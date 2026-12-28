// Second-round data for the power-flow surrogate. Differences from surrogate-data.test.ts:
//  - every case the fast decoupled load flow fails on is retried with Newton-Raphson (reactive limits enforced, two
//    starting points), so "unsolved" means no solution was found by either method, not that one iteration gave up;
//  - a sample of solved cases is solved again by Newton-Raphson, to measure how far the labels are from it;
//  - the load range is set per grid (HI) so that every grid is pushed to overloads and past its last solvable point.
//   DATA=1 REGIONS=dhaka HI=1.6 N=20000 PART=0 npx vitest run src/ai/powerflow-data.test.ts
import { it } from 'vitest';
import fs from 'node:fs';
import { RegionSim, type RegionData } from '../grid/region';
import { fdlf, newtonRaphson, branchFlows, type ACBranch, type ACBus, type ACResult } from '../grid/acflow';
import { mulberry32 } from '../grid/profiles';
import { surrogateBase, isSync } from './surrogate';
import { nonBridges } from './nonbridges';

const OUT = 'ml/data/powerflow';
const TOL = 1e-6;

/** Newton-Raphson with reactive limits: PV buses over their limit become PQ and the case is solved again. */
function nrLimited(buses: ACBus[], br: ACBranch[], start: { V0?: ArrayLike<number>; theta0?: ArrayLike<number> }): ACResult {
  const b = buses.map((x) => ({ ...x }));
  let r = newtonRaphson(b, br, TOL, 15, start);
  for (let k = 0; k < 8 && r.converged; k++) {
    let hit = false;
    b.forEach((x, i) => {
      if (x.type !== 'pv') return;
      const q = r.Qgen[i];
      if (q > x.Qmax + 1e-5 || q < x.Qmin - 1e-5) { x.type = 'pq'; x.Q += q > x.Qmax ? x.Qmax : x.Qmin; hit = true; }
    });
    if (!hit) return r;
    r = newtonRaphson(b, br, TOL, 15, { V0: r.V, theta0: r.theta });
  }
  return r;
}
const sane = (r: ACResult) => r.converged && r.V.every((v) => v > 0.5 && v < 1.5);

it.skipIf(!process.env.DATA)('generate stressed power-flow samples', () => {
  fs.mkdirSync(OUT, { recursive: true });
  const id = process.env.REGIONS!, N = Number(process.env.N ?? 20000), part = Number(process.env.PART ?? 0), HI = Number(process.env.HI ?? 1.45);
  const data: RegionData = JSON.parse(fs.readFileSync(`${process.env.GRIDS ?? 'public/data/regions'}/${id}.json`, 'utf8'));
  const { s, m, prob, V0, th0 } = surrogateBase(new RegionSim(structuredClone(data), { loadScale: 0.9 }));
  const n = m.length, L = prob.acbr.length, cand = nonBridges(n, prob.acbr);
  const served0 = m.map((b) => s.buses[b].served), gp0 = s.gens.map((g) => g.p);
  const rand = mulberry32(104729 + part * 7919 + id.length * 31);
  const gauss = () => Math.sqrt(-2 * Math.log(rand() + 1e-12)) * Math.cos(2 * Math.PI * rand());
  const W = 2 * n + 1 + n + L + 1, rows = new Float32Array(N * W);
  let rescued = 0, unsolved = 0, over = 0, checked = 0, differ = 0, dV = 0, dL = 0, tF = 0;
  const load = (br: ACBranch[], pr: typeof prob, r: ACResult) => br.map((b, j) => {
    if (!b.closed) return 0;
    const f = branchFlows(b, r.V, r.theta);
    return (Math.hypot(f.P, f.Q) * 100) / Math.max(0.3, r.V[b.from]) / s.branches[pr.brIdx[j]].def.mva;
  });
  for (let k = 0; k < N; k++) {
    const scale = 0.55 + rand() * (HI - 0.55);
    m.forEach((b, i) => { s.buses[b].served = served0[i] * scale * Math.exp(0.15 * gauss()); });
    s.gens.forEach((g, i) => { if (g.online) g.p = isSync(g.def.kind) ? Math.min(g.avail, gp0[i] * scale * (0.6 + rand() * 0.65)) : g.def.mw * rand(); });
    const pr = s.islandProblem(m)!;
    const out = rand() < 0.75 && cand.length ? cand[Math.floor(rand() * cand.length)] : -1;
    const br: ACBranch[] = pr.acbr.map((b, j) => ({ ...b, closed: j !== out }));
    const t = performance.now();
    let r = fdlf(pr.acb, br, { V0, theta0: th0, maxIter: 100, tol: TOL });
    tF += performance.now() - t;
    let how = sane(r) ? 1 : 0;
    if (!how) {
      r = nrLimited(pr.acb, br, { V0, theta0: th0 });
      if (!sane(r)) r = nrLimited(pr.acb, br, {});
      if (sane(r)) { how = 2; rescued++; } else unsolved++;
    } else if (rand() < 0.02) {
      const q = nrLimited(pr.acb, br, { V0, theta0: th0 });
      if (sane(q)) {
        checked++;
        let d = 0;
        for (let i = 0; i < n; i++) d = Math.max(d, Math.abs(q.V[i] - r.V[i]));
        if (d > 1e-4) differ++; // another solution, usually a different set of plants at their reactive limit
        dV = Math.max(dV, d);
        const a = load(br, pr, r), b = load(br, pr, q);
        for (let j = 0; j < L; j++) dL = Math.max(dL, Math.abs(a[j] - b[j]));
      }
    }
    const o = k * W;
    pr.acb.forEach((b, i) => { rows[o + i] = b.P; rows[o + n + i] = b.Q; });
    rows[o + 2 * n] = out;
    if (how) {
      for (let i = 0; i < n; i++) rows[o + 2 * n + 1 + i] = r.V[i];
      const l = load(br, pr, r);
      l.forEach((v, j) => { rows[o + 3 * n + 1 + j] = v; });
      if (l.some((v) => v > 1)) over++;
    }
    rows[o + W - 1] = how;
  }
  const meta = { region: id, n, L, N, W, cand, HI, unsolved, rescued, over, checked, differ, dV, dL, ms: tF / N,
    from: prob.acbr.map((b) => b.from), to: prob.acbr.map((b) => b.to), x: prob.acbr.map((b) => b.x), r: prob.acbr.map((b) => b.r), bc: prob.acbr.map((b) => b.b),
    mva: prob.brIdx.map((i) => s.branches[i].def.mva) };
  if (!process.env.PROBE) {
    fs.writeFileSync(`${OUT}/${id}-${part}.bin`, Buffer.from(rows.buffer));
    fs.writeFileSync(`${OUT}/${id}-${part}.json`, JSON.stringify(meta));
  }
  fs.appendFileSync(`${OUT}/log.txt`, ` ${id} HI ${HI}: n ${n} L ${L} N ${N} unsolved ${(100 * unsolved / N).toFixed(1)} % rescued by NR ${(100 * rescued / N).toFixed(2)} % overloaded ${(100 * over / N).toFixed(1)} %  checked ${checked} differ ${differ} max dV ${dV.toExponential(1)} dLoading ${dL.toExponential(1)}  fdlf ${(tF / N).toFixed(2)} ms\n`);
}, 48 * 3600e3);
