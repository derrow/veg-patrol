-- Behaviour tests for the core schema: tenant isolation, role permissions and
-- the two data-honesty rules. Run after the shim and all migrations.
-- Any failed assertion raises and stops psql (ON_ERROR_STOP).
\set ON_ERROR_STOP on

-- Fixtures (as superuser) ---------------------------------------------------
insert into public.utilities (id, name, slug) values
  ('00000000-0000-0000-0000-0000000000a1', 'Utility A', 'a'),
  ('00000000-0000-0000-0000-0000000000b1', 'Utility B', 'b');

insert into auth.users (id) values
  ('00000000-0000-0000-0000-00000000aaa1'),  -- A reviewer
  ('00000000-0000-0000-0000-00000000aaa2'),  -- A viewer
  ('00000000-0000-0000-0000-00000000aaa3'),  -- A crew member
  ('00000000-0000-0000-0000-00000000bbb1');  -- B admin

insert into public.circuits (id, utility_id, name, voltage_kv) values
  ('00000000-0000-0000-0000-0000000c0001', '00000000-0000-0000-0000-0000000000a1', 'A 345kV', 345),
  ('00000000-0000-0000-0000-0000000c0002', '00000000-0000-0000-0000-0000000000b1', 'B 138kV', 138);

-- utility_id omitted: filled from circuit
insert into public.segments (id, circuit_id, geometry, length_mi) values
  ('00000000-0000-0000-0000-00000005e601', '00000000-0000-0000-0000-0000000c0001',
   extensions.st_geomfromtext('LINESTRING(-86.1 39.7, -86.0 39.8)', 4326), 8.2),
  ('00000000-0000-0000-0000-00000005e602', '00000000-0000-0000-0000-0000000c0002',
   extensions.st_geomfromtext('LINESTRING(-85.1 40.7, -85.0 40.8)', 4326), 5.0);

insert into public.spans (id, segment_id, length_ft) values
  ('00000000-0000-0000-0000-0000000005a1', '00000000-0000-0000-0000-00000005e601', 900);

insert into public.crews (id, utility_id, name, type) values
  ('00000000-0000-0000-0000-00000000c1e1', '00000000-0000-0000-0000-0000000000a1', 'Trim 1', 'veg_trim');

insert into public.profiles (id, utility_id, role, crew_id) values
  ('00000000-0000-0000-0000-00000000aaa1', '00000000-0000-0000-0000-0000000000a1', 'hq_reviewer', null),
  ('00000000-0000-0000-0000-00000000aaa2', '00000000-0000-0000-0000-0000000000a1', 'viewer', null),
  ('00000000-0000-0000-0000-00000000aaa3', '00000000-0000-0000-0000-0000000000a1', 'crew', '00000000-0000-0000-0000-00000000c1e1'),
  ('00000000-0000-0000-0000-00000000bbb1', '00000000-0000-0000-0000-0000000000b1', 'admin', null);

insert into public.findings (id, segment_id, span_id, category, severity, lat, lon, first_seen_at) values
  ('00000000-0000-0000-0000-0000000f1001', '00000000-0000-0000-0000-00000005e601',
   '00000000-0000-0000-0000-0000000005a1', 'vegetation_encroachment', 4, 39.75, -86.05, '2026-11-01');

insert into public.work_orders (id, utility_id, finding_ids, crew_id, status) values
  ('00000000-0000-0000-0000-00000000f0a1', '00000000-0000-0000-0000-0000000000a1',
   '{00000000-0000-0000-0000-0000000f1001}', '00000000-0000-0000-0000-00000000c1e1', 'dispatched');

do $$ begin
  assert (select utility_id from public.segments where id = '00000000-0000-0000-0000-00000005e601')
         = '00000000-0000-0000-0000-0000000000a1', 'segment utility_id should fill from circuit';
  assert (select utility_id from public.findings where id = '00000000-0000-0000-0000-0000000f1001')
         = '00000000-0000-0000-0000-0000000000a1', 'finding utility_id should fill from segment';
  assert (select nerc_covered from public.circuits where id = '00000000-0000-0000-0000-0000000c0001'),
         '345 kV circuit should be NERC covered';
  assert (select extensions.st_srid(geom) from public.findings limit 1) = 4326, 'finding geom SRID';
  assert public.risk_level_for(90) = 'critical' and public.risk_level_for(70) = 'high'
     and public.risk_level_for(40) = 'medium' and public.risk_level_for(10) = 'low', 'risk bands';
end $$;

-- Rule: first_seen_at sticks ---------------------------------------------------
update public.findings set first_seen_at = now(), clearance_ft = 9.5
  where id = '00000000-0000-0000-0000-0000000f1001';
do $$ begin
  assert (select first_seen_at::date from public.findings where id = '00000000-0000-0000-0000-0000000f1001')
         = '2026-11-01', 'first_seen_at must not change';
