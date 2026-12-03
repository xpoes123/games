"""Shared plumbing for the 2-player phone games (evens, halfsies, tandem).

A room has two seats. Each seat is held by a random token the browser keeps in
localStorage, so a phone that sleeps (or a service restart) reconnects to the
same seat instead of becoming a stranger. Game rules live in a per-game class:

    class Game:
        over: bool
        def __init__(self, prev: "Game | None"): ...      # prev = last game in this room
        def view(self, seat: int) -> dict: ...            # what that phone may see
        def act(self, seat: int, msg: dict) -> str | None # error text, or None
        def result(self) -> dict: ...                     # {"winner": 0|1|None, "coop": bool, "duration": s|None}

Game.act is synchronous and every handler runs on one event loop, so a
"first claim wins" race is decided by message arrival order with no locks.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src import auth, store

log = logging.getLogger("duo")
COUNTDOWN_S = 3
ROOM_TTL_S = 6 * 3600  # rooms with nobody connected are swept after this


@dataclass
class Seat:
    name: str
    token: str
    guest_id: str = ""
    ws: object = None


@dataclass
class Room:
    code: str
    seats: list = field(default_factory=lambda: [None, None])
    phase: str = "lobby"  # lobby | countdown | play | over
    game: object = None
    tally: dict = field(default_factory=dict)
    last_seen: float = field(default_factory=time.time)
    countdown_task: object = field(default=None, repr=False)


def _token() -> str:
    return secrets.token_urlsafe(16)  # seat-reclaim credential: must be unguessable


def make_app(slug: str, title: str, game_cls, static_dir: Path) -> FastAPI:
    app = FastAPI(title=f"{title} — games.djiang.xyz", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=static_dir), name="static")
    rooms: dict[str, Room] = {}
    app.state.rooms = rooms

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(static_dir / "index.html", headers={"Cache-Control": "no-cache"})

    def sweep() -> None:
        now = time.time()
        for code, r in list(rooms.items()):
            if not any(s and s.ws for s in r.seats) and now - r.last_seen > ROOM_TTL_S:
                rooms.pop(code, None)

    def new_room(code: str = "") -> Room:
        sweep()
        while not code or code in rooms:
            code = "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ", k=4))
        rooms[code] = Room(code=code)
        return rooms[code]

    def refresh_tally(room: Room) -> None:
        if all(room.seats):
            a, b = room.seats
            room.tally = store.head_to_head(slug, a.name, b.name)
        else:
            room.tally = {}

    def state_for(room: Room, seat: int) -> dict:
        players = [
            {"name": s.name, "online": bool(s.ws)} if s else None for s in room.seats
        ]
        return {
            "type": "state",
            "code": room.code,
            "seat": seat,
            "phase": room.phase,
            "players": players,
            "tally": room.tally,
            "game": room.game.view(seat) if room.game else None,
            "result": room.game.result() if room.game and room.phase == "over" else None,
        }

    async def send(seat: Seat | None, payload: dict) -> None:
        if seat and seat.ws:
            try:
                await seat.ws.send_text(json.dumps(payload))
            except Exception as e:
                log.warning("send failed: %r", e)

    async def broadcast_state(room: Room) -> None:
        room.last_seen = time.time()
        for i, s in enumerate(room.seats):
            await send(s, state_for(room, i))

    def finish(room: Room) -> None:
        room.phase = "over"
        res = room.game.result()
        a, b = room.seats
        if not (a and b):
            return
        for i, (me, them) in enumerate(((a, b), (b, a))):
            won = bool(res.get("coop") and res.get("winner") is not None) or res.get("winner") == i
            store.record_game(slug, me.guest_id, me.name, won, "coop" if res.get("coop") else "duo",
                              them.name, res.get("duration"), res.get("score"))
        refresh_tally(room)

    async def start(room: Room) -> None:
        if room.phase in ("countdown", "play") or not all(room.seats):
            return
        room.phase = "countdown"
        await broadcast_state(room)
        for s in room.seats:
            await send(s, {"type": "countdown", "seconds": COUNTDOWN_S})

        async def go() -> None:
            await asyncio.sleep(COUNTDOWN_S)
            if room.phase != "countdown":
                return
            room.game = game_cls(room.game)
            room.phase = "play"
            await broadcast_state(room)

        room.countdown_task = asyncio.create_task(go())

    @app.websocket("/ws")
    async def ws(sock: WebSocket) -> None:
        await sock.accept()
        try:
            hello = json.loads(await sock.receive_text())
            name = (str(hello.get("name") or "").strip()[:16]) or "player"
            code = str(hello.get("code") or "").strip().upper()[:4]
            token = str(hello.get("token") or "")[:40]
        except Exception:
            await sock.close(code=4400)
            return

        room = rooms.get(code)
        if code and room is None:
            if not token:
                await sock.send_text(json.dumps({"type": "error", "fatal": True,
                                                 "msg": f"no room called {code}"}))
                await sock.close()
                return
            room = new_room(code)  # service restarted under us: rebuild the room, keep the seat
        elif room is None:
            room = new_room()

        seat_i = next((i for i, s in enumerate(room.seats) if s and token and s.token == token), None)
        if seat_i is None:
            seat_i = next((i for i, s in enumerate(room.seats) if s is None), None)
            if seat_i is None:
                await sock.send_text(json.dumps({"type": "error", "fatal": True,
                                                 "msg": f"room {room.code} is full"}))
                await sock.close()
                return
            room.seats[seat_i] = Seat(name=name, token=token or _token())
        me = room.seats[seat_i]
        old = me.ws
        me.ws, me.name = sock, name
        if old is not None and old is not sock:
            try:
                await old.close(code=4001)  # same phone, newer tab/connection wins
            except Exception:
                pass
        ident = auth.identity(sock.cookies)
        me.guest_id = ident["guest_id"]
        if ident["discord_id"]:
            store.link_guest(me.guest_id, ident["discord_id"])
        refresh_tally(room)
        await send(me, {"type": "joined", "code": room.code, "token": me.token, "seat": seat_i})
        await broadcast_state(room)

        try:
            while True:
                msg = json.loads(await sock.receive_text())
                kind = msg.get("type")
                if kind == "ping":
                    await send(me, {"type": "pong"})
                elif kind in ("start", "rematch"):
                    await start(room)
                elif kind == "leave":
                    room.seats[seat_i] = None
                    if room.phase != "lobby":
                        room.phase, room.game = "lobby", None
                    refresh_tally(room)
                    me.ws = None
                    await broadcast_state(room)
                    await sock.close()
                    return
                elif kind == "act" and room.phase == "play" and room.game:
                    err = room.game.act(seat_i, msg)
                    if err:
                        await send(me, {"type": "error", "msg": err})
                        continue
                    if room.game.over:
                        finish(room)
                    await broadcast_state(room)
        except (WebSocketDisconnect, RuntimeError, ValueError):
            pass
        finally:
            if me.ws is sock:
                me.ws = None
                await broadcast_state(room)

    return app
