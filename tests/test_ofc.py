import random

from src.ofc.game import (FIVE, FLUSH, FULL, PAIR, QUADS, SF, STRAIGHT, TRIPS, Game, best,
                          compare, evaluate, fantasy_cards, key, royalty)


def b(top, mid, bot):
    return {"top": top.split(), "mid": mid.split(), "bot": bot.split()}


def test_categories():
    assert key("As Ks Qs Js Ts".split())[0] == SF
    assert key("Ah 2s 3d 4c 5h".split()) == (STRAIGHT, 5)
    assert key("2h 2s 2d 9c 9h".split())[0] == FULL
    assert key("2h 7h 9h Jh Kh".split())[0] == FLUSH
    assert key("Qh Qs 4d".split()) == (PAIR, 12, 12, 4)
    assert key("Qh Qs 4d".split()) < key("Qh Qs 4d 3c 2c".split())  # top QQ4 < mid QQ432


def test_jokers_wild():
    assert best("Ah Ad Ac As X1".split())[0] == FIVE
    assert best("X1 X2 Kd".split()) == (TRIPS, 13, 13, 13)
    assert best("9h Th Jh X1 X2".split()) == (SF, 13)
    # capped: joker drops to the best value that doesn't beat the row below
    assert best("Kh Kd X1".split(), cap=key("Kc Ks 9d 8d 2c".split()))[0] == PAIR


def test_joker_avoids_foul():
    e = evaluate(b("Kh Kd X1", "Ks Kc 9d 8d 2c", "Ah Ad 3c 3s 4h"))
    assert not e["foul"] and e["names"][0] == "pair of Ks"


def test_foul():
    assert evaluate(b("Ah Ad 2c", "Kh Kd 3c 4c 5d", "Qh Qd 7c 8c 9d"))["foul"]


def test_royalties():
    assert royalty("top", key("6h 6d 2c".split())) == 1
    assert royalty("top", key("Ah Ad 2c".split())) == 9
    assert royalty("top", key("Ah Ad Ac".split())) == 22
    assert royalty("mid", key("As Ks Qs Js Ts".split())) == 50
    assert royalty("bot", key("2h 2s 2d 2c 9h".split())) == 10


def test_scoop_and_foul_scoring():
    good = evaluate(b("2h 3d 4c", "6h 6d 8c 9c Td", "Ah Kh 7h 5h 2h"))  # flush bottom +4
    bad = evaluate(b("Ah Ad 2c", "Kh Kd 3c 4c 5d", "Qh Qd 7c 8c 9d"))
    assert compare(good, bad)["points"] == 6 + 4
    assert compare(bad, bad)["points"] == 0
    weak = evaluate(b("2s 3s 5c", "7h 7d 8d 9d Jd", "Th Td 3h 4s 6s"))
    assert compare(good, weak) == {"points": -1 - 1 + 1 + 4, "rows": [-1, -1, 1], "scoop": 0}


def test_fantasyland():
    assert fantasy_cards(evaluate(b("Qh Qd 2c", "Kh Kd 3c 4c 5d", "Ah Ad 7c 8c 9d")), False) == 14
    assert fantasy_cards(evaluate(b("X1 Ad 2c", "Kh Kd Kc 4c 5d", "2h 2d 2c 2s 9d")), False) == 16
    assert fantasy_cards(evaluate(b("Jh Jd 2c", "Kh Kd 3c 4c 5d", "2h 2d 2c 2s 9d")), True) == 14


def _place(g, s):
    hand = list(g.hands[s])
    n = g.need(s)
    slots = [r for r, cap in (("bot", 5), ("mid", 5), ("top", 3)) for _ in range(cap - len(g.boards[s][r]))]
    return g.act(s, {"do": "set", "place": dict(zip(hand[:n], slots))})


def test_full_hand_and_fantasy_carryover():
    g = Game(rng=random.Random(4))
    assert g.need(0) == 5 and len(g.hands[0]) == 5
    assert _place(g, 0) is None
    assert g.hands[0] == []  # waits for the other player
    assert g.act(0, {"do": "set", "place": {}}) == "waiting for the next cards"
    assert _place(g, 1) is None
    assert len(g.hands[0]) == 3 and g.need(0) == 2
    while not g.over:
        for s in (0, 1):
            if g.hands[s]:
                assert _place(g, s) is None
    assert all(len(d) == 4 for d in g.discards)
    assert g.totals[0] == -g.totals[1] == g.outcome["points"]
    v = g.view(1)
    assert v["result"]["points"] == -g.outcome["points"]

    g.next_fl = [15, 0]
    g2 = Game(g, rng=random.Random(5))
    assert len(g2.hands[0]) == 15 and g2.need(0) == 13
    assert g2.view(1)["opp"]["board"] == {"top": [], "mid": [], "bot": []}
    assert _place(g2, 0) is None
    assert g2.view(1)["opp"]["board"]["top"] == ["??"] * 3  # hidden until the end
    assert len(g2.discards[0]) == 2


def test_rejects_wrong_count_and_foreign_cards():
    g = Game(rng=random.Random(6))
    assert g.act(0, {"do": "set", "place": {g.hands[0][0]: "bot"}}) == "place exactly 5 cards"
    assert g.act(0, {"do": "set", "place": {"ZZ": "bot"}}) == "those aren't your cards"
    assert g.act(0, {"do": "set", "place": dict.fromkeys(g.hands[0], "top")}) == "the top row only holds 3"
