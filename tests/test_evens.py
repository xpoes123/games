import random

from src.evens.game import Game, find_claim, xor_all


def test_full_table_always_has_claim():
    rng = random.Random(1)
    for _ in range(200):
        g = Game(rng=rng)
        assert find_claim(g.table) is not None


def test_bad_claims_rejected():
    g = Game(rng=random.Random(2))
    odd = [g.table[0]]
    assert g.act(0, {"do": "claim", "cards": odd}) == "not even yet"
    assert g.act(0, {"do": "claim", "cards": [999]}) == "too slow!"
    assert g.act(0, {"do": "claim", "cards": []})
    assert g.act(0, {"do": "claim", "cards": [g.table[0], g.table[0]]})
    assert g.scores == [0, 0]


def test_second_identical_claim_is_too_slow():
    g = Game(rng=random.Random(3))
    claim = find_claim(g.table)
    assert g.act(1, {"do": "claim", "cards": claim}) is None
    assert g.scores[1] == len(claim)
    assert g.act(0, {"do": "claim", "cards": claim}) in ("too slow!", "not even yet")


def test_game_plays_to_empty_table():
    rng = random.Random(4)
    g = Game(rng=rng)
    seat = 0
    while not g.over:
        claim = find_claim(g.table)
        assert claim, "table stuck without a claim"
        assert g.act(seat, {"do": "claim", "cards": claim}) is None
        seat = 1 - seat
    assert sum(g.scores) == 63
    assert not any(g.table) and not g.deck
    assert g.result()["winner"] in (0, 1, None)


def test_xor():
    assert xor_all([0b101, 0b011, 0b110]) == 0
