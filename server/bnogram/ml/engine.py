"""Measuring engine: photo of the printed Bnogram card -> four corner marks -> flatten to a known scale ->
measure ground coffee grains. A port of the page's engine.js; tests/test_parity_engine.py runs both on the
same photos.

Input images are RGB uint8 arrays (H, W, 3).
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass

import cv2
import numpy as np
from numba import njit

CARD_C = np.array([[15, 15], [133, 15], [15, 195], [133, 195]], float)   # mark centres, mm (TL TR BL BR)
AREA = (10, 30, 138, 180)                                                 # working area, mm
STRIP = dict(x=38, y=10.5, w=9, h=9, v=[20, 45, 70, 95, 120, 145, 170, 195])
PX = 16                                                                   # flattened scale, pixels per mm

_v = np.arange(256) / 255.0
LIN = np.where(_v <= .04045, _v / 12.92, ((_v + .055) / 1.055) ** 2.4)


class Bad(Exception):
    """A photo that cannot be measured. code is one of: card, marks<n>, strip, far, few, crowd, nobeans."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def lstar(y):
    y = np.asarray(y, float)
    return np.where(y > .008856, 116 * np.cbrt(y) - 16, 903.3 * y) / 100


def luma(img: np.ndarray) -> np.ndarray:
    i = img.astype(np.uint32)
    return ((i[..., 0] * 77 + i[..., 1] * 150 + i[..., 2] * 29) >> 8).astype(np.uint8)


@njit(cache=True)
def _shrink(g, k):
    h, w = g.shape
    W, H = int(math.floor(w / k)), int(math.floor(h / k))
    o = np.zeros((H, W), np.uint8)
    for y in range(H):
        y0 = int(math.floor(y * k)); y1 = max(y0 + 1, int(math.floor((y + 1) * k)))
        for x in range(W):
            x0 = int(math.floor(x * k)); x1 = max(x0 + 1, int(math.floor((x + 1) * k)))
            s = 0.0
            for v in range(y0, y1):
                for u in range(x0, x1):
                    s += g[v, u]
            o[y, x] = int(s / ((y1 - y0) * (x1 - x0)))
    return o


def shrink(g: np.ndarray, side: int):
    h, w = g.shape
    k = max(1.0, max(w, h) / side)
    return _shrink(g, k), k


def homography(src, dst) -> np.ndarray:
    A, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    try:
        h = np.linalg.solve(np.array(A, float), np.array(b, float))
    except np.linalg.LinAlgError:
        raise Bad("card")
    return np.r_[h, 1.0].reshape(3, 3)


def proj(H, x, y):
    x = np.asarray(x, float); y = np.asarray(y, float)
    w = H[2, 0] * x + H[2, 1] * y + 1
    return (H[0, 0] * x + H[0, 1] * y + H[0, 2]) / w, (H[1, 0] * x + H[1, 1] * y + H[1, 2]) / w


def sample(g, x, y):
    """Bilinear sample of a grey image; 255 outside, as in the page."""
    h, w = g.shape
    x = np.asarray(x, float); y = np.asarray(y, float)
    a = np.floor(x).astype(np.int64); b = np.floor(y).astype(np.int64)
    out = (a < 0) | (b < 0) | (a >= w - 1) | (b >= h - 1)
    a = np.clip(a, 0, w - 2); b = np.clip(b, 0, h - 2)
    u = x - a; v = y - b; G = g.astype(float)
    r = (G[b, a] * (1 - u) + G[b, a + 1] * u) * (1 - v) + (G[b + 1, a] * (1 - u) + G[b + 1, a + 1] * u) * v
    return np.where(out, 255.0, r)


def _js_round(x):
    return np.floor(np.asarray(x, float) + .5).astype(np.int64)


