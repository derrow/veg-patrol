"""Command line: python -m vegsim <command>

  lines     Import Indiana transmission lines (69 kV+) to out/indiana_lines.geojson
  run       Build the pilot network, seed trees, simulate daily sweeps, write
            out/pilot/*.json, *.geojson and out/seed.sql
"""

from __future__ import annotations

import argparse
import hashlib
import pickle
import json
import random
import time
from datetime import date
from pathlib import Path

import shapely

from . import config as C
from . import export, network, sources

DEFAULT_CACHE = Path.home() / ".cache" / "vegsim"
DEFAULT_OUT = Path(__file__).resolve().parent.parent / "out"


def _load_lines(args, region):
    if args.hifld:
        return network.load_hifld_lines(Path(args.hifld), region), None, "hifld"
    lines, towers = network.load_osm_lines(sources.fetch_power(args.cache), region)
    return lines, towers, "osm"


def cmd_lines(args):
    indiana = sources.fetch_indiana(args.cache)
    lines, towers, src = _load_lines(args, indiana)
    circuits = network.merge_circuits(lines, indiana, source=src)
    feats = [{
        "type": "Feature",
        "geometry": shapely.geometry.mapping(shapely.simplify(c.geom, 0.00005)),
        "properties": {"id": c.id, "name": c.name, "voltage_kv": c.voltage_kv, "owner_utility": c.owner_utility,
                       "length_mi": round(network.length_m(c.geom) / C.M_PER_MI, 2)},
    } for c in circuits]
    args.out.mkdir(parents=True, exist_ok=True)
    out = args.out / "indiana_lines.geojson"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")))
    by_kv = {}
    for f in feats:
        by_kv[f["properties"]["voltage_kv"]] = by_kv.get(f["properties"]["voltage_kv"], 0) + f["properties"]["length_mi"]
    print(json.dumps({"circuits": len(feats), "miles_by_kv": {k: round(v) for k, v in sorted(by_kv.items())},
                      "out": str(out)}, indent=1))


def cmd_run(args):
    from .canopy import Rasters, seed_circuit
    from .simulate import Simulator, World

    t0 = time.time()
    bbox = tuple(args.bbox) if args.bbox else C.DEFAULT_PILOT_BBOX
    area = shapely.box(*bbox).intersection(sources.fetch_indiana(args.cache))
    lines, towers, src = _load_lines(args, area)
    circuits = network.build_network(lines, area, towers, source=src)
    for i, c in enumerate(circuits, 1):
        if " kV line " in c.name:
            c.name = f"{args.area_name} {c.voltage_kv} kV-{i:02d}"
    summary = network.summarize(circuits)
    print("network", json.dumps(summary))
    key = hashlib.sha1(json.dumps([bbox, args.seed, args.start.year, src, summary]).encode()).hexdigest()[:12]
    seeded = args.cache / f"seeded_{key}.pkl"
    if seeded.exists():
        geoms, trees, extra = pickle.loads(seeded.read_bytes())
    else:
        rng = random.Random(args.seed)
        rasters = Rasters(args.cache)
        geoms, trees, extra = {}, [], {}
        for c in circuits:
            g, t, e = seed_circuit(c, rasters, rng, sim_start_year=args.start.year)
            geoms.update(g)
            trees.extend(t)
            extra.update(e)
        seeded.write_bytes(pickle.dumps((geoms, trees, extra)))
    print(f"seeded {len(trees)} trees near the wire zone, "
          f"{sum(e.get('canopy_trees', 0) for e in extra.values())} canopy trees in corridors ({time.time() - t0:.0f}s)")
    cfg = C.SimConfig(start=args.start, days=args.days, seed=args.seed, docks=args.docks,
                      owner_utility=args.owner)
    sim = Simulator(World(circuits, geoms, trees, extra, cfg))
    rows = sim.run()
    pilot = args.out / "pilot"
    export.write_json(rows, pilot)
    (pilot / "risk_history.json").write_text(json.dumps(sim.history, indent=1))
    export.write_geojson(rows, pilot)
    groups = {c.segment_group_id: f"{args.area_name} {c.voltage_kv} kV" for c in circuits}
    export.write_sql(rows, args.out / "seed.sql", args.utility_name, args.slug, groups)
    stats = {t: len(r) for t, r in rows.items()}
    stats["risk_levels"] = {lv: sum(1 for s in rows["segments"] if s["risk_level"] == lv)
                            for lv in ("low", "medium", "high", "critical")}
    stats["findings_by_category"] = {}
    for f in rows["findings"]:
        stats["findings_by_category"][f["category"]] = stats["findings_by_category"].get(f["category"], 0) + 1
    stats["findings_by_status"] = {}
    for f in rows["findings"]:
        stats["findings_by_status"][f["status"]] = stats["findings_by_status"].get(f["status"], 0) + 1
    stats["work_orders_by_status"] = {}
    for w in rows["work_orders"]:
        stats["work_orders_by_status"][w["status"]] = stats["work_orders_by_status"].get(w["status"], 0) + 1
    stats["network"] = summary
    stats["config"] = {"bbox": bbox, "start": args.start.isoformat(), "days": args.days, "seed": args.seed}
    (args.out / "summary.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1))
    print(f"done in {time.time() - t0:.0f}s -> {args.out}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="vegsim")
    p.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--hifld", help="Use a HIFLD transmission lines GeoJSON instead of OSM")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("lines")
    r = sub.add_parser("run")
    r.add_argument("--bbox", type=float, nargs=4, metavar=("W", "S", "E", "N"))
    r.add_argument("--area-name", default="Monroe")
    r.add_argument("--start", type=date.fromisoformat, default=date(2026, 6, 1))
    r.add_argument("--days", type=int, default=197)
    r.add_argument("--seed", type=int, default=7)
    r.add_argument("--docks", type=int, default=4)
    r.add_argument("--owner", default=None, help="owner_utility for every circuit")
    r.add_argument("--utility-name", default="Indiana pilot (simulated)")
    r.add_argument("--slug", default="sim-indiana")
    args = p.parse_args(argv)
    {"lines": cmd_lines, "run": cmd_run}[args.cmd](args)


if __name__ == "__main__":
    main()
