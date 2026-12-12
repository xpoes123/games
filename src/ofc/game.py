"""Open-face Chinese poker, Pineapple, with two jokers. One Game = one hand.

Each player builds three rows: top (3 cards) <= middle (5) <= bottom (5).
First deal is 5 cards, all placed; then four deals of 3: place 2, burn 1.
Both players place at the same time and see each other's board after each set.

Jokers are fully wild (any card, duplicates allowed, so five of a kind exists).
A joker takes the best value that doesn't foul: bottom is maximised first,
then middle under bottom, then top under middle.

Fantasyland: QQ+ on top (unfouled) deals 14/15/16/17 cards (QQ/KK/AA/trips)
next hand, set all at once, hidden from the opponent until the end. Stay in
with trips on top, a full house+ in the middle, or quads+ on the bottom (14).
"""
from __future__ import annotations

import random
import time
from collections import Counter
from itertools import product

RANKS = "23456789TJQKA"
SUITS = "shdc"
JOKERS = ["X1", "X2"]
ROWS = {"top": 3, "mid": 5, "bot": 5}
ALL52 = [r + s for r in RANKS for s in SUITS]

HIGH, PAIR, TWO_PAIR, TRIPS, STRAIGHT, FLUSH, FULL, QUADS, SF, FIVE = range(10)
CAT_NAMES = ["high card", "pair", "two pair", "trips", "straight", "flush",
             "full house", "quads", "straight flush", "five of a kind"]
MID_ROYALTY = {TRIPS: 2, STRAIGHT: 4, FLUSH: 8, FULL: 12, QUADS: 20, SF: 30, FIVE: 60}
BOT_ROYALTY = {STRAIGHT: 2, FLUSH: 4, FULL: 6, QUADS: 10, SF: 15, FIVE: 30}
ROYAL = {"mid": 50, "bot": 25}


def rank(c: str) -> int:
    return RANKS.index(c[0]) + 2


def key(cards: list[str]) -> tuple:
    """Comparable strength. 3-card keys compare correctly against 5-card ones
    (a shorter tuple that is a prefix loses, so QQK on top < QQK54 in the middle)."""
    counts = Counter(rank(c) for c in cards)
    groups = sorted(counts.items(), key=lambda g: (g[1], g[0]), reverse=True)
    order = [r for r, n in groups for _ in range(n)]
    shape = [n for _, n in groups]
    if len(cards) == 3:
        return ((TRIPS if shape[0] == 3 else PAIR if shape[0] == 2 else HIGH), *order)
    flush = len({c[1] for c in cards}) == 1
    ranks = sorted(counts, reverse=True)
    straight = len(ranks) == 5 and (ranks[0] - ranks[4] == 4 or ranks == [14, 5, 4, 3, 2])
    if straight:
        high = 5 if ranks[0] == 14 and ranks[1] == 5 else ranks[0]
        return (SF if flush else STRAIGHT, high)
    if shape[0] == 5:
        return (FIVE, *order)
    if shape[0] == 4:
        return (QUADS, *order)
    if shape[:2] == [3, 2]:
        return (FULL, *order)
    if flush:
        return (FLUSH, *order)
    if shape[0] == 3:
        return (TRIPS, *order)
    if shape[:2] == [2, 2]:
        return (TWO_PAIR, *order)
    return (PAIR if shape[0] == 2 else HIGH, *order)


def best(cards: list[str], cap: tuple | None = None) -> tuple | None:
    """Strongest key with jokers filled in, no stronger than cap. None if impossible."""
    real = [c for c in cards if c not in JOKERS]
    n = len(cards) - len(real)
    # ponytail: brute force, 52^2 = 2704 evals worst case per row; fine for 2 players
    top = None
    for fill in product(ALL52, repeat=n):
        k = key(real + list(fill))
        if (cap is None or k <= cap) and (top is None or k > top):
            top = k
    return top


def name(k: tuple) -> str:
    r = lambda v: RANKS[v - 2]
    cat = k[0]
    if cat in (STRAIGHT, SF):
        return "royal flush" if cat == SF and k[1] == 14 else f"{r(k[1])}-high {CAT_NAMES[cat]}"
    if cat == HIGH:
        return f"{r(k[1])} high"
    if cat == PAIR:
        return f"pair of {r(k[1])}s"
    if cat == TWO_PAIR:
        return f"{r(k[1])}s and {r(k[3])}s"
    if cat == FLUSH:
        return f"{r(k[1])}-high flush"
    if cat == FULL:
        return f"{r(k[1])}s full of {r(k[4])}s"
    return f"{CAT_NAMES[cat]}, {r(k[1])}s"


def royalty(row: str, k: tuple) -> int:
    cat = k[0]
    if row == "top":
        if cat == TRIPS:
            return k[1] + 8  # 222 = 10 ... AAA = 22
        return max(0, k[1] - 5) if cat == PAIR else 0  # 66 = 1 ... AA = 9
    if cat == SF and k[1] == 14:
        return ROYAL[row]
    return (MID_ROYALTY if row == "mid" else BOT_ROYALTY).get(cat, 0)


def evaluate(board: dict) -> dict:
    bot = best(board["bot"])
    mid = best(board["mid"], bot)
    top = best(board["top"], mid) if mid else None
    if top is None:
        return {"foul": True, "keys": None, "royalties": [0, 0, 0], "names": [
            name(best(board[r])) for r in ROWS]}
    keys = [top, mid, bot]
    return {"foul": False, "keys": keys, "names": [name(k) for k in keys],
            "royalties": [royalty(r, k) for r, k in zip(ROWS, keys)]}


