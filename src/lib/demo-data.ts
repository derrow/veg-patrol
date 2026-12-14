/**
 * Small simulated dataset for demo mode (no Supabase configured). Deterministic
 * so the demo looks the same on every load. Circuits are fictional lines placed
 * in central Indiana; nothing here is real utility data. The full simulated
 * dataset lives in sim/ and loads into Supabase instead.
 */
import {
  type Circuit,
  type Crew,
  type Finding,
  type FindingCategory,
  type Segment,
  type WorkOrder,
  FINDING_CATEGORIES,
  riskLevelFor,
} from "./domain";

export const DEMO_UTILITY_ID = "00000000-0000-4000-8000-000000000001";
const NOW = Date.parse("2026-12-14T12:00:00Z");
const DAY = 86_400_000;

function rng(seed: number) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 2 ** 32;
  };
}

function uuid(n: number) {
  return `00000000-0000-4000-8000-${n.toString(16).padStart(12, "0")}`;
}

const iso = (ms: number) => new Date(ms).toISOString();

const CIRCUITS: { name: string; kv: number; from: [number, number]; to: [number, number]; segs: number }[] = [
  { name: "Demo North 345 kV", kv: 345, from: [-86.52, 40.12], to: [-85.68, 40.21], segs: 6 },
  { name: "Demo West 138 kV", kv: 138, from: [-86.78, 39.62], to: [-86.25, 39.98], segs: 5 },
  { name: "Demo South 69 kV", kv: 69, from: [-86.2, 39.35], to: [-85.74, 39.58], segs: 4 },
];

export type DemoDataset = {
  circuits: Circuit[];
  segments: Segment[];
  findings: Finding[];
  crews: Crew[];
  workOrders: WorkOrder[];
};

