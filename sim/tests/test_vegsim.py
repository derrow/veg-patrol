"""Offline tests: geometry, scoring, and simulator invariants on a small
synthetic line (no network access needed)."""

import random
from datetime import date

import pytest
from shapely.geometry import LineString

from vegsim import config as C
from vegsim import network
from vegsim.canopy import Tree, can_fall_in, clearance_ft, height_for_clearance, span_geom
from vegsim.export import write_sql
from vegsim.scoring import score_segment
from vegsim.simulate import Simulator, World


def _circuit(kv=69, miles=3.0):
    lon0, lat0 = -86.5, 39.1
    dlon = miles * C.M_PER_MI / (111320 * 0.7760)
    raw = network.RawLine(LineString([(lon0, lat0), (lon0 + dlon, lat0 + 0.002)]), kv, None, None, "t")
    c = network.merge_circuits([raw], raw.geom.buffer(0.01), source="test")[0]
    network.build_structures(c)
    network.build_spans_segments(c)
    c.segment_group_id = network.uid("g")
    return c


def _tree(span_id, t=0.5, d=0.0, h=30.0, ground=700.0, rate=4.0):
    return Tree(id=network.uid("tree", span_id, t, d, h), span_id=span_id, t=t, d_ft=d, ground_ft=ground,
                height_ft=h, canopy_height_ft=h, species="fast", growth_ft_yr=rate, mature_ft=90, lon=-86.5, lat=39.1)


def test_network_structures_and_segments():
    c = _circuit()
    spans = c.spans
    assert len(c.structures) == len(spans) + 1
    # synthetic structures at roughly the typical span for 69 kV
    avg = sum(s.length_ft for s in spans) / len(spans)
    assert 0.6 * C.TYPICAL_SPAN_FT[69] < avg < 1.5 * C.TYPICAL_SPAN_FT[69]
    assert abs(sum(s.length_mi for s in c.segments) - 3.0) < 0.1
    assert all(sp.segment_id for sp in spans)


def test_clearance_geometry():
    c = _circuit()
    sp = c.spans[0]
    g = span_geom(sp, 700.0, 700.0)
    assert g.conductor_elev(0) == pytest.approx(700 + C.ATTACH_HEIGHT_FT[69])
    assert g.conductor_elev(0.5) < g.conductor_elev(0)  # sag
    under = _tree(sp.id, d=0, h=20)
    assert clearance_ft(g, under) == pytest.approx(g.conductor_elev(0.5) - 720, abs=0.01)
    contact = _tree(sp.id, d=0, h=80)
    assert clearance_ft(g, contact) == 0.0
    far = _tree(sp.id, d=200, h=30)
    assert clearance_ft(g, far) > 150
    h = height_for_clearance(g, under, 20)
    assert clearance_ft(g, under, h) == pytest.approx(20, abs=0.05)
    assert can_fall_in(g, _tree(sp.id, d=40, h=80))
    assert not can_fall_in(g, _tree(sp.id, d=120, h=60))


def test_scoring_overrides():
    base = dict(status="triaged", category="vegetation_encroachment", ai_confidence=0.95, severity=3,
                required_clearance_ft=1.1)
    s, lvl, _ = score_segment([], 69)
    assert lvl == "low"
    s, lvl, _ = score_segment([{**base, "clearance_ft": 0.5, "days_to_violation": 0, "severity": 5}], 69)
    assert lvl == "critical" and s >= 85
    s, lvl, _ = score_segment([{**base, "clearance_ft": 6, "days_to_violation": 20}], 69)
    assert lvl == "high"
    s, lvl, _ = score_segment([{**base, "clearance_ft": 14, "days_to_violation": 2000, "severity": 1}], 69)
    assert lvl == "low"


@pytest.fixture(scope="module")
def sim_rows():
    c = _circuit(kv=138, miles=4.0)
    rng = random.Random(3)
    geoms, trees, extra = {}, [], {}
    for sp in c.spans:
        geoms[sp.id] = span_geom(sp, 700.0, 705.0)
        extra[sp.id] = {"terrain_ft": 702.0}
        for k in range(6):
            trees.append(_tree(sp.id, t=rng.uniform(0.1, 0.9), d=rng.uniform(-60, 60), h=rng.uniform(25, 65),
                               rate=rng.uniform(1, 5)))
    cfg = C.SimConfig(start=date(2026, 5, 1), days=120, seed=5)
    sim = Simulator(World([c], geoms, trees, extra, cfg))
    return sim.run(), sim


def test_sim_produces_all_tables(sim_rows):
    rows, sim = sim_rows
    for t in ["circuits", "structures", "segments", "spans", "patrols", "media", "findings", "crews",
              "work_orders", "agent_actions"]:
        assert rows[t], t
    assert len(sim.history) == 120


def test_sim_invariants(sim_rows):
    rows, _ = sim_rows
    media = {m["id"]: m for m in rows["media"]}
    findings = {f["id"]: f for f in rows["findings"]}
    for f in rows["findings"]:
        assert f["status"] in ("new", "triaged", "assigned", "in_progress", "resolved", "dismissed")
        assert 1 <= f["severity"] <= 5
        assert f["first_seen_at"] <= f["detected_at"]
        if f["status"] == "dismissed":
            assert f["dismissed_reason"]
        assert all(m in media for m in f["media_ids"])
    # Dedupe rule: at most one open encroachment finding per span.
    open_keys = [(f["span_id"], f["category"]) for f in rows["findings"]
                 if f["status"] not in ("resolved", "dismissed") and f["category"] == "vegetation_encroachment"
                 and f["ai_confidence"] >= 0.6]
    assert len(open_keys) == len(set(open_keys))
    for w in rows["work_orders"]:
        if w["status"] == "verified":
            assert w["closeout_check"] == "pass"
            covered = {media[m]["span_id"] for m in w["after_media_ids"]}
            assert {findings[f]["span_id"] for f in w["finding_ids"]} <= covered
    for m in rows["media"]:
        assert 0 <= m["heading"] < 360 and m["kind"] in ("photo", "lidar_tile", "video")
        assert m["patrol_id"] or m["work_order_id"]
    for a in rows["agent_actions"]:
        assert a["agent"] in ("segment", "detection", "triage", "dispatch")
        assert a["human_decision"] in (None, "approved", "edited", "rejected", "pending")
    for p in rows["patrols"]:
        assert p["sensor"] in ("rgb", "lidar", "thermal")
        assert p["status"] in ("planned", "flown", "processed", "failed")


def test_growth_season(sim_rows):
    rows, sim = sim_rows
    # some vegetation work happened and trees were trimmed back
    assert any(f["category"] == "vegetation_encroachment" for f in rows["findings"])
    assert any(w["status"] == "verified" for w in rows["work_orders"])


def test_sql_export(sim_rows, tmp_path):
    rows, _ = sim_rows
    out = tmp_path / "seed.sql"
    write_sql(rows, out, "Test utility", "test", {rows["circuits"][0]["segment_group_id"]: "G"})
    sql = out.read_text()
    assert sql.startswith("-- Generated") and sql.rstrip().endswith("commit;")
    assert "np.float" not in sql
    assert "st_geomfromtext('LINESTRING(" in sql
    assert "update public.work_orders set status = 'verified'" in sql
