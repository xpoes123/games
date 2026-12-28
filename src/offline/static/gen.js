// Board generators for evens / countdown / unlock, ported from SharpLab shared/daily_games/*.py
// (random instead of seeded). `_witness` is a known solution. No DOM here: tests run this in node.
const rnd = n => Math.floor(Math.random() * n);
const shuffled = a => { for (let i = a.length - 1; i > 0; i--) { const j = rnd(i + 1); [a[i], a[j]] = [a[j], a[i]]; } return a; };

// Projective set: every nonzero k-bit card once. Any k+1 of them contain a set XORing to 0.
const genEvens = k => ({ k, deck: shuffled(Array.from({ length: 2 ** k - 1 }, (_, i) => i + 1)) });

// ── countdown: positive integers and exact division only ──
const CD_OPS = {
  "+": (a, b) => a + b,
  "−": (a, b) => a > b ? a - b : null,
  "×": (a, b) => a * b,
  "÷": (a, b) => a % b === 0 ? a / b : null,
};
// Expression using ALL the items [value, text] to hit target, or null.
function cdUseAll(items, target) {
  if (items.length === 1) return items[0][0] === target ? items[0][1] : null;
  for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++) {
    const rest = items.filter((_, x) => x !== i && x !== j);
    const [hi, lo] = items[i][0] >= items[j][0] ? [items[i], items[j]] : [items[j], items[i]];
    for (const op in CD_OPS) {
      if (lo[0] === 1 && (op === "×" || op === "÷")) continue;
      const v = CD_OPS[op](hi[0], lo[0]);
      if (v === null) continue;
      const r = cdUseAll([...rest, [v, `(${hi[1]} ${op} ${lo[1]})`]], target);
      if (r) return r;
    }
  }
  return null;
}
// Fewest-numbers solution using at most `max` numbers, or null.
function cdSolve(numbers, target, max) {
  for (let size = 1; size <= max; size++)
    for (let m = 1; m < 1 << numbers.length; m++) {
      const sub = numbers.filter((_, i) => m >> i & 1);
      if (sub.length !== size) continue;
      const r = cdUseAll(sub.map(n => [n, `${n}`]), target);
      if (r) return { size, expr: size > 1 ? r.slice(1, -1) : r };
    }
  return null;
}
function genCountdown(level) {
  const [lo, hi] = { easy: [101, 499], medium: [101, 799], hard: [300, 999] }[level];
  for (;;) {
    const large = rnd(5), small = Array.from({ length: 20 }, (_, i) => 1 + i % 10);
    const numbers = shuffled([...shuffled([25, 50, 75, 100]).slice(0, large), ...shuffled(small).slice(0, 6 - large)]);
    const target = lo + rnd(hi - lo + 1), s = cdSolve(numbers, target, level === "easy" ? 4 : 5);
    // Easy needs exactly 4 numbers: 2-3 is trivial, 5-6 takes minutes. Boards that need all 6
    // are dropped at every level: proving one takes seconds on a phone.
    if (s && (level !== "easy" || s.size === 4)) return { numbers, target, _witness: s.expr };
  }
}

// ── unlock: random walks (so always solvable), keep the one a parity-reading solver finds hardest ──
const UL_PARAMS = { easy: [4, 7, 9, 30, 20], medium: [4, 9, 13, 60, null], hard: [5, 12, 18, 60, null] };
const UL_EFFORT = 40000, UL_BUDGET = 200000, UL_MAX_SOLUTIONS = 3;
const gcd2 = (a, b) => b ? gcd2(b, a % b) : a;
function ulPath(n, a, b) { // every lattice dot from a to b inclusive
  const r = Math.floor(a / n), c = a % n, dr = Math.floor(b / n) - r, dc = b % n - c;
  const k = gcd2(Math.abs(dr), Math.abs(dc)), out = [];
  for (let i = 0; i <= k; i++) out.push((r + i * dr / k) * n + c + i * dc / k);
  return out;
}
const ulEdges = p => p.slice(1).map((q, i) => Math.min(p[i], q) * 100 + Math.max(p[i], q));
// A stroke over an unused dot is the same as selecting that dot first, so it isn't a separate move.
const ulOpen = (path, used) => path.slice(1, -1).every(d => used[d]);

