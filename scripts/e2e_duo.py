"""Two phones play each 2-player game end to end (evens, halfsies, lanterns).

    python scripts/e2e_duo.py BASE_URL OUT_DIR [ENGINE_A] [ENGINE_B]

Phone A is an Android-sized context (412x915), phone B an iPhone-sized one
(390x844); each can run on chromium or webkit. Covers: lobby -> share link
join -> countdown -> a full game -> rematch, a phone "sleeping" mid-game
(page closed, reopened from the bare URL), a mid-game reload, double taps,
leave + rejoin, horizontal overflow and tap-target sizes. Screenshots land in
OUT_DIR. Exits non-zero on the first failed check.
"""
from __future__ import annotations

import os
import random
import sys
import time
from itertools import combinations
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:7781"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "/tmp/duo-e2e")
ENG_A = sys.argv[3] if len(sys.argv) > 3 else "chromium"
ENG_B = sys.argv[4] if len(sys.argv) > 4 else "chromium"
OUT.mkdir(parents=True, exist_ok=True)
# Throwaway names so test games never touch a real pair's all-time tally.
NAME_A, NAME_B = os.environ.get("E2E_NAMES", "testbot-a,testbot-b").split(",")
PHONES = {"A": dict(viewport={"width": 412, "height": 915}, device_scale_factor=2, is_mobile=True, has_touch=True),
          "B": dict(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)}
problems: list[str] = []


def check(cond, msg: str) -> None:
    if not cond:
        problems.append(msg)
        print("  FAIL:", msg)


def shot(page: Page, name: str) -> None:
    page.screenshot(path=str(OUT / f"{name}.png"))


def st(page: Page) -> dict:
    return page.evaluate("() => window.Duo && Duo.state")


def wait_phase(page: Page, phase: str, timeout=15000) -> None:
    page.wait_for_function("p => window.Duo && Duo.state && Duo.state.phase === p", arg=phase, timeout=timeout)


def wait_change(page: Page, before: str, timeout=8000) -> None:
    page.wait_for_function("b => JSON.stringify(Duo.state && [Duo.state.phase, Duo.state.game]) !== b", arg=before, timeout=timeout)


def gjson(page: Page) -> str:
    return page.evaluate("() => JSON.stringify(Duo.state && [Duo.state.phase, Duo.state.game])")


def layout_checks(page: Page, label: str) -> None:
    res = page.evaluate("""() => {
      const out = {overflow: document.documentElement.scrollWidth - innerWidth, small: []};
      for (const el of document.querySelectorAll('button, .ecard, .lan, input')) {
        const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
        if (!r.width || cs.visibility === 'hidden' || el.closest('.hidden')) continue;
        if (r.height < 44 || r.width < 44) out.small.push((el.id || el.className || el.tagName) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
      }
      return out;
    }""")
    check(res["overflow"] <= 0, f"{label}: horizontal overflow {res['overflow']}px")
    check(not res["small"], f"{label}: small tap targets {res['small'][:5]}")


def lobby(pa: Page, pb: Page, slug: str) -> str:
    pa.goto(f"{BASE}/{slug}/")
    pa.fill("#duo-name", NAME_A)
    shot(pa, f"{slug}-0-lobby")
    layout_checks(pa, f"{slug} lobby")
    pa.locator("#duo-new").tap()
    pa.wait_for_function("() => document.querySelector('#duo-wcode').textContent.length === 4")
    code = pa.inner_text("#duo-wcode")
    pb.goto(f"{BASE}/{slug}/?r={code}")
    pb.fill("#duo-name", NAME_B)
    pb.locator("#duo-join").tap()
    pa.wait_for_function("() => Duo.state && Duo.state.players[1]")
    shot(pa, f"{slug}-1-waiting")
    layout_checks(pa, f"{slug} waiting")
    pa.locator("#duo-start").dblclick()  # double tap shouldn't double-start
    wait_phase(pa, "countdown", 4000)
    time.sleep(0.6)
    shot(pb, f"{slug}-2-countdown")
    wait_phase(pa, "play"); wait_phase(pb, "play")
    return code


# --- per-game bots: one move by whoever should move; True if moved -----------
def evens_move(pages: dict, turn: list) -> bool:
    seat = turn[0] % 2
    page = pages[seat]
    g = st(page)["game"]
    cards = [c for c in g["table"] if c]
    claim = None
    for k in range(1, len(cards) + 1):
        for combo in combinations(cards, k):
            x = 0
            for c in combo:
                x ^= c
            if x == 0:
                claim = combo
                break
        if claim:
            break
    before = gjson(page)
    for c in claim:
        page.locator(f'.ecard[data-v="{c}"]').dispatch_event("pointerdown")
    wait_change(page, before)
    turn[0] += 1
    return True


def halfsies_move(pages: dict, turn: list) -> bool:
    s0 = st(pages[0])
    g = s0["game"]
    if g["resolved"]:
        p = pages[random.choice((0, 1))]
        before = gjson(p)
        p.locator("#next").tap()
        wait_change(p, before)
        return True
    seat = g["turn"]
    page = pages[seat]
    mine = st(page)["game"]["mine"]
    before = gjson(page)
    if g["high"] is not None and (g["price"] * 2 >= mine + 5 or random.random() < 0.25):
        page.locator("#letgo").tap()
    else:
        page.locator("[data-bid]").first.tap()
    wait_change(page, before)
    return True


