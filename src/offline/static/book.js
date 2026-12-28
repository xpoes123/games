// Props and lines for "beat the book". No DOM: tests/test_offline_book.py runs this in node.
const rnd = n => Math.floor(Math.random() * n), ri = (a, b) => a + rnd(b - a + 1), pick = a => a[rnd(a.length)];
const roll = (n, s) => Array.from({ length: n }, () => 1 + rnd(s));
const add = a => a.reduce((x, y) => x + y, 0);
const pct = p => `${(100 * p).toFixed(1).replace(/\.0$/, "")}%`;
function draw(n) { // cards 0-51: rank = c >> 2 (0 = deuce … 12 = ace), suit = c & 3 (0,1 black; 2,3 red)
  const d = Array.from({ length: 52 }, (_, i) => i);
  return Array.from({ length: n }, () => d.splice(rnd(d.length), 1)[0]);
}
const RANK = "23456789TJQKA", cards = a => a.map(c => RANK[c >> 2].replace("T", "10") + "♠♣♥♦"[c & 3]).join(" ");
const flips = a => a.map(x => x === 1 ? "H" : "T").join("");
// Count all s^n outcomes that win.
function count(n, s, win) {
  let w = 0; const total = s ** n;
  for (let i = 0; i < total; i++) { const a = []; for (let k = 0, x = i; k < n; k++, x = Math.floor(x / s)) a.push(1 + x % s); if (win(a)) w++; }
  return [w, total];
}
const enumerated = (q, n, s, win, show, unit) => {
  const [w, t] = count(n, s, win);
  return { q, p: w / t, why: `${w} of ${t} ${unit}`, sim: () => { const a = roll(n, s); return [win(a), show(a)]; } };
};
const dice = (q, n, win, show = a => a.join(" ")) => enumerated(q, n, 6, win, show, "rolls");
const coins = (q, n, win) => enumerated(q, n, 2, win, flips, "sequences");
const NUM = ["", "one", "two", "three", "four", "five", "six", "seven", "eight"];

// Each returns { q: yes/no question, p, why, sim: () => [won, what happened] }.
const PROPS = [
  () => { const k = ri(4, 9); return dice(`Two dice total over ${k}.5`, 2, a => add(a) > k, a => `${a.join(" + ")} = ${add(a)}`); },
  () => { const k = ri(7, 13); return dice(`Three dice total over ${k}.5`, 3, a => add(a) > k, a => `${a.join(" + ")} = ${add(a)}`); },
  () => { const n = ri(2, 6); return { ...dice(`At least one 6 in ${NUM[n]} rolls`, n, a => a.includes(6)), why: `1 − (5/6)^${n}` }; },
  () => { const k = ri(4, 6); return dice(`Higher of two dice is ${k === 6 ? "a 6" : `${k} or more`}`, 2, a => Math.max(...a) >= k); },
  () => { const n = ri(3, 4); return dice(`${n === 3 ? "Three" : "Four"} dice all different`, n, a => new Set(a).size === n); },
  () => { const n = ri(3, 8), k = ri(Math.ceil(n / 2), n - 1); return coins(`${k} or more heads in ${NUM[n]} flips`, n, a => a.filter(x => x === 1).length >= k); },
  () => { const n = ri(3, 6); return coins(`Two heads in a row somewhere in ${NUM[n]} flips`, n, a => flips(a).includes("HH")); },
  () => ({ q: "Flip until HH or TH: HH comes first", p: 1 / 4, why: "only if the first two are HH; after any tail, TH gets there first",
    sim: () => { let s = ""; while (!/HH$|TH$/.test(s)) s += "HT"[rnd(2)]; return [s.endsWith("HH"), s]; } }),
  () => { const r = ri(2, 10), up = 4 * (12 - r); // ranks 4…Q
    return { q: `You hold a ${RANK[r].replace("T", "10")}. Next card is higher (ace high)`, p: up / 51, why: `${up} of 51 cards`,
      sim: () => { let c; do c = rnd(52); while (c === r * 4); return [c >> 2 > r, cards([c])]; } }; },
  () => { const n = ri(2, 5), [name, m, is] = pick([["ace", 4, c => c >> 2 === 12], ["face card (J Q K)", 12, c => c >> 2 >= 9 && c >> 2 < 12], ["heart", 13, c => (c & 3) === 2]]);
    let miss = 1; for (let i = 0; i < n; i++) miss *= (52 - m - i) / (52 - i);
    return { q: `At least one ${name} in ${NUM[n]} cards`, p: 1 - miss, why: `1 − ${Array.from({ length: n }, (_, i) => `${52 - m - i}/${52 - i}`).join("·")}`,
      sim: () => { const a = draw(n); return [a.some(is), cards(a)]; } }; },
  () => { const n = ri(3, 6); let miss = 1; for (let i = 0; i < n; i++) miss *= (52 - 4 * i) / (52 - i);
    return { q: `A pair or better by rank in ${NUM[n]} cards`, p: 1 - miss, why: `1 − ${Array.from({ length: n - 1 }, (_, i) => `${48 - 4 * i}/${51 - i}`).join("·")}`,
      sim: () => { const a = draw(n); return [new Set(a.map(c => c >> 2)).size < n, cards(a)]; } }; },
  () => pick([
    { q: "Two cards share a suit", p: 12 / 51, why: "12 of 51 match the first card", sim: () => { const a = draw(2); return [(a[0] & 3) === (a[1] & 3), cards(a)]; } },
    { q: "Two cards share a colour", p: 25 / 51, why: "25 of 51 match the first card", sim: () => { const a = draw(2); return [(a[0] & 3) >> 1 === (a[1] & 3) >> 1, cards(a)]; } },
    { q: "Three cards, three different suits", p: 39 / 51 * 26 / 50, why: "39/51 · 26/50", sim: () => { const a = draw(3); return [new Set(a.map(c => c & 3)).size === 3, cards(a)]; } }]),
  () => { const r = ri(4, 14), b = ri(4, 14), n = r + b;
    return { q: `Deck is down to ${r} red, ${b} black. Next two are the same colour`, p: (r * (r - 1) + b * (b - 1)) / (n * (n - 1)), why: `(${r}·${r - 1} + ${b}·${b - 1}) / ${n}·${n - 1}`,
      sim: () => { const one = rnd(n) < r, two = rnd(n - 1) < (one ? r - 1 : r); return [one === two, `${one ? "red" : "black"}, ${two ? "red" : "black"}`]; } }; },
];

