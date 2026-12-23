"""The server's numbers must equal the page's numbers (model.js run in Node)."""
import json, math, random, shutil, subprocess
from pathlib import Path
import pytest
from bnogram.ml import grinders as M

JS = Path(__file__).parent / "js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")


def run_js(cases):
    out = subprocess.run(["node", str(JS / "model_cli.js")], input=json.dumps(cases), capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def cases(seed=7):
    rnd = random.Random(seed); C = []
    for g in M.GRINDERS:
        for _ in range(25):
            C.append({"k": "fmt", "g": g.id, "x": rnd.uniform(g.lo, g.hi)})
        for s in ("12", "٣٫٥", "4.2", "1.1", "7", "60", "5,5"):
            C.append({"k": "parse", "g": g.id, "s": s})
        cal = [{"x": rnd.uniform(g.a, g.b), "D": rnd.uniform(.55, 1.05), "n": rnd.randint(50, 3000)} for _ in range(rnd.randint(0, 5))]
        C.append({"k": "unit", "g": g.id, "cal": cal, "u": rnd.uniform(450, 750)})
        if g.espresso is not None:
            for _ in range(12):
                o = {"um": g.um_e, "T": 28, "Y": 36, "st": g.step, "x0": g.espresso, "s0": 4 / max(1, g.um_e / 9) * 1.1}
                shots = [{"x": g.espresso + rnd.uniform(-3, 3), "t": rnd.uniform(12, 45), "y": rnd.uniform(30, 44)} for _ in range(rnd.randint(0, 7))]
                C.append({"k": "coach", "g": g.id, "shots": shots, "o": o})
    for D in (.4, .5, .7, .9, 1.1, 1.4):
        C.append({"k": "uOf", "g": "df54", "D": D})
    for u in (300, 400, 600, 800, 1000):
        C.append({"k": "sizeAt", "g": "df54", "u": u})
    C.append({"k": "unit", "g": "other", "cust": {"name": "x", "usual": 14, "um": 22}, "cal": [{"x": 14, "D": .8, "n": 900}], "u": 600})
    return C


def py(c):
    g = M.custom("x", c["cust"]["usual"], c["cust"]["um"]) if c["g"] == "other" else M.BY_ID[c["g"]]
    k = c["k"]
    if k == "fmt": return g.fmt(c["x"])
    if k == "parse": return g.parse(c["s"])
    if k == "uOf": return M.u_of(c["D"])
    if k == "sizeAt": return M.size_at(c["u"])
    if k == "unit":
        U = M.unit(g, c["cal"]); return [U.n, U.shift, U.dial(c["u"]), U.sd(c["u"])]
    if k == "coach":
        r = M.coach(c["shots"], c["o"]); return [r["v"], r["x"], r.get("ideal"), r["sd"], r["n"]]


def same(a, b):
    if isinstance(a, list): return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        if a is None or b is None: return a is b
        if math.isnan(a) and (b is None or (isinstance(b, float) and math.isnan(b))): return True
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    return a == b


def test_model_matches_page():
    C = cases(); J = run_js(C); bad = [(c, py(c), j) for c, j in zip(C, J) if not same(py(c), j)]
    assert not bad, f"{len(bad)} of {len(C)} differ, first: {bad[:3]}"
    assert len(C) > 400