def candidates(S: np.ndarray):
    h, w = S.shape
    I = np.zeros((h + 1, w + 1)); I[1:, 1:] = S.astype(float).cumsum(0).cumsum(1)
    r = int(_js_round(max(w, h) / 22))
    ys = np.arange(h); xs = np.arange(w)
    a = np.maximum(0, ys - r); b = np.minimum(h, ys + r + 1); c = np.maximum(0, xs - r); d = np.minimum(w, xs + r + 1)
    tot = I[b][:, d] - I[a][:, d] - I[b][:, c] + I[a][:, c]
    M = tot / ((b - a)[:, None] * (d - c)[None, :])
    m = (S < M * .8).astype(np.uint8)
    n, L, st, cen = cv2.connectedComponentsWithStats(m, connectivity=8)
    big = max(w, h); out = []
    for i in range(1, n):
        x0, y0, W, H, area = st[i]
        s = max(W, H)
        if s < big * .016 or s > big * .16 or min(W, H) / s < .5:
            continue
        f = area / (W * H)
        if f < .2 or f > .72:
            continue
        cx, cy = cen[i]
        j = L[int(_js_round(cy)), int(_js_round(cx))]
        if not j or j == i:
            continue
        q = max(st[j][2], st[j][3])
        bx, by = cen[j]
        if q / s < .26 or q / s > .64 or math.hypot(cx - bx, cy - by) > s * .14:
            continue
        out.append(((cx + bx) / 2, (cy + by) / 2, math.sqrt(W * H)))
    return out


def quad(C):
    if len(C) < 4:
        raise Bad(f"marks{len(C)}")
    C = sorted(C, key=lambda p: -p[2])[:9]
    best = None
    from itertools import combinations
    for P in combinations(C, 4):
        mx = sum(p[0] for p in P) / 4; my = sum(p[1] for p in P) / 4
        P = sorted(P, key=lambda p: math.atan2(p[1] - my, p[0] - mx))
        e = [math.hypot(P[(i + 1) % 4][0] - P[i][0], P[(i + 1) % 4][1] - P[i][1]) for i in range(4)]
        sz = [p[2] for p in P]
        r1 = min(e[0], e[2]) / max(e[0], e[2]); r2 = min(e[1], e[3]) / max(e[1], e[3])
        ar = (e[0] + e[2]) / (e[1] + e[3]); ar = 1 / ar if ar > 1 else ar
        want = sum(e) / 596 * 14
        sc = r1 + r2 + min(sz) / max(sz) - 4 * abs(ar - 118 / 180) - abs(math.log(sum(sz) / 4 / want))
        if best is None or sc > best[0]:
            best = (sc, P, e)
    if best[0] < 1.2:
        raise Bad("card")
    _, P, e = best
    k = 0 if e[0] + e[2] < e[1] + e[3] else 1
    return [[(P[(i + k + o) % 4][0], P[(i + k + o) % 4][1]) for i in (0, 1, 3, 2)] for o in (0, 2)]


def refine(g, pts):
    N = 124; st = 15.5 / N; ii = (np.arange(N) + .5) * st
    for _ in range(3):
        H = homography(CARD_C, pts); new = []
        for cx, cy in CARD_C:
            X, Y = np.meshgrid(cx - 7.75 + ii, cy - 7.75 + ii)
            x, y = proj(H, X, Y); v = sample(g, x, y)
            t = (v.min() + v.max()) / 2; dark = v < t
            if dark.sum() < N * N * .2:
                raise Bad("card")
            jy, jx = np.nonzero(dark)
            new.append(tuple(float(z) for z in proj(H, cx - 7.75 + (jx.mean() + .5) * st, cy - 7.75 + (jy.mean() + .5) * st)))
        pts = new
    return pts


def read_strip(g, H):
    o = []
    for k in range(len(STRIP["v"])):
        jj, iii = np.meshgrid(np.arange(12), np.arange(12), indexing="ij")
        x, y = proj(H, STRIP["x"] + k * STRIP["w"] + 2 + iii * (STRIP["w"] - 4) / 11, STRIP["y"] + 2 + jj * (STRIP["h"] - 4) / 11)
        o.append(float(_median(sample(g, x, y).ravel())))
    i = np.repeat(np.arange(60), 3); yy = np.tile([23, 25, 27], 60)
    x, y = proj(H, 30 + i * 88 / 59, yy)
    return o, float(_median(sample(g, x, y)))


def _median(a):
    b = np.sort(np.asarray(a, float).ravel())
    return b[len(b) >> 1] if len(b) else math.nan       # upper median, as the page does


