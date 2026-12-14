# vegsim: Indiana line data and patrol simulator

Builds the Veg Patrol demo dataset. Line geometry and canopy heights are real public data. Patrols, detections, defects, crews and work orders are simulated. The output loads straight into the Supabase schema (`supabase/migrations/20261214000000_core_schema.sql`).

## What it does

1. **Lines.** Pulls OpenStreetMap `power=line` ways at 69 kV and up, plus tower and pole points, from the [Overture Maps](https://docs.overturemaps.org/) `base/infrastructure` GeoParquet on public S3. Clips them to the Indiana boundary (Overture `divisions`). Ways of the same voltage are merged into continuous lines, and each continuous piece becomes a circuit.
2. **Structures, spans, segments.** Line vertices that match an OSM tower or pole become structures (88% in the default pilot). Long gaps get synthetic structures at a typical span length for the voltage. Spans run structure to structure. Segments are runs of spans of about 1 mile, which is the unit a dock sweeps and HQ ranks.
3. **Trees.** For each segment corridor (ROW half-width + 60 ft fall-in buffer), it reads the [Meta/WRI 1 m global canopy height map](https://registry.opendata.aws/dataforgood-fb-forests/) and takes local maxima as tree tops. Ground elevation comes from [USGS 3DEP 1/3 arc-second DEM](https://www.usgs.gov/3d-elevation-program). Each tree is placed along its span (`t`) and offset from the centreline (`d`), then given an Indiana species group, growth rate and mature height.
4. **Trim history.** The canopy map shows trees as mapped, before a utility's trim cycle. Each span is given a last trim 0.2 to 5 years ago. Anything inside the trim target is cut back to it at that date and then grown forward. That is why the first sweeps in June find a backlog.
5. **Daily simulation** (default 2026-06-01 to 2026-12-14):
   - Trees grow on an Indiana seasonal curve (mid-April to mid-August). Storm days lean a few trees toward the line.
   - Non-vegetation defects (insulator, hardware, structure, conductor, ROW access) appear at planning hazard rates.
   - Segment agent: each segment is swept on a cadence set by its risk (critical daily, high every 3 days, medium weekly, low every 14 days). Four docks fly up to 18 miles each per day. Weather grounds some days. A few flights abort and are re-planned.
   - Detection agent: measures the worst tree per span with sensor noise (LiDAR ±0.6 ft, RGB ±3 ft) and flags fall-in hazards and defects. A seen-again finding updates the same row (`first_seen_at` stays). Growth is a species prior, refined by the LiDAR closing rate.
   - Triage agent: scores segments from the design doc's risk weights. A finding inside MVCD makes the segment critical. A tree under 30 days from violation makes it at least high (see `scoring.py` for why).
   - Simulated HQ: confirms findings, dismisses low-confidence false positives with a reason, and asks for LiDAR re-flies.
   - Dispatch agent: bundles confirmed findings (severity 3+) per segment and crew type into work orders (P1 to P3), which HQ approves. Crews work them, submit after photos, and the closeout check passes (92%) or sends the order back. A pass trims the trees to target, removes hazard trees and fixes defects.
   - Every agent proposal and human decision is written to `agent_actions`.

## Run it

```bash
cd sim
pip install -e '.[dev]'
python -m vegsim run                  # pilot: Monroe County, ~70 line miles, writes out/
python -m vegsim lines                # statewide lines to out/indiana_lines.geojson
python -m vegsim run --bbox -86.9 38.8 -86.3 39.3 --area-name Lawrence --start 2026-04-01 --days 140
python -m vegsim --hifld lines.geojson run   # use a HIFLD transmission lines export instead of OSM
pytest                                # offline tests
```

The first run downloads about 30 MB of line data and makes about 150 windowed reads from the canopy and DEM COGs, which takes about 3 minutes. Everything is cached in `~/.cache/vegsim`, so later runs take seconds. The same `--seed` always produces the same ids and data.

## Load into Postgres / Supabase

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sim/out/seed.sql
```

The seed creates one tenant, `utilities.slug = 'sim-indiana'`. Running it again deletes that tenant and reloads it. It was tested against the foundation migration on PostgreSQL 16 + PostGIS 3.4. Verified work orders are inserted as `submitted` and flipped to `verified` after their after photos exist, so the closeout trigger checks them like real data.

## Outputs (`out/`)

| File | What |
| --- | --- |
| `seed.sql` | All ten tables plus `utilities` and `segment_groups` |
| `summary.json` | Row counts, risk levels, findings by category and status, network stats |
| `pilot/*.geojson` | Segments (with risk), structures, findings for maps |
| `pilot/risk_history.json` | Daily segments by risk level, open findings, open work orders, flights |
| `indiana_lines.geojson` | Every OSM-mapped 69 kV+ line piece in Indiana (about 14,800 miles) |
| `pilot/*.json` | One JSON file per table (git-ignored; regenerate with `run`) |

## Default pilot run (seed 7)

70 line miles (47 at 69 kV, 23 at 138 kV), 31 circuits, 75 segments, 1,238 spans and 22,000 trees near the wire zone (out of 348,000 in the corridors). The June to December run produced 640 patrols, 434 findings, 210 work orders and 2,644 agent actions. Risk peaks in mid-June (15 critical segments) as the first sweeps find the backlog, then falls to all-low by December once crews catch up and growth stops.

## Assumptions and limits

- **Engineering constants are planning values, not utility standards.** That covers attach heights, phase offsets, ROW widths, sag, action and trim-target clearances, growth rates, hazard rates and cost-avoided estimates. They all live in `config.py` and `simulate.cost_avoided`. MVCD values are from NERC FAC-003-5 Table 2 (500 to 1,000 ft column).
- **OSM coverage.** Lines with no voltage tag are skipped. Parallel circuits on one structure line are a single way. Circuits are continuous line pieces, not utility circuit IDs, and most Indiana lines have no `operator` tag, so `owner_utility` falls back to "Pilot utility (simulated)" (override with `--owner`).
- **HIFLD.** The HIFLD and Overpass hosts were not reachable from the build environment, so OSM via Overture is the default. `--hifld` accepts a HIFLD GeoJSON export.
- **Canopy map.** It is about 1 m resolution with metre-level height error, from imagery up to about 2020. The trim-history step stands in for the work done since then.
- **Media** URLs are `sim://...` placeholders; there is no imagery.
- **People.** `reviewed_by`, `approved_by` and `decided_by` reference `auth.users`, so they are left null. Who reviewed or approved is in `agent_actions.reason` and `work_orders.notes`.

## Data licences

OpenStreetMap data © OpenStreetMap contributors, ODbL, via Overture Maps. Meta/WRI canopy height map: CC BY 4.0. USGS 3DEP: public domain.