function ulWalk(n, length) {
  const seq = [rnd(n * n)], used = [], edges = new Set();
  used[seq[0]] = true;
  while (seq.length < length) {
    const opts = [];
    for (let t = 0; t < n * n; t++) if (!used[t]) {
      const p = ulPath(n, seq[seq.length - 1], t);
      // Favour strokes crossing used dots: they retrace lines and break the odd-degree read.
      if (ulOpen(p, used)) for (let w = 1 + 3 * (p.length - 2); w > 0; w--) opts.push(p);
    }
    if (!opts.length) break;
    const p = opts[rnd(opts.length)], t = p[p.length - 1];
    ulEdges(p).forEach(e => edges.add(e));
    used[t] = true; seq.push(t);
  }
  return { seq, edges };
}
// DFS over dot orders drawing exactly `edges`. Stops at `cap` solutions or `budget` nodes.
function ulSearch(n, edges, cap, budget) {
  const list = [...edges], idx = new Map(list.map((e, i) => [e, i])), deg = {};
  for (const e of list) for (const d of [Math.floor(e / 100), e % 100]) deg[d] = (deg[d] || 0) + 1;
  const dots = Object.keys(deg).map(Number), moves = {};
  for (const a of dots) moves[a] = dots.filter(b => b !== a).map(b => ulPath(n, a, b))
    .map(p => ({ t: p[p.length - 1], mid: p.slice(1, -1), es: ulEdges(p).map(e => idx.get(e)) }))
    .filter(m => m.es.every(e => e !== undefined))
    .sort((x, y) => x.mid.length - y.mid.length);
  const used = [], drawn = new Array(list.length).fill(0);
  let left = list.length, nodes = 0, found = 0;
  const dfs = cur => {
    if (found >= cap || nodes >= budget) return;
    nodes++;
    if (!left) { found++; return; } // every dot is on an edge, so nothing is left to visit
    for (const m of moves[cur]) {
      if (used[m.t] || !m.mid.every(d => used[d])) continue;
      used[m.t] = true; for (const e of m.es) if (!drawn[e]++) left--;
      dfs(m.t);
      used[m.t] = false; for (const e of m.es) if (!--drawn[e]) left++;
    }
  };
  for (const d of dots.sort((a, b) => (deg[a] % 2 === 0) - (deg[b] % 2 === 0) || a - b)) {
    used[d] = true; dfs(d); used[d] = false;
  }
  return { nodes, found };
}
function genUnlock(level) {
  const [n, lo, hi, tries, want] = UL_PARAMS[level], cands = [];
  while (!cands.length) for (let i = 0; i < tries; i++) {
    const w = ulWalk(n, lo + rnd(hi - lo + 1));
    if (w.seq.length >= lo) cands.push({ ...w, effort: ulSearch(n, w.edges, 1, UL_EFFORT).nodes });
  }
  cands.sort((a, b) => want ? Math.abs(a.effort - want) - Math.abs(b.effort - want) : b.effort - a.effort);
  // Many valid orders = easy to stumble into.
  const c = cands.find(c => ulSearch(n, c.edges, UL_MAX_SOLUTIONS + 1, UL_BUDGET).found <= UL_MAX_SOLUTIONS) || cands[0];
  return { n, edges: [...c.edges].map(e => [Math.floor(e / 100), e % 100]), _witness: c.seq };
}

// ── set: card 0-80, base-3 digits = [number, colour, shape, fill]; cards 0-26 are all solid ──
const setDigits = c => [c % 3, Math.floor(c / 3) % 3, Math.floor(c / 9) % 3, Math.floor(c / 27)];
// Attributes that are neither all the same nor all different (their digits don't sum to 0 mod 3).
const setBad = cards => [0, 1, 2, 3].filter(i => cards.reduce((s, c) => s + setDigits(c)[i], 0) % 3);
function findSet(t) {
  for (let i = 0; i < t.length; i++) for (let j = i + 1; j < t.length; j++) for (let k = j + 1; k < t.length; k++)
    if (!setBad([t[i], t[j], t[k]]).length) return [t[i], t[j], t[k]];
  return null;
}
const genSet = cards => ({ deck: shuffled(Array.from({ length: cards }, (_, i) => i)), size: cards === 81 ? 12 : 9 });
