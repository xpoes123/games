import random

from src.lanterns.game import HAND, MAX_WHISPERS, Game, match_score


def _card(c, s):
    return {"colour": c, "symbol": s}


def test_match_score():
    assert match_score(_card("rose", "moon"), _card("rose", "moon")) == 3
    assert match_score(_card("rose", "moon"), _card("rose", "star")) == 1
    assert match_score(_card("rose", "moon"), _card("gold", "moon")) == 1
    assert match_score(_card("rose", "moon"), _card("gold", "star")) == 0


def test_own_cards_hidden_partner_visible():
    g = Game(rng=random.Random(1))
    v = g.view(0)
    assert len(v["mine"]) == HAND and all("colour" not in c for c in v["mine"])
    assert all("colour" in c for c in v["theirs"])


def test_whisper_marks_and_eliminates():
    g = Game(rng=random.Random(2))
    target = g.hands[1][0]["colour"]
    assert g.act(1, {"do": "whisper", "kind": "colour", "value": target}) == "it's your partner's turn"
    assert g.act(0, {"do": "whisper", "kind": "colour", "value": target}) is None
    assert g.whispers == MAX_WHISPERS - 1
    for c in g.hands[1]:
        if c["colour"] == target:
            assert c["maybe_c"] == [target] and c["hinted"]
        else:
            assert target not in c["maybe_c"]
    assert g.turn == 1


def test_whisper_needs_a_hit_and_tokens():
    g = Game(rng=random.Random(3))
    have = {c["symbol"] for c in g.hands[1]}
    missing = next(s for s in ("moon", "star", "leaf", "drop") if s not in have) if len(have) < 4 else None
    if missing:
        assert g.act(0, {"do": "whisper", "kind": "symbol", "value": missing})
    g.whispers = 0
    assert "no whispers" in g.act(0, {"do": "whisper", "kind": "symbol", "value": g.hands[1][0]["symbol"]})


def test_pair_scoring_candles_and_twin_refund():
    g = Game(rng=random.Random(4))
    g.whispers = 3
    g.hands[0][0].update(colour="rose", symbol="moon")
    g.hands[1][0].update(colour="rose", symbol="moon")
    assert g.act(0, {"do": "pair", "mine": g.hands[0][0]["id"], "theirs": g.hands[1][0]["id"]}) is None
    assert g.score == 3 and g.whispers == 4 and g.twins == 1
    assert len(g.hands[0]) == HAND and len(g.hands[1]) == HAND
    g.hands[1][0].update(colour="gold", symbol="star")
    g.hands[0][0].update(colour="jade", symbol="leaf")
    assert g.act(1, {"do": "pair", "mine": g.hands[1][0]["id"], "theirs": g.hands[0][0]["id"]}) is None
    assert g.candles == 2 and g.score == 3


def test_three_misses_end_the_night():
    g = Game(rng=random.Random(5))
    for _ in range(3):
        s = g.turn
        g.hands[s][0].update(colour="rose", symbol="moon")
        g.hands[1 - s][0].update(colour="gold", symbol="star")
        assert g.act(s, {"do": "pair", "mine": g.hands[s][0]["id"], "theirs": g.hands[1 - s][0]["id"]}) is None
    assert g.over and g.candles == 0


def test_stale_card_ids_rejected():
    g = Game(rng=random.Random(6))
    assert g.act(0, {"do": "pair", "mine": 999, "theirs": g.hands[1][0]["id"]})
    assert g.act(0, {"do": "letgo", "mine": g.hands[1][0]["id"]})  # not yours


def test_game_ends_after_deck_runs_out():
    g = Game(rng=random.Random(7))
    while not g.over:
        g.act(g.turn, {"do": "letgo", "mine": g.hands[g.turn][0]["id"]})
        assert g.moves < 100
    assert not g.deck and g.final_turns == 0
    assert all("colour" in c for c in g.view(0)["mine"])  # revealed at the end
    assert Game(prev=g).turn == 1