def lanterns_move(pages: dict, turn: list) -> bool:
    g0 = st(pages[0])["game"]
    seat = g0["turn"]
    page = pages[seat]
    g = st(page)["game"]
    before = gjson(page)
    known = [c for c in g["mine"] if len(c["maybe_c"]) == 1 or len(c["maybe_s"]) == 1]
    pair = None
    for c in known:
        for t in g["theirs"]:
            if (len(c["maybe_c"]) == 1 and c["maybe_c"][0] == t["colour"]) or \
               (len(c["maybe_s"]) == 1 and c["maybe_s"][0] == t["symbol"]):
                pair = (c["id"], t["id"])
                break
        if pair:
            break
    if pair:
        page.locator(f'[data-mine="{pair[0]}"]').tap()
        page.locator(f'[data-theirs="{pair[1]}"]').tap()
        page.locator("#aPair").tap()
    elif g["whispers"] > 0 and random.random() < 0.7:
        t = random.choice(g["theirs"])
        page.locator(f'[data-theirs="{t["id"]}"]').tap()
        page.locator(f'[data-w="{random.choice(["colour", "symbol"])}"]').tap()
    else:
        page.locator(f'[data-mine="{g["mine"][0]["id"]}"]').tap()
        page.locator("#aLet").tap()
    wait_change(page, before)
    return True


BOTS = {"evens": evens_move, "halfsies": halfsies_move, "lanterns": lanterns_move}


def play_to_end(pa: Page, pb: Page, slug: str, disrupt: bool) -> tuple[Page, Page]:
    turn = [0]
    moves = 0
    while st(pa)["phase"] == "play":
        pages = {st(pa)["seat"]: pa, st(pb)["seat"]: pb}
        BOTS[slug](pages, turn)
        moves += 1
        if moves == 2:
            shot(pa, f"{slug}-3-play-A"); shot(pb, f"{slug}-3-play-B")
            layout_checks(pa, f"{slug} play A"); layout_checks(pb, f"{slug} play B")
        if disrupt and moves == 3:
            # Phone B "sleeps": its page dies; A should see the asleep banner.
            ctx = pb.context
            pb.close()
            pa.wait_for_function("() => !document.querySelector('#duo-banner').classList.contains('hidden')", timeout=5000)
            shot(pa, f"{slug}-4-partner-asleep")
            pb = ctx.new_page()
            pb.goto(f"{BASE}/{slug}/")  # bare URL: saved seat should auto-rejoin
            wait_phase(pb, "play")
            check(st(pb)["players"][1]["name"] == NAME_B, f"{slug}: rejoined wrong seat")
            pa.wait_for_function("() => document.querySelector('#duo-banner').classList.contains('hidden')", timeout=5000)
        if disrupt and moves == 5:
            pa.reload()
            wait_phase(pa, "play")
        if moves > 200:
            check(False, f"{slug}: game did not finish")
            break
        time.sleep(0.05)
    wait_phase(pa, "over"); wait_phase(pb, "over")
    pa.wait_for_selector("#duo-overov:not(.hidden)", timeout=5000)
    pb.wait_for_selector("#duo-overov:not(.hidden)", timeout=5000)
    print(f"  {slug}: finished in {moves} moves")
    return pa, pb


def run_game(browsers: dict, slug: str) -> None:
    print(f"== {slug}  (A={ENG_A}, B={ENG_B})")
    ca = browsers["A"].new_context(**PHONES["A"])
    cb = browsers["B"].new_context(**PHONES["B"])
    pa, pb = ca.new_page(), cb.new_page()
    errs = []
    for p, n in ((pa, "A"), (pb, "B")):
        p.on("pageerror", lambda e, n=n: errs.append(f"{n}: {e}"))
    try:
        code = lobby(pa, pb, slug)
        pa, pb = play_to_end(pa, pb, slug, disrupt=True)
        shot(pa, f"{slug}-5-over-A"); shot(pb, f"{slug}-5-over-B")
        layout_checks(pb, f"{slug} over")
        tally = st(pa)["tally"]
        check(tally.get("games", 0) >= 1, f"{slug}: tally not recorded {tally}")
        # Peek at the final board, then come back.
        pb.locator("#duo-peek").tap()
        shot(pb, f"{slug}-6-peek")
        pb.locator("#duo-peekbar").tap()
        # One-tap rematch (double-tapped) from B.
        pb.locator("#duo-rematch").dblclick()
        wait_phase(pa, "play"); wait_phase(pb, "play")
        turn = [0]
        pages = {st(pa)["seat"]: pa, st(pb)["seat"]: pb}
        BOTS[slug](pages, turn)
        shot(pb, f"{slug}-7-rematch")
        # Leave and rejoin by code.
        pb.evaluate("() => document.querySelector('.duo-leave').click()")
        pa.wait_for_function("() => Duo.state && !Duo.state.players[1]")
        check(st(pa)["phase"] == "lobby", f"{slug}: room not back to lobby after leave")
        pb.fill("#duo-code", code)
        pb.locator("#duo-join").tap()
        pa.wait_for_function("() => Duo.state && Duo.state.players[1]")
        shot(pa, f"{slug}-8-rejoined")
    except Exception as e:
        check(False, f"{slug}: {type(e).__name__}: {str(e)[:300]}")
        try:
            shot(pa, f"{slug}-ERR-A"); shot(pb, f"{slug}-ERR-B")
        except Exception:
            pass
    check(not errs, f"{slug}: page errors {errs[:3]}")
    ca.close(); cb.close()


def main() -> int:
    with sync_playwright() as p:
        engines = {"chromium": p.chromium, "webkit": p.webkit}
        launched = {e: engines[e].launch() for e in {ENG_A, ENG_B}}
        browsers = {"A": launched[ENG_A], "B": launched[ENG_B]}
        try:
            for slug in (sys.argv[5].split(",") if len(sys.argv) > 5 else BOTS):
                run_game(browsers, slug)
        finally:
            for b in launched.values():
                b.close()
    print("\nPROBLEMS:" if problems else "\nall checks passed", *problems, sep="\n  ")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
