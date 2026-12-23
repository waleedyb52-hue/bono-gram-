"""Measure every DF54 test photo with the Python engine, then ask: which size number predicts the dial best,
judged by leaving each photo out in turn (the photo being judged never helps fit the line)."""
import json, sys, time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import cv2, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bnogram.ml import engine

PH = Path(sys.argv[1]); OUT = Path(sys.argv[2])


def one(p):
    im = cv2.imread(str(p))[:, :, ::-1].copy(); t = time.time()
    try:
        g = engine.grains(im)
    except engine.Bad as e:
        return {"f": p.name, "bad": e.code}
    d = np.asarray(g["d"], float)                      # equivalent diameters, mm
    v = d ** 3; a = d ** 2; o = np.argsort(d)
    return {"f": p.name, "ms": round((time.time() - t) * 1000), "n": int(d.size), "flag": g["flag"], "D32": float(g["D32"]),
            "D43": float((v * d).sum() / v.sum()), "D50": float(np.median(d)), "Dv50": float(np.interp(.5, np.cumsum(v[o]) / v.sum(), d[o])), "Da50": float(np.interp(.5, np.cumsum(a[o]) / a.sum(), d[o])), "fines": float(v[d < .3].sum() / v.sum())}


if __name__ == "__main__":
    known = {r["f"].split("/")[-1]: r["s"] for r in json.load(open(PH / "man.json"))}
    files = sorted(p for p in PH.glob("*.jpg") if not p.name.startswith("b_"))
    with ProcessPoolExecutor(2) as ex:
        rows = list(ex.map(one, files))
    for r in rows:
        r["s"] = known.get(r["f"]) or int(r["f"].split("_")[1])
    OUT.write_text(json.dumps(rows, indent=1))
    print(len(rows), "photos", sum("bad" in r for r in rows), "refused")
