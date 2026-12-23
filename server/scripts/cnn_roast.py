"""Small CNN on paper-relative bean crops (JAX), trained beside the feature model; the two are averaged.
python3 -I scripts/cnn_roast.py data_cache.npz out_prefix [seeds]"""
import sys, time, json
import numpy as np, jax, jax.numpy as jnp, optax
z = np.load(sys.argv[1]); C = z["C"].astype(np.float32); y = z["y"]; te = z["te"]; var = z["var"]; grp = z["grp"]
SEEDS = int(sys.argv[3]) if len(sys.argv) > 3 else 1
# inputs: log colour relative to paper (3) + mask (1); scale to roughly unit range
X = C.copy(); X[..., :3] = X[..., :3] / 2.0
CH = [4, 16, 32, 48]


def init(key):
    p = []
    for a, b in zip(CH[:-1], CH[1:]):
        key, k = jax.random.split(key); p.append((jax.random.normal(k, (3, 3, a, b)) * np.sqrt(2 / (9 * a)), jnp.zeros(b)))
    key, k = jax.random.split(key); w = jax.random.normal(k, (2 * CH[-1], 4)) * .05
    return p, (w, jnp.zeros(4))


def net(P, x, train=False, key=None):
    cs, (w, b) = P
    for i, (k, c) in enumerate(cs):
        x = jax.lax.conv_general_dilated(x, k, (1, 1), "SAME", dimension_numbers=("NHWC", "HWIO", "NHWC")) + c
        x = jax.nn.relu(x)
        x = jax.lax.reduce_window(x, -jnp.inf, jax.lax.max, (1, 2, 2, 1), (1, 2, 2, 1), "VALID")
    h = jnp.concatenate([x.mean((1, 2)), x.max((1, 2))], -1)
    if train:
        h = h * jax.random.bernoulli(key, .8, h.shape) / .8
    return h @ w + b


def train(Xt, yt, seed, epochs=30, bs=64):
    rng = np.random.default_rng(seed); P = init(jax.random.PRNGKey(seed)); n = len(Xt); steps = epochs * (n // bs)
    opt = optax.chain(optax.clip_by_global_norm(1.0), optax.adamw(optax.cosine_onecycle_schedule(steps, 3e-3), weight_decay=1e-3)); s = opt.init(P)

    @jax.jit
    def step(P, s, x, yy, key):
        def L(P): return optax.softmax_cross_entropy_with_integer_labels(net(P, x, True, key), yy).mean()
        l, g = jax.value_and_grad(L)(P); u, s = opt.update(g, s, P); return optax.apply_updates(P, u), s, l
    key = jax.random.PRNGKey(seed + 100)
    for e in range(epochs):
        o = rng.permutation(n)
        for bi in range(n // bs):
            i = o[bi * bs:(bi + 1) * bs]; x = Xt[i]
            if rng.random() < .5: x = x[:, ::-1]
            if rng.random() < .5: x = x[:, :, ::-1]
            x = np.rot90(x, rng.integers(4), (1, 2))
            x = x.copy(); x[..., :3] += rng.normal(0, .03, (len(x), 1, 1, 3)).astype(np.float32)   # leftover white-balance error
            key, k = jax.random.split(key); P, s, l = step(P, s, jnp.asarray(x), jnp.asarray(yt[i]), k)
    return P


fwd = jax.jit(lambda P, x: net(P, x))


def logits(P, Xs):
    out = []
    for i in range(0, len(Xs), 512):
        b = Xs[i:i + 512]; t = sum(np.asarray(fwd(P, jnp.asarray(np.rot90(b, r, (1, 2)).copy()))) for r in range(4)) / 4   # 4 rotations averaged
        out.append(t)
    return np.concatenate(out)


tr = ~te; t0 = time.time()
# out-of-fold logits on the training photos (5 folds by photo), for the ensemble weights and temperature
from sklearn.model_selection import GroupKFold
OOF = np.zeros((tr.sum(), 4)); Xtr, ytr, gtr = X[tr], y[tr], grp[tr]
for f, (a, b) in enumerate(GroupKFold(5).split(Xtr, ytr, gtr)):
    P = train(Xtr[a], ytr[a], 10 + f, epochs=20); OOF[b] = logits(P, Xtr[b]); print("fold", f, f"{(OOF[b].argmax(1) == ytr[b]).mean()*100:.2f}%", f"{time.time()-t0:.0f}s", flush=True)
print("cnn cv accuracy", f"{(OOF.argmax(1) == ytr).mean()*100:.2f}%")
TE = np.zeros((te.sum(), 4)); Ps = []
for sd in range(SEEDS):
    P = train(Xtr, ytr, 1 + sd); TE += logits(P, X[te]) / SEEDS; Ps.append(P)
yt = y[te]; vt = var[te]
print("cnn test as photographed", f"{(TE[vt == 0].argmax(1) == yt[vt == 0]).mean()*100:.2f}%", "changed light", f"{(TE[vt > 0].argmax(1) == yt[vt > 0]).mean()*100:.2f}%")
np.savez(sys.argv[2] + "_cnn_out.npz", oof=OOF, test=TE)
J = [{"k": np.asarray(k).tolist(), "c": np.asarray(c).tolist()} for k, c in Ps[0][0]]
json.dump({"conv": [[{"k": np.asarray(k).tolist(), "c": np.asarray(c).tolist()} for k, c in P[0]] for P in Ps],
           "head": [{"w": np.asarray(P[1][0]).tolist(), "b": np.asarray(P[1][1]).tolist()} for P in Ps]}, open(sys.argv[2] + "_cnn.json", "w"))
print("done", f"{time.time()-t0:.0f}s")
