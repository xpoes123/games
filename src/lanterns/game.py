"""Lanterns: a co-op night where you can see your partner's lanterns, never your own.

Each lantern has a colour and a symbol (4 x 4, two copies of each = 32). On
your turn you either
  - whisper: spend a whisper to point out every lantern in your partner's hand
    that has one colour or one symbol,
  - release a pair: one of YOUR lanterns (unseen) with one of THEIRS. Sharing
    a colour or a symbol scores 1; an exact twin scores 3 and earns a whisper
    back. Sharing nothing blows out a candle; lose all three and the night ends,
  - let one go: discard one of your own lanterns to earn a whisper back.
When the deck runs dry, each of you gets one last turn.
"""
from __future__ import annotations

import random
import time

COLOURS = ["rose", "gold", "jade", "iris"]
SYMBOLS = ["moon", "star", "leaf", "drop"]
COPIES = 2
HAND = 4
MAX_WHISPERS = 5
CANDLES = 3


def make_deck(rng: random.Random) -> list[dict]:
    deck = [{"colour": c, "symbol": s} for c in COLOURS for s in SYMBOLS for _ in range(COPIES)]
    rng.shuffle(deck)
    return deck


def match_score(a: dict, b: dict) -> int:
    same_c, same_s = a["colour"] == b["colour"], a["symbol"] == b["symbol"]
    return 3 if same_c and same_s else 1 if same_c or same_s else 0


class Game:
    def __init__(self, prev=None, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.first = 1 - prev.first if isinstance(prev, Game) else 0
        self.deck = make_deck(self.rng)
        self.hands: list[list[dict]] = [[], []]
        self._uid = 0
        for seat in (0, 1):
            for _ in range(HAND):
                self._draw(seat)
        self.turn = self.first
        self.whispers = MAX_WHISPERS
        self.candles = CANDLES
        self.score = 0
        self.pairs = 0
        self.twins = 0
        self.final_turns: int | None = None  # counts down once the deck is empty
        self.last: dict | None = None
        self.moves = 0
        self.over = False
        self.end_reason = ""
        self.t0 = time.time()

    def _draw(self, seat: int) -> None:
        if not self.deck:
            return
        card = dict(self.deck.pop())
        self._uid += 1
        card["id"] = self._uid
        card["maybe_c"] = list(COLOURS)  # what the holder can still rule in
        card["maybe_s"] = list(SYMBOLS)
        card["hinted"] = False
        self.hands[seat].append(card)

    def _find(self, seat: int, cid) -> int | None:
        return next((i for i, c in enumerate(self.hands[seat]) if c["id"] == cid), None)

    def act(self, seat: int, msg: dict) -> str | None:
        if self.over:
            return "the night is over"
        if seat != self.turn:
            return "it's your partner's turn"
        do = msg.get("do")
        other = 1 - seat
        if do == "whisper":
            if self.whispers <= 0:
                return "no whispers left: let a lantern go to earn one"
            kind, value = msg.get("kind"), msg.get("value")
            key = {"colour": "colour", "symbol": "symbol"}.get(kind)
            if key is None or value not in (COLOURS if key == "colour" else SYMBOLS):
                return "bad whisper"
            hits = [c for c in self.hands[other] if c[key] == value]
            if not hits:
                return f"they have no {value} lanterns"
            maybe = "maybe_c" if key == "colour" else "maybe_s"
            for c in self.hands[other]:
                if c[key] == value:
                    c[maybe] = [value]
                    c["hinted"] = True
                elif value in c[maybe]:
                    c[maybe] = [v for v in c[maybe] if v != value]
            self.whispers -= 1
            self.last = {"by": seat, "do": "whisper", "kind": key, "value": value,
                         "ids": [c["id"] for c in hits]}
        elif do == "pair":
            mi, ti = self._find(seat, msg.get("mine")), self._find(other, msg.get("theirs"))
            if mi is None or ti is None:
                return "pick one of yours and one of theirs"
            mine, theirs = self.hands[seat].pop(mi), self.hands[other].pop(ti)
            pts = match_score(mine, theirs)
            self.score += pts
            if pts:
                self.pairs += 1
            if pts == 3:
                self.twins += 1
                self.whispers = min(MAX_WHISPERS, self.whispers + 1)
            if pts == 0:
                self.candles -= 1
            self.last = {"by": seat, "do": "pair", "points": pts,
                         "cards": [_public(mine), _public(theirs)]}
            self._draw(seat)
            self._draw(other)
        elif do == "letgo":
            mi = self._find(seat, msg.get("mine"))
            if mi is None:
                return "pick one of your lanterns"
            card = self.hands[seat].pop(mi)
            self.whispers = min(MAX_WHISPERS, self.whispers + 1)
            self.last = {"by": seat, "do": "letgo", "cards": [_public(card)]}
            self._draw(seat)
        else:
            return "unknown action"
        self.moves += 1
        self.last["n"] = self.moves
        self._advance()
        return None

    def _advance(self) -> None:
        if self.candles <= 0:
            self.over, self.end_reason = True, "the wind blew out every candle"
            return
        if self.final_turns is not None:
            self.final_turns -= 1
        elif not self.deck:
            self.final_turns = 2  # this turn's draw emptied it: one last turn each
        if self.final_turns == 0 or not (self.hands[0] and self.hands[1]):
            self.over, self.end_reason = True, "the last lantern drifted off"
            return
        self.turn = 1 - self.turn

    def view(self, seat: int) -> dict:
        other = 1 - seat
        mine = [{"id": c["id"], "maybe_c": c["maybe_c"], "maybe_s": c["maybe_s"],
                 "hinted": c["hinted"],
                 **({"colour": c["colour"], "symbol": c["symbol"]} if self.over else {})}
                for c in self.hands[seat]]
        theirs = [{**_public(c), "id": c["id"], "maybe_c": c["maybe_c"], "maybe_s": c["maybe_s"],
                   "hinted": c["hinted"]} for c in self.hands[other]]
        return {"mine": mine, "theirs": theirs, "turn": self.turn, "deck": len(self.deck),
                "whispers": self.whispers, "max_whispers": MAX_WHISPERS,
                "candles": self.candles, "max_candles": CANDLES, "score": self.score,
                "pairs": self.pairs, "twins": self.twins, "last": self.last,
                "final_turns": self.final_turns, "over": self.over, "end_reason": self.end_reason,
                "moves": self.moves, "colours": COLOURS, "symbols": SYMBOLS}

    def result(self) -> dict:
        return {"winner": 0, "coop": True, "score": self.score, "pairs": self.pairs,
                "twins": self.twins, "reason": self.end_reason,
                "duration": round(time.time() - self.t0, 1)}


def _public(c: dict) -> dict:
    return {"colour": c["colour"], "symbol": c["symbol"]}
