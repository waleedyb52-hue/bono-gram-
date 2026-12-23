"""Roast reader: a photo of whole beans on white paper -> roast level for each bean -> one answer for the photo.

The paper is the colour reference: a smooth model of its colour under this photo's light is divided out, so a
warm lamp or a dim kitchen moves every pixel the same way the paper moved. Each bean gets colour and texture
features; a small model trained in scripts/train_roast.py turns them into probabilities, and the beans vote.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

CLASSES = ("green", "light", "medium", "dark")
_v = np.arange(256) / 255.0
LIN = np.where(_v <= .04045, _v / 12.92, ((_v + .055) / 1.055) ** 2.4).astype(np.float32)
FEATURES = ("L10", "L25", "L50", "L75", "L92", "Lsd", "a25", "a50", "a75", "b25", "b50", "b75", "C50", "h50",
            "rg", "gb", "tex", "crease")


class NotReadable(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code            # paper | nobeans | unsure


def shrink(img: np.ndarray, side: int = 520) -> np.ndarray:
    """RGB uint8 -> linear RGB float32, box-averaged so the long side is about `side`."""
    lin = LIN[img]
    h, w = img.shape[:2]
    k = max(1.0, max(w, h) / side)
    if k > 1:
        lin = cv2.resize(lin, (round(w / k), round(h / k)), interpolation=cv2.INTER_AREA)
    return lin


def _basis(u, v):
    return np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], -1)


def paper_model(S: np.ndarray):
    """Fit log(paper colour) as a smooth quadratic over the photo, from the brightest part of a 10x10 grid."""
    H, W = S.shape[:2]; N = 10
    Y = S @ np.array([.2126, .7152, .0722], np.float32)
    cells = []
    for gy in range(N):
        for gx in range(N):
            ys, xs = slice(gy * H // N, (gy + 1) * H // N), slice(gx * W // N, (gx + 1) * W // N)
            y = Y[ys, xs].ravel(); c = S[ys, xs].reshape(-1, 3)
            if y.size < 4:
                continue
            o = np.argsort(-y); t = o[int(y.size * .05):max(2, int(y.size * .35))]
            m = np.r_[c[t].mean(0), y[t].mean()]
            cells.append(((gx + .5) / N * 2 - 1, (gy + .5) / N * 2 - 1, *np.log(m + 1e-4)))
    C = np.array(cells); B = _basis(C[:, 0], C[:, 1])
    on = C[:, 5] > np.sort(C[:, 5])[int(len(C) * .9)] - .75
    reg = np.diag([1e-3, .6, .6, .6, .6, .6])
    fit = lambda i, on: np.linalg.solve(B[on].T @ B[on] + reg, B[on].T @ C[on, 2 + i])
    for it in range(5):
        w = fit(3, on); new = C[:, 5] > B @ w - .16 + .02 * it
        if new.sum() < 12:
            break
        on = new
    return np.stack([fit(i, on) for i in range(3)]), float(on.mean())


def normalise(S, Wp):
    H, W = S.shape[:2]
    v, u = np.mgrid[0:H, 0:W].astype(np.float32)
    B = _basis((u + .5) / W * 2 - 1, (v + .5) / H * 2 - 1)
    return S / np.exp(B @ Wp.T).astype(np.float32)


def to_lab(R):
    """Paper-relative linear RGB (paper = 1) -> CIE Lab with paper at L about 96."""
    x = R * .88
    M = np.array([[.4124, .3576, .1805], [.2126, .7152, .0722], [.0193, .1192, .9505]], np.float32)
    X = x @ M.T / np.array([.9505, 1, 1.089], np.float32)
    f = np.where(X > .008856, np.cbrt(np.maximum(X, 0)), 7.787 * X + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


CROP = 48


@dataclass
class Bean:
    f: np.ndarray
    crop: np.ndarray                         # 48x48: log colour relative to paper (3) + mask (1), for the image network
    box: tuple[float, float, float, float]   # x, y, w, h as fractions of the photo
    n: int
    el: float
    sol: float
    fill: float
    edge: bool


def segment(R):
    Y = R @ np.array([.2126, .7152, .0722], np.float32)
    hi, lo = R.max(2), R.min(2); s = (hi - lo) / (hi + 1e-4)
    white = float(((Y > .72) & (s < .2)).mean())
    m = ((Y < .16) | ((s > .3) & (Y < .78))).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3)))
    n, L, st, cen = cv2.connectedComponentsWithStats(m, connectivity=4)
    return Y, L, st, white


def bean_features(R, lab, Y, L, i, st) -> Bean | None:
    x0, y0, w, h, n = st[i]
    H, W = L.shape
    if n <= 60:
        return None
    sub = (L[y0:y0 + h, x0:x0 + w] == i).astype(np.uint8)
    k = max(1, round(math.sqrt(n / math.pi) * .16))
    core = cv2.erode(np.pad(sub, k), cv2.getStructuringElement(cv2.MORPH_CROSS, (2 * k + 1, 2 * k + 1)))[k:-k, k:-k] > 0
    if core.sum() < 25:
        return None
    lb = lab[y0:y0 + h, x0:x0 + w][core]; rgb = R[y0:y0 + h, x0:x0 + w][core]
    Lc, ac, bc = lb[:, 0], lb[:, 1], lb[:, 2]
    q = lambda a, p: float(np.percentile(a, p))
    C = np.hypot(ac, bc); hue = np.degrees(np.arctan2(bc, ac))
    med = np.median(rgb, 0) + 1e-4
    Lpatch = lab[y0:y0 + h, x0:x0 + w, 0].astype(np.float32)
    tex = float(np.abs(cv2.Laplacian(Lpatch, cv2.CV_32F, ksize=3))[core].mean())
    crease = q(Lc, 92) - q(Lc, 50)            # the light centre cut stands out more on darker roasts
    f = np.array([q(Lc, 10), q(Lc, 25), q(Lc, 50), q(Lc, 75), q(Lc, 92), float(Lc.std()), q(ac, 25), q(ac, 50), q(ac, 75),
                  q(bc, 25), q(bc, 50), q(bc, 75), float(np.median(C)), float(np.median(hue)),
                  float(np.log(med[0] / med[1])), float(np.log(med[1] / med[2])), tex, crease], np.float32)
    yy, xx = np.nonzero(sub); cx, cy = xx.mean(), yy.mean()
    cxx = ((xx - cx) ** 2).mean() + .08; cyy = ((yy - cy) ** 2).mean() + .08; cxy = ((xx - cx) * (yy - cy)).mean()
    tr = (cxx + cyy) / 2; df = math.sqrt(((cxx - cyy) / 2) ** 2 + cxy ** 2)
    el = math.sqrt((tr + df) / max(1e-6, tr - df)); sol = n / (4 * math.pi * math.sqrt(max(1e-6, (tr + df) * (tr - df))))
    edge = x0 < 2 or y0 < 2 or x0 + w > W - 2 or y0 + h > H - 2
    return Bean(f, crop_of(R, L, i, st), (x0 / W, y0 / H, w / W, h / H), int(n), el, sol, n / (w * h), edge)


def crop_of(R, L, i, st, S: int = CROP) -> np.ndarray:
    x0, y0, w, h, n = st[i]; c = max(w, h) * 1.15; cx, cy = x0 + w / 2, y0 + h / 2
    M = np.float32([[S / c, 0, S / 2 - cx * S / c], [0, S / c, S / 2 - cy * S / c]])
    img = cv2.warpAffine(np.log(np.clip(R, 1e-3, 2)).astype(np.float32), M, (S, S), flags=cv2.INTER_AREA, borderValue=(0, 0, 0))
    mk = cv2.warpAffine((L == i).astype(np.float32), M, (S, S), flags=cv2.INTER_AREA)
    return np.dstack([img / 2.0, mk]).astype(np.float32)


def scan(img: np.ndarray, side: int = 520):
    S = shrink(img, side)
    Wp, on = paper_model(S)
    R = normalise(S, Wp)
    Y, L, st, white = segment(R)
    lab = to_lab(R)
    beans = [b for i in range(1, len(st)) if (b := bean_features(R, lab, Y, L, i, st)) is not None]
    return beans, on, white, L.size


class RoastModel:
    """Two readers that vote: a linear model on colour features and a small image network on the bean itself.
    Stored as plain numbers in JSON (no pickle, so loading cannot run code) and checked against its sha256."""

    def __init__(self, path: Path, sha256: str | None = None):
        raw = Path(path).read_bytes()
        if sha256 and hashlib.sha256(raw).hexdigest() != sha256:
            raise RuntimeError("roast model file does not match its checksum")
        z = json.loads(raw)
        self.version = z["version"]
        self.mu, self.sd = np.array(z["mu"]), np.array(z["sd"])
        self.W = [np.array(w) for w in z["W"]]; self.b = [np.array(b) for b in z["b"]]
        self.cnn = [([(np.array(c["k"], np.float32), np.array(c["c"], np.float32)) for c in conv], np.array(h["w"], np.float32), np.array(h["b"], np.float32))
                    for conv, h in zip(z.get("cnn", {}).get("conv", []), z.get("cnn", {}).get("head", []))]
        self.mix = float(z.get("mix", 1.0))          # weight of the feature model; the rest goes to the image network
        self.T = float(z.get("temperature", 1.0))
        self.ood_mu, self.ood_icov, self.ood_cut = np.array(z["ood_mu"]), np.array(z["ood_icov"]), float(z["ood_cut"])
        self.min_conf = float(z.get("min_conf", .6))
        self.metrics = z.get("metrics", {})

    def feature_logits(self, F: np.ndarray) -> np.ndarray:
        a = (np.atleast_2d(F) - self.mu) / self.sd
        for i, (w, b) in enumerate(zip(self.W, self.b)):
            a = a @ w + b
            if i < len(self.W) - 1:
                a = np.maximum(a, 0)
        return a

    @staticmethod
    def _net(conv, w, b, x):
        for k, c in conv:
            N, H, W, C = x.shape; p = np.pad(x, ((0, 0), (1, 1), (1, 1), (0, 0)))
            cols = np.concatenate([p[:, dy:dy + H, dx:dx + W, :] for dy in range(3) for dx in range(3)], -1)
            x = np.maximum(cols @ k.reshape(9 * C, -1) + c, 0)
            x = x[:, :H // 2 * 2, :W // 2 * 2].reshape(N, H // 2, 2, W // 2, 2, -1).max((2, 4))
        return np.concatenate([x.mean((1, 2)), x.max((1, 2))], -1) @ w + b

    def image_logits(self, X: np.ndarray) -> np.ndarray:
        X = np.asarray(X, np.float32)
        out = [sum(self._net(conv, w, b, np.rot90(X, r, (1, 2)).copy()) for r in range(4)) / 4 for conv, w, b in self.cnn]
        return sum(out) / len(out)

    def logits(self, F: np.ndarray, X: np.ndarray | None = None) -> np.ndarray:
        zf = self.feature_logits(F)
        if not self.cnn or X is None or self.mix >= 1:
            return zf
        return self.mix * zf + (1 - self.mix) * self.image_logits(X)

    def proba(self, F: np.ndarray, X: np.ndarray | None = None) -> np.ndarray:
        z = self.logits(F, X) / self.T
        z = z - z.max(1, keepdims=True); e = np.exp(z)
        return e / e.sum(1, keepdims=True)

    @staticmethod
    def vote(L: np.ndarray, T: float = 1.0) -> int:
        z = L / T; z = z - z.max(1, keepdims=True); P = np.exp(z); P /= P.sum(1, keepdims=True)
        return int(np.log(P + .02).mean(0).argmax())

    def readers_agree(self, F: np.ndarray, X: np.ndarray) -> bool:
        """Each reader votes on the whole photo by itself. On our own test photos the one photo the blend got wrong was an
        overexposed one where the two readers disagreed, so disagreement means: do not guess, ask for another photo."""
        if not self.cnn or self.mix >= 1:
            return True
        return self.vote(self.feature_logits(F), self.T) == self.vote(self.image_logits(X), self.T)

    def strangeness(self, F: np.ndarray) -> np.ndarray:
        d = (np.atleast_2d(F) - self.mu) / self.sd - self.ood_mu
        return np.einsum("ij,jk,ik->i", d, self.ood_icov, d)


def crop_card(img: np.ndarray) -> np.ndarray | None:
    """If the photo holds the printed Bnogram card, keep only its working area (no marks, no grey strip)."""
    from . import engine
    try:
        loc = engine.locate(img)
    except engine.Bad:
        return None
    x0, y0, x1, y1 = engine.AREA; k = min(8.0, max(3.0, loc.pxmm))
    T = np.array([[1 / k, 0, x0 + .5 / k], [0, 1 / k, y0 + .5 / k], [0, 0, 1]])
    return cv2.warpPerspective(img, loc.H @ T, (round((x1 - x0) * k), round((y1 - y0) * k)),
                               flags=cv2.INTER_AREA | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def read(img: np.ndarray, model: RoastModel, card: bool = True) -> dict:
    """The answer for one photo. Raises NotReadable with a code the app can explain."""
    c = crop_card(img) if card else None
    beans, on, white, npx = scan(c if c is not None else img)
    if on < .16 or white < .22:
        raise NotReadable("paper")
    allb = [b for b in beans if b.n > 90]
    like = [b for b in allb if b.el < 2.35 and b.sol > .86 and b.fill > .5]
    if not like or sum(b.n for b in like) < .55 * sum(b.n for b in allb):
        raise NotReadable("nobeans")
    if len(like) == 1 and (white < .42 or like[0].n / npx < .035):
        raise NotReadable("nobeans")
    big = sorted(b.n for b in like)[int(len(like) * .75)]
    b = [x for x in like if big * .3 < x.n < big * 4]
    F = np.stack([x.f for x in b]); X = np.stack([x.crop for x in b])
    P = model.proba(F, X)
    odd = model.strangeness(F) > model.ood_cut
    use = ~odd if (~odd).sum() >= max(1, len(b) // 2) else np.ones(len(b), bool)   # drop beans unlike anything trained on
    if not model.readers_agree(F[use], X[use]):
        raise NotReadable("light")
    lp = np.log(P[use] + .02).mean(0); p = np.exp(lp - lp.max()); p /= p.sum()
    i = int(p.argmax())
    agree = float((P[use].argmax(1) == i).mean())
    sure = float(p[i])
    res = {"ok": True, "cls": CLASSES[i], "p": {c: float(v) for c, v in zip(CLASSES, p)}, "n": len(b), "used": int(use.sum()),
           "agree": agree, "sure": sure, "L": float(np.median(F[:, 2])),
           "beans": [{"box": [round(v, 4) for v in x.box], "cls": CLASSES[int(q.argmax())], "odd": bool(o)} for x, q, o in zip(b, P, odd)],
           "features": np.round(F[use], 3).tolist(), "model": model.version}
    res["unsure"] = sure < model.min_conf or (len(b) >= 3 and agree < .5) or bool(odd.all())
    return res
