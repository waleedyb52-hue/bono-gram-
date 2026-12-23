"""Blend the two roast readers (colour features + image network), choose the blend on out-of-fold predictions only,
then judge once on the held-out test photos and write the server's model file."""
import hashlib, json, sys, time
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bnogram.ml.roast import RoastModel

cache, cnn_out, cnn_w, base, out = sys.argv[1:6]
z = np.load(cache); F = z["F"].astype(float); C = z["C"].astype(np.float32); C[..., :3] /= 2; y = z["y"]; te = z["te"]; var = z["var"]; grp = z["grp"]; tr = ~te
c = np.load(cnn_out); OOF_c, TE_c = c["oof"], c["test"]
M = json.load(open(base))

# feature model: out-of-fold logits with the same folds as the network (GroupKFold is deterministic for the same groups)
sc = StandardScaler().fit(F[tr]); Z = sc.transform(F); OOF_f = np.zeros((tr.sum(), 4))
for a, b in GroupKFold(5).split(Z[tr], y[tr], grp[tr]):
    m = LogisticRegression(C=1.0, max_iter=4000).fit(Z[tr][a], y[tr][a]); OOF_f[b] = Z[tr][b] @ m.coef_.T + m.intercept_
fm = RoastModel(Path(base)); TE_f = fm.feature_logits(F[te])

def nll(L, yy, T=1.0):
    q = L / T; q = q - q.max(1, keepdims=True); return float(-(q[np.arange(len(yy)), yy] - np.log(np.exp(q).sum(1))).mean())

yt, ytr = y[te], y[tr]
grid = np.linspace(0, 1, 21); Ts = np.exp(np.linspace(np.log(.3), np.log(4), 120)); best = None
for w in grid:
    L = w * OOF_f + (1 - w) * OOF_c; T = Ts[np.argmin([nll(L, ytr, t) for t in Ts])]; v = nll(L, ytr, T)
    if best is None or v < best[0]: best = (v, w, float(T))
_, w, T = best
for nm, L in (("features", OOF_f), ("network", OOF_c), (f"blend {w:.2f}", w * OOF_f + (1 - w) * OOF_c)):
    print(f"out-of-fold {nm:12s} accuracy {(L.argmax(1) == ytr).mean()*100:.2f}%")
print(f"picked on out-of-fold: feature weight {w:.2f}, temperature {T:.3f}")

def report(L, k, name):
    p = L.argmax(1); ok = p == yt
    print(f"{name:10s} as photographed {ok[var[te] == 0].mean()*100:.2f}%  changed light {ok[var[te] > 0].mean()*100:.2f}%  all {ok.mean()*100:.2f}%")
    return ok
report(TE_f, None, "features"); report(TE_c, None, "network"); ok = report(w * TE_f + (1 - w) * TE_c, None, "blend")
Lb = (w * TE_f + (1 - w) * TE_c) / T; P = np.exp(Lb - Lb.max(1, keepdims=True)); P /= P.sum(1, keepdims=True)
cm = np.zeros((4, 4), int); np.add.at(cm, (yt, P.argmax(1)), 1); print("rows true green/light/medium/dark, columns read:\n", cm)
conf = P.max(1); e = 0
for lo in np.linspace(0, 1, 11)[:-1]:
    k = (conf > lo) & (conf <= lo + .1)
    if k.any(): e += k.mean() * abs(ok[k].mean() - conf[k].mean())
r2 = np.random.default_rng(11); hits = []; ch = var[te] > 0
for cl in range(4):
    idx = np.nonzero((yt == cl) & ch)[0]
    for _ in range(500):
        s = r2.choice(idx, 8, replace=False); hits.append(int(np.log(P[s] + .02).mean(0).argmax() == cl))
print(f"calibration error {e:.3f}; photo of 8 beans, changed light {np.mean(hits)*100:.2f}%")

W = json.load(open(cnn_w))
M["cnn"] = {"conv": W["conv"], "head": W["head"], "input": "48x48 crop: log(colour / paper) / 2 and mask; averaged over 4 quarter turns"}
M["mix"] = w; M["temperature"] = T; M["version"] = "roast-blend-" + time.strftime("%Y%m%d")
M["metrics"]["blend"] = {"feature_weight": w, "test_all": float(ok.mean()), "test_as_photographed": float(ok[var[te] == 0].mean()),
                         "test_changed_light": float(ok[var[te] > 0].mean()), "ece": e, "photo_of_8_beans": float(np.mean(hits)), "confusion": cm.tolist()}
Path(out).write_text(json.dumps(M)); h = hashlib.sha256(Path(out).read_bytes()).hexdigest()
Path(out).with_suffix(".sha256").write_text(h + "\n"); print("wrote", out, h)

# the server's numpy forward pass must give what JAX gave
srv = RoastModel(Path(out), h); k = np.nonzero(te)[0][:64]
d = np.abs(srv.image_logits(C[k]) - TE_c[:64]).max(); print(f"server network vs training network, largest logit difference {d:.2e}")
