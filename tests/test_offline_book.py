"""beat the book: stated odds must match what the simulator deals, and lines must have the edge they claim."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).parent.parent / "src/offline/static/book.js"
RUN = """
const props = [], lines = [];
for (const f of PROPS) for (let i = 0; i < 12; i++) {
  const pr = f(), N = 10000; let w = 0;
  for (let k = 0; k < N; k++) if (pr.sim()[0]) w++;
  props.push([pr.q, pr.p, w / N, N]);
}
for (const l in LEVELS) for (let i = 0; i < 40; i++)
  lines.push([LEVELS[l].edge, makeSession(l).map(x => ({ best: x.best, sides: x.sides }))]);
console.log(JSON.stringify({ props, lines }));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_probabilities_and_lines():
    out = json.loads(subprocess.run(["node", "-"], input=JS.read_text() + RUN, text=True,
                                    capture_output=True, check=True, timeout=60).stdout)
    for q, p, freq, n in out["props"]:
        assert abs(freq - p) < 5.5 * (p * (1 - p) / n) ** 0.5, (q, p, freq)
    traps = [sum(x["best"] < 0 for x in session) for _, session in out["lines"]]
    assert abs(sum(traps) / (10 * len(traps)) - 0.4) < 0.08 and len(set(traps)) > 3  # ~40%, and it varies
    for (lo, hi), session in out["lines"]:
        assert len(session) == 10
        for x in session:
            evs = []
            for s in x["sides"]:  # recompute from the posted odds
                b = s["a"] / 100 if s["a"] > 0 else 100 / -s["a"]
                evs.append(s["p"] * b - (1 - s["p"]))
            if x["best"] < 0:
                assert max(evs) <= 0
            else:
                assert lo <= evs[x["best"]] <= hi and evs[1 - x["best"]] < 0
                assert 0 < x["sides"][x["best"]]["kelly"] <= 0.35
