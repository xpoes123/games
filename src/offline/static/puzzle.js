// Shared page shell for evens / countdown / unlock: level picker, clock, per-level best.
// `mount(el, board, { onSolved, onGiveUp })` draws one board; `teardown` (optional) removes listeners.
function puzzle({ id, levels, level, make, mount, teardown }) {
  const $ = x => document.getElementById(x);
  const store = {
    get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
  };
  $("shell").innerHTML = `<div class="row" id="levels" style="justify-content:center"></div>
    <p class="muted" id="stats" style="text-align:center"></p><div id="stage"></div>
    <p id="msg" style="text-align:center;min-height:1.5em"></p>
    <div class="row" style="justify-content:center"><button id="new">new</button></div>`;
  const stats = store.get(`${id}.stats`, {}), names = Object.keys(levels);
  let cur = store.get(`${id}.level`, level), t0, over, live = false;
  if (!names.includes(cur)) cur = level;
  const fmt = ms => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;
  function render() {
    const s = stats[cur];
    $("stats").textContent = `${fmt(over ?? Date.now() - t0)} · solved ${s?.solved ?? 0}` + (s ? ` · best ${fmt(s.best)}` : "");
  }
  function end() { if (over !== null) return false; over = Date.now() - t0; return true; }
  function deal() {
    if (live && teardown) teardown();
    $("levels").innerHTML = names.map(l => `<button class="${l === cur ? "sel" : ""}">${l}</button>`).join("");
    const board = make(levels[cur]);
    $("msg").textContent = ""; over = null; t0 = Date.now(); live = true;
    mount($("stage"), board, {
      onSolved() {
        if (!end()) return;
        const s = stats[cur], pb = s && over < s.best;
        stats[cur] = { solved: (s?.solved ?? 0) + 1, best: Math.min(over, s?.best ?? Infinity) };
        store.set(`${id}.stats`, stats);
        $("msg").textContent = `solved in ${fmt(over)}${pb ? " · best" : ""}`; render();
      },
      onGiveUp(text) { if (end()) { $("msg").textContent = text; render(); } },
    });
    render();
  }
  $("levels").onclick = e => { if (e.target.tagName === "BUTTON") { cur = e.target.textContent; store.set(`${id}.level`, cur); deal(); } };
  $("new").onclick = deal;
  setInterval(() => { if (over === null) render(); }, 250);
  deal();
}
