"""Room plumbing shared by evens/halfsies/lanterns: seats, reconnect, rematch."""
import pytest
from fastapi.testclient import TestClient

from src import duo, store
from src.main import app
import src.halfsies.app as halfsies_app


@pytest.fixture
def c():
    # One shared portal: every socket's handler must run on the same event loop,
    # as in production (otherwise cross-socket sends race between threads).
    with TestClient(app) as client:
        yield client


def _hello(ws, name, code="", token=""):
    ws.send_json({"type": "hello", "name": name, "code": code, "token": token})
    joined = ws.receive_json()
    assert joined["type"] == "joined", joined
    return joined


def _state(ws):
    while True:
        m = ws.receive_json()
        assert m["type"] != "error", m
        if m["type"] == "state":
            return m


def test_two_players_play_halfsies_with_rematch_and_reconnect(monkeypatch, c):
    store.configure(None)
    monkeypatch.setattr(duo, "COUNTDOWN_S", 0)
    with c.websocket_connect("/halfsies/ws") as a:
        ja = _hello(a, "David")
        _state(a)
        with c.websocket_connect("/halfsies/ws") as b:
            jb = _hello(b, "Steph", ja["code"])
            assert jb["seat"] == 1
            assert _state(b)["players"][0]["name"] == "David"
            _state(a)
            a.send_json({"type": "start"})
            while _state(a)["phase"] != "play":
                pass
            while _state(b)["phase"] != "play":
                pass
            for _ in range(7):
                room = halfsies_app.app.state.rooms[ja["code"]]
                g = room.game
                who = g.turn
                (a if who == 0 else b).send_json({"type": "act", "do": "bid", "amount": 1})
                _state(a); _state(b)
                (b if who == 0 else a).send_json({"type": "act", "do": "letgo"})
                _state(a); _state(b)
                a.send_json({"type": "act", "do": "next"})
                sa = _state(a); _state(b)
            assert sa["phase"] == "over"
            assert sa["tally"]["games"] == 1
            assert sa["tally"]["a_wins"] + sa["tally"]["b_wins"] <= 1

        # Steph's phone sleeps; David sees her offline, then she reconnects to seat 1.
        st = _state(a)
        assert st["players"][1]["online"] is False
        with c.websocket_connect("/halfsies/ws") as b2:
            jb2 = _hello(b2, "Steph", ja["code"], jb["token"])
            assert jb2["seat"] == 1
            assert _state(b2)["phase"] == "over"
            b2.send_json({"type": "rematch"})
            while _state(b2)["phase"] != "play":
                pass


def test_unknown_code_without_token_errors_and_full_room(c):
    with c.websocket_connect("/evens/ws") as x:
        x.send_json({"type": "hello", "name": "x", "code": "QQQQ"})
        assert x.receive_json()["type"] == "error"
    with c.websocket_connect("/evens/ws") as a:
        code = _hello(a, "a")["code"]
        with c.websocket_connect("/evens/ws") as b:
            _hello(b, "b", code)
            with c.websocket_connect("/evens/ws") as z:
                z.send_json({"type": "hello", "name": "z", "code": code})
                m = z.receive_json()
                assert m["type"] == "error" and "full" in m["msg"]


def test_token_rebuilds_room_after_restart(c):
    with c.websocket_connect("/lanterns/ws") as a:
        j = _hello(a, "David", "ZZZZ", "tok123")
        assert j["code"] == "ZZZZ" and j["seat"] == 0


def test_head_to_head_counts_each_game_once():
    store.configure(None)
    store.record_game("evens", "g1", "David", True, "duo", "Steph")
    store.record_game("evens", "g2", "Steph", False, "duo", "David")
    store.record_game("evens", "g1", "david", False, "duo", "steph")
    store.record_game("evens", "g2", "steph", True, "duo", "david")
    store.record_game("evens", "g3", "Other", True, "duo", "David")
    t = store.head_to_head("evens", "David", "Steph")
    assert t["games"] == 2 and t["a_wins"] == 1 and t["b_wins"] == 1
