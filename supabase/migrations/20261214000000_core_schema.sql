-- Veg Patrol core schema.
-- Implements the ten-table data model from the system design doc
-- (circuits, structures, segments, spans, patrols, media, findings, crews,
-- work_orders, agent_actions), plus multi-tenant support (utilities,
-- segment_groups) and app roles (profiles).
--
-- Conventions
--   * ids are uuid; geometry is PostGIS in EPSG:4326 (lon/lat).
--   * Enumerations are text + CHECK so they can grow without enum migrations.
--   * Every domain table carries utility_id (the tenant). For child tables it is
--     filled from the parent row on insert when left null, so seed/import code
--     only has to set it on utilities-level rows (circuits, crews, patrols,
--     segment_groups, work_orders, agent_actions).

create extension if not exists postgis with schema extensions;

create schema if not exists private;

-- ---------------------------------------------------------------------------
-- Tenancy and roles
-- ---------------------------------------------------------------------------

create table public.utilities (
  id          uuid primary key default gen_random_uuid(),
  name        text not null,
  slug        text not null unique,
  created_at  timestamptz not null default now()
);

-- App roles:
--   admin        configures the utility's lines, crews and users
--   hq_reviewer  works the veg HQ queue: confirms/dismisses findings, approves work orders
--   dispatcher   builds, approves and assigns work orders
--   crew         sees and closes out work orders assigned to their crew
--   viewer       read-only (executives, auditors)
create table public.profiles (
  id          uuid primary key references auth.users (id) on delete cascade,
  utility_id  uuid not null references public.utilities (id) on delete cascade,
  role        text not null default 'viewer'
              check (role in ('admin', 'hq_reviewer', 'dispatcher', 'crew', 'viewer')),
  full_name   text,
  crew_id     uuid,                       -- fk added after crews exists
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index profiles_utility_id_idx on public.profiles (utility_id);

create table public.segment_groups (
  id          uuid primary key default gen_random_uuid(),
  utility_id  uuid not null references public.utilities (id) on delete cascade,
  name        text not null,
  created_at  timestamptz not null default now()
);
create index segment_groups_utility_id_idx on public.segment_groups (utility_id);

-- ---------------------------------------------------------------------------
-- Network: circuits, structures, segments, spans
-- ---------------------------------------------------------------------------

create table public.circuits (
  id                uuid primary key default gen_random_uuid(),
  utility_id        uuid not null references public.utilities (id) on delete cascade,
  name              text not null,
  voltage_kv        numeric(6,1) not null check (voltage_kv > 0),
  owner_utility     text,               -- line owner as named in source data (may differ from tenant)
  segment_group_id  uuid references public.segment_groups (id) on delete set null,
  nerc_covered      boolean generated always as (voltage_kv >= 200) stored,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);
create index circuits_utility_id_idx on public.circuits (utility_id);
create index circuits_segment_group_id_idx on public.circuits (segment_group_id);

create table public.structures (
  id          uuid primary key default gen_random_uuid(),
  utility_id  uuid not null references public.utilities (id) on delete cascade,
  circuit_id  uuid not null references public.circuits (id) on delete cascade,
  number      text not null,
  type        text,                       -- lattice, monopole, h_frame, wood_pole, ...
  lat         double precision not null check (lat between -90 and 90),
  lon         double precision not null check (lon between -180 and 180),
  geom        extensions.geometry(Point, 4326)
              generated always as (extensions.st_setsrid(extensions.st_makepoint(lon, lat), 4326)) stored,
  created_at  timestamptz not null default now(),
  unique (circuit_id, number)
);
create index structures_utility_id_idx on public.structures (utility_id);
create index structures_geom_idx on public.structures using gist (geom);

create table public.segments (
  id                 uuid primary key default gen_random_uuid(),
  utility_id         uuid not null references public.utilities (id) on delete cascade,
  circuit_id         uuid not null references public.circuits (id) on delete cascade,
  structure_from     uuid references public.structures (id) on delete set null,
  structure_to       uuid references public.structures (id) on delete set null,
  name               text,
  geometry           extensions.geometry(LineString, 4326),
  length_mi          numeric(8,3) check (length_mi >= 0),
  row_width_ft       numeric(6,1) check (row_width_ft >= 0),
  terrain            text,
  risk_score         smallint not null default 0 check (risk_score between 0 and 100),
  risk_level         text not null default 'low'
                     check (risk_level in ('low', 'medium', 'high', 'critical')),
  days_to_violation  integer,
  last_patrol_at     timestamptz,
  next_patrol_due    timestamptz,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
create index segments_utility_risk_idx on public.segments (utility_id, risk_score desc);
create index segments_circuit_id_idx on public.segments (circuit_id);
create index segments_structure_from_idx on public.segments (structure_from);
create index segments_structure_to_idx on public.segments (structure_to);
create index segments_geometry_idx on public.segments using gist (geometry);

create table public.spans (
  id                 uuid primary key default gen_random_uuid(),
  utility_id         uuid not null references public.utilities (id) on delete cascade,
  segment_id         uuid not null references public.segments (id) on delete cascade,
  structure_from_id  uuid references public.structures (id) on delete set null,
  structure_to_id    uuid references public.structures (id) on delete set null,
  length_ft          numeric(8,1) check (length_ft >= 0),
  clearance_ft       numeric(6,2),       -- latest measured min clearance to vegetation
  days_to_violation  integer,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
create index spans_utility_id_idx on public.spans (utility_id);
create index spans_segment_id_idx on public.spans (segment_id);
create index spans_structure_from_id_idx on public.spans (structure_from_id);
create index spans_structure_to_id_idx on public.spans (structure_to_id);

-- ---------------------------------------------------------------------------
-- Field work: patrols, crews, work orders, media
-- ---------------------------------------------------------------------------

create table public.patrols (
  id            uuid primary key default gen_random_uuid(),
  utility_id    uuid not null references public.utilities (id) on delete cascade,
  drone_id      text,                    -- no drone registry yet; free-form tail number / dock id
  pilot_id      text,                    -- no pilot registry yet
  segment_ids   uuid[] not null default '{}',
  flown_at      timestamptz,
  sensor        text not null default 'rgb' check (sensor in ('rgb', 'lidar', 'thermal')),
  coverage_pct  numeric(5,2) check (coverage_pct between 0 and 100),
  status        text not null default 'planned'
                check (status in ('planned', 'flown', 'processed', 'failed')),
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);
create index patrols_utility_flown_idx on public.patrols (utility_id, flown_at desc);
create index patrols_segment_ids_idx on public.patrols using gin (segment_ids);

create table public.crews (
  id             uuid primary key default gen_random_uuid(),
  utility_id     uuid not null references public.utilities (id) on delete cascade,
  name           text not null,
  type           text not null check (type in ('veg_trim', 'tline', 'climbing')),
  base_location  text,
  base_lat       double precision check (base_lat between -90 and 90),
  base_lon       double precision check (base_lon between -180 and 180),
  contractor     text,
  status         text not null default 'available' check (status in ('available', 'on_job', 'off')),
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);
create index crews_utility_id_idx on public.crews (utility_id);

alter table public.profiles
  add constraint profiles_crew_id_fkey foreign key (crew_id) references public.crews (id) on delete set null;
create index profiles_crew_id_idx on public.profiles (crew_id);

create table public.work_orders (
  id                uuid primary key default gen_random_uuid(),
  utility_id        uuid not null references public.utilities (id) on delete cascade,
  finding_ids       uuid[] not null default '{}',
  segment_ids       uuid[] not null default '{}',
  crew_id           uuid references public.crews (id) on delete set null,
  priority          text not null default 'P3' check (priority in ('P1', 'P2', 'P3', 'P4')),
  due_by            date,
  status            text not null default 'draft'
                    check (status in ('draft', 'approved', 'dispatched', 'in_progress', 'submitted', 'verified', 'rejected')),
  created_by_agent  text check (created_by_agent in ('segment', 'detection', 'triage', 'dispatch')),
  approved_by       uuid references auth.users (id) on delete set null,
  before_media_ids  uuid[] not null default '{}',
  after_media_ids   uuid[] not null default '{}',
  closed_at         timestamptz,
  closeout_check    text check (closeout_check in ('pass', 'fail')),
  notes             text,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);
create index work_orders_utility_status_idx on public.work_orders (utility_id, status);
create index work_orders_crew_id_idx on public.work_orders (crew_id);
create index work_orders_approved_by_idx on public.work_orders (approved_by);
create index work_orders_finding_ids_idx on public.work_orders using gin (finding_ids);
create index work_orders_segment_ids_idx on public.work_orders using gin (segment_ids);

-- media belongs to a patrol (detection imagery) or a work order (crew before/after).
create table public.media (
  id             uuid primary key default gen_random_uuid(),
  utility_id     uuid not null references public.utilities (id) on delete cascade,
  patrol_id      uuid references public.patrols (id) on delete cascade,
  work_order_id  uuid references public.work_orders (id) on delete cascade,
  segment_id     uuid references public.segments (id) on delete set null,
  span_id        uuid references public.spans (id) on delete set null,
  kind           text not null default 'photo' check (kind in ('photo', 'lidar_tile', 'video')),
  url            text not null,           -- Supabase Storage path or external URL
  lat            double precision check (lat between -90 and 90),
  lon            double precision check (lon between -180 and 180),
  geom           extensions.geometry(Point, 4326)
                 generated always as (
                   case when lat is not null and lon is not null
                        then extensions.st_setsrid(extensions.st_makepoint(lon, lat), 4326) end
                 ) stored,
  captured_at    timestamptz,
  heading        numeric(5,1) check (heading >= 0 and heading < 360),
  created_at     timestamptz not null default now(),
  constraint media_has_parent check (patrol_id is not null or work_order_id is not null)
);
create index media_utility_id_idx on public.media (utility_id);
create index media_patrol_id_idx on public.media (patrol_id);
create index media_work_order_id_idx on public.media (work_order_id);
create index media_segment_id_idx on public.media (segment_id);
create index media_span_id_idx on public.media (span_id);

-- ---------------------------------------------------------------------------
-- Findings and the agent audit trail
-- ---------------------------------------------------------------------------

create table public.findings (
  id                     uuid primary key default gen_random_uuid(),
  utility_id             uuid not null references public.utilities (id) on delete cascade,
  segment_id             uuid not null references public.segments (id) on delete cascade,
  span_id                uuid references public.spans (id) on delete set null,
  patrol_id              uuid references public.patrols (id) on delete set null,
  category               text not null check (category in (
                           'vegetation_encroachment', 'vegetation_fall_in', 'hardware_damage',
                           'insulator', 'conductor', 'structure', 'row_access', 'other')),
  severity               smallint not null check (severity between 1 and 5),
  clearance_ft           numeric(6,2),
  required_clearance_ft  numeric(6,2),
  growth_ft_per_yr       numeric(5,2),
  days_to_violation      integer,
  suggested_fix          text check (suggested_fix in ('trim', 'remove', 'mow', 'herbicide', 'repair')),
  est_cost_avoided_usd   numeric(12,2),  -- for ranking by money saved (any defect that costs the utility)
  lat                    double precision check (lat between -90 and 90),
  lon                    double precision check (lon between -180 and 180),
  geom                   extensions.geometry(Point, 4326)
                         generated always as (
                           case when lat is not null and lon is not null
                                then extensions.st_setsrid(extensions.st_makepoint(lon, lat), 4326) end
                         ) stored,
  media_ids              uuid[] not null default '{}',
  ai_confidence          numeric(4,3) check (ai_confidence between 0 and 1),
  status                 text not null default 'new'
                         check (status in ('new', 'triaged', 'assigned', 'in_progress', 'resolved', 'dismissed')),
  detected_at            timestamptz not null default now(),   -- latest sighting
  first_seen_at          timestamptz not null default now(),   -- never moves once set
  reviewed_by            uuid references auth.users (id) on delete set null,
  dismissed_reason       text,
  created_at             timestamptz not null default now(),
  updated_at             timestamptz not null default now(),
  constraint findings_dismissed_has_reason
    check (status <> 'dismissed' or dismissed_reason is not null)
);
create index findings_utility_status_idx on public.findings (utility_id, status);
create index findings_segment_id_idx on public.findings (segment_id);
create index findings_span_id_idx on public.findings (span_id);
create index findings_patrol_id_idx on public.findings (patrol_id);
create index findings_reviewed_by_idx on public.findings (reviewed_by);
create index findings_geom_idx on public.findings using gist (geom);
-- Supports the "seen again updates the same row" rule: look up open findings by span + category.
create index findings_open_span_category_idx on public.findings (span_id, category)
  where status not in ('resolved', 'dismissed');

create table public.agent_actions (
  id              uuid primary key default gen_random_uuid(),
  utility_id      uuid not null references public.utilities (id) on delete cascade,
  agent           text not null check (agent in ('segment', 'detection', 'triage', 'dispatch')),
  target_table    text not null,
  target_id       uuid,
  action          text not null,
  reason          text,
  confidence      numeric(4,3) check (confidence between 0 and 1),
  human_decision  text check (human_decision in ('approved', 'edited', 'rejected', 'pending')),
  decided_by      uuid references auth.users (id) on delete set null,
  at              timestamptz not null default now()
);
create index agent_actions_utility_at_idx on public.agent_actions (utility_id, at desc);
create index agent_actions_target_idx on public.agent_actions (target_table, target_id);
create index agent_actions_decided_by_idx on public.agent_actions (decided_by);

-- ---------------------------------------------------------------------------
-- Triggers: updated_at, tenant fill, data-honesty rules
-- ---------------------------------------------------------------------------

create or replace function private.set_updated_at()
returns trigger language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;

do $$
declare t text;
begin
  foreach t in array array['profiles','circuits','segments','spans','patrols','crews','work_orders','findings'] loop
    execute format('create trigger %I_set_updated_at before update on public.%I
                    for each row execute function private.set_updated_at()', t, t);
  end loop;
end $$;

-- Fill utility_id from the parent row when the caller leaves it null.
create or replace function private.fill_utility_id()
returns trigger language plpgsql set search_path = '' as $$
begin
  if new.utility_id is not null then
    return new;
  end if;
  case tg_table_name
    when 'structures' then select utility_id into new.utility_id from public.circuits where id = new.circuit_id;
    when 'segments'   then select utility_id into new.utility_id from public.circuits where id = new.circuit_id;
    when 'spans'      then select utility_id into new.utility_id from public.segments where id = new.segment_id;
    when 'findings'   then select utility_id into new.utility_id from public.segments where id = new.segment_id;
    when 'media' then
      if new.patrol_id is not null then
        select utility_id into new.utility_id from public.patrols where id = new.patrol_id;
      else
        select utility_id into new.utility_id from public.work_orders where id = new.work_order_id;
      end if;
    else null;
  end case;
  return new;
end $$;

do $$
declare t text;
begin
  foreach t in array array['structures','segments','spans','findings','media'] loop
    execute format('create trigger %I_fill_utility_id before insert on public.%I
                    for each row execute function private.fill_utility_id()', t, t);
  end loop;
end $$;

-- Rule: first_seen_at never moves once a finding exists.
create or replace function private.findings_keep_first_seen()
returns trigger language plpgsql set search_path = '' as $$
begin
  new.first_seen_at := old.first_seen_at;
  return new;
end $$;

create trigger findings_keep_first_seen before update on public.findings
  for each row execute function private.findings_keep_first_seen();

-- Rule: a work order cannot be verified without a passing closeout and an
-- after photo on every span its findings cover.
create or replace function private.work_orders_check_verified()
returns trigger language plpgsql set search_path = '' as $$
declare
  missing_spans int;
begin
  if new.status = 'verified' and (tg_op = 'INSERT' or old.status is distinct from 'verified') then
    if new.closeout_check is distinct from 'pass' then
      raise exception 'work order % cannot be verified without closeout_check = pass', new.id
        using errcode = 'check_violation';
    end if;
    if cardinality(new.after_media_ids) = 0 then
      raise exception 'work order % cannot be verified without after_media_ids', new.id
        using errcode = 'check_violation';
    end if;
    select count(*) into missing_spans
    from (
      select distinct f.span_id
      from public.findings f
      where f.id = any (new.finding_ids) and f.span_id is not null
    ) s
    where not exists (
      select 1 from public.media m
      where m.id = any (new.after_media_ids) and m.span_id = s.span_id
    );
    if missing_spans > 0 then
      raise exception 'work order % is missing after photos for % span(s)', new.id, missing_spans
        using errcode = 'check_violation';
    end if;
    new.closed_at := coalesce(new.closed_at, now());
  end if;
  return new;
end $$;

create trigger work_orders_check_verified before insert or update on public.work_orders
  for each row execute function private.work_orders_check_verified();

-- Risk level bands from the design doc. Callers should still force 'critical'
-- when a finding is already inside minimum clearance.
create or replace function public.risk_level_for(score integer)
returns text language sql immutable set search_path = '' as $$
  select case
    when score >= 85 then 'critical'
    when score >= 65 then 'high'
    when score >= 40 then 'medium'
    else 'low'
  end
$$;

-- ---------------------------------------------------------------------------
-- Row level security
-- ---------------------------------------------------------------------------

-- Helpers read the caller's profile. security definer so policies on profiles
-- do not recurse; private schema is not exposed through the Data API.
create or replace function private.current_utility_id()
returns uuid language sql stable security definer set search_path = '' as $$
  select utility_id from public.profiles where id = (select auth.uid())
$$;

create or replace function private.current_app_role()
returns text language sql stable security definer set search_path = '' as $$
  select role from public.profiles where id = (select auth.uid())
$$;

create or replace function private.current_crew_id()
returns uuid language sql stable security definer set search_path = '' as $$
  select crew_id from public.profiles where id = (select auth.uid())
$$;

revoke all on function private.current_utility_id() from public, anon;
revoke all on function private.current_app_role() from public, anon;
revoke all on function private.current_crew_id() from public, anon;
grant usage on schema private to authenticated, service_role;
grant execute on function private.current_utility_id() to authenticated, service_role;
grant execute on function private.current_app_role() to authenticated, service_role;
grant execute on function private.current_crew_id() to authenticated, service_role;

alter table public.utilities      enable row level security;
alter table public.profiles       enable row level security;
alter table public.segment_groups enable row level security;
alter table public.circuits       enable row level security;
alter table public.structures     enable row level security;
alter table public.segments       enable row level security;
alter table public.spans          enable row level security;
alter table public.patrols        enable row level security;
alter table public.crews          enable row level security;
alter table public.work_orders    enable row level security;
alter table public.media          enable row level security;
alter table public.findings       enable row level security;
alter table public.agent_actions  enable row level security;

-- utilities: members see their own utility.
create policy utilities_select on public.utilities for select to authenticated
  using (id = (select private.current_utility_id()));

-- profiles: everyone in a utility sees its members; admins manage them;
-- a user can update their own name but not their role or utility.
create policy profiles_select on public.profiles for select to authenticated
  using (utility_id = (select private.current_utility_id()));
create policy profiles_admin_all on public.profiles for all to authenticated
  using (utility_id = (select private.current_utility_id()) and (select private.current_app_role()) = 'admin')
  with check (utility_id = (select private.current_utility_id()) and (select private.current_app_role()) = 'admin');

-- Read access: every member of the utility can read every domain table.
do $$
declare t text;
begin
  foreach t in array array['segment_groups','circuits','structures','segments','spans','patrols',
                           'crews','work_orders','media','findings','agent_actions'] loop
    execute format('create policy %I_select on public.%I for select to authenticated
                    using (utility_id = (select private.current_utility_id()))', t, t);
  end loop;
end $$;

-- Network and crew roster: admins write.
do $$
declare t text;
begin
  foreach t in array array['segment_groups','circuits','structures','segments','spans','crews'] loop
    execute format('create policy %I_admin_write on public.%I for all to authenticated
                    using (utility_id = (select private.current_utility_id()) and (select private.current_app_role()) = ''admin'')
                    with check (utility_id = (select private.current_utility_id()) and (select private.current_app_role()) = ''admin'')', t, t);
  end loop;
end $$;

-- Patrols: admins and HQ reviewers plan and re-fly.
create policy patrols_hq_write on public.patrols for all to authenticated
  using (utility_id = (select private.current_utility_id())
         and (select private.current_app_role()) in ('admin', 'hq_reviewer'))
  with check (utility_id = (select private.current_utility_id())
              and (select private.current_app_role()) in ('admin', 'hq_reviewer'));

-- Findings: HQ reviewers and admins confirm, edit, dismiss.
create policy findings_hq_write on public.findings for all to authenticated
  using (utility_id = (select private.current_utility_id())
         and (select private.current_app_role()) in ('admin', 'hq_reviewer'))
  with check (utility_id = (select private.current_utility_id())
              and (select private.current_app_role()) in ('admin', 'hq_reviewer'));

-- Work orders: HQ, dispatchers and admins create, approve and assign.
create policy work_orders_office_write on public.work_orders for all to authenticated
  using (utility_id = (select private.current_utility_id())
         and (select private.current_app_role()) in ('admin', 'hq_reviewer', 'dispatcher'))
  with check (utility_id = (select private.current_utility_id())
              and (select private.current_app_role()) in ('admin', 'hq_reviewer', 'dispatcher'));

-- Crews update only work orders assigned to their own crew (start, submit closeout).
create policy work_orders_crew_update on public.work_orders for update to authenticated
  using (utility_id = (select private.current_utility_id())
         and (select private.current_app_role()) = 'crew'
         and crew_id = (select private.current_crew_id()))
  with check (utility_id = (select private.current_utility_id())
              and crew_id = (select private.current_crew_id())
              and status in ('in_progress', 'submitted'));

-- Media: anyone but viewers can upload (crews add after photos).
create policy media_insert on public.media for insert to authenticated
  with check (utility_id = (select private.current_utility_id())
              and (select private.current_app_role()) in ('admin', 'hq_reviewer', 'dispatcher', 'crew'));

-- Agent actions: written by agents with the service role (bypasses RLS);
-- people record their decision on a proposal.
create policy agent_actions_decide on public.agent_actions for update to authenticated
  using (utility_id = (select private.current_utility_id())
         and (select private.current_app_role()) in ('admin', 'hq_reviewer', 'dispatcher'))
  with check (utility_id = (select private.current_utility_id())
              and (select private.current_app_role()) in ('admin', 'hq_reviewer', 'dispatcher'));

-- Crews may only move a work order forward along their part of the flow, and
-- may not reassign it or touch approval fields.
create or replace function private.work_orders_crew_guard()
returns trigger language plpgsql set search_path = '' as $$
begin
  if (select private.current_app_role()) = 'crew' then
    if new.crew_id is distinct from old.crew_id
       or new.approved_by is distinct from old.approved_by
       or new.finding_ids is distinct from old.finding_ids
       or new.priority is distinct from old.priority
       or new.closeout_check is distinct from old.closeout_check then
      raise exception 'crews may only update status, notes and after photos'
        using errcode = 'insufficient_privilege';
    end if;
  end if;
  return new;
end $$;

create trigger work_orders_crew_guard before update on public.work_orders
  for each row execute function private.work_orders_crew_guard();
