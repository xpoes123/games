"""Root FastAPI app — landing page + mounts per game."""
from __future__ import annotations

import logging
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from src import auth, store
from src.bridge.app import app as bridge_app
from src.chess import persistence as chess_persistence
from src.chess.app import app as chess_app
from src.ers.app import app as ers_app
from src.evens.app import app as evens_app
from src.halfsies.app import app as halfsies_app
from src.lanterns.app import app as lanterns_app
from src.math24.app import app as math24_app
from src.ofc.app import app as ofc_app
from src.zetamac.app import app as zetamac_app
from src.config import settings

# Wire persistence at import time so schemas are ready before the first request.
# Empty path → no-op / in-memory (tests, ephemeral dev).
chess_persistence.configure(settings.chess_db_path or None)
store.configure(settings.accounts_db_path or None)

log = logging.getLogger("games")

app = FastAPI(title="games.djiang.xyz", docs_url=None, redoc_url=None)


@app.middleware("http")
async def guest_cookie(request, call_next):
    """Issue a stable anonymous guest id so every visitor's games can be saved,
    logged in or not. Applies across all mounted games."""
    resp = await call_next(request)
    if not request.cookies.get(auth.GUEST_COOKIE):
        resp.set_cookie(
            auth.GUEST_COOKIE, auth.new_guest_id(), max_age=5 * 365 * 24 * 3600,
            httponly=True, samesite="lax", secure=settings.web_base_url.startswith("https"),
        )
    return resp


app.include_router(auth.router)


@app.get("/healthz")
async def healthz() -> dict:
    return {"ok": True}


LANDING_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>games</title>
  <style>
    :root { color-scheme: dark; --bg: #1a1b26; --fg: #c0caf5; --muted: #565f89;
            --border: #414868; --accent: #7aa2f7; --panel: #24283b; }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
           background: var(--bg); color: var(--fg); font-size: 14px; line-height: 1.5; }
    main { max-width: 720px; margin: 0 auto; padding: 3rem 1.25rem; }
    h1 { font-size: 1.4rem; font-weight: 600; margin: 0 0 1.5rem; }
    ul { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.75rem; }
    li a { display: block; padding: 1rem 1.25rem; background: var(--panel);
           border: 1px solid var(--border); color: var(--fg); text-decoration: none; }
    li a:hover { border-color: var(--accent); color: var(--accent); }
    li .name { font-weight: 600; }
    li .blurb { color: var(--muted); font-size: 0.85rem; margin-top: 0.25rem; }
    #auth { text-align: right; min-height: 1.4em; color: var(--muted); }
    #auth a { color: var(--accent); }
    #nosignal { display: none; color: var(--muted); }
    .nosignal #nosignal { display: block; }
    .nosignal .offline { order: -1; }
    .nosignal li:not(.offline) { opacity: .35; pointer-events: none; }
  </style>
</head>
<body>
  <main>
    <div id="auth"></div>
    <h1>games</h1>
    <p id="nosignal">no signal: only the offline games work</p>
    <ul>
      <li><a href="/evens/">
        <div class="name">evens</div>
        <div class="blurb">2-player race: grab cards until every colour pairs up</div>
      </a></li>
      <li><a href="/halfsies/">
        <div class="name">halfsies</div>
        <div class="blurb">2-player auction where you each know half the treasure</div>
      </a></li>
      <li><a href="/lanterns/">
        <div class="name">lanterns</div>
        <div class="blurb">2-player co-op: see their lanterns, never your own</div>
      </a></li>
      <li><a href="/ofc/">
        <div class="name">pineapple</div>
        <div class="blurb">2-player open-face chinese poker, pineapple, with two jokers</div>
      </a></li>
      <li><a href="/bridge/">
        <div class="name">bridge variant</div>
        <div class="blurb">4-player trick taker with asymmetric partnership</div>
      </a></li>
      <li><a href="/chess/">
        <div class="name">hearthstone chess</div>
        <div class="blurb">2-player chess + card game hybrid; king capture wins</div>
      </a></li>
      <li><a href="/ers/">
        <div class="name">math ers</div>
        <div class="blurb">2–6 player slap game; latency-fair slap resolution</div>
      </a></li>
      <li><a href="/math24/">
        <div class="name">math 24</div>
        <div class="blurb">race to make 24 from four numbers with + − × ÷</div>
      </a></li>
      <li><a href="/zetamac/">
        <div class="name">zetamac race</div>
        <div class="blurb">90s head-to-head arithmetic speed drill</div>
      </a></li>
      <li class="offline"><a href="/offline/">
        <div class="name">offline (subway mode)</div>
        <div class="blurb">solo puzzles, drills and market games; add to home screen, works with no signal</div>
      </a></li>
    </ul>
  </main>
  <script>
    const signal = on => document.body.classList.toggle("nosignal", !on);
    addEventListener("online", () => signal(true));
    addEventListener("offline", () => signal(false));
    signal(navigator.onLine);
    if ("serviceWorker" in navigator) for (const sw of ["/sw.js", "/offline/sw.js"])
      navigator.serviceWorker.register(sw).catch(e => console.warn("offline cache failed", sw, e));
    fetch("/auth/me").then(r => r.json()).then(m => {
      const el = document.getElementById("auth");
      if (m.authenticated) el.innerHTML = m.user.username + ' · <a href="/auth/logout">logout</a>';
      else if (m.oauth) el.innerHTML = '<a href="/auth/discord/login">login with Discord</a>';
    }).catch(() => {});
  </script>
