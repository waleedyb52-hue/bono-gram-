/* Bnogram numbers: grinder scales, grind size <-> dial, personal calibration, espresso coach. Shared by the page and the tests. */
(function (root) {
'use strict';
/* a, b: dial position at 400 and at 700 microns (published V60 bounds). Positions are counted in the grinder's own smallest clicks. */
const whole = x => String(Math.round(x)), num = s => parseFloat(String(s).replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/[٫,]/g, '.'));
const ode = {f: x => { const i = Math.max(0, Math.round(x)), r = i % 3; return (1 + (i - r) / 3) + (r ? '.' + r : ''); }, p: s => { const v = num(s), n = Math.floor(v + 1e-6); return (n - 1) * 3 + Math.min(2, Math.round((v - n) * 10)); }};
const half = {f: x => { const v = Math.round(x * 2) / 2; return String(v); }, p: num};
const GR = [
  {id: 'df54', n: 'DF54', a: 34, b: 67, lo: 0, hi: 90, mj: 10, esp: 12, ...half, st: .5, u: 'علامة'},
  {id: 'df64g2', n: 'DF64 Gen 2', a: 23, b: 53, lo: 0, hi: 90, mj: 10, esp: 11.5, ...half, st: .5, u: 'علامة'},
  {id: 'df64v', n: 'DF64V', a: 30, b: 59, lo: 0, hi: 90, mj: 10, esp: 17, ...half, st: .5, u: 'علامة'},
  {id: 'ode2', n: 'Fellow Ode Gen 2', a: 4.3, b: 14.4, lo: 0, hi: 30, mj: 3, ...ode, st: 1, u: 'نقرة'},
  {id: 'ode1', n: 'Fellow Ode Gen 1', a: -5.3, b: 5.3, lo: 0, hi: 30, mj: 3, ...ode, st: 1, u: 'نقرة'},
  {id: 'c40', n: 'Comandante C40', a: 15, b: 25, lo: 0, hi: 40, mj: 5, esp: 10, f: whole, p: num, st: 1, u: 'نقرة'},
  {id: 'c3', n: 'Timemore C3', a: 11, b: 18, lo: 0, hi: 25, mj: 5, f: whole, p: num, st: 1, u: 'نقرة'},
  {id: 'c2', n: 'Timemore C2', a: 13, b: 22, lo: 0, hi: 30, mj: 5, f: whole, p: num, st: 1, u: 'نقرة'},
  {id: 'kultra', n: '1Zpresso K-Ultra', a: 53, b: 92, lo: 0, hi: 100, mj: 10, esp: 37, f: x => (Math.round(x) / 10).toFixed(1), p: s => num(s) * 10, st: 1, u: 'نقرة'},
  {id: 'k6', n: 'KINGrinder K6', a: 48, b: 82, lo: 0, hi: 160, mj: 20, esp: 33, f: whole, p: num, st: 1, u: 'نقرة'},
  {id: 'encore', n: 'Baratza Encore', a: 7, b: 18, lo: 0, hi: 40, mj: 5, f: whole, p: num, st: 1, u: 'درجة'},
  {id: 'encoreesp', n: 'Baratza Encore ESP', a: 15, b: 25, lo: 0, hi: 40, mj: 5, esp: 8, umE: 12, f: whole, p: num, st: 1, u: 'درجة'}
];
const custom = c => ({id: 'other', n: c.name || 'مطحنتي', a: c.usual - 200 / c.um, b: c.usual + 100 / c.um, lo: 0, hi: Math.max(20, Math.ceil(c.usual * 2 / 10) * 10), mj: 10, esp: Math.max(1, c.usual * .25), ...half, st: .5, u: 'رقم'});
const um = g => 300 / (g.b - g.a), umE = g => g.umE || um(g), x2u = (g, x) => 400 + (x - g.a) * um(g), u2x = (g, u) => g.a + (u - 400) / um(g);

/* measured size (D32, mm) <-> microns on the published scale. Fitted on 16 real phone photos of a DF54 at 20, 40, 60 and 80. */
const K = [.451643, .0109677, -2.47710e-5], D54 = GR[0];
const sizeAt = u => { const s = u2x(D54, u); return K[0] + K[1] * s + K[2] * s * s; };
const uOf = D => { const s = (-K[1] + Math.sqrt(Math.max(0, K[1] * K[1] - 4 * K[2] * (K[0] - D)))) / (2 * K[2]); return x2u(D54, Math.max(-8, Math.min(120, s))); };
const sdOf = n => Math.hypot(773 / Math.sqrt(Math.max(20, n)), 12);                // microns: counting error plus a fixed part
const ROAST = {light: {n: 'فاتح', u: 555}, medium: {n: 'متوسط', u: 600}, dark: {n: 'غامق', u: 645}};
const roastOf = L => L > 42 ? 'light' : L > 31 ? 'medium' : 'dark';

/* two-parameter Bayesian line: y = m0 + m1 * x, prior mean p and sd s */
function line(obs, p, s) {
  let a = 1 / s[0] ** 2, b = 0, c = 1 / s[1] ** 2, r = p[0] * a, q = p[1] * c;
  for (const o of obs) { const w = o.w; a += w; b += w * o.x; c += w * o.x * o.x; r += w * o.y; q += w * o.x * o.y; }
  const D = a * c - b * b; return {m: [(c * r - b * q) / D, (a * q - b * r) / D], v: [c / D, -b / D, a / D]};
}
/* this grinder unit: where its dial really sits. cal = [{x: dial, D: measured size, n: grains}] */
function unit(g, cal) {
  const F = line((cal || []).map(c => ({x: (uOf(c.D) - 600) / 100, y: x2u(g, c.x) - 600, w: 1 / sdOf(c.n) ** 2})), [0, 100], [60, 12]);
  return {n: (cal || []).length, shift: F.m[0] / um(g), dial: u => u2x(g, 600 + F.m[0] + F.m[1] * (u - 600) / 100), sd: u => { const z = (u - 600) / 100; return Math.sqrt(F.v[0] + 2 * z * F.v[1] + z * z * F.v[2]) / um(g); }};
}
/* Espresso. Log of the shot time at the target weight falls 1.17% per micron (270 real shots); repeats of one setting scatter 18%. */
const SL = -.0117, NOISE = .18, PHI = z => { const t = 1 / (1 + .2316419 * Math.abs(z)), d = .3989423 * Math.exp(-z * z / 2), p = d * t * (.3193815 + t * (-.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274)))); return z > 0 ? 1 - p : p; };
const fixT = (s, Y) => s.t * Y / s.y;
function coach(shots, o) {                                                        // o: {um, T, Y, st, x0, s0} in dial steps
  const b0 = SL * o.um, ok = shots.filter(s => s.y > o.Y * .75 && s.y < o.Y * 1.35 && s.t > 5 && !s.skip);
  if (!ok.length) return {v: 'start', x: o.x0, n: 0, sd: o.s0};
  const c = ok.reduce((a, s) => a + s.x, 0) / ok.length, Z = ok.map(s => ({x: s.x - c, y: Math.log(fixT(s, o.Y) / o.T), w: 1})); let sg = NOISE, F, r;
  for (let k = 0; k < 6; k++) {
    for (const z of Z) z.w = z.k = (z.q || 1) / (sg * sg);
    F = line(Z, [b0 * (c - o.x0), b0], [Math.abs(b0) * o.s0, Math.abs(b0) * .22]); r = Z.map(z => z.y - F.m[0] - F.m[1] * z.x);
    Z.forEach((z, i) => z.q = 5 / (4 + (r[i] / sg) ** 2)); sg = Math.sqrt((8 * NOISE ** 2 + Z.reduce((a, z, i) => a + z.q * r[i] ** 2, 0)) / (8 + Z.length)); sg = Math.max(.05, sg);
  }
  const m1 = Math.min(F.m[1], b0 * .4), ideal = c - F.m[0] / m1, dx = (ideal - c), sd = Math.sqrt(Math.max(1e-6, F.v[0] + 2 * dx * F.v[1] + dx * dx * F.v[2])) / Math.abs(m1);
  const last = ok[ok.length - 1], gap = ideal - last.x, p = PHI((Math.abs(gap) - .5) / sd), odd = ok.length > 2 && Math.abs(r[r.length - 1]) > 2 * sg;
  const far = ok.length === 1 ? 4 / Math.max(1, o.um / 9) : 99, to = last.x + Math.max(-far, Math.min(far, gap)), q = o.st, X = Math.round(to / q) * q;
  let v = Math.abs(gap) < .6 || X === last.x ? (sd < 1.15 || ok.length > 3 ? 'keep' : 'repeat') : p > .72 ? 'move' : 'repeat'; if (odd && v !== 'keep') v = 'repeat';
  return {v, x: v === 'move' ? X : last.x, ideal, sd, p, n: ok.length, odd, noise: sg, dir: Math.sign(gap), at: last.x, mean: o.T * Math.exp(F.m[0] + F.m[1] * (last.x - c))};
}
root.BnModel = {GR, custom, um, umE, x2u, u2x, sizeAt, uOf, sdOf, ROAST, roastOf, unit, coach, fixT, num, SL};
if (typeof module !== 'undefined') module.exports = root.BnModel;
})(typeof self !== 'undefined' ? self : globalThis);