def compare(e0: dict, e1: dict) -> dict:
    """Points for seat 0 (seat 1 gets the negation), with per-row results."""
    roy = [sum(e0["royalties"]), sum(e1["royalties"])]
    if e0["foul"] and e1["foul"]:
        return {"points": 0, "rows": [0, 0, 0], "scoop": 0}
    if e0["foul"] or e1["foul"]:
        sign = -1 if e0["foul"] else 1
        return {"points": sign * 6 + roy[0] - roy[1], "rows": [sign] * 3, "scoop": sign}
    rows = [(a > b) - (a < b) for a, b in zip(e0["keys"], e1["keys"])]
    scoop = 1 if rows == [1, 1, 1] else -1 if rows == [-1, -1, -1] else 0
    return {"points": sum(rows) + 3 * scoop + roy[0] - roy[1], "rows": rows, "scoop": scoop}


def fantasy_cards(e: dict, in_fl: bool) -> int:
    if e["foul"]:
        return 0
    top, mid, bot = e["keys"]
    if in_fl:
        return 14 if top[0] == TRIPS or mid[0] >= FULL or bot[0] >= QUADS else 0
    if top[0] == TRIPS:
        return 17
    return {12: 14, 13: 15, 14: 16}.get(top[1], 0) if top[0] == PAIR else 0


class Game:
    def __init__(self, prev=None, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        old = prev if isinstance(prev, Game) else None
        self.totals = list(old.totals) if old else [0, 0]
        self.fl = list(old.next_fl) if old else [0, 0]
        self.hand_no = old.hand_no + 1 if old else 1
        self.deck = ALL52 + JOKERS
        self.rng.shuffle(self.deck)
        self.boards = [{r: [] for r in ROWS} for _ in range(2)]
        self.hands: list[list[str]] = [[], []]
        self.discards: list[list[str]] = [[], []]
        self.sets = [0, 0]
        self.over = False
        self.evals = None
        self.outcome = None
        self.next_fl = [0, 0]
        self.t0 = time.time()
        for s in (0, 1):
            self._deal(s, self.fl[s] or 5)

    def _deal(self, seat: int, n: int) -> None:
        self.hands[seat] = [self.deck.pop() for _ in range(n)]

    def _full(self, seat: int) -> bool:
        return all(len(self.boards[seat][r]) == n for r, n in ROWS.items())

    def need(self, seat: int) -> int:
        if not self.hands[seat]:
            return 0
        return 13 if self.fl[seat] else 5 if self.sets[seat] == 0 else 2

    def act(self, seat: int, msg: dict) -> str | None:
        if self.over:
            return "the hand is over"
        if msg.get("do") != "set":
            return "unknown action"
        if not self.hands[seat]:
            return "waiting for the next cards"
        place = msg.get("place")
        if not isinstance(place, dict) or any(c not in self.hands[seat] for c in place):
            return "those aren't your cards"
        if any(r not in ROWS for r in place.values()):
            return "bad row"
        if len(place) != self.need(seat):
            return f"place exactly {self.need(seat)} cards"
        board = self.boards[seat]
        for r, n in ROWS.items():
            if len(board[r]) + sum(v == r for v in place.values()) > n:
                return f"the {r} row only holds {n}"
        for c, r in place.items():
            board[r].append(c)
        self.discards[seat] += [c for c in self.hands[seat] if c not in place]
        self.hands[seat] = []
        self.sets[seat] += 1
        self._advance()
        return None

    def _advance(self) -> None:
        if self._full(0) and self._full(1):
            self._finish()
            return
        # Normal players move in lock-step; a fantasyland player never waits.
        normal = [s for s in (0, 1) if not self.fl[s]]
        if all(not self.hands[s] for s in normal):
            for s in normal:
                if not self._full(s):
                    self._deal(s, 3)

    def _finish(self) -> None:
        self.evals = [evaluate(b) for b in self.boards]
        self.outcome = compare(*self.evals)
        p = self.outcome["points"]
        self.totals = [self.totals[0] + p, self.totals[1] - p]
        self.next_fl = [fantasy_cards(e, bool(f)) for e, f in zip(self.evals, self.fl)]
        self.over = True

    def view(self, seat: int) -> dict:
        opp = 1 - seat
        hide_opp = self.fl[opp] and not self.over
        v = {
            "hand_no": self.hand_no, "over": self.over,
            "me": {"board": self.boards[seat], "hand": self.hands[seat], "need": self.need(seat),
                   "discards": self.discards[seat], "fl": self.fl[seat]},
            "opp": {"board": {r: ["??"] * len(c) for r, c in self.boards[opp].items()} if hide_opp
                    else self.boards[opp],
                    "thinking": bool(self.hands[opp]), "fl": self.fl[opp]},
            "totals": [self.totals[seat], self.totals[opp]],
        }
        if self.over:
            sign = 1 if seat == 0 else -1
            o = self.outcome
            v["result"] = {
                "me": _pub(self.evals[seat]), "opp": _pub(self.evals[opp]),
                "rows": [r * sign for r in o["rows"]], "scoop": o["scoop"] * sign,
                "points": o["points"] * sign,
                "next_fl": [self.next_fl[seat], self.next_fl[opp]],
            }
            v["opp"]["discards"] = self.discards[opp]
        return v

    def result(self) -> dict:
        p = self.outcome["points"] if self.outcome else 0
        return {"winner": 0 if p > 0 else 1 if p < 0 else None, "coop": False,
                "duration": round(time.time() - self.t0, 1)}


def _pub(e: dict) -> dict:
    return {"foul": e["foul"], "names": e["names"], "royalties": e["royalties"]}