</body>
</html>
"""


# Root-scope worker: only the home page is cached. /offline/ has its own worker, and the
# online games need the server anyway, so everything else goes straight to the network.
HOME_SW = """const CACHE = "home";
self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.add("/")).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", e => {
  if (e.request.mode !== "navigate" || new URL(e.request.url).pathname !== "/") return;
  const net = fetch(e.request).then(async r => {
    if (r.ok) await (await caches.open(CACHE)).put("/", r.clone());
    return r;
  });
  e.waitUntil(net.catch(() => {}));
  e.respondWith(caches.open(CACHE).then(c => c.match("/")).then(hit => hit || net));
});
"""


@app.get("/sw.js", include_in_schema=False)
async def home_sw() -> Response:
    return Response(HOME_SW, media_type="application/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/")
async def landing() -> HTMLResponse:
    return HTMLResponse(LANDING_HTML)


# /bridge → /bridge/ so relative URLs in index.html resolve correctly.
@app.get("/bridge")
async def bridge_slash() -> RedirectResponse:
    return RedirectResponse("/bridge/", status_code=307)


@app.get("/chess")
async def chess_slash() -> RedirectResponse:
    return RedirectResponse("/chess/", status_code=307)


@app.get("/ers")
async def ers_slash() -> RedirectResponse:
    return RedirectResponse("/ers/", status_code=307)


@app.get("/math24")
async def math24_slash() -> RedirectResponse:
    return RedirectResponse("/math24/", status_code=307)


@app.get("/offline")
async def offline_slash() -> RedirectResponse:
    return RedirectResponse("/offline/", status_code=307)


for _slug in ("evens", "halfsies", "lanterns", "ofc"):
    app.add_api_route(f"/{_slug}", lambda _s=_slug: RedirectResponse(f"/{_s}/", status_code=307),
                      include_in_schema=False)


@app.get("/zetamac")
async def zetamac_slash() -> RedirectResponse:
    return RedirectResponse("/zetamac/", status_code=307)


# Single vendored copy of the shared Tokyo Night token file (see
# shared/tokyo-night.css) — served at a top-level prefix so every game's
# HTML, regardless of its own mount depth, can link it with one absolute path.
SHARED_DIR = Path(__file__).parent.parent / "shared"
app.mount("/shared", StaticFiles(directory=SHARED_DIR), name="shared")

# Each game is its own sub-app — isolated state, isolated WS endpoints.
app.mount("/bridge", bridge_app)
app.mount("/chess", chess_app)
app.mount("/ers", ers_app)
app.mount("/evens", evens_app)
app.mount("/halfsies", halfsies_app)
app.mount("/lanterns", lanterns_app)
app.mount("/math24", math24_app)
app.mount("/ofc", ofc_app)
app.mount("/zetamac", zetamac_app)
# Installable offline PWA: pure static, games run client-side (no WS).
app.mount("/offline", StaticFiles(directory=Path(__file__).parent / "offline" / "static", html=True), name="offline")


def main() -> None:
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    uvicorn.run(
        "src.main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level,
    )


if __name__ == "__main__":
    main()
