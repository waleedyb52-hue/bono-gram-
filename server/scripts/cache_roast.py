"""Build the training cache once: per photo variant, the bean's features and a 48x48 paper-relative crop.
python3 -I scripts/cache_roast.py <roast_levels dir> <out.npz>"""
import glob, sys, time
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bnogram.ml import roast as R
ROOT, OUT = Path(sys.argv[1]), sys.argv[2]
exec(open(Path(__file__).with_name("train_roast.py")).read().split("def feat(rgb):")[0].split("rng = np.random.default_rng(5)")[1].replace("\ndef aug", "def aug"), globals()) if False else None
rng = np.random.default_rng(5)
src = open(Path(__file__).with_name("train_roast.py")).read(); a = src.index("def aug(im):"); b = src.index("def feat(rgb):"); exec(src[a:b])
S = 48


def crop(rgb):
    """Largest bean -> features + square crop of its paper-relative colour (log scale), centred, 48x48, with its mask."""
    Sm = R.shrink(rgb); Wp, on = R.paper_model(Sm); Rn = R.normalise(Sm, Wp); Y, L, st, white = R.segment(Rn); lab = R.to_lab(Rn)
    best = None
    for i in range(1, len(st)):
        b = R.bean_features(Rn, lab, Y, L, i, st)
        if b and b.n > 90 and (best is None or b.n > best[0].n): best = (b, i)
    if best is None: return None
    b, i = best; x0, y0, w, h, n = st[i]; c = max(w, h) * 1.15; cx, cy = x0 + w / 2, y0 + h / 2
    M = np.float32([[S / c, 0, S / 2 - cx * S / c], [0, S / c, S / 2 - cy * S / c]])
    img = cv2.warpAffine(np.log(np.clip(Rn, 1e-3, 2)).astype(np.float32), M, (S, S), flags=cv2.INTER_AREA, borderValue=(0, 0, 0))
    mk = cv2.warpAffine((L == i).astype(np.float32), M, (S, S), flags=cv2.INTER_AREA)
    return b.f, np.dstack([img, mk]).astype(np.float16)


F, C, y, grp, te, var = [], [], [], [], [], []; gid = 0; t0 = time.time()
for sp, k in (("train", 5), ("test", 4)):
    for ci, c in enumerate(R.CLASSES):
        for f in sorted(glob.glob(str(ROOT / sp / c / "*"))):
            im = cv2.imread(f); gid += 1
            for v in range(k):
                z = im if v == 0 else aug(im); r = crop(cv2.cvtColor(z, cv2.COLOR_BGR2RGB))
                if r is None: continue
                F.append(r[0]); C.append(r[1]); y.append(ci); grp.append(gid); te.append(sp == "test"); var.append(v)
np.savez_compressed(OUT, F=np.array(F), C=np.array(C), y=np.array(y), grp=np.array(grp), te=np.array(te), var=np.array(var))
print(len(F), "rows", f"{time.time()-t0:.0f}s")
