// Touch keypad shared by quant + market. Same trick as zetamac: hit-test the nearest
// key for every touch in changedTouches so fast two-thumb input isn't dropped.
function makePad(el, layout, onKey) {
  el.innerHTML = layout.map(k => k ? `<button>${k}</button>` : "<span></span>").join("");
  const keys = [...el.querySelectorAll("button")];
  const press = (x, y) => {
    let best = null, bd = Infinity;
    for (const b of keys) {
      const r = b.getBoundingClientRect(), d = (x - r.x - r.width / 2) ** 2 + (y - r.y - r.height / 2) ** 2;
      if (d < bd) { bd = d; best = b; }
    }
    best.classList.add("down"); setTimeout(() => best.classList.remove("down"), 80);
    onKey(best.textContent);
  };
  el.addEventListener("touchstart", e => {
    e.preventDefault();
    for (const t of e.changedTouches) press(t.clientX, t.clientY);
  }, { passive: false });
  el.addEventListener("mousedown", e => { e.preventDefault(); press(e.clientX, e.clientY); });
  addEventListener("keydown", e => {
    const k = { Backspace: "⌫", Enter: "✓", "-": "−" }[e.key] ?? e.key;
    if (layout.includes(k)) onKey(k);
  });
}
