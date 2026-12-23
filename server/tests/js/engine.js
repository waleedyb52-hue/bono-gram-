/* Bnogram measuring engine. Runs in a Web Worker in the page, and in Node for tests.
   Photo of the printed card -> find 4 corner marks -> flatten to a known scale -> measure grains or beans. */
(function (root) {
'use strict';
const CARD = {w:148, h:210, mk:14, c:[[15,15],[133,15],[15,195],[133,195]], area:[10,30,138,180],
  strip:{x:38, y:10.5, w:9, h:9, v:[20,45,70,95,120,145,170,195]}};
const LIN = new Float32Array(256);
for (let i = 0; i < 256; i++) { const v = i / 255; LIN[i] = v <= .04045 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }
const lstar = y => (y > .008856 ? 116 * Math.cbrt(y) - 16 : 903.3 * y) / 100;   // 1 = paper white
class Bad extends Error { constructor(code) { super(code); this.code = code; } }
const median = a => { const b = Float64Array.from(a).sort(); return b.length ? b[b.length >> 1] : NaN; };

function luma(img) {
  const {data, width: w, height: h} = img, g = new Uint8Array(w * h);
  for (let i = 0, j = 0; i < g.length; i++, j += 4) g[i] = (data[j] * 77 + data[j + 1] * 150 + data[j + 2] * 29) >> 8;
  return g;
}
function shrink(g, w, h, side) {
  const k = Math.max(1, Math.max(w, h) / side), W = Math.floor(w / k), H = Math.floor(h / k), o = new Uint8Array(W * H);
  for (let y = 0; y < H; y++) {
    const y0 = Math.floor(y * k), y1 = Math.max(y0 + 1, Math.floor((y + 1) * k));
    for (let x = 0; x < W; x++) {
      const x0 = Math.floor(x * k), x1 = Math.max(x0 + 1, Math.floor((x + 1) * k)); let s = 0;
      for (let v = y0; v < y1; v++) for (let u = x0, q = v * w + x0; u < x1; u++, q++) s += g[q];
      o[y * W + x] = s / ((y1 - y0) * (x1 - x0));
    }
  }
  return {g: o, w: W, h: H, k};
}
/* connected components of a 0/1 mask; returns labels and per-blob box, area, centre */
function blobs(m, w, h, eight) {
  const L = new Int32Array(w * h), st = new Int32Array(w * h), out = [null];
  for (let i = 0; i < L.length; i++) {
    if (!m[i] || L[i]) continue;
    const id = out.length; let n = 0, sp = 0, sx = 0, sy = 0, x0 = w, x1 = 0, y0 = h, y1 = 0; st[sp++] = i; L[i] = id;
    while (sp) {
      const p = st[--sp], x = p % w, y = (p / w) | 0; n++; sx += x; sy += y;
      if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
        if (!eight && dx && dy) continue;
        const X = x + dx, Y = y + dy; if (X < 0 || Y < 0 || X >= w || Y >= h) continue;
        const q = Y * w + X; if (m[q] && !L[q]) { L[q] = id; st[sp++] = q; }
      }
    }
    out.push({n, cx: sx / n, cy: sy / n, x0, x1, y0, y1});
  }
  return {L, b: out};
}
/* 4-point homography, card millimetres -> image pixels */
function homography(src, dst) {
  const A = [];
  for (let i = 0; i < 4; i++) {
    const [x, y] = src[i], [u, v] = dst[i];
    A.push([x, y, 1, 0, 0, 0, -u * x, -u * y, u], [0, 0, 0, x, y, 1, -v * x, -v * y, v]);
  }
  for (let c = 0; c < 8; c++) {
    let p = c; for (let r = c + 1; r < 8; r++) if (Math.abs(A[r][c]) > Math.abs(A[p][c])) p = r;
    [A[c], A[p]] = [A[p], A[c]]; const d = A[c][c]; if (Math.abs(d) < 1e-12) throw new Bad('card');
    for (let k = c; k < 9; k++) A[c][k] /= d;
    for (let r = 0; r < 8; r++) if (r !== c) { const f = A[r][c]; if (f) for (let k = c; k < 9; k++) A[r][k] -= f * A[c][k]; }
  }
  return [...A.map(r => r[8]), 1];
}
const proj = (H, x, y) => { const w = H[6] * x + H[7] * y + 1; return [(H[0] * x + H[1] * y + H[2]) / w, (H[3] * x + H[4] * y + H[5]) / w]; };

function candidates(S) {
  const {g, w, h} = S, I = new Float64Array((w + 1) * (h + 1));
  for (let y = 0; y < h; y++) { let s = 0; for (let x = 0; x < w; x++) { s += g[y * w + x]; I[(y + 1) * (w + 1) + x + 1] = I[y * (w + 1) + x + 1] + s; } }
  const r = Math.round(Math.max(w, h) / 22), m = new Uint8Array(w * h);
  for (let y = 0; y < h; y++) {
    const a = Math.max(0, y - r), b = Math.min(h, y + r + 1);
    for (let x = 0; x < w; x++) {
      const c = Math.max(0, x - r), d = Math.min(w, x + r + 1), M = (I[b * (w + 1) + d] - I[a * (w + 1) + d] - I[b * (w + 1) + c] + I[a * (w + 1) + c]) / ((b - a) * (d - c));
      m[y * w + x] = g[y * w + x] < M * .8 ? 1 : 0;
    }
  }
  const {L, b} = blobs(m, w, h, true), M = Math.max(w, h), out = [];
  for (let i = 1; i < b.length; i++) {
    const A = b[i], W = A.x1 - A.x0 + 1, H = A.y1 - A.y0 + 1, s = Math.max(W, H);
    if (s < M * .016 || s > M * .16 || Math.min(W, H) / s < .5) continue;
    const f = A.n / (W * H); if (f < .2 || f > .72) continue;
    const j = L[Math.round(A.cy) * w + Math.round(A.cx)]; if (!j || j === i) continue;
    const B = b[j], q = Math.max(B.x1 - B.x0, B.y1 - B.y0) + 1;
    if (q / s < .26 || q / s > .64 || Math.hypot(A.cx - B.cx, A.cy - B.cy) > s * .14) continue;
    out.push({x: (A.cx + B.cx) / 2, y: (A.cy + B.cy) / 2, s: Math.sqrt(W * H)});
  }
  return out;
}
function quad(C) {
  if (C.length < 4) throw new Bad('marks' + C.length);
  C.sort((a, b) => b.s - a.s); C = C.slice(0, 9); let best = null;
  for (let a = 0; a < C.length; a++) for (let b = a + 1; b < C.length; b++) for (let c = b + 1; c < C.length; c++) for (let d = c + 1; d < C.length; d++) {
    const P = [C[a], C[b], C[c], C[d]], mx = P.reduce((s, p) => s + p.x, 0) / 4, my = P.reduce((s, p) => s + p.y, 0) / 4;
    P.sort((p, q) => Math.atan2(p.y - my, p.x - mx) - Math.atan2(q.y - my, q.x - mx));
    const e = P.map((p, i) => Math.hypot(P[(i + 1) % 4].x - p.x, P[(i + 1) % 4].y - p.y)), sz = P.map(p => p.s);
    const r1 = Math.min(e[0], e[2]) / Math.max(e[0], e[2]), r2 = Math.min(e[1], e[3]) / Math.max(e[1], e[3]);
    let ar = (e[0] + e[2]) / (e[1] + e[3]); if (ar > 1) ar = 1 / ar;
    const want = (e[0] + e[1] + e[2] + e[3]) / 596 * 14;                        // expected mark size from the side lengths
    const sc = r1 + r2 + Math.min(...sz) / Math.max(...sz) - 4 * Math.abs(ar - 118 / 180) - Math.abs(Math.log(sz.reduce((x, y) => x + y) / 4 / want));
    if (!best || sc > best.sc) best = {sc, P, e};
  }
  if (best.sc < 1.2) throw new Bad('card');
  const {P, e} = best, k = e[0] + e[2] < e[1] + e[3] ? 0 : 1;                      // top edge is a short one
  return [0, 2].map(o => [0, 1, 3, 2].map(i => { const p = P[(i + k + o) % 4]; return [p.x, p.y]; }));  // TL TR BL BR, two ways up
}
const sample = (g, w, h, x, y) => {
  const a = Math.floor(x), b = Math.floor(y); if (a < 0 || b < 0 || a >= w - 1 || b >= h - 1) return 255;
  const u = x - a, v = y - b, i = b * w + a; return (g[i] * (1 - u) + g[i + 1] * u) * (1 - v) + (g[i + w] * (1 - u) + g[i + w + 1] * u) * v;
};
function refine(g, w, h, pts) {
  for (let it = 0; it < 3; it++) {
    const H = homography(CARD.c, pts);
    pts = CARD.c.map(([cx, cy]) => {
      const N = 124, st = 15.5 / N, v = new Float32Array(N * N); let lo = 255, hi = 0;
      for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) { const [x, y] = proj(H, cx - 7.75 + (i + .5) * st, cy - 7.75 + (j + .5) * st), s = v[j * N + i] = sample(g, w, h, x, y); if (s < lo) lo = s; if (s > hi) hi = s; }
      const t = (lo + hi) / 2; let n = 0, sx = 0, sy = 0;
      for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) if (v[j * N + i] < t) { n++; sx += i; sy += j; }
      if (n < N * N * .2) throw new Bad('card');
      return proj(H, cx - 7.75 + (sx / n + .5) * st, cy - 7.75 + (sy / n + .5) * st);
    });
  }
  return pts;
}
function readStrip(g, w, h, H) {
  const s = CARD.strip, o = [];
  for (let k = 0; k < s.v.length; k++) { const a = []; for (let j = 0; j < 12; j++) for (let i = 0; i < 12; i++) { const [x, y] = proj(H, s.x + k * s.w + 2 + i * (s.w - 4) / 11, s.y + 2 + j * (s.h - 4) / 11); a.push(sample(g, w, h, x, y)); } o.push(median(a)); }
  const p = []; for (let i = 0; i < 60; i++) for (const yy of [23, 25, 27]) { const [x, y] = proj(H, 30 + i * 88 / 59, yy); p.push(sample(g, w, h, x, y)); }
  return {o, paper: median(p)};
}
/* camera grey -> linear reflectance, anchored on the printed steps; falls back to plain sRGB */
function toneCurve(st) {
  const x = [...st.o, st.paper], y = [...CARD.strip.v, 255]; let ok = st.paper > 90 && st.paper - st.o[0] > 60;
  for (let i = 1; i < x.length; i++) if (x[i] < x[i - 1] - 3) ok = false;
  const T = new Float32Array(256); if (!ok) { T.set(LIN); return {T, ok: false}; }
  for (let i = 1; i < x.length; i++) if (x[i] <= x[i - 1]) x[i] = x[i - 1] + .5;
  for (let v = 0; v < 256; v++) {
    let i = 1; while (i < x.length - 1 && v > x[i]) i++;
    const s = (y[i] - y[i - 1]) / (x[i] - x[i - 1]), z = Math.max(1, Math.min(330, y[i - 1] + s * (v - x[i - 1]))), q = z / 255;
    T[v] = q <= .04045 ? q / 12.92 : Math.pow((q + .055) / 1.055, 2.4);
  }
  return {T, ok: true};
}
function locate(img) {
  const {width: w, height: h} = img, g = luma(img), S = shrink(g, w, h, 1000), C = candidates(S);
  let best = null;
  for (const q of quad(C)) {
    const pts = refine(g, w, h, q.map(p => [(p[0] + .5) * S.k - .5, (p[1] + .5) * S.k - .5])), H = homography(CARD.c, pts), st = readStrip(g, w, h, H);
    let m = 0; for (let i = 1; i < st.o.length; i++) m += Math.sign(Math.round(st.o[i] - st.o[i - 1])); m += (st.paper - st.o[0]) / 50;
    if (!best || m > best.m) best = {m, H, pts, st};
  }
  if (best.m < 4) throw new Bad('strip');
  const P = best.pts, pxmm = (Math.hypot(P[1][0] - P[0][0], P[1][1] - P[0][1]) / 118 + Math.hypot(P[2][0] - P[0][0], P[2][1] - P[0][1]) / 180 + Math.hypot(P[3][0] - P[1][0], P[3][1] - P[1][1]) / 180 + Math.hypot(P[3][0] - P[2][0], P[3][1] - P[2][1]) / 118) / 4;
  return {g, w, h, H: best.H, pts: P, strip: best.st, tone: toneCurve(best.st), pxmm};
}
/* flatten the working area: lightness relative to the local paper, plus colour for skipping chaff */
const PX = 16;
function flatten(img, loc) {
  const [x0, y0, x1, y1] = CARD.area, W = (x1 - x0) * PX, H = (y1 - y0) * PX, {w, h} = img, D = img.data, sw = img.width, sh = img.height, M = loc.H;
  const G = new Uint8Array(W * H), V = new Uint8Array(W * H), Sa = new Uint8Array(W * H);
  for (let j = 0; j < H; j++) {
    const Y = y0 + (j + .5) / PX;
    for (let i = 0; i < W; i++) {
      const X = x0 + (i + .5) / PX, q = M[6] * X + M[7] * Y + 1, x = (M[0] * X + M[1] * Y + M[2]) / q, y = (M[3] * X + M[4] * Y + M[5]) / q;
      const a = x | 0, b = y | 0, o = j * W + i; if (x < 0 || y < 0 || a >= sw - 1 || b >= sh - 1) { G[o] = V[o] = 255; continue; }
      const u = x - a, v = y - b, p = (b * sw + a) * 4, n = p + sw * 4, A = (1 - u) * (1 - v), B = u * (1 - v), C = (1 - u) * v, E = u * v;
      const r = D[p] * A + D[p + 4] * B + D[n] * C + D[n + 4] * E, gg = D[p + 1] * A + D[p + 5] * B + D[n + 1] * C + D[n + 5] * E, bb = D[p + 2] * A + D[p + 6] * B + D[n + 2] * C + D[n + 6] * E;
      const mx = r > gg ? (r > bb ? r : bb) : (gg > bb ? gg : bb), mn = r < gg ? (r < bb ? r : bb) : (gg < bb ? gg : bb);
      G[o] = (r * 77 + gg * 150 + bb * 29) / 256 + .5; V[o] = mx; Sa[o] = mx ? 255 * (mx - mn) / mx : 0;
    }
  }
  // paper level on a coarse grid: upper part of each tile's histogram, then smoothed
  const t = 5 * PX, gw = Math.ceil(W / t), gh = Math.ceil(H / t), P0 = new Float32Array(gw * gh), hist = new Uint32Array(256);
  for (let a = 0; a < gh; a++) for (let b = 0; b < gw; b++) {
    hist.fill(0); let n = 0; for (let y = a * t; y < Math.min(H, (a + 1) * t); y += 2) for (let x = b * t; x < Math.min(W, (b + 1) * t); x += 2) { hist[G[y * W + x]]++; n++; }
    let c = 0, v = 255; while (v > 0 && (c += hist[v]) < n * .4) v--; P0[a * gw + b] = v;
  }
  const md = new Float32Array(gw * gh), P1 = new Float32Array(gw * gh);
  for (let a = 0; a < gh; a++) for (let b = 0; b < gw; b++) { const k = []; for (let c = -2; c <= 2; c++) for (let d = -2; d <= 2; d++) if (P0[(a + c) * gw + b + d] !== undefined && a + c >= 0 && a + c < gh && b + d >= 0 && b + d < gw) k.push(P0[(a + c) * gw + b + d]); md[a * gw + b] = median(k); }
  for (let a = 0; a < gh; a++) for (let b = 0; b < gw; b++) { let s = 0, n = 0; for (let c = -1; c <= 1; c++) for (let d = -1; d <= 1; d++) { const y = a + c, x = b + d; if (y >= 0 && y < gh && x >= 0 && x < gw) { s += md[y * gw + x]; n++; } } P1[a * gw + b] = s / n; }
  const T = loc.tone.T, R = new Float32Array(W * H), lut = new Map();
  const tl = v => { const i = v | 0, f = v - i; return T[i] + (T[Math.min(255, i + 1)] - T[i]) * f; };
  for (let j = 0; j < H; j++) {
    const fy = Math.max(0, Math.min(gh - 1, j / t - .5)), a = Math.min(gh - 2, fy | 0), v = fy - a;
    for (let i = 0; i < W; i++) {
      const fx = Math.max(0, Math.min(gw - 1, i / t - .5)), b = Math.min(gw - 2, fx | 0), u = fx - b, o = j * W + i;
      const pp = (P1[a * gw + b] * (1 - u) + P1[a * gw + b + 1] * u) * (1 - v) + (P1[(a + 1) * gw + b] * (1 - u) + P1[(a + 1) * gw + b + 1] * u) * v, k = Math.round(pp * 2);
      let L = lut.get(k); if (!L) { L = new Float32Array(256); const d = tl(Math.min(255, k / 2)); for (let z = 0; z < 256; z++) L[z] = Math.min(1.15, lstar(T[z] / d)); lut.set(k, L); }
      R[o] = L[G[o]]; V[o] = Math.min(255, V[o] * 200 / Math.max(60, pp));
    }
  }
  return {W, H, R, V, S: Sa};
}
/* 5-7-11 chamfer distance inside a mask, in pixels */
function dist(m, W, H) {
  const d = new Float32Array(W * H), a = 1, b = 1.4, c = 2.1969; const I = 1e6;
  for (let i = 0; i < d.length; i++) d[i] = m[i] ? I : 0;
  for (let y = 2; y < H - 2; y++) for (let i = y * W + 2, e = y * W + W - 2; i < e; i++) { if (!d[i]) continue; let v = d[i - 1] + a, t; if ((t = d[i - W] + a) < v) v = t; if ((t = d[i - W - 1] + b) < v) v = t; if ((t = d[i - W + 1] + b) < v) v = t; if ((t = d[i - 2 * W - 1] + c) < v) v = t; if ((t = d[i - 2 * W + 1] + c) < v) v = t; if ((t = d[i - W - 2] + c) < v) v = t; if ((t = d[i - W + 2] + c) < v) v = t; if (v < d[i]) d[i] = v; }
  for (let y = H - 3; y >= 2; y--) for (let i = y * W + W - 3, e = y * W + 2; i >= e; i--) { if (!d[i]) continue; let v = d[i + 1] + a, t; if ((t = d[i + W] + a) < v) v = t; if ((t = d[i + W + 1] + b) < v) v = t; if ((t = d[i + W - 1] + b) < v) v = t; if ((t = d[i + 2 * W + 1] + c) < v) v = t; if ((t = d[i + 2 * W - 1] + c) < v) v = t; if ((t = d[i + W + 2] + c) < v) v = t; if ((t = d[i + W - 2] + c) < v) v = t; if (v < d[i]) d[i] = v; }
  return d;
}
function maskDark(F, rel) {
  const {W, H, R} = F, hist = new Uint32Array(1201), E = PX >> 1; let n = 0;
  for (let y = E; y < H - E; y += 2) for (let x = E; x < W - E; x += 2) { hist[Math.max(0, Math.min(1200, R[y * W + x] * 1000 | 0))]++; n++; }
  let c = 0, d = 0; while (d < 1200 && (c += hist[d]) < n * .003) d++;
  const dark = Math.min(.42, d / 1000), thr = dark + (rel || .5) * (1 - dark), m = new Uint8Array(W * H);
  for (let y = 2; y < H - 2; y++) for (let x = 2, o = y * W + 2; x < W - 2; x++, o++) m[o] = R[o] < thr ? 1 : 0;
  // holes (flash highlights inside a grain) become grain
  const bg = new Uint8Array(W * H), st = new Int32Array(W * H); let sp = 0; st[sp++] = 0; bg[0] = 1;
  while (sp) { const p = st[--sp], x = p % W; if (x > 0 && !m[p - 1] && !bg[p - 1]) { bg[p - 1] = 1; st[sp++] = p - 1; } if (x < W - 1 && !m[p + 1] && !bg[p + 1]) { bg[p + 1] = 1; st[sp++] = p + 1; } if (p >= W && !m[p - W] && !bg[p - W]) { bg[p - W] = 1; st[sp++] = p - W; } if (p < W * (H - 1) && !m[p + W] && !bg[p + W]) { bg[p + W] = 1; st[sp++] = p + W; } }
  let fg = 0; for (let i = 0; i < m.length; i++) { if (!m[i] && !bg[i]) m[i] = 1; fg += m[i]; }
  return {m, thr, dark, cover: fg / (W * H)};
}
/* flood from the thickest point outward; touching grains stay apart when the neck is clearly thinner */
function split(m, W, H, ratio) {
  const d0 = dist(m, W, H), d = new Float32Array(W * H), px = [];
  for (let y = 2; y < H - 2; y++) for (let x = 2, o = y * W + 2; x < W - 2; x++, o++) if (m[o]) { d[o] = (d0[o] * 4 + (d0[o - 1] + d0[o + 1] + d0[o - W] + d0[o + W]) * 2 + d0[o - W - 1] + d0[o - W + 1] + d0[o + W - 1] + d0[o + W + 1]) / 16; px.push(o); }
  let mx = 0; for (const o of px) if (d[o] > mx) mx = d[o];
  const B = Math.ceil(mx * 32) + 1, cnt = new Uint32Array(B + 1); for (const o of px) cnt[B - 1 - (d[o] * 32 | 0)]++;
  let s = 0; for (let i = 0; i <= B; i++) { const t = cnt[i]; cnt[i] = s; s += t; }
  const ord = new Int32Array(px.length); for (const o of px) ord[cnt[B - 1 - (d[o] * 32 | 0)]++] = o;
  const L = new Int32Array(W * H), par = [0], pk = [0], find = i => { while (par[i] !== i) { par[i] = par[par[i]]; i = par[i]; } return i; }, nb = [-1, 1, -W, W, -W - 1, -W + 1, W - 1, W + 1];
  for (const o of ord) {
    let a = 0, top = 0;
    for (const q of nb) { const l = L[o + q]; if (!l) continue; const r = find(l); if (!a) { a = r; top = d[o + q]; continue; } if (r === a) continue;
      if (d[o] > ratio * Math.min(pk[a], pk[r])) { if (pk[r] > pk[a]) { par[a] = r; a = r; } else par[r] = a; } else if (d[o + q] > top) { a = r; top = d[o + q]; } }
    if (!a) { a = par.length; par.push(a); pk.push(d[o]); } L[o] = a;
  }
  for (const o of px) L[o] = find(L[o]);
  return {L, d: d0, px};
}
function shadow(F, m) {
  const {W, H, R} = F, inv = new Uint8Array(W * H); for (let i = 0; i < inv.length; i++) inv[i] = m[i] ? 0 : 1;
  const d = dist(inv, W, H), s = new Float64Array(8), n = new Float64Array(8); let far = 0, fn = 0, near = 0, nn = 0;
  for (let y = 4; y < H - 4; y++) for (let x = 4, o = y * W + 4; x < W - 4; x++, o++) {
    const v = d[o]; if (v > 2.2 && v <= 5.8) { const k = Math.min(7, ((Math.atan2(d[o + W] - d[o - W], d[o + 1] - d[o - 1]) + Math.PI) / (Math.PI / 4)) | 0); s[k] += R[o]; n[k]++; near += R[o]; nn++; } else if (v > 18) { far += R[o]; fn++; }
  }
  const q = [...s].map((v, i) => v / Math.max(1, n[i])); return {asym: Math.max(...q) - Math.min(...q), halo: far / Math.max(1, fn) - near / Math.max(1, nn)};
}
function sharpness(F, m, d) {                                                     // how quickly brightness jumps across a grain's edge
  const {W, H, R} = F; let a = 0, n = 0, b = 0, k = 0;
  for (let y = 3; y < H - 3; y++) for (let x = 3, o = y * W + 3; x < W - 3; x++, o++) { if (m[o]) { if (d[o] > .9 && d[o] < 1.6) { a += R[o]; n++; } } else if (m[o - 1] || m[o + 1] || m[o - W] || m[o + W]) { b += R[o]; k++; } }
  return b / Math.max(1, k) - a / Math.max(1, n);
}
const d32 = d => { let a = 0, b = 0; for (const x of d) { a += x * x * x; b += x * x; } return a / b; };