def tone_curve(strip, paper):
    x = list(strip) + [paper]; y = STRIP["v"] + [255]
    ok = paper > 90 and paper - strip[0] > 60
    for i in range(1, len(x)):
        if x[i] < x[i - 1] - 3:
            ok = False
    if not ok:
        return LIN.copy(), False
    for i in range(1, len(x)):
        if x[i] <= x[i - 1]:
            x[i] = x[i - 1] + .5
    T = np.empty(256)
    for v in range(256):
        i = 1
        while i < len(x) - 1 and v > x[i]:
            i += 1
        s = (y[i] - y[i - 1]) / (x[i] - x[i - 1])
        q = max(1, min(330, y[i - 1] + s * (v - x[i - 1]))) / 255
        T[v] = q / 12.92 if q <= .04045 else ((q + .055) / 1.055) ** 2.4
    return T, True


@dataclass
class Located:
    H: np.ndarray
    pts: list
    tone: np.ndarray
    tone_ok: bool
    pxmm: float


def locate(img: np.ndarray, g: np.ndarray | None = None) -> Located:
    g = luma(img) if g is None else g
    S, k = shrink(g, 1000)
    best = None
    for q in quad(candidates(S)):
        pts = refine(g, [((p[0] + .5) * k - .5, (p[1] + .5) * k - .5) for p in q])
        H = homography(CARD_C, pts); o, paper = read_strip(g, H)
        m = sum(np.sign(round(o[i] - o[i - 1])) for i in range(1, len(o))) + (paper - o[0]) / 50
        if best is None or m > best[0]:
            best = (m, H, pts, o, paper)
    m, H, P, o, paper = best
    if m < 4:
        raise Bad("strip")
    d = lambda a, b: math.hypot(P[b][0] - P[a][0], P[b][1] - P[a][1])
    pxmm = (d(0, 1) / 118 + d(0, 2) / 180 + d(1, 3) / 180 + d(2, 3) / 118) / 4
    T, ok = tone_curve(o, paper)
    return Located(H, P, T, ok, pxmm)


@njit(cache=True)
def _paper_grid(G, t):
    H, W = G.shape
    gw = (W + t - 1) // t; gh = (H + t - 1) // t
    P0 = np.zeros((gh, gw))
    hist = np.zeros(256, np.int64)
    for a in range(gh):
        for b in range(gw):
            hist[:] = 0; n = 0
            for y in range(a * t, min(H, (a + 1) * t), 2):
                for x in range(b * t, min(W, (b + 1) * t), 2):
                    hist[G[y, x]] += 1; n += 1
            c = 0; v = 255
            while v > 0:
                c += hist[v]
                if c >= n * .4:
                    break
                v -= 1
            P0[a, b] = v
    return P0


@dataclass
class Flat:
    R: np.ndarray       # lightness relative to local paper, 1 = paper
    V: np.ndarray
    S: np.ndarray


def flatten(img: np.ndarray, loc: Located) -> Flat:
    x0, y0, x1, y1 = AREA; W, H = (x1 - x0) * PX, (y1 - y0) * PX
    T = np.array([[1 / PX, 0, x0 + .5 / PX], [0, 1 / PX, y0 + .5 / PX], [0, 0, 1]])
    M = loc.H @ T
    rgb = cv2.warpPerspective(img.astype(np.float32), M, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_CONSTANT, borderValue=(-1, -1, -1))
    out = rgb[..., 0] < 0
    r, gg, bb = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    G = np.floor((r * 77 + gg * 150 + bb * 29) / 256 + .5)
    mx = rgb.max(2); mn = rgb.min(2)
    Sa = np.where(mx > 0, 255 * (mx - mn) / np.maximum(mx, 1e-9), 0)
    G = np.where(out, 255, np.clip(G, 0, 255)).astype(np.uint8)
    V = np.where(out, 255, mx); Sa = np.where(out, 0, Sa)
    t = 5 * PX
    P0 = _paper_grid(G, t)
    gh, gw = P0.shape
    md = np.empty_like(P0)
    for a in range(gh):
        for b in range(gw):
            md[a, b] = _median(P0[max(0, a - 2):a + 3, max(0, b - 2):b + 3])
    P1 = cv2.blur(md, (3, 3), borderType=cv2.BORDER_ISOLATED) if False else _mean3(md)
    fy = np.clip(np.arange(H) / t - .5, 0, gh - 1); ay = np.minimum(gh - 2, fy.astype(int)); vy = fy - ay
    fx = np.clip(np.arange(W) / t - .5, 0, gw - 1); bx = np.minimum(gw - 2, fx.astype(int)); ux = fx - bx
    pp = ((P1[ay][:, bx] * (1 - ux) + P1[ay][:, bx + 1] * ux) * (1 - vy)[:, None]
          + (P1[ay + 1][:, bx] * (1 - ux) + P1[ay + 1][:, bx + 1] * ux) * vy[:, None])
    k = _js_round(pp * 2)
    Tl = loc.tone
    dv = np.minimum(255, k / 2); di = dv.astype(int); df = dv - di
    d = Tl[di] + (Tl[np.minimum(255, di + 1)] - Tl[di]) * df
    R = np.minimum(1.15, lstar(Tl[G] / d)).astype(np.float32)
    V = np.floor(np.minimum(255, V * 200 / np.maximum(60, pp))).astype(np.uint8)
    return Flat(R, V, np.floor(Sa).astype(np.uint8))


