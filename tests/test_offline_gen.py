"""Every board the offline generators deal must be solvable: replay each witness independently."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

GEN = Path(__file__).parent.parent / "src/offline/static/gen.js"
RUN = """
const out = { cd: [], ul: [], ev: [], set: genSet(81).deck, set27: genSet(27).deck.map(setDigits), sets: 0 };
for (const l of ["easy", "medium", "hard"]) for (let i = 0; i < 5; i++) {
  out.cd.push(genCountdown(l)); out.ul.push(genUnlock(l));
}
for (const k of [4, 5, 6]) out.ev.push(genEvens(k));
for (let a = 0; a < 81; a++) for (let b = a + 1; b < 81; b++) for (let c = b + 1; c < 81; c++)
  if (findSet([a, b, c])) out.sets++;
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_boards_are_solvable():
    out = json.loads(subprocess.run(["node", "-"], input=GEN.read_text() + RUN, text=True,
                                    capture_output=True, check=True, timeout=60).stdout)
    for b in out["cd"]:
        expr = b["_witness"].replace("×", "*").replace("÷", "/").replace("−", "-")
        assert eval(expr) == b["target"]  # our own generator's output
        left = list(b["numbers"])
        for n in "".join(c if c.isdigit() else " " for c in expr).split():
            left.remove(int(n))
    for b in out["ul"]:
        n, seq, drawn = b["n"], b["_witness"], set()
        assert len(set(seq)) == len(seq)
        for a, z in zip(seq, seq[1:]):
            (r0, c0), (r1, c1) = divmod(a, n), divmod(z, n)
            k = max(k for k in range(1, n) if (r1 - r0) % k == 0 and (c1 - c0) % k == 0)
            path = [(r0 + i * (r1 - r0) // k) * n + c0 + i * (c1 - c0) // k for i in range(k + 1)]
            assert all(p in seq[:seq.index(z)] for p in path[1:-1])
            drawn |= {tuple(sorted(e)) for e in zip(path, path[1:])}
        assert drawn == {tuple(e) for e in b["edges"]}
    for b in out["ev"]:
        assert sorted(b["deck"]) == list(range(1, 2 ** b["k"]))
    assert sorted(out["set"]) == list(range(81))
    assert len(out["set27"]) == 27 and all(d[3] == 0 for d in out["set27"])
    assert out["sets"] == 1080  # known count: 81 * 80 / 6