// ── odds: a = American, b = net payout per 1 staked ──
const toB = a => a > 0 ? a / 100 : 100 / -a;
function toAmerican(b) {
  const a = b >= 1 ? 100 * b : -100 / b, step = Math.abs(a) >= 400 ? 25 : 5, r = Math.round(a / step) * step;
  return r === -100 ? 100 : r;
}
const fmtA = a => a > 0 ? `+${a}` : `−${-a}`;
const ev = (p, b) => p * b - (1 - p);
const kelly = (p, b) => Math.max(0, ev(p, b) / b);
const growth = (p, b, f) => p * Math.log(1 + f * b) + (1 - p) * Math.log(1 - f); // expected log growth: ignores luck

const VIG = 1.045, MAX_STAKE = 0.35;
const LEVELS = { easy: { secs: 30, edge: [.15, .4] }, medium: { secs: 20, edge: [.08, .25] }, hard: { secs: 12, edge: [.04, .15] } };
// A prop with a line on it. `good` = one side has an edge in the level's range; otherwise neither side does.
function makeLine(good, [lo, hi]) {
  for (;;) {
    const pr = pick(PROPS)(); if (pr.p < .08 || pr.p > .92) continue;
    const ps = [pr.p, 1 - pr.p], s = rnd(2), e = good ? lo + Math.random() * (hi - lo) : -Math.random() * (VIG - 1);
    const b = (1 + e) / ps[s] - 1, other = VIG - 1 / (1 + b); // book's implied chances sum to VIG
    if (b <= .06 || other <= .06 || other >= .94) continue;
    const odds = []; odds[s] = toAmerican(b); odds[1 - s] = toAmerican(1 / other - 1);
    const sides = ps.map((p, i) => ({ p, a: odds[i], b: toB(odds[i]) })).map(x => ({ ...x, ev: ev(x.p, x.b), kelly: kelly(x.p, x.b) }));
    const top = sides[0].ev >= sides[1].ev ? 0 : 1, m = sides[top].ev;
    if (good ? m < lo || m > hi || sides[top].kelly > MAX_STAKE : m > 0) continue;
    return { ...pr, sides, best: good ? top : -1 };
  }
}
const ROUNDS = 20, TRAPS = 8;
function makeSession(level) {
  const kinds = Array.from({ length: ROUNDS }, (_, i) => i >= TRAPS);
  for (let i = ROUNDS - 1; i > 0; i--) { const j = rnd(i + 1); [kinds[i], kinds[j]] = [kinds[j], kinds[i]]; }
  return kinds.map(g => makeLine(g, LEVELS[level].edge));
}