def _mean3(a):
    gh, gw = a.shape; o = np.empty_like(a)
    for i in range(gh):
        for j in range(gw):
            o[i, j] = a[max(0, i - 1):i + 2, max(0, j - 1):j + 2].mean()
    return o


def mask_dark(F: Flat, rel: float = .5):
    R = F.R; H, W = R.shape; E = PX >> 1
    s = R[E:H - E:2, E:W - E:2].ravel()
    hist = np.bincount(np.clip((s * 1000).astype(np.int64), 0, 1200), minlength=1201)
    c = np.cumsum(hist); d = int(np.searchsorted(c, s.size * .003))
    dark = min(.42, d / 1000); thr = dark + (rel or .5) * (1 - dark)
    m = np.zeros((H, W), np.uint8); m[2:H - 2, 2:W - 2] = R[2:H - 2, 2:W - 2] < thr
    ff = (1 - m).copy(); mask = np.zeros((H + 2, W + 2), np.uint8)
    cv2.floodFill(ff, mask, (0, 0), 2, flags=4)
    m[ff == 1] = 1                                       # holes inside a grain (flash highlights) become grain
    return m, thr, dark, float(m.mean())


def chamfer(m):
    return cv2.distanceTransform(m, cv2.DIST_L2, 5).astype(np.float64)


@njit(cache=True)
def _split(d, m, ratio):
    H, W = m.shape
    n = 0
    for y in range(2, H - 2):
        for x in range(2, W - 2):
            if m[y, x]:
                n += 1
    px = np.empty(n, np.int64); i = 0
    for y in range(2, H - 2):
        for x in range(2, W - 2):
            if m[y, x]:
                px[i] = y * W + x; i += 1
    df = d.ravel()
    mx = 0.0
    for o in px:
        if df[o] > mx:
            mx = df[o]
    B = int(math.ceil(mx * 32)) + 1
    cnt = np.zeros(B + 1, np.int64)
    for o in px:
        cnt[B - 1 - int(df[o] * 32)] += 1
    s = 0
    for i in range(B + 1):
        t = cnt[i]; cnt[i] = s; s += t
    ordr = np.empty(n, np.int64)
    for o in px:
        k = B - 1 - int(df[o] * 32); ordr[cnt[k]] = o; cnt[k] += 1
    L = np.zeros(H * W, np.int64)
    par = np.zeros(n + 1, np.int64); pk = np.zeros(n + 1); np_ = 1
    nb = np.array([-1, 1, -W, W, -W - 1, -W + 1, W - 1, W + 1])
    for o in ordr:
        a = 0; top = 0.0
        for q in nb:
            l = L[o + q]
            if l == 0:
                continue
            r = l
            while par[r] != r:
                par[r] = par[par[r]]; r = par[r]
            if a == 0:
                a = r; top = df[o + q]; continue
            if r == a:
                continue
            if df[o] > ratio * min(pk[a], pk[r]):
                if pk[r] > pk[a]:
                    par[a] = r; a = r
                else:
                    par[r] = a
            elif df[o + q] > top:
                a = r; top = df[o + q]
        if a == 0:
            a = np_; par[a] = a; pk[a] = df[o]; np_ += 1
        L[o] = a
    for o in px:
        r = L[o]
        while par[r] != r:
            r = par[r]
        L[o] = r
    return L.reshape(H, W), px