end $$;

-- Rule: verify needs pass + after photo on every span --------------------------
do $$ begin
  begin
    update public.work_orders set status = 'verified', closeout_check = 'pass'
      where id = '00000000-0000-0000-0000-00000000f0a1';
    raise exception 'verify without after photos should fail';
  exception when check_violation then null;
  end;
end $$;

insert into public.media (id, work_order_id, span_id, url) values
  ('00000000-0000-0000-0000-0000000ed1a1', '00000000-0000-0000-0000-00000000f0a1', null, 'x.jpg');
do $$ begin
  begin
    update public.work_orders set status = 'verified', closeout_check = 'pass',
      after_media_ids = '{00000000-0000-0000-0000-0000000ed1a1}'
      where id = '00000000-0000-0000-0000-00000000f0a1';
    raise exception 'verify with photo on wrong span should fail';
  exception when check_violation then null;
  end;
end $$;

-- Tenant isolation and roles --------------------------------------------------
set role authenticated;

-- A reviewer
set request.jwt.claim.sub = '00000000-0000-0000-0000-00000000aaa1';
do $$ begin
  assert (select count(*) from public.segments) = 1, 'A sees only its own segments';
  assert (select count(*) from public.utilities) = 1, 'A sees only its own utility';
end $$;
update public.findings set status = 'triaged' where id = '00000000-0000-0000-0000-0000000f1001';
do $$ begin
  assert (select status from public.findings where id = '00000000-0000-0000-0000-0000000f1001') = 'triaged',
         'reviewer can triage';
end $$;
-- reviewer cannot edit network (admin only): update silently matches 0 rows
update public.circuits set name = 'hacked' where id = '00000000-0000-0000-0000-0000000c0001';
do $$ begin
  assert (select name from public.circuits where id = '00000000-0000-0000-0000-0000000c0001') = 'A 345kV',
         'reviewer cannot edit circuits';
end $$;

-- A viewer: read only
set request.jwt.claim.sub = '00000000-0000-0000-0000-00000000aaa2';
update public.findings set status = 'dismissed', dismissed_reason = 'x'
  where id = '00000000-0000-0000-0000-0000000f1001';
do $$ begin
  assert (select status from public.findings where id = '00000000-0000-0000-0000-0000000f1001') = 'triaged',
         'viewer cannot change findings';
  begin
    insert into public.media (work_order_id, url) values ('00000000-0000-0000-0000-00000000f0a1', 'v.jpg');
    raise exception 'viewer insert into media should fail';
  exception when insufficient_privilege then null;
  end;
end $$;

-- Crew: may start its own job, may not reassign it
set request.jwt.claim.sub = '00000000-0000-0000-0000-00000000aaa3';
update public.work_orders set status = 'in_progress' where id = '00000000-0000-0000-0000-00000000f0a1';
do $$ begin
  assert (select status from public.work_orders where id = '00000000-0000-0000-0000-00000000f0a1') = 'in_progress',
         'crew can start its own work order';
  begin
    update public.work_orders set priority = 'P1' where id = '00000000-0000-0000-0000-00000000f0a1';
    raise exception 'crew priority change should fail';
  exception when insufficient_privilege then null;
  end;
  begin
    update public.work_orders set status = 'verified' where id = '00000000-0000-0000-0000-00000000f0a1';
    raise exception 'crew verify should fail';
  exception when insufficient_privilege or check_violation then null;
  end;
end $$;

-- B admin: sees nothing of A
set request.jwt.claim.sub = '00000000-0000-0000-0000-00000000bbb1';
do $$ begin
  assert (select count(*) from public.findings) = 0, 'B cannot see A findings';
  assert (select count(*) from public.work_orders) = 0, 'B cannot see A work orders';
  assert (select count(*) from public.segments) = 1, 'B sees its own segment';
end $$;

-- anon: nothing
reset role;
set role anon;
do $$ begin
  assert (select count(*) from public.segments) = 0, 'anon sees nothing';
end $$;
reset role;

-- Service role (agents) verifies with a matching after photo
set role service_role;
insert into public.media (id, work_order_id, span_id, url) values
  ('00000000-0000-0000-0000-0000000ed1a2', '00000000-0000-0000-0000-00000000f0a1',
   '00000000-0000-0000-0000-0000000005a1', 'after.jpg');
update public.work_orders set status = 'verified', closeout_check = 'pass',
  after_media_ids = '{00000000-0000-0000-0000-0000000ed1a2}'
  where id = '00000000-0000-0000-0000-00000000f0a1';
do $$ begin
  assert (select closed_at is not null from public.work_orders where id = '00000000-0000-0000-0000-00000000f0a1'),
         'verified work order gets closed_at';
end $$;
reset role;

select 'ALL DB TESTS PASSED' as result;
