#!/usr/bin/env bash
# Apply the Supabase shim, every migration, then the DB tests, against
# DATABASE_URL (a throwaway PostGIS database). Used by CI and `npm run db:test`.
set -euo pipefail
: "${DATABASE_URL:?set DATABASE_URL to a throwaway postgres database}"
here="$(cd "$(dirname "$0")/.." && pwd)"
run() { psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -f "$1"; }
run "$here/supabase/tests/00_supabase_shim.sql"
for f in "$here"/supabase/migrations/*.sql; do echo "migrate: $(basename "$f")"; run "$f"; done
if [ -f "$here/supabase/seed.sql" ]; then echo "seed: supabase/seed.sql"; run "$here/supabase/seed.sql"; fi
for f in "$here"/supabase/tests/[1-9]*.sql; do echo "test: $(basename "$f")"; run "$f"; done
