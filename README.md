# Veg Patrol

Drones sweep transmission corridors, AI flags encroaching vegetation and any
other line defect that costs the utility time or money, veg HQ ranks segments
by risk, and approved work orders go to tree and line crews and close only with
after photos.

This repo is the product foundation: a Next.js app, the Supabase/PostGIS data
model, roles and row level security, and CI. There are no real drones, imagery
or line data yet; everything runs on public and simulated data.

## Stack

- Next.js 16 (App Router) + TypeScript + Tailwind
- MapLibre GL with an OpenFreeMap basemap (no API key)
- Supabase: Postgres + PostGIS, Auth (email link), Storage for media
- Vitest for unit tests, plain `psql` scripts for database tests

## Run it

```bash
npm install
npm run dev            # http://localhost:3000/hq
```

With no Supabase env vars the app runs in **demo mode** on a small simulated
dataset (`src/lib/demo-data.ts`). To use a database, copy `.env.example` to
`.env.local` and fill in the Supabase URL and publishable key.

### Local database

```bash
npx supabase start     # local Supabase stack (Docker); applies supabase/migrations
npm run db:types       # regenerate src/lib/supabase/database.types.ts
```

Database tests run against any throwaway PostGIS database:

```bash
docker run -d --name vpdb -e POSTGRES_PASSWORD=pw -p 5432:5432 postgis/postgis:16-3.4
DATABASE_URL=postgres://postgres:pw@localhost:5432/postgres npm run db:test
```

`supabase/tests/00_supabase_shim.sql` stands in for the Supabase roles and
`auth` schema so this works without the full stack.

## Data model

`supabase/migrations/20261214000000_core_schema.sql` implements the ten tables
from the system design doc, plus tenancy and roles:

| Table | Purpose |
| --- | --- |
| utilities | A customer utility (tenant). Every domain row has `utility_id`. |
| profiles | One per auth user: `utility_id`, `role`, optional `crew_id`. |
| segment_groups | A circuit or district owned by one Segment agent. |
| circuits | Transmission line, 69 kV+. `nerc_covered` is derived (≥ 200 kV). |
| structures | Towers and poles (`lat`, `lon`, generated `geom`). |
| segments | Unit a drone sweeps and HQ ranks. `geometry` LineString 4326, `risk_score`, `risk_level`. |
| spans | Structure-to-structure wire run; clearance is measured here. |
| patrols | One flight. |
| media | Photo, LiDAR tile or video tied to a patrol or work order and a span. |
| findings | A detected issue: category, severity, clearance, confidence, status. |
| crews | `veg_trim`, `tline` or `climbing`. |
| work_orders | Bundles findings for a crew; P1-P4; draft → verified. |
| agent_actions | Audit trail of every agent proposal and the human decision. |

Conventions: uuid ids, PostGIS EPSG:4326, enums as `text` + `CHECK`. On
insert, `utility_id` is filled from the parent for structures, segments, spans,
findings and media, so importers only set it on circuits, crews, patrols,
segment_groups, work_orders and agent_actions.

Rules enforced in the database:

- A finding's `first_seen_at` never changes after insert (re-sightings update the row).
- A work order can only become `verified` with `closeout_check = 'pass'` and an
  after photo on every span its findings cover; `closed_at` is set then.

### Roles

| Role | Can |
| --- | --- |
| admin | Everything in their utility, including circuits, crews and users |
| hq_reviewer | Triage findings, plan re-flies, create and approve work orders |
| dispatcher | Create, approve and assign work orders |
| crew | Read; start and submit their own crew's work orders; upload photos |
| viewer | Read only |

All members read everything in their own utility and nothing in any other.
AI agents write with the service role key on the server, which bypasses RLS,
and log each proposal in `agent_actions`.

## Deploy

The demo deploy runs on Vercel in demo mode. Set the Supabase env vars in the
Vercel project to switch it to a real database.
