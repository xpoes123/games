"""Halfsies: auction a treasure when each of you knows only half its worth.

Each round a treasure is worth A + B. Seat 0 secretly sees A, seat 1 sees B
(each 1-9). Players alternate raising the price; when one lets go, the other
buys it at the current price. The buyer banks (worth - price) and the player
who let go pockets the price, so buying only beats letting go when the price
is under half the worth. Your bids leak your half; bluffing pushes the
other player into overpaying.
"""
from __future__ import annotations

import random
import time

ROUNDS = 7
HALF_MIN, HALF_MAX = 1, 9
MAX_PRICE = 40


class Game:
    def __init__(self, prev=None, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        # Alternate who opens the first round from game to game.
        self.first = 1 - prev.first if isinstance(prev, Game) else 0
        self.scores = [0, 0]
        self.history: list[dict] = []
        self.round = 0
        self.over = False
        self.t0 = time.time()
        self._deal()

    def _deal(self) -> None:
        self.round += 1
        self.halves = [self.rng.randint(HALF_MIN, HALF_MAX) for _ in range(2)]
        self.opener = (self.first + self.round - 1) % 2
        self.turn = self.opener
        self.price = 0
        self.high: int | None = None
        self.bids: list[dict] = []
        self.resolved: dict | None = None  # set when the round is decided, until "next"

    def act(self, seat: int, msg: dict) -> str | None:
        do = msg.get("do")
        if do == "next":
            if not self.resolved:
                return "round still going"
            if self.round >= ROUNDS:
                self.over = True
            else:
                self._deal()
            return None
        if self.resolved:
            return "round is over"
        if seat != self.turn:
            return "not your turn"
        if do == "bid":
            try:
                amt = int(msg.get("amount"))
            except (TypeError, ValueError):
                return "bad bid"
            if amt <= self.price or amt > MAX_PRICE:
                return f"bid more than {self.price}"
            self.price, self.high = amt, seat
            self.bids.append({"seat": seat, "amount": amt})
            self.turn = 1 - seat
            return None
        if do == "letgo":
            if self.high is None:
                return "open with a bid first"
            self._resolve(buyer=self.high)
            return None
        return "unknown action"

    def _resolve(self, buyer: int) -> None:
        worth = sum(self.halves)
        self.scores[buyer] += worth - self.price
        self.scores[1 - buyer] += self.price
        self.resolved = {"round": self.round, "halves": list(self.halves), "worth": worth,
                         "price": self.price, "buyer": buyer,
                         "gain": [worth - self.price if s == buyer else self.price for s in (0, 1)]}
        self.history.append(self.resolved)
        self.turn = None

    def view(self, seat: int) -> dict:
        return {
            "round": self.round, "rounds": ROUNDS,
            "mine": self.halves[seat],
            "theirs": self.halves[1 - seat] if self.resolved else None,
            "price": self.price, "high": self.high, "turn": self.turn,
            "opener": self.opener, "bids": self.bids,
            "scores": self.scores, "resolved": self.resolved,
            "history": self.history, "last_round": self.round >= ROUNDS,
            "max_price": MAX_PRICE,
        }

    def result(self) -> dict:
        a, b = self.scores
        return {"winner": None if a == b else (0 if a > b else 1), "coop": False,
                "scores": self.scores, "duration": round(time.time() - self.t0, 1)}
