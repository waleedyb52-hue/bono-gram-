// reads JSON cases on stdin, prints the page's own answers
const M = require('./model.js'); let s = ''; process.stdin.on('data', d => s += d).on('end', () => {
  const C = JSON.parse(s), out = C.map(c => {
    const g = c.g === 'other' ? M.custom(c.cust) : M.GR.find(x => x.id === c.g);
    if (c.k === 'fmt') return g.f(c.x); if (c.k === 'parse') return g.p(c.s); if (c.k === 'uOf') return M.uOf(c.D); if (c.k === 'sizeAt') return M.sizeAt(c.u);
    if (c.k === 'unit') { const U = M.unit(g, c.cal); return [U.n, U.shift, U.dial(c.u), U.sd(c.u)]; }
    if (c.k === 'coach') { const r = M.coach(c.shots, c.o); return [r.v, r.x, r.ideal ?? null, r.sd, r.n]; }
  }); process.stdout.write(JSON.stringify(out));
});
