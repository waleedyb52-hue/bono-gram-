/* Bnogram: reads roast level from a photo of whole beans on white paper. The paper is the colour reference, so no card is needed. */
(root => {
const LIN = Float32Array.from({length: 256}, (_, i) => { const c = i / 255; return c <= .04045 ? c / 12.92 : Math.pow((c + .055) / 1.055, 2.4); });
const f3 = t => t > .008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116;
const lab = (r, g, b) => { const X = f3((.4124 * r + .3576 * g + .1805 * b) / .9505), Y = f3(.2126 * r + .7152 * g + .0722 * b), Z = f3((.0193 * r + .1192 * g + .9505 * b) / 1.089); return [116 * Y - 16, 500 * (X - Y), 200 * (Y - Z)]; };
const at = (a, q) => a[Math.max(0, Math.min(a.length - 1, Math.round(q * (a.length - 1))))];
function shrink(img, max) {                                              // box average in linear light
  const {data: D, width: w, height: h} = img, k = Math.max(1, Math.max(w, h) / max), W = Math.round(w / k), H = Math.round(h / k), o = [0, 1, 2].map(() => new Float32Array(W * H));
  for (let j = 0; j < H; j++) { const y0 = Math.floor(j * k), y1 = Math.min(h, Math.max(y0 + 1, Math.floor((j + 1) * k))); for (let i = 0; i < W; i++) { const x0 = Math.floor(i * k), x1 = Math.min(w, Math.max(x0 + 1, Math.floor((i + 1) * k))); let r = 0, g = 0, b = 0, n = 0; for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) { const p = (y * w + x) * 4; r += LIN[D[p]]; g += LIN[D[p + 1]]; b += LIN[D[p + 2]]; n++; } const q = j * W + i; o[0][q] = r / n; o[1][q] = g / n; o[2][q] = b / n; } }
  return {c: o, W, H};
}
function solve(A, b) { const n = b.length; for (let i = 0; i < n; i++) { let p = i; for (let r = i + 1; r < n; r++) if (Math.abs(A[r][i]) > Math.abs(A[p][i])) p = r; [A[i], A[p]] = [A[p], A[i]]; [b[i], b[p]] = [b[p], b[i]]; for (let r = 0; r < n; r++) if (r !== i) { const f = A[r][i] / (A[i][i] || 1e-9); for (let c = i; c < n; c++) A[r][c] -= f * A[i][c]; b[r] -= f * b[i]; } } return b.map((v, i) => v / (A[i][i] || 1e-9)); }
function paper(S) {                                                      // smooth colour of the paper under the light of this photo
  const {c, W, H} = S, N = 10, cells = [];
  for (let gy = 0; gy < N; gy++) for (let gx = 0; gx < N; gx++) {
    const x0 = gx * W / N | 0, x1 = (gx + 1) * W / N | 0, y0 = gy * H / N | 0, y1 = (gy + 1) * H / N | 0, px = [];
    for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) { const q = y * W + x; px.push([c[0][q] * .2126 + c[1][q] * .7152 + c[2][q] * .0722, q]); }
    px.sort((a, b) => b[0] - a[0]); const t = px.slice(px.length * .05 | 0, Math.max(2, px.length * .35 | 0)), m = [0, 0, 0, 0]; for (const [y, q] of t) { m[0] += c[0][q]; m[1] += c[1][q]; m[2] += c[2][q]; m[3] += y; }
    cells.push({u: (gx + .5) / N * 2 - 1, v: (gy + .5) / N * 2 - 1, m: m.map(v => Math.log(v / t.length + 1e-4)), on: true});
  }
  const top = cells.map(k => k.m[3]).sort((a, b) => a - b)[N * N * .9 | 0]; for (const k of cells) k.on = k.m[3] > top - .75;
  const B = k => [1, k.u, k.v, k.u * k.u, k.u * k.v, k.v * k.v], fit = i => { const A = Array.from({length: 6}, (_, r) => Array.from({length: 6}, (_, s) => r === s ? (r ? .6 : 1e-3) : 0)), b = Array(6).fill(0); for (const k of cells) if (k.on) { const z = B(k); for (let r = 0; r < 6; r++) { b[r] += z[r] * k.m[i]; for (let s = 0; s < 6; s++) A[r][s] += z[r] * z[s]; } } return solve(A, b); };
  const ev = (w, k) => B(k).reduce((a, v, i) => a + v * w[i], 0); let w; for (let it = 0; it < 5; it++) { w = fit(3); let n = 0; for (const k of cells) { k.on = k.m[3] > ev(w, k) - .16 + .02 * it; n += k.on; } if (n < 12) break; }
  return {w: [0, 1, 2].map(fit), on: cells.filter(k => k.on).length / cells.length};
}
function segment(S, P) {
  const {c, W, H} = S, n = W * H, R = [0, 1, 2].map(() => new Float32Array(n)), m = new Uint8Array(n); let white = 0;
  for (let y = 0; y < H; y++) { const v = (y + .5) / H * 2 - 1; for (let x = 0; x < W; x++) { const u = (x + .5) / W * 2 - 1, q = y * W + x; let hi = 0, lo = 9; for (let i = 0; i < 3; i++) { const w = P.w[i], r = R[i][q] = c[i][q] / Math.exp(w[0] + w[1] * u + w[2] * v + w[3] * u * u + w[4] * u * v + w[5] * v * v); if (r > hi) hi = r; if (r < lo) lo = r; } const Y = .2126 * R[0][q] + .7152 * R[1][q] + .0722 * R[2][q], s = (hi - lo) / (hi + 1e-4); if (Y > .72 && s < .2) white++; m[q] = Y < .16 || (s > .3 && Y < .78) ? 1 : 0; } }
  // open by one pixel, then label
  const e = new Uint8Array(n), o = new Uint8Array(n); for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) { const q = y * W + x; e[q] = m[q] & m[q - 1] & m[q + 1] & m[q - W] & m[q + W]; } for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) { const q = y * W + x; o[q] = e[q] | e[q - 1] | e[q + 1] | e[q - W] | e[q + W]; }
  const L = new Int32Array(n), st = [], out = []; let id = 0;
  for (let s = 0; s < n; s++) if (o[s] && !L[s]) { id++; L[s] = id; st.push(s); const px = []; while (st.length) { const q = st.pop(), x = q % W; px.push(q); for (const t of [q - W, q + W, x ? q - 1 : -1, x < W - 1 ? q + 1 : -1]) if (t >= 0 && t < n && o[t] && !L[t]) { L[t] = id; st.push(t); } } if (px.length > 60) out.push({id, px}); }
  return {R, L, blobs: out, white: white / n};
}
function feats(S, G, b) {
  const {W, H} = S, {R, L} = G, d = new Map(); let x0 = 1e9, x1 = 0, y0 = 1e9, y1 = 0, sx = 0, sy = 0;
  for (const q of b.px) { const x = q % W, y = q / W | 0; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); sx += x; sy += y; }
  const k = Math.max(1, Math.round(Math.sqrt(b.px.length / Math.PI) * .16)), V = [[], [], []], rgb = [[], [], []];
  for (const q of b.px) { const x = q % W; if (x < k || x >= W - k || q < k * W || q >= L.length - k * W || L[q - k] !== b.id || L[q + k] !== b.id || L[q - k * W] !== b.id || L[q + k * W] !== b.id) continue; const r = R[0][q], g = R[1][q], z = R[2][q], l = lab(r * .88, g * .88, z * .88); for (let i = 0; i < 3; i++) { V[i].push(l[i]); rgb[i].push([r, g, z][i]); } }
  if (V[0].length < 25) return null; const N = b.px.length, cx = sx / N, cy = sy / N; let xx = 0, yy = 0, xy = 0; for (const q of b.px) { const u = q % W - cx, v = (q / W | 0) - cy; xx += u * u; yy += v * v; xy += u * v; } xx = xx / N + .08; yy = yy / N + .08; xy /= N; const tr = (xx + yy) / 2, df = Math.sqrt(((xx - yy) / 2) ** 2 + xy * xy), el = Math.sqrt((tr + df) / Math.max(1e-6, tr - df)), sol = N / (4 * Math.PI * Math.sqrt(Math.max(1e-6, (tr + df) * (tr - df)))); for (const a of [...V, ...rgb]) a.sort((p, q) => p - q);
  return {f: [at(V[0], .25), at(V[0], .5), at(V[0], .75), at(V[0], .92), at(V[1], .5), at(V[2], .25), at(V[2], .5), at(V[2], .75)], rgb: rgb.map(a => at(a, .5)), x: sx / b.px.length / W, y: sy / b.px.length / H, w: (x1 - x0 + 1) / W, h: (y1 - y0 + 1) / H, n: b.px.length, el, sol, edge: x0 < 2 || y0 < 2 || x1 > W - 3 || y1 > H - 3, ar: (x1 - x0 + 1) / (y1 - y0 + 1), fill: b.px.length / ((x1 - x0 + 1) * (y1 - y0 + 1))};
}
/*NET*/const NET = {m:[29.7269,37.5144,44.95,53.3503,3.8951,18.7345,22.419,25.2454],s:[14.0778,13.8368,13.2648,12.7496,3.9464,10.7332,11.3324,11.8127],w:[[[-0.2845,0.0379,-0.3993,-0.0713,0.2188,0.5411,-0.0675,-0.3441,-0.377,-0.1924,-0.5381,-0.0791],[-0.3281,-0.4917,0.0573,0.0626,-0.7118,0.042,-0.1297,0.0124,0.0401,0.1128,-0.1163,-0.4602],[-0.2996,0.2418,-0.4935,-0.202,-0.263,0.5302,0.7275,0.2123,0.5169,0.3433,-0.0426,-0.666],[-0.1596,0.0666,-0.1771,-0.2907,-0.4552,0.1315,-0.2384,-0.5481,-0.0634,0.215,-0.1866,-0.3014],[-0.2468,-0.6746,-0.1124,0.5609,0.2233,-0.9529,-0.9726,-0.2516,0.3301,0.4496,0.7861,0.2633],[-0.083,0.4305,-0.5079,0.1817,-0.4633,0.2144,-0.1948,-0.5332,0.48,-0.0965,0.1018,-0.012],[0.6201,0.4617,-0.1244,-0.453,-0.8346,-0.417,-0.3104,-0.8081,-0.6238,0.4589,-0.7111,0.4962],[1.0144,0.8385,0.261,-0.4907,-0.1229,0.1643,0.1459,-0.7195,-0.1313,0.8275,-0.5923,0.7707]],[[1.1055,0.228,-0.6437,0.7958,-0.3841,-0.3204,-0.5687,0.8284],[0.4884,-0.23,-0.9005,-0.1495,0.2039,0.5889,0.5022,0.4906],[0.0158,0.0773,0.9182,0.8106,-0.3881,-0.4846,-0.7914,0.5715],[-0.0922,0.3329,-0.2149,-0.64,0.1306,0.8652,0.3101,-0.7488],[0.5758,-0.2681,0.6147,0.1125,0.0094,0.7373,0.3779,-0.2737],[0.0,-0.5276,0.1653,-0.0058,0.8183,-0.33,0.6617,0.6174],[0.4161,-0.2041,-0.1577,-0.635,0.4103,0.6262,0.7509,0.8643],[-0.5103,0.2941,0.8004,-0.1212,-0.3106,0.5423,0.3671,-0.3785],[-0.2286,-0.1966,0.5131,-0.1844,0.7459,0.0252,0.1355,-0.2766],[0.7941,0.1231,-0.2663,1.0638,-0.1246,0.5406,-0.9953,-0.379],[0.2811,-0.2084,0.2655,-0.6696,0.2779,0.7681,1.0383,-0.5308],[0.352,-0.5447,0.3822,0.59,-0.4771,-0.8264,-0.2912,0.5329]],[[-0.3584,1.077,-0.5791,-1.1644],[-0.4358,-0.0777,-0.8196,-0.5928],[-0.646,-1.0522,0.7829,0.5941],[-0.9238,0.7717,0.4264,-1.8974],[0.2531,-0.735,0.182,-0.7952],[-0.8107,0.4365,-0.9437,0.2564],[1.0346,-0.6272,-1.0802,0.765],[0.5027,-0.1575,-1.2481,-0.429]]],b:[[0.1575,0.2146,0.6324,-0.4544,-0.0771,0.5659,0.1504,0.8529,0.3982,0.0161,-0.7538,0.565],[-0.4137,-0.1555,0.589,0.5323,0.6147,-0.4886,0.0482,-0.1044],[-0.9676,-0.81,0.8667,-0.9634]]};/*END*/
const CLS = ['green', 'light', 'medium', 'dark'];
function net(f) { let a = f.map((v, i) => (v - NET.m[i]) / NET.s[i]); NET.w.forEach((w, l) => { const o = w[0].map((_, j) => a.reduce((s, v, i) => s + v * w[i][j], NET.b[l][j])); a = l < NET.w.length - 1 ? o.map(v => Math.max(0, v)) : o; }); const mx = Math.max(...a), e = a.map(v => Math.exp(v - mx)), t = e.reduce((p, q) => p + q, 0); return e.map(v => v / t); }
function scan(img, max) { const S = shrink(img, max || 520), P = paper(S), G = segment(S, P), B = G.blobs.map(b => feats(S, G, b)).filter(Boolean); return {S, P, G, B}; }
function read(img) {
  const {P, G, B} = scan(img); if (P.on < .16 || G.white < .22) return {ok: false, code: 'paper'};
  const all = B.filter(v => v.n > 90), like = v => v.el < 2.35 && v.sol > .86 && v.fill > .5; let b = all.filter(like); if (!b.length || b.reduce((s, v) => s + v.n, 0) < .55 * all.reduce((s, v) => s + v.n, 0)) return {ok: false, code: 'nobeans'};
  if (b.length === 1 && (G.white < .42 || b[0].n / G.L.length < .035)) return {ok: false, code: 'nobeans'};
  const big = b.map(v => v.n).sort((p, q) => p - q)[b.length * .75 | 0]; b = b.filter(v => v.n > big * .3 && v.n < big * 4); const p = [0, 0, 0, 0], rgb = [0, 0, 0];
  for (const v of b) { v.p = net(v.f); v.cls = CLS[v.p.indexOf(Math.max(...v.p))]; v.p.forEach((q, i) => p[i] += Math.log(q + .02) / b.length); v.rgb.forEach((q, i) => rgb[i] += q / b.length); }
  const mx = Math.max(...p), e = p.map(v => Math.exp(v - mx)), t = e.reduce((x, y) => x + y, 0), pr = e.map(v => v / t), i = pr.indexOf(Math.max(...pr));
  return {ok: true, cls: CLS[i], p: pr, n: b.length, L: b.map(v => v.f[1]).sort((x, y) => x - y)[b.length >> 1], rgb, beans: b.map(({x, y, w, h, cls}) => ({x, y, w, h, cls}))};
}
/* a photo may also hold our printed card: keep only the part between its four corner marks */
function photo(img) {
  const {B} = scan(img), q = B.filter(b => b.ar > .72 && b.ar < 1.4 && b.fill > .86 && b.f[1] < 30); if (q.length < 3 || q.length > 12) return read(img);
  let x0 = 1, x1 = 0, y0 = 1, y1 = 0; for (const b of q) { x0 = Math.min(x0, b.x); x1 = Math.max(x1, b.x); y0 = Math.min(y0, b.y); y1 = Math.max(y1, b.y); } if (x1 - x0 < .3 || y1 - y0 < .3) return read(img);
  const mx = (x1 - x0) * .13, my = (y1 - y0) * .13, X = Math.round((x0 + mx) * img.width), Y = Math.round((y0 + my) * img.height), w = Math.round((x1 - x0 - 2 * mx) * img.width), h = Math.round((y1 - y0 - 2 * my) * img.height), d = new Uint8ClampedArray(w * h * 4); for (let j = 0; j < h; j++) d.set(img.data.subarray(((Y + j) * img.width + X) * 4, ((Y + j) * img.width + X + w) * 4), j * w * 4);
  const r = read({data: d, width: w, height: h}); if (r.ok) for (const b of r.beans) { b.x = (X + b.x * w) / img.width; b.y = (Y + b.y * h) / img.height; b.w *= w / img.width; b.h *= h / img.height; } return r;
}
root.Roast = {read, photo, scan, CLS}; if (typeof module !== 'undefined') module.exports = root.Roast;
if (typeof WorkerGlobalScope !== 'undefined' && root instanceof WorkerGlobalScope) root.onmessage = e => { const {id, img} = e.data; let r; try { r = photo(img); } catch { r = {ok: false, code: 'error'}; } root.postMessage({id, r}); };
})(typeof self !== 'undefined' ? self : globalThis);
