"""Evens: race to pick cards where every colour shows up an even number of times.

Each card is a non-empty subset of 6 colours (a 6-bit number, 63 cards). A
claim is valid when the XOR of the chosen cards is 0. Any 7 cards in a 6-bit
space are linearly dependent, so a full table of 7 always has a claim. All 63
cards XOR to 0 and every claim XORs to 0, so whatever is left at the end is
itself a claim: the game always ends with an empty table.
"""
from __future__ import annotations

import random
import time
from itertools import combinations

N_COLOURS = 6
TABLE = 7


def xor_all(cards) -> int:
    x = 0
    for c in cards:
        x ^= c
    return x


def find_claim(table: list[int]) -> list[int] | None:
    """Smallest non-empty subset of table cards that XORs to 0."""
    cards = [c for c in table if c]
    for k in range(1, len(cards) + 1):
        for combo in combinations(cards, k):
            if xor_all(combo) == 0:
                return list(combo)
    return None


class Game:
    def __init__(self, prev=None, rng: random.Random | None = None):
        rng = rng or random.Random()
        self.deck = list(range(1, 2 ** N_COLOURS))
        rng.shuffle(self.deck)
        self.table: list[int] = [self.deck.pop() for _ in range(TABLE)]
        self.scores = [0, 0]
        self.claims = 0
        self.last = None  # {"seat", "cards", "n"} for the claim flash
        self.over = False
        self.t0 = time.time()
        self.last_claim_at = self.t0

    def act(self, seat: int, msg: dict) -> str | None:
        if msg.get("do") != "claim":
            return "unknown action"
        try:
            cards = [int(c) for c in msg.get("cards", [])]
        except (TypeError, ValueError):
            return "bad cards"
        if not cards or len(set(cards)) != len(cards):
            return "pick some cards"
        if any(c not in self.table for c in cards):
            return "too slow!"
        if xor_all(cards) != 0:
            return "not even yet"
        for c in cards:
            i = self.table.index(c)
            self.table[i] = self.deck.pop() if self.deck else 0
        self.scores[seat] += len(cards)
        self.claims += 1
        self.last = {"seat": seat, "cards": cards, "n": self.claims}
        self.last_claim_at = time.time()
        if not any(self.table):
            self.over = True
        return None

    def view(self, seat: int) -> dict:
        return {
            "table": self.table,
            "deck": len(self.deck),
            "scores": self.scores,
            "last": self.last,
            "over": self.over,
            "since_claim": round(time.time() - self.last_claim_at, 1),
            "nudge": (find_claim(self.table) or [None])[0],
        }

    def result(self) -> dict:
        a, b = self.scores
        return {"winner": None if a == b else (0 if a > b else 1), "coop": False,
                "scores": self.scores, "duration": round(time.time() - self.t0, 1)}
