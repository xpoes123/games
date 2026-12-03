import random

from src.halfsies.game import ROUNDS, Game


def test_bidding_and_resolution():
    g = Game(rng=random.Random(1))
    g.halves = [6, 4]
    assert g.turn == 0
    assert g.act(1, {"do": "bid", "amount": 3}) == "not your turn"
    assert g.act(0, {"do": "letgo"}) == "open with a bid first"
    assert g.act(0, {"do": "bid", "amount": 3}) is None
    assert g.act(1, {"do": "bid", "amount": 3})  # must beat the price
    assert g.act(1, {"do": "bid", "amount": 4}) is None
    assert g.act(0, {"do": "letgo"}) is None
    # seat 1 bought a 10 for 4: banks 6; seat 0 pockets 4
    assert g.scores == [4, 6]
    assert g.resolved["buyer"] == 1
    assert g.view(0)["theirs"] == 4


def test_hidden_half_until_resolved():
    g = Game(rng=random.Random(2))
    assert g.view(0)["theirs"] is None and g.view(1)["theirs"] is None
    assert g.view(0)["mine"] == g.halves[0]
    assert g.view(1)["mine"] == g.halves[1]


def test_full_game_and_opener_alternates():
    g = Game(rng=random.Random(3))
    openers = []
    while not g.over:
        openers.append(g.opener)
        g.act(g.turn, {"do": "bid", "amount": 2})
        g.act(g.turn, {"do": "letgo"})
        assert g.act(0, {"do": "next"}) is None
    assert len(openers) == ROUNDS
    assert openers[:3] == [0, 1, 0]
    assert sum(g.scores) == sum(h["worth"] for h in g.history)
    g2 = Game(prev=g)
    assert g2.opener == 1


def test_next_only_after_resolution_and_no_bid_after():
    g = Game(rng=random.Random(4))
    assert g.act(0, {"do": "next"}) == "round still going"
    g.act(0, {"do": "bid", "amount": 1})
    g.act(1, {"do": "letgo"})
    assert g.act(1, {"do": "bid", "amount": 5}) == "round is over"
    assert g.act(0, {"do": "bid", "amount": "x"}) == "round is over"
