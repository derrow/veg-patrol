"""Turn raw line geometry into circuits, structures, spans and segments.

Sources:
- OSM power=line ways (via Overture), whose vertices are usually the tower
  and pole nodes. Vertices that match an OSM power=tower/pole point become
  structures; long gaps get synthetic structures at the typical span length.
- Or a HIFLD-style GeoJSON (fields VOLTAGE, OWNER, ID), which has no
  structures, so all structures are synthetic.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import shapely
from pyproj import Geod
from shapely.geometry import LineString, MultiLineString, Point

from . import config as C

GEOD = Geod(ellps="WGS84")
NS = uuid.UUID("6f1c3c38-4b8e-4f7e-9a51-0b7c8a7f2e10")


def uid(*parts) -> str:
    return str(uuid.uuid5(NS, "/".join(str(p) for p in parts)))


def length_m(geom) -> float:
    return GEOD.geometry_length(geom)


@dataclass
class RawLine:
    geom: LineString
    kv: int
    operator: str | None
    name: str | None
    source_id: str


@dataclass
class Structure:
    id: str
    circuit_id: str
    number: int
    type: str
    lon: float
    lat: float
    osm_id: str | None = None


@dataclass
class Span:
    id: str
    segment_id: str | None
    circuit_id: str
    structure_from_id: str
    structure_to_id: str
    a: tuple[float, float]
    b: tuple[float, float]
    length_ft: float
    kv: int


@dataclass
class Segment:
    id: str
    circuit_id: str
    structure_from: str
    structure_to: str
    span_ids: list[str]
    coords: list[tuple[float, float]]
    length_mi: float
    row_width_ft: float
    terrain: str = "rolling"


@dataclass
class Circuit:
    id: str
    name: str
    voltage_kv: int
    owner_utility: str | None
    segment_group_id: str
    geom: LineString
    source: str
    structures: list[Structure] = field(default_factory=list)
    spans: list[Span] = field(default_factory=list)
    segments: list[Segment] = field(default_factory=list)


def _kv_from_tags(tags: dict) -> float | None:
    v = (tags.get("voltage") or "").replace(",", ";")
    vals = [int(x) for x in v.split(";") if x.strip().isdigit()]
    return max(vals) / 1000 if vals else None


def load_osm_lines(power_parquet: Path, region) -> tuple[list[RawLine], list[tuple[str, str, Point]]]:
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    t = pq.read_table(power_parquet)
    lines_t = t.filter(pc.field("class") == "power_line")
    pts_t = t.filter(pc.field("class").isin(["power_tower", "power_pole"]))
    lines: list[RawLine] = []
    for oid, tags, names, wkb in zip(
        lines_t["id"].to_pylist(),
        lines_t["source_tags"].to_pylist(),
        lines_t["names"].to_pylist(),
        lines_t["geometry"].to_pylist(),
    ):
        tags = dict(tags or [])
        kv = _kv_from_tags(tags)
        if not kv or kv < C.MIN_KV:
            continue
        g = shapely.from_wkb(wkb)
        if not region.intersects(g):
            continue
        name = (names or {}).get("primary") or tags.get("name") or tags.get("ref")
        lines.append(RawLine(g, C.kv_class(kv), tags.get("operator"), name, oid))
    pts = []
    for oid, cls, wkb in zip(pts_t["id"].to_pylist(), pts_t["class"].to_pylist(), pts_t["geometry"].to_pylist()):
        p = shapely.from_wkb(wkb)
        if region.intersects(p):
            pts.append((oid, cls, p))
    return lines, pts


def load_hifld_lines(geojson: Path, region) -> list[RawLine]:
    data = json.loads(Path(geojson).read_text())
    out = []
    for i, f in enumerate(data["features"]):
        p = {k.upper(): v for k, v in (f.get("properties") or {}).items()}
        kv = p.get("VOLTAGE")
        if kv is None or float(kv) < C.MIN_KV:
            continue
        g = shapely.geometry.shape(f["geometry"])
        if not region.intersects(g):
            continue
        out.append(RawLine(g, C.kv_class(float(kv)), p.get("OWNER"), p.get("SUB_1") and f"{p.get('SUB_1')} - {p.get('SUB_2')}", str(p.get("ID", i))))
    return out


def _parts(g) -> list[LineString]:
    if g.is_empty:
        return []
    if isinstance(g, LineString):
        return [g]
    if hasattr(g, "geoms"):
        out = []
        for x in g.geoms:
            out.extend(_parts(x))
        return out
    return []


def merge_circuits(lines: list[RawLine], clip, min_mi: float = 0.3, source: str = "osm") -> list[Circuit]:
    """Merge touching ways of the same voltage into continuous lines, clip to
    the area, and call each continuous piece a circuit."""
    circuits: list[Circuit] = []
    by_kv: dict[int, list[RawLine]] = {}
    for ln in lines:
        by_kv.setdefault(ln.kv, []).append(ln)
    for kv, group in sorted(by_kv.items()):
        merged = shapely.line_merge(MultiLineString([p for ln in group for p in _parts(ln.geom)]))
        tree = shapely.STRtree([ln.geom for ln in group])
        for piece in _parts(shapely.intersection(merged, clip)):
            if length_m(piece) / C.M_PER_MI < min_mi:
                continue
            # Pick name / operator from the source ways it overlaps most.
            idx = tree.query(piece, predicate="intersects")
            ops = [group[i].operator for i in idx if group[i].operator]
            names = [group[i].name for i in idx if group[i].name]
            n = len(circuits) + 1
            key = f"{kv}-{round(piece.coords[0][0], 5)}-{round(piece.coords[0][1], 5)}-{round(piece.coords[-1][0], 5)}"
            cid = uid("circuit", key)
            name = max(set(names), key=names.count) if names else f"{kv} kV line {n:04d}"
            circuits.append(
                Circuit(
                    id=cid,
                    name=name,
                    voltage_kv=kv,
                    owner_utility=max(set(ops), key=ops.count) if ops else None,
                    segment_group_id="",
                    geom=piece,
                    source=source,
                )
            )
    return circuits


def _interp(a, b, f):
    return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)


def build_structures(c: Circuit, towers=None, tower_tree=None, snap_m: float = 4.0) -> None:
    """Structures along a circuit: matched OSM tower/pole vertices, plus
    synthetic ones wherever the gap is far longer than a typical span."""
    coords = list(c.geom.coords)
    typical_m = C.TYPICAL_SPAN_FT[c.voltage_kv] / C.FT_PER_M
    keep: list[tuple[tuple[float, float], str, str | None]] = []
    for i, xy in enumerate(coords):
        kind, oid = None, None
        if tower_tree is not None:
            p = Point(xy)
            # ~4 m in degrees at Indiana latitude
            hits = tower_tree.query(p.buffer(snap_m / 85000.0))
            if len(hits):
                oid, cls, _ = towers[hits[0]]
                kind = "lattice_tower" if cls == "power_tower" else "pole"
        if kind or i in (0, len(coords) - 1):
            keep.append((xy, kind or "synthetic", oid))
        elif tower_tree is None:
            # HIFLD vertices are not structures; still keep sharp bends.
            pass
    # Make sure bends are honoured: if two kept points skip vertices, the
    # straight span would cut the corner, so keep bend vertices too.
    out: list[tuple[tuple[float, float], str, str | None]] = []
    vi = {xy: i for i, xy in enumerate(coords)}
    for k, item in enumerate(keep):
        if k:
            i0, i1 = vi[keep[k - 1][0]], vi[item[0]]
            for j in range(i0 + 1, i1):
                out.append((coords[j], "synthetic", None))
        out.append(item)
    # Split long gaps into typical spans.
    final: list[tuple[tuple[float, float], str, str | None]] = [out[0]]
    for item in out[1:]:
        a = final[-1][0]
        d = GEOD.inv(a[0], a[1], item[0][0], item[0][1])[2]
        n = int(d // (typical_m * 1.4))
        for s in range(1, n + 1):
            final.append((_interp(a, item[0], s / (n + 1)), "synthetic", None))
        final.append(item)
    # Drop near-duplicates (< 15 m apart).
    dedup = [final[0]]
    for item in final[1:]:
        a = dedup[-1][0]
        if GEOD.inv(a[0], a[1], item[0][0], item[0][1])[2] >= 15:
            dedup.append(item)
    c.structures = [
        Structure(uid("structure", c.id, i), c.id, i + 1, kind, xy[0], xy[1], oid)
        for i, (xy, kind, oid) in enumerate(dedup)
    ]


def build_spans_segments(c: Circuit) -> None:
    st = c.structures
    spans = []
    for a, b in zip(st, st[1:]):
        d = GEOD.inv(a.lon, a.lat, b.lon, b.lat)[2]
        spans.append(
            Span(uid("span", a.id, b.id), None, c.id, a.id, b.id, (a.lon, a.lat), (b.lon, b.lat), d * C.FT_PER_M, c.voltage_kv)
        )
    c.spans = spans
    target_ft = C.TARGET_SEGMENT_MI * 5280
    groups: list[list[Span]] = [[]]
    acc = 0.0
    for sp in spans:
        groups[-1].append(sp)
        acc += sp.length_ft
        if acc >= target_ft:
            groups.append([])
            acc = 0.0
    if not groups[-1]:
        groups.pop()
    # Fold a short tail into the previous segment.
    if len(groups) > 1 and sum(s.length_ft for s in groups[-1]) < target_ft * 0.35:
        groups[-2].extend(groups.pop())
    segs = []
    for g in groups:
        sid = uid("segment", g[0].structure_from_id, g[-1].structure_to_id)
        for sp in g:
            sp.segment_id = sid
        coords = [g[0].a] + [sp.b for sp in g]
        segs.append(
            Segment(
                sid,
                c.id,
                g[0].structure_from_id,
                g[-1].structure_to_id,
                [sp.id for sp in g],
                coords,
                sum(sp.length_ft for sp in g) / 5280,
                C.ROW_WIDTH_FT[c.voltage_kv],
            )
        )
    c.segments = segs


def build_network(lines: list[RawLine], clip, towers=None, source="osm") -> list[Circuit]:
    circuits = merge_circuits(lines, clip, source=source)
    tree = shapely.STRtree([p for _, _, p in towers]) if towers else None
    for c in circuits:
        build_structures(c, towers, tree)
        build_spans_segments(c)
    # Segment groups: one per voltage class within the area (a "district").
    for c in circuits:
        c.segment_group_id = uid("segment_group", source, c.voltage_kv)
    return [c for c in circuits if c.spans]


def summarize(circuits: list[Circuit]) -> dict:
    return {
        "circuits": len(circuits),
        "structures": sum(len(c.structures) for c in circuits),
        "spans": sum(len(c.spans) for c in circuits),
        "segments": sum(len(c.segments) for c in circuits),
        "line_miles": round(sum(s.length_mi for c in circuits for s in c.segments), 1),
        "by_kv_miles": {
            kv: round(sum(s.length_mi for c in circuits if c.voltage_kv == kv for s in c.segments), 1)
            for kv in sorted({c.voltage_kv for c in circuits})
        },
        "matched_structures_pct": round(
            100
            * np.mean([s.type != "synthetic" for c in circuits for s in c.structures] or [0]),
            1,
        ),
    }