export function buildDemoDataset(): DemoDataset {
  const rand = rng(42);
  let id = 100;
  const circuits: Circuit[] = [];
  const segments: Segment[] = [];
  const findings: Finding[] = [];

  for (const c of CIRCUITS) {
    const circuitId = uuid(id++);
    circuits.push({
      id: circuitId,
      utility_id: DEMO_UTILITY_ID,
      name: c.name,
      voltage_kv: c.kv,
      owner_utility: "Demo Utility",
      segment_group_id: null,
      nerc_covered: c.kv >= 200,
      created_at: iso(NOW - 400 * DAY),
      updated_at: iso(NOW - 400 * DAY),
    });
    for (let i = 0; i < c.segs; i++) {
      const a = i / c.segs;
      const b = (i + 1) / c.segs;
      const lerp = (t: number): [number, number] => [
        +(c.from[0] + (c.to[0] - c.from[0]) * t).toFixed(5),
        +(c.from[1] + (c.to[1] - c.from[1]) * t + Math.sin(t * 9) * 0.02).toFixed(5),
      ];
      const coords = [0, 0.33, 0.66, 1].map((k) => lerp(a + (b - a) * k));
      const score = Math.round(rand() ** 1.6 * 100);
      const segId = uuid(id++);
      const lastPatrol = NOW - Math.round(rand() * 6) * DAY;
      segments.push({
        id: segId,
        utility_id: DEMO_UTILITY_ID,
        circuit_id: circuitId,
        name: `${c.name.split(" ")[1]}-${String(i + 1).padStart(2, "0")}`,
        structure_from: null,
        structure_to: null,
        geometry: { type: "LineString", coordinates: coords },
        length_mi: +(2 + rand() * 6).toFixed(2),
        row_width_ft: c.kv >= 200 ? 150 : 100,
        terrain: rand() > 0.5 ? "farmland" : "woodland",
        risk_score: score,
        risk_level: riskLevelFor(score),
        days_to_violation: score > 40 ? Math.round((100 - score) * 3) : null,
        last_patrol_at: iso(lastPatrol),
        next_patrol_due: iso(lastPatrol + (score >= 85 ? 1 : score >= 65 ? 3 : 14) * DAY),
        created_at: iso(NOW - 400 * DAY),
        updated_at: iso(lastPatrol),
      });

      const nFindings = score >= 40 ? 1 + Math.floor(rand() * 3) : rand() > 0.6 ? 1 : 0;
      for (let f = 0; f < nFindings; f++) {
        const isVeg = rand() < 0.7;
        const category: FindingCategory = isVeg
          ? rand() < 0.8
            ? "vegetation_encroachment"
            : "vegetation_fall_in"
          : FINDING_CATEGORIES[2 + Math.floor(rand() * 5)];
        const [lon, lat] = lerp(a + (b - a) * rand());
        const required = c.kv >= 345 ? 10 : c.kv >= 138 ? 8 : 6;
        const clearance = isVeg ? +(required - 2 + rand() * 12).toFixed(1) : null;
        const growth = isVeg ? +(1 + rand() * 4).toFixed(1) : null;
        const seen = NOW - Math.round(rand() * 60) * DAY;
        findings.push({
          id: uuid(id++),
          utility_id: DEMO_UTILITY_ID,
          segment_id: segId,
          span_id: null,
          patrol_id: null,
          category,
          severity: Math.max(1, Math.min(5, Math.round(score / 20) + (f === 0 ? 0 : -1))),
          clearance_ft: clearance,
          required_clearance_ft: isVeg ? required : null,
          growth_ft_per_yr: growth,
          days_to_violation:
            clearance !== null && growth ? Math.max(0, Math.round(((clearance - required) / growth) * 365)) : null,
          suggested_fix: isVeg ? (category === "vegetation_fall_in" ? "remove" : "trim") : "repair",
          est_cost_avoided_usd: Math.round((5 + rand() * 95) * 1000),
          lat,
          lon,
          geom: null,
          media_ids: [],
          ai_confidence: +(0.55 + rand() * 0.44).toFixed(3),
          status: f === 0 && score >= 65 ? "triaged" : "new",
          detected_at: iso(NOW - Math.round(rand() * 3) * DAY),
          first_seen_at: iso(seen),
          reviewed_by: null,
          dismissed_reason: null,
          created_at: iso(seen),
          updated_at: iso(NOW),
        });
      }
    }
  }

  const crews: Crew[] = [
    ["Kokomo Trim 1", "veg_trim", "Kokomo, IN", 40.4864, -86.1336],
    ["Muncie Trim 2", "veg_trim", "Muncie, IN", 40.1934, -85.3864],
    ["Indy T-Line A", "tline", "Indianapolis, IN", 39.7684, -86.1581],
    ["Columbus Climb", "climbing", "Columbus, IN", 39.2014, -85.9214],
  ].map(([name, type, base, la, lo], i) => ({
    id: uuid(900 + i),
    utility_id: DEMO_UTILITY_ID,
    name: name as string,
    type: type as string,
    base_location: base as string,
    base_lat: la as number,
    base_lon: lo as number,
    contractor: i < 2 ? "Demo Tree Co." : null,
    status: i === 0 ? "on_job" : "available",
    created_at: iso(NOW - 400 * DAY),
    updated_at: iso(NOW),
  }));

  const top = [...findings].sort((x, y) => y.severity - x.severity).slice(0, 3);
  const workOrders: WorkOrder[] = top.map((f, i) => ({
    id: uuid(950 + i),
    utility_id: DEMO_UTILITY_ID,
    finding_ids: [f.id],
    segment_ids: [f.segment_id],
    crew_id: crews[i === 2 ? 2 : 0].id,
    priority: i === 0 ? "P1" : "P2",
    due_by: iso(NOW + (i + 1) * 2 * DAY).slice(0, 10),
    status: ["dispatched", "approved", "draft"][i],
    created_by_agent: "dispatch",
    approved_by: null,
    before_media_ids: [],
    after_media_ids: [],
    closed_at: null,
    closeout_check: null,
    notes: null,
    created_at: iso(NOW - DAY),
    updated_at: iso(NOW),
  }));

  return { circuits, segments, findings, crews, workOrders };
}
