// usage: node engine_cli.js file.rgb W H  -> the page's measurement of that exact pixel array
const fs = require('fs'), E = require('./engine.js'); const [, , f, w, h] = process.argv; const rgb = fs.readFileSync(f), W = +w, H = +h, d = new Uint8ClampedArray(W * H * 4);
for (let i = 0, j = 0; i < W * H; i++, j += 3) { d[i * 4] = rgb[j]; d[i * 4 + 1] = rgb[j + 1]; d[i * 4 + 2] = rgb[j + 2]; d[i * 4 + 3] = 255; }
try { const r = E.grains({data: d, width: W, height: H}); process.stdout.write(JSON.stringify({ok: true, D32: r.D32, n: r.n, cover: r.cover, asym: r.asym, sharp: r.sharp, halo: r.halo, flag: r.flag, pxmm: r.pxmm, tone: r.tone, chaff: r.chaff, ms: r.ms})); }
catch (x) { process.stdout.write(JSON.stringify({ok: false, code: x.code || String(x)})); }
