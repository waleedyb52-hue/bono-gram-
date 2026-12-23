"""Train the roast reader on the USK coffee-bean photos, compare models honestly, export the chosen one.

python3 -I scripts/train_roast.py <roast_levels dir> <out.json> [baseline feat.jsonl]
Train: every training photo as taken + 4 copies under simulated phone light. Test: the 400 held-out photos,
as taken + 3 changed-light copies. Augmented copies of one photo always stay in the same fold.
"""
import glob, json, sys, time, hashlib
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bnogram.ml import roast as R
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.svm import SVC
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import confusion_matrix, log_loss

ROOT, OUT = Path(sys.argv[1]), Path(sys.argv[2]); BASE = sys.argv[3] if len(sys.argv) > 3 else None
rng = np.random.default_rng(5)


def aug(im):                       # same recipe as the page's training: light falloff, exposure, white balance, gamma, noise, size, blur, JPEG
    h, w = im.shape[:2]; x = (im.astype(np.float32) / 255) ** 2.2
    yy, xx = np.mgrid[0:h, 0:w] / max(h, w) - .5; a = rng.uniform(0, 6.28)
    x *= (1 + rng.uniform(0, .9) * (xx * np.cos(a) + yy * np.sin(a)))[..., None]
    x *= 2 ** rng.uniform(-1.4, .35); x *= np.array([rng.uniform(.75, 1.35), 1, rng.uniform(.68, 1.25)], np.float32)
    x = np.clip(x, 0, 1) ** (1 / 2.2 * rng.uniform(.85, 1.18)); y = (np.clip(x + rng.normal(0, rng.uniform(0, .018), x.shape), 0, 1) * 255).astype(np.uint8)
    k = rng.uniform(.33, 1); y = cv2.resize(y, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    if rng.random() < .5: y = cv2.GaussianBlur(y, (0, 0), rng.uniform(.4, 1.1))
    return cv2.imdecode(cv2.imencode('.jpg', y, [1, int(rng.integers(55, 92))])[1], 1)


def feat(rgb):
    beans, on, white, npx = R.scan(rgb)
    b = [x for x in beans if x.n > 90 and x.el < 2.35 and x.sol > .86 and x.fill > .5] or [x for x in beans if x.n > 90]
    return max(b, key=lambda x: x.n).f if b else None


def build():
    X, y, grp, split, var = [], [], [], [], []; miss = 0; gid = 0
    for sp, k in (("train", 5), ("test", 4)):
        for ci, c in enumerate(R.CLASSES):
            for f in sorted(glob.glob(str(ROOT / sp / c / "*"))):
                im = cv2.imread(f); gid += 1
                for v in range(k):
                    z = im if v == 0 else aug(im); F = feat(cv2.cvtColor(z, cv2.COLOR_BGR2RGB))
                    if F is None: miss += 1; continue
                    X.append(F); y.append(ci); grp.append(gid); split.append(sp == "test"); var.append(v)
    return np.array(X), np.array(y), np.array(grp), np.array(split), np.array(var), miss


t0 = time.time(); X, y, grp, te, var, miss = build()
print(f"features: {len(X)} rows ({miss} photos gave no bean) in {time.time()-t0:.0f}s")
tr = ~te; sc = StandardScaler().fit(X[tr]); Z = sc.transform(X)
cands = {
    "logistic": lambda: LogisticRegression(C=1.0, max_iter=4000),
    "mlp 16": lambda: MLPClassifier((16,), alpha=1e-2, max_iter=1500, early_stopping=True, n_iter_no_change=30, random_state=3),
    "mlp 32x16": lambda: MLPClassifier((32, 16), alpha=1e-2, max_iter=1500, early_stopping=True, n_iter_no_change=30, random_state=3),
    "mlp 64x32": lambda: MLPClassifier((64, 32), alpha=3e-2, max_iter=1500, early_stopping=True, n_iter_no_change=30, random_state=3),
    "svm rbf": lambda: SVC(C=3, gamma="scale", probability=True, random_state=3),
    "gradient boosting": lambda: HistGradientBoostingClassifier(max_iter=300, learning_rate=.08, random_state=3),
}
gkf = GroupKFold(5); cv = {}
for name, mk in cands.items():
    P = np.zeros((tr.sum(), 4))
    for a, b in gkf.split(Z[tr], y[tr], grp[tr]):
        m = mk().fit(Z[tr][a], y[tr][a]); P[b] = m.predict_proba(Z[tr][b])
    cv[name] = (float((P.argmax(1) == y[tr]).mean()), float(log_loss(y[tr], np.clip(P, 1e-6, 1))))
    print(f"cv {name:18s} accuracy {cv[name][0]*100:.2f}%  log-loss {cv[name][1]:.3f}")
exportable = [n for n in cv if n.startswith("mlp") or n == "logistic"]
pick = min(exportable, key=lambda n: (cv[n][1], -cv[n][0])); print("picked (exportable without pickle):", pick)

# out-of-fold logits for temperature scaling
def logits_of(m, Zs):
    if isinstance(m, LogisticRegression): return Zs @ m.coef_.T + m.intercept_
    a = Zs
    for i, (w, b) in enumerate(zip(m.coefs_, m.intercepts_)):
        a = a @ w + b
        if i < len(m.coefs_) - 1: a = np.maximum(a, 0)
    return a
OOF = np.zeros((tr.sum(), 4))
for a, b in gkf.split(Z[tr], y[tr], grp[tr]):
    m = cands[pick]().fit(Z[tr][a], y[tr][a]); OOF[b] = logits_of(m, Z[tr][b])
def nll(T, L, yy):
    z = L / T; z -= z.max(1, keepdims=True); return float(-(z[np.arange(len(yy)), yy] - np.log(np.exp(z).sum(1))).mean())
Ts = np.exp(np.linspace(np.log(.3), np.log(4), 200)); T = float(Ts[np.argmin([nll(t, OOF, y[tr]) for t in Ts])]); print("temperature", round(T, 3))
final = cands[pick]().fit(Z[tr], y[tr])

def proba(Zs):
    z = logits_of(final, Zs) / T; z -= z.max(1, keepdims=True); e = np.exp(z); return e / e.sum(1, keepdims=True)

def ece(P, yy, bins=10):
    c = P.max(1); ok = P.argmax(1) == yy; e = 0
    for lo in np.linspace(0, 1, bins + 1)[:-1]:
        k = (c > lo) & (c <= lo + 1 / bins)
        if k.any(): e += k.mean() * abs(ok[k].mean() - c[k].mean())
    return float(e)

# strangeness: squared Mahalanobis distance in standardised space; refuse the furthest 0.5% of training beans
mu = Z[tr].mean(0); icov = np.linalg.pinv(np.cov(Z[tr].T) + 1e-3 * np.eye(Z.shape[1]))
dist = lambda Zs: np.einsum("ij,jk,ik->i", Zs - mu, icov, Zs - mu); cut = float(np.percentile(dist(Z[tr]), 99.5))

M = {"cv": {k: {"accuracy": v[0], "log_loss": v[1]} for k, v in cv.items()}, "picked": pick, "temperature": T}
for nm, k in (("test, as photographed", te & (var == 0)), ("test, changed light", te & (var > 0)), ("test, all", te)):
    P = proba(Z[k]); p = P.argmax(1); roasted = y[k] > 0
    M[nm] = {"n": int(k.sum()), "accuracy": float((p == y[k]).mean()), "roasted_only": float((p == y[k])[roasted].mean()),
             "within_one_step": float((np.abs(p - y[k]) <= 1).mean()), "ece": ece(P, y[k]), "confusion": confusion_matrix(y[k], p).tolist()}
    print(f"{nm:24s} n={k.sum():4d} accuracy {M[nm]['accuracy']*100:.2f}%  roasted only {M[nm]['roasted_only']*100:.2f}%  calibration error {M[nm]['ece']:.3f}")
    print(np.array(M[nm]["confusion"]))
# a photo has many beans: vote like the server does (mean log probability), 8 beans of one class under one light
k = te & (var > 0); Pt = proba(Z[k]); yt = y[k]; hits = []; r2 = np.random.default_rng(11)
for c in range(4):
    idx = np.nonzero(yt == c)[0]
    for _ in range(500):
        s = r2.choice(idx, 8, replace=False); lp = np.log(Pt[s] + .02).mean(0); hits.append(int(lp.argmax() == c))
M["photo of 8 beans, changed light"] = {"trials": len(hits), "accuracy": float(np.mean(hits))}; print("photo of 8 beans, changed light:", f"{np.mean(hits)*100:.2f}%")
far = dist(Z[te]) > cut; M["strangeness"] = {"cut": cut, "test_flagged": float(far.mean())}

if BASE:  # the page's current model on the same test photos (its own 8 features, its own recipe)
    d = [json.loads(l) for l in open(BASE)]; d = [q for q in d if q["f"]]
    Xb = np.array([q["f"] for q in d]); yb = np.array([q["c"] for q in d]); tb = np.array([q["t"] for q in d]); vb = np.array([q["v"] for q in d])
    m0, s0 = Xb[tb == 0].mean(0), Xb[tb == 0].std(0); Zb = (Xb - m0) / s0; best = None
    for h in ((10,), (16,), (12, 8)):
        for a in (1e-3, 1e-2, 1e-1):
            c = MLPClassifier(h, alpha=a, max_iter=900, random_state=3, early_stopping=True, n_iter_no_change=25, validation_fraction=.15).fit(Zb[tb == 0], yb[tb == 0])
            if best is None or c.best_validation_score_ > best[0]: best = (c.best_validation_score_, c)
    c = best[1]; M["page model"] = {}
    for nm, k in (("test, as photographed", (tb == 1) & (vb == 0)), ("test, changed light", (tb == 1) & (vb > 0)), ("test, all", tb == 1)):
        acc = float((c.predict(Zb[k]) == yb[k]).mean()); M["page model"][nm] = acc; print(f"page model {nm:22s} {acc*100:.2f}%")

W = [w.tolist() for w in (final.coefs_ if hasattr(final, "coefs_") else [final.coef_.T])]
B = [b.tolist() for b in (final.intercepts_ if hasattr(final, "intercepts_") else [final.intercept_])]
out = {"version": "roast-" + time.strftime("%Y%m%d"), "features": list(R.FEATURES), "classes": list(R.CLASSES),
       "mu": sc.mean_.tolist(), "sd": sc.scale_.tolist(), "W": W, "b": B, "temperature": T, "ood_mu": mu.tolist(),
       "ood_icov": icov.tolist(), "ood_cut": cut, "min_conf": .6, "metrics": M}
OUT.write_text(json.dumps(out)); print("wrote", OUT, hashlib.sha256(OUT.read_bytes()).hexdigest())
