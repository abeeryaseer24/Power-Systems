// Control for the cascade data: what does each grid lose in the same 94 s with no contingency at all?
//   DATA=1 GRIDS=ml/data/matpower REGIONS=ieee118 npx vitest run src/ai/cascade-control.test.ts
import { it } from 'vitest';
import fs from 'node:fs';
import { RegionSim, type RegionData } from '../grid/region';

it.skipIf(!process.env.DATA)('grids with no contingency', () => {
  for (const id of process.env.REGIONS!.split(',')) {
    const data: RegionData = JSON.parse(fs.readFileSync(`${process.env.GRIDS ?? 'public/data/regions'}/${id}.json`, 'utf8'));
    const out = Array.from({ length: 24 }, (_, i) => 0.74 + 0.02 * i).slice(Number(process.env.A || 0), Number(process.env.B || 24)).map((k) => {
      const s = new RegionSim(structuredClone(data), { loadScale: k });
      s.uflsWorks = 0.65; s.responseShare = 0.28; s.advance(4);
      const d0 = s.demand, a = s.served; s.advance(90);
      return [+k.toFixed(2), Math.round(d0), +(1 - a / d0).toFixed(3), +(1 - s.served / d0).toFixed(3), s.events[0]?.title ?? ''];
    });
    fs.appendFileSync(process.env.OUT ?? 'ml/data/cascade_control.jsonl', JSON.stringify({ id, out }) + '\n');
  }
}, 600e3);