function grains(img, opt) {
  const t0 = Date.now(), loc = locate(img), k = (opt && opt.scale) || 1; if (loc.pxmm < 8.5) throw new Bad('far');
  const F = flatten(img, loc), M = maskDark(F); if (M.cover < .0015) throw new Bad('few'); if (M.cover > .22) throw new Bad('crowd');
  const {W, H} = F, sh = shadow(F, M.m), Q = split(M.m, W, H, .75), n = new Map();
  for (const o of Q.px) { const l = Q.L[o]; let e = n.get(l); if (!e) n.set(l, e = [0, 0, 0, 0]); e[0]++; e[1] += F.S[o]; e[2] += F.V[o]; const x = o % W, y = (o / W) | 0; if (x < PX || y < PX || x > W - PX || y > H - PX) e[3] = 1; }
  const d = [], keep = new Set(); let chaff = 0;
  for (const [l, e] of n) { const D = Math.sqrt(4 * e[0] / Math.PI) / PX; if (e[3] || D < .16 || D > 3.6) continue; if (e[2] / e[0] > 95 && e[1] / e[0] > 70) { chaff++; continue; } d.push(D * k); keep.add(l); }
  if (d.length < 40) throw new Bad('few');
  const sharp = sharpness(F, M.m, Q.d), res = {ok: true, d: Float32Array.from(d), n: d.length, D32: d32(d), cover: M.cover, asym: sh.asym, halo: sh.halo, sharp, chaff, pxmm: loc.pxmm, tone: loc.tone.ok, pts: loc.pts, ms: Date.now() - t0};
  res.flag = sh.asym > .03 ? 'shadow' : sharp < .24 ? 'blur' : M.cover > .13 ? 'crowd' : '';
  if (opt && opt.preview) res.preview = preview(F, Q.L, keep, opt.preview);
  return res;
}
function preview(F, L, keep, N) {                                                 // a 24 mm close-up with the outlines the count really used
  const {W, H, R} = F, s = 24 * PX; let bx = 0, by = 0, bs = -1;
  for (let y = PX; y < H - s - PX; y += s >> 1) for (let x = PX; x < W - s - PX; x += s >> 1) { let c = 0; for (let j = 0; j < s; j += 6) for (let i = 0; i < s; i += 6) if (L[(y + j) * W + x + i]) c++; const v = -Math.abs(c / (s * s / 36) - .06); if (c && v > bs || bs === -1) { bs = v; bx = x; by = y; } }
  const o = new Uint8ClampedArray(s * s * 4);
  for (let j = 0; j < s; j++) for (let i = 0; i < s; i++) { const p = (by + j) * W + bx + i, v = Math.min(255, R[p] * 246), l = L[p], e = l && keep.has(l) && (L[p - 1] !== l || L[p + 1] !== l || L[p - W] !== l || L[p + W] !== l), q = (j * s + i) * 4; if (e) { o[q] = 214; o[q + 1] = 28; o[q + 2] = 54; } else o[q] = o[q + 1] = o[q + 2] = v; o[q + 3] = 255; }
  return {data: o, width: s, height: s, mm: 24};
}
function beans(img) {
  const t0 = Date.now(), loc = locate(img); if (loc.pxmm < 5) throw new Bad('far');
  const F = flatten(img, loc), M = maskDark(F, .62), {W, H, R} = F, {L, b} = blobs(M.m, W, H, false), d = dist(M.m, W, H), tone = [];
  const vals = b.map(() => null);
  for (let i = 1; i < b.length; i++) { const D = Math.sqrt(4 * b[i].n / Math.PI) / PX, r = (b[i].x1 - b[i].x0 + 1) / (b[i].y1 - b[i].y0 + 1); if (D > 4.2 && D < 26 && r > .2 && r < 5) vals[i] = {a: [], D}; }
  for (let o = 0; o < L.length; o += 1) { const v = vals[L[o]]; if (v && d[o] > .9 * PX) v.a.push(R[o]); }
  for (const v of vals) if (v && v.a.length > 200) tone.push(median(v.a));
  if (tone.length < 3) throw new Bad('nobeans');
  return {ok: true, L: median(tone) * 100, n: tone.length, tone: loc.tone.ok, pxmm: loc.pxmm, pts: loc.pts, ms: Date.now() - t0};
}
root.Bnogram = {CARD, grains, beans, locate, d32, homography, proj, PX};
if (typeof module !== 'undefined') module.exports = root.Bnogram;
if (typeof WorkerGlobalScope !== 'undefined' && root instanceof WorkerGlobalScope) root.onmessage = e => {
  const {id, kind, img, opt} = e.data;
  try { const r = kind === 'beans' ? beans(img) : grains(img, opt); root.postMessage({id, r}); } catch (x) { root.postMessage({id, r: {ok: false, code: x.code || 'error', msg: String(x && x.message)}}); }
};
})(typeof self !== 'undefined' ? self : globalThis);