def split(m, ratio=.75):
    d0 = chamfer(m)
    H, W = m.shape
    k = np.array([[1, 2, 1], [2, 4, 2], [1, 2, 1]], float) / 16
    sm = cv2.filter2D(d0, -1, k, borderType=cv2.BORDER_CONSTANT)
    d = np.where(m > 0, sm, 0.0); d[:2] = 0; d[-2:] = 0; d[:, :2] = 0; d[:, -2:] = 0
    L, px = _split(d, m, ratio)
    return L, d0


def shadow(F: Flat, m):
    R = F.R.astype(np.float64); H, W = m.shape
    d = cv2.distanceTransform((1 - m).astype(np.uint8), cv2.DIST_L2, 5).astype(np.float64)
    c = d[4:H - 4, 4:W - 4]; Rc = R[4:H - 4, 4:W - 4]
    near = (c > 2.2) & (c <= 5.8); far = c > 18
    gy = d[5:H - 3, 4:W - 4] - d[3:H - 5, 4:W - 4]; gx = d[4:H - 4, 5:W - 3] - d[4:H - 4, 3:W - 5]
    k = np.minimum(7, ((np.arctan2(gy, gx) + math.pi) / (math.pi / 4)).astype(int))
    q = [Rc[near & (k == i)].sum() / max(1, (near & (k == i)).sum()) for i in range(8)]
    halo = Rc[far].sum() / max(1, far.sum()) - Rc[near].sum() / max(1, near.sum())
    return max(q) - min(q), halo


def sharpness(F: Flat, m, d):
    R = F.R.astype(np.float64); H, W = m.shape
    sl = (slice(3, H - 3), slice(3, W - 3)); mm = m[sl] > 0; dd = d[sl]
    inner = mm & (dd > .9) & (dd < 1.6)
    nb = (m[3:H - 3, 2:W - 4] | m[3:H - 3, 4:W - 2] | m[2:H - 4, 3:W - 3] | m[4:H - 2, 3:W - 3]) > 0
    outer = (~mm) & nb
    return R[sl][outer].sum() / max(1, outer.sum()) - R[sl][inner].sum() / max(1, inner.sum())


def d32(d):
    d = np.asarray(d, float)
    return float((d ** 3).sum() / (d ** 2).sum())


def grains(img: np.ndarray, scale: float = 1.0) -> dict:
    """Measure ground coffee spread on the card. Returns D32 (mm), grain diameters and quality flags."""
    t0 = time.time()
    loc = locate(img)
    if loc.pxmm < 8.5:
        raise Bad("far")
    F = flatten(img, loc)
    m, thr, dark, cover = mask_dark(F)
    if cover < .0015:
        raise Bad("few")
    if cover > .22:
        raise Bad("crowd")
    asym, halo = shadow(F, m)
    L, d0 = split(m, .75)
    H, W = m.shape
    lab = L.ravel(); sel = lab > 0; ids = lab[sel]
    yy, xx = np.divmod(np.nonzero(sel)[0], W)
    border = (xx < PX) | (yy < PX) | (xx > W - PX) | (yy > H - PX)
    uniq, inv, cnt = np.unique(ids, return_inverse=True, return_counts=True)
    sS = np.bincount(inv, F.S.ravel()[sel].astype(float)); sV = np.bincount(inv, F.V.ravel()[sel].astype(float))
    edge = np.bincount(inv, border.astype(float)) > 0
    D = np.sqrt(4 * cnt / math.pi) / PX
    good = (~edge) & (D >= .16) & (D <= 3.6)
    chaff_m = good & (sV / cnt > 95) & (sS / cnt > 70)
    keep = good & ~chaff_m
    dd = D[keep] * scale
    if dd.size < 40:
        raise Bad("few")
    sharp = sharpness(F, m, d0)
    res = {"ok": True, "d": dd.astype(np.float32), "n": int(dd.size), "D32": d32(dd), "cover": cover, "asym": float(asym),
           "halo": float(halo), "sharp": float(sharp), "chaff": int(chaff_m.sum()), "pxmm": loc.pxmm, "tone": loc.tone_ok,
           "pts": loc.pts, "ms": int((time.time() - t0) * 1000)}
    res["flag"] = "shadow" if asym > .03 else "blur" if sharp < .24 else "crowd" if cover > .13 else ""
    return res
