import json, sys
import numpy as np
R = [r for r in json.load(open(sys.argv[1])) if "bad" not in r]
s = np.array([r["s"] for r in R], float); kind = [r["f"].split("_")[0] for r in R]
print(f"{len(R)} photos, settings {sorted(set(s))}")
res = {}
for m in ("D32", "D43", "D50", "Dv50", "Da50"):
    x = np.log(np.array([r[m] for r in R]))
    for deg in (1, 2):
        err = []
        for i in range(len(R)):
            k = np.arange(len(R)) != i
            c = np.polyfit(x[k], s[k], deg); err.append(np.polyval(c, x[i]) - s[i])
        e = np.abs(err); res[(m, deg)] = e
        print(f"{m:5s} deg{deg}: mean error {e.mean():.2f} clicks, 90% within {np.percentile(e, 90):.2f}, worst {e.max():.2f} ({R[int(e.argmax())]['f']})")
best = min(res, key=lambda k: res[k].mean()); e = res[best]
print("best:", best)
for kd in sorted(set(kind)):
    w = [i for i, q in enumerate(kind) if q == kd]; print(f"  {kd:8s} n={len(w):2d} mean {e[w].mean():.2f} worst {e[w].max():.2f}")
# the step between neighbouring dial settings, measured in the same size number: how far apart 20/40/60/80 really are
x = np.array([r[best[0]] for r in R])
for v in sorted(set(s)):
    q = x[s == v]; print(f"  setting {int(v)}: {best[0]} {q.mean()*1000:.0f} µm ± {q.std()*1000:.0f}")
