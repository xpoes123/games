// Shared client for the 2-player phone games: lobby, room code, reconnect,
// countdown, game-over + rematch. A game page calls Duo.init({...}) and gets
// render(state) calls with the server's per-seat view.
(function () {
  const $ = (s, el = document) => el.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const store = {
    get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
    del(k) { try { localStorage.removeItem(k); } catch {} },
  };
  const REJOIN_MS = 6 * 3600 * 1000;

  const Duo = { state: null, seat: null, esc };
  let cfg, ws = null, roomCode = "", token = "", wantOpen = false, retry = 0, retryTimer = null,
      pingTimer = null, pongTimer = null, lastPhase = null, countTimer = null;

  function shell() {
    $("#duo").innerHTML = `
      <div id="duo-top">
        <a class="home" href="/">‹ games</a>
        <div id="duo-title">${esc(cfg.title)}</div>
        <div id="duo-tally"></div>
      </div>
      <div id="duo-lobby" class="screen">
        <div class="lobby-hero"><h1>${esc(cfg.title)}</h1><p>${esc(cfg.tagline)}</p></div>
        <input id="duo-name" class="field" placeholder="your name" maxlength="16" autocomplete="off" enterkeyhint="done" />
        <button id="duo-new" class="btn primary">Start a new room</button>
        <div class="or">or join your partner's room</div>
        <div class="join-row">
          <input id="duo-code" class="field" placeholder="CODE" maxlength="4" autocomplete="off"
                 autocapitalize="characters" spellcheck="false" enterkeyhint="go" />
          <button id="duo-join" class="btn">Join</button>
        </div>
        <button id="duo-back" class="btn quiet hidden"></button>
      </div>
      <div id="duo-wait" class="screen hidden">
        <div class="center muted">room code</div>
        <div class="code-big" id="duo-wcode"></div>
        <div class="seats" id="duo-seats"></div>
        <button id="duo-share" class="btn">Send the link to your partner</button>
        <button id="duo-start" class="btn primary" disabled>Waiting for your partner…</button>
        <button class="btn quiet duo-leave">leave room</button>
      </div>
      <div id="duo-play" class="hidden">
        <div id="duo-hint"></div>
        <div id="duo-game"></div>
      </div>
      <div id="duo-banner" class="hidden"></div>
      <div id="duo-toast"></div>
      <div id="duo-countov" class="overlay hidden"><div id="duo-count">3</div></div>
      <div id="duo-overov" class="overlay hidden"><div class="card">
        <div id="duo-over"></div>
        <div id="duo-overtally" class="center muted"></div>
        <button id="duo-rematch" class="btn primary">${esc(cfg.againLabel || "Play again")}</button>
        <button id="duo-peek" class="btn quiet">look at the board</button>
        <button class="btn quiet duo-leave">leave room</button>
      </div></div>`;

    const saved = store.get("duo:name");
    if (saved) $("#duo-name").value = saved;
    const urlCode = (new URLSearchParams(location.search).get("r") || "").toUpperCase().slice(0, 4);
    if (urlCode) { $("#duo-code").value = urlCode; $("#duo-join").classList.add("primary"); $("#duo-new").classList.remove("primary"); }
    const last = store.get("duo:" + cfg.slug);
    if (last && last.code && !urlCode) {
      const b = $("#duo-back"); b.textContent = `back to room ${last.code}`; b.classList.remove("hidden");
      b.onclick = () => { if (needName()) { token = last.token; open(last.code); } };
    }

    $("#duo-new").onclick = () => { if (needName()) { token = ""; open(""); } };
    $("#duo-join").onclick = () => {
      const code = $("#duo-code").value.trim().toUpperCase();
      if (code.length !== 4) { toast("enter the 4-letter code"); $("#duo-code").focus(); return; }
      if (!needName()) return;
      const mine = store.get("duo:" + cfg.slug);
      token = mine && mine.code === code ? mine.token : "";
      open(code);
    };
    $("#duo-code").addEventListener("keydown", e => { if (e.key === "Enter") $("#duo-join").click(); });
    $("#duo-name").addEventListener("keydown", e => { if (e.key === "Enter") e.target.blur(); });
    $("#duo-start").onclick = () => { $("#duo-start").disabled = true; send({ type: "start" }); };
    $("#duo-rematch").onclick = () => { $("#duo-rematch").disabled = true; send({ type: "rematch" }); };
    $("#duo-peek").onclick = () => { $("#duo-overov").classList.add("hidden"); peeking = true; showPeekBar(); };
    $("#duo-share").onclick = share;
    document.querySelectorAll(".duo-leave").forEach(b => b.onclick = leave);

    // A saved seat from the last few hours, or a link to it: drop straight back in.
    if (last && last.code && (!urlCode || urlCode === last.code) && Date.now() - (last.at || 0) < REJOIN_MS && saved) {
      token = last.token; open(last.code);
    }
  }
  let peeking = false;

  function needName() {
    const n = $("#duo-name").value.trim();
    if (!n) { toast("type your name first"); $("#duo-name").focus(); return false; }
    store.set("duo:name", n);
    return true;
  }

  function show(id) {
    for (const s of ["duo-lobby", "duo-wait", "duo-play"]) $("#" + s).classList.toggle("hidden", s !== id);
  }

  function open(code) {
    roomCode = code; wantOpen = true;
    connect();
  }

  function connect() {
    clearTimeout(retryTimer);
    if (ws && (ws.readyState === 0 || ws.readyState === 1)) return;
    const sock = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/" + cfg.slug + "/ws");
    ws = sock;
    sock.onopen = () => {
      retry = 0;
      sock.send(JSON.stringify({ type: "hello", name: store.get("duo:name") || "player", code: roomCode, token }));
      startPings();
    };
    sock.onmessage = ev => {
      if (sock !== ws) return;
      const m = JSON.parse(ev.data);
      if (m.type === "pong") { clearTimeout(pongTimer); return; }
      if (m.type === "joined") {
        roomCode = m.code; token = m.token; Duo.seat = m.seat;
        store.set("duo:" + cfg.slug, { code: m.code, token: m.token, at: Date.now() });
        history.replaceState(null, "", location.pathname + "?r=" + m.code);
        banner("");
      } else if (m.type === "state") onState(m);
      else if (m.type === "countdown") countdown(m.seconds);
      else if (m.type === "error") {
        if (m.fatal) { wantOpen = false; store.del("duo:" + cfg.slug); show("duo-lobby"); banner(""); }
        toast(m.msg);
        if (cfg.onError) cfg.onError(m.msg);
      }
    };
    sock.onclose = ev => {
      if (sock !== ws) return;
      stopPings();
      if (!wantOpen) return;
      if (ev.code === 4001) { wantOpen = false; banner("this room is open on another tab"); return; }
      banner("reconnecting…");
      retryTimer = setTimeout(connect, Math.min(5000, 500 * 2 ** retry++));
    };
  }

  // Phones silently drop sockets while asleep; a ping that goes unanswered
  // means the socket is dead even if readyState still says open.
  function startPings() {
    stopPings();
    pingTimer = setInterval(ping, 15000);
  }
  function stopPings() { clearInterval(pingTimer); clearTimeout(pongTimer); }
  function ping() {
    if (!ws || ws.readyState !== 1) return;
    try { ws.send(JSON.stringify({ type: "ping" })); } catch {}
    clearTimeout(pongTimer);
    const sock = ws;
    pongTimer = setTimeout(() => { if (sock === ws) { try { sock.close(); } catch {} ws = null; connect(); } }, 4000);
  }
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState !== "visible" || !wantOpen) return;
    if (!ws || ws.readyState > 1) { retry = 0; connect(); } else ping();
  });
  window.addEventListener("online", () => { if (wantOpen) { retry = 0; connect(); } });
  window.addEventListener("pageshow", e => { if (e.persisted && wantOpen) { retry = 0; connect(); } });

  function send(obj) {
    if (ws && ws.readyState === 1) { ws.send(JSON.stringify(obj)); return true; }
    toast("reconnecting… try again in a second");
    if (wantOpen) connect();
    return false;
  }
  Duo.act = obj => send({ type: "act", ...obj });

  function leave() {
    send({ type: "leave" });
    wantOpen = false; store.del("duo:" + cfg.slug);
    try { ws && ws.close(); } catch {}
    ws = null; Duo.state = null; lastPhase = null;
    history.replaceState(null, "", location.pathname);
    $("#duo-overov").classList.add("hidden"); $("#duo-countov").classList.add("hidden");
    $("#duo-back").classList.add("hidden"); $("#duo-tally").innerHTML = "";
    banner(""); show("duo-lobby");
  }

  async function share() {
    const url = location.origin + location.pathname + "?r=" + roomCode;
    const text = `${cfg.title}: join my room ${roomCode}`;
    try {
      if (navigator.share) { await navigator.share({ title: cfg.title, text, url }); return; }
    } catch (e) { if (e && e.name === "AbortError") return; }
    try { await navigator.clipboard.writeText(url); toast("link copied"); }
    catch { toast(url); }
  }

  let toastTimer;
  function toast(msg) {
    const t = $("#duo-toast"); t.textContent = msg; t.classList.add("show");
    clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("show"), 2200);
  }
  Duo.toast = toast;
  function banner(msg) { const b = $("#duo-banner"); b.textContent = msg; b.classList.toggle("hidden", !msg); }

  function countdown(n) {
    const ov = $("#duo-countov"), el = $("#duo-count");
    $("#duo-overov").classList.add("hidden");
    ov.classList.remove("hidden"); el.textContent = n;
    clearInterval(countTimer);
    countTimer = setInterval(() => { n--; if (n <= 0) { clearInterval(countTimer); } else el.textContent = n; }, 1000);
  }

  function names(st) { return st.players.map(p => p ? p.name : "…"); }
  Duo.names = () => Duo.state ? names(Duo.state) : ["you", "them"];
  Duo.me = () => Duo.names()[Duo.seat];
  Duo.them = () => Duo.names()[1 - Duo.seat];

  function tallyHTML(st) {
    const t = st.tally || {};
    if (!st.players[0] || !st.players[1] || !t.games) return "";
    return cfg.tally ? cfg.tally(t, names(st), st) :
      `<b>${esc(st.players[0].name)}</b> ${t.a_wins} – ${t.b_wins} <b>${esc(st.players[1].name)}</b>`;
  }

  function onState(st) {
    Duo.state = st; Duo.seat = st.seat;
    const other = st.players[1 - st.seat];
    $("#duo-tally").innerHTML = tallyHTML(st);
    if (other && !other.online && st.phase !== "lobby") banner(`${other.name}'s phone is asleep… waiting`);
    else banner("");

    if (st.phase === "lobby" || (st.phase === "countdown" && !st.game)) {
      show("duo-wait");
      $("#duo-wcode").textContent = st.code;
      $("#duo-seats").innerHTML = st.players.map((p, i) => p
        ? `<div class="seat on ${p.online ? "" : "away"}"><span class="dot"></span>${esc(p.name)}${i === st.seat ? " (you)" : ""}</div>`
        : `<div class="seat">waiting…</div>`).join("");
      const both = st.players[0] && st.players[1];
      $("#duo-share").classList.toggle("hidden", !!both);
      const sb = $("#duo-start");
      sb.disabled = !both || st.phase === "countdown";
      sb.textContent = both ? (st.phase === "countdown" ? "Starting…" : "Start") : "Waiting for your partner…";
    } else {
      show("duo-play");
    }
    if (st.phase !== "countdown") { $("#duo-countov").classList.add("hidden"); clearInterval(countTimer); }
    if (st.game) cfg.render(st.game, st);
    $("#duo-hint").innerHTML = st.game && cfg.hint ? cfg.hint(st.game, st) : "";

    const ov = $("#duo-overov");
    if (st.phase === "over") {
      $("#duo-over").innerHTML = cfg.over(st.game, st.result, st);
      $("#duo-overtally").innerHTML = tallyHTML(st);
      $("#duo-rematch").disabled = !(st.players[0] && st.players[1]);
      if (lastPhase !== "over") { peeking = false; setTimeout(() => { if (Duo.state && Duo.state.phase === "over" && !peeking) ov.classList.remove("hidden"); }, cfg.overDelay ?? 900); }
      else if (!peeking) ov.classList.remove("hidden");
    } else {
      ov.classList.add("hidden");
      $("#duo-rematch").disabled = false;
    }
    if (st.phase === "over" && peeking) showPeekBar(); else hidePeekBar();
    lastPhase = st.phase;
  }

  function showPeekBar() {
    let b = $("#duo-peekbar");
    if (!b) {
      b = document.createElement("button"); b.id = "duo-peekbar"; b.className = "btn primary";
      b.style.marginTop = "16px"; b.textContent = "back to results";
      b.onclick = () => { peeking = false; $("#duo-overov").classList.remove("hidden"); hidePeekBar(); };
      $("#duo-play").appendChild(b);
    }
  }
  function hidePeekBar() { const b = $("#duo-peekbar"); if (b) b.remove(); }

  Duo.init = c => { cfg = c; shell(); };
  window.Duo = Duo;
})();
