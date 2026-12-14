"""Seed trees along each span from the Meta 1 m canopy height map and USGS
3DEP terrain, and compute conductor clearance.

The canopy map gives a height per 1.2 m pixel. Local maxima become tree tops.
Each tree is placed relative to its span (position along it, t, and signed
lateral offset from centreline, d) so clearance can be recomputed cheaply as
the tree grows.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import numpy as np

from . import config as C
from .network import Circuit, Span, uid


@dataclass
class SpanGeom:
    span_id: str
    kv: int
    length_ft: float
    ground_a_ft: float
    ground_b_ft: float
    attach_ft: float
    sag_ft: float
    offset_ft: float

    def conductor_elev(self, t: float) -> float:
        base = (1 - t) * (self.ground_a_ft + self.attach_ft) + t * (self.ground_b_ft + self.attach_ft)
        return base - 4 * self.sag_ft * t * (1 - t)


@dataclass
class Tree:
    id: str
    span_id: str
    t: float
    d_ft: float
    ground_ft: float
    height_ft: float
    canopy_height_ft: float  # as mapped, before trim history
    species: str
    growth_ft_yr: float
    mature_ft: float
    hazard: bool = False  # dead, dying or leaning toward the line
    last_trim: str | None = None
    lon: float = 0.0
    lat: float = 0.0

    def crown_radius_ft(self) -> float:
        return min(0.18 * self.height_ft, 15.0)


def span_geom(sp: Span, ground_a_ft: float, ground_b_ft: float) -> SpanGeom:
    kv = sp.kv
    attach = C.ATTACH_HEIGHT_FT[kv]
    sag = max(0.0, min(0.03 * sp.length_ft, attach - C.MIN_GROUND_CLEARANCE_FT[kv] - 3))
    return SpanGeom(sp.id, kv, sp.length_ft, ground_a_ft, ground_b_ft, attach, sag, C.OUTER_PHASE_OFFSET_FT[kv])


def clearance_ft(g: SpanGeom, tree: Tree, height_ft: float | None = None) -> float:
    """Shortest gap from the tree crown to the nearest outer conductor.
    0 means contact or growth into the conductor."""
    h = tree.height_ft if height_ft is None else height_ft
    crown = min(0.18 * h, 15.0)
    horiz = abs(tree.d_ft) - g.offset_ft - crown
    vert = g.conductor_elev(tree.t) - (tree.ground_ft + h)
    if horiz <= 0 and vert <= 0:
        return 0.0
    if horiz <= 0:
        return vert
    if vert <= 0:
        return horiz
    return math.hypot(horiz, vert)


def can_fall_in(g: SpanGeom, tree: Tree) -> bool:
    dx = max(0.0, abs(tree.d_ft) - g.offset_ft)
    dz = g.conductor_elev(tree.t) - tree.ground_ft
    return tree.height_ft >= math.hypot(dx, max(dz, 0.0)) * 0.95


def height_for_clearance(g: SpanGeom, tree: Tree, target_ft: float) -> float:
    """Tallest height at which the tree still keeps target_ft clearance."""
    lo, hi = 0.0, max(tree.height_ft, 1.0)
    if clearance_ft(g, tree, hi) >= target_ft:
        return hi
    for _ in range(30):
        mid = (lo + hi) / 2
        if clearance_ft(g, tree, mid) >= target_ft:
            lo = mid
        else:
            hi = mid
    return lo


def pick_species(rng: random.Random) -> C.SpeciesGroup:
    r = rng.random()
    acc = 0.0
    for sg in C.SPECIES_GROUPS:
        acc += sg.share
        if r <= acc:
            return sg
    return C.SPECIES_GROUPS[-1]


# ---------------------------------------------------------------- raster I/O


class Rasters:
    """Windowed reads from the canopy and DEM COGs, cached per window."""

    def __init__(self, cache_dir):
        from . import sources

        self.sources = sources
        self.tiles = sources.chm_tiles(cache_dir)
        self._open = {}

    def _src(self, url):
        import rasterio

        if url not in self._open:
            self._open[url] = rasterio.open(url)
        return self._open[url]

    def chm_tile_for(self, lon, lat):
        import shapely

        p = shapely.Point(lon, lat)
        for tile, poly in self.tiles:
            if poly.contains(p):
                return tile
        return None

    def read_chm(self, bounds_ll, pad_m=0.0):
        """Return (array_m, transform, crs) for lon/lat bounds, from every
        canopy tile the bounds touch, mosaicked."""
        import shapely
        from pyproj import Transformer
        from rasterio.windows import from_bounds

        box = shapely.box(*bounds_ll)
        tiles = [t for t, poly in self.tiles if poly.intersects(box)]
        if not tiles:
            raise RuntimeError(f"no canopy tile covers {bounds_ll}")
        tr = Transformer.from_crs(4326, 3857, always_xy=True)
        x0, y0 = tr.transform(bounds_ll[0], bounds_ll[1])
        x1, y1 = tr.transform(bounds_ll[2], bounds_ll[3])
        x0, y0, x1, y1 = x0 - pad_m, y0 - pad_m, x1 + pad_m, y1 + pad_m
        out = None
        transform = None
        for t in tiles:
            src = self._src(self.sources.chm_url(t))
            win = from_bounds(x0, y0, x1, y1, src.transform).round_offsets().round_lengths()
            a = src.read(1, window=win, boundless=True, fill_value=0)
            if out is None:
                out, transform = a, src.window_transform(win)
            else:
                out = np.maximum(out, a)
        return out.astype(np.float32), transform

    def dem_ft(self, lons, lats):
        """Ground elevation (ft) at points, nearest 1/3 arc-second cell."""
        lons = np.asarray(lons)
        lats = np.asarray(lats)
        out = np.zeros(len(lons), dtype=np.float64)
        keys = {}
        for i, (x, y) in enumerate(zip(lons, lats)):
            keys.setdefault(self.sources.dem_url(x, y), []).append(i)
        for url, idx in keys.items():
            src = self._src(url)
            xs, ys = lons[idx], lats[idx]
            from rasterio.windows import from_bounds

            win = from_bounds(xs.min() - 0.001, ys.min() - 0.001, xs.max() + 0.001, ys.max() + 0.001, src.transform)
            win = win.round_offsets().round_lengths()
            a = src.read(1, window=win, boundless=True, fill_value=np.nan)
            wt = src.window_transform(win)
            inv = ~wt
            for j, (x, y) in zip(idx, zip(xs, ys)):
                c, r = inv * (x, y)
                r = min(max(int(r), 0), a.shape[0] - 1)
                c = min(max(int(c), 0), a.shape[1] - 1)
                out[j] = a[r, c]
        # DEM is metres.
        out = np.where(np.isfinite(out), out, np.nanmean(out) if np.isfinite(out).any() else 200.0)
        return out * C.FT_PER_M


# ----------------------------------------------------------------- seeding


def _local_xy(lon, lat, lon0, lat0):
    kx = 111320.0 * math.cos(math.radians(lat0))
    return (np.asarray(lon) - lon0) * kx, (np.asarray(lat) - lat0) * 110540.0


def seed_circuit(c: Circuit, rasters: Rasters, rng: random.Random, sim_start_year: int = 2026):
    """Return (span_geoms, trees, span_extra) for every span on a circuit."""
    from pyproj import Transformer
    from scipy.ndimage import maximum_filter

    to_ll = Transformer.from_crs(3857, 4326, always_xy=True)
    st_by_id = {s.id: s for s in c.structures}
    st_ground = rasters.dem_ft([s.lon for s in c.structures], [s.lat for s in c.structures])
    ground = {s.id: g for s, g in zip(c.structures, st_ground)}

    geoms: dict[str, SpanGeom] = {}
    trees: list[Tree] = []
    extra: dict[str, dict] = {}
    half_ft = C.ROW_WIDTH_FT[c.voltage_kv] / 2 + C.FALL_IN_BUFFER_FT
    half_m = half_ft / C.FT_PER_M
    for seg in c.segments:
        spans = [sp for sp in c.spans if sp.segment_id == seg.id]
        lons = [p[0] for p in seg.coords]
        lats = [p[1] for p in seg.coords]
        chm, tf = rasters.read_chm((min(lons), min(lats), max(lons), max(lats)), pad_m=half_m + 5)
        peaks = (chm == maximum_filter(chm, size=5)) & (chm >= 3)
        rows, cols = np.nonzero(peaks)
        xs, ys = tf * (cols + 0.5, rows + 0.5)
        plon, plat = to_ll.transform(np.asarray(xs), np.asarray(ys))
        hts = chm[rows, cols] * C.FT_PER_M
        lat0 = float(np.mean(lats))
        lon0 = float(np.mean(lons))
        px, py = _local_xy(plon, plat, lon0, lat0)
        best_d = np.full(len(px), np.inf)
        best_span = np.full(len(px), -1)
        best_t = np.zeros(len(px))
        best_sd = np.zeros(len(px))
        for k, sp in enumerate(spans):
            ax, ay = _local_xy(sp.a[0], sp.a[1], lon0, lat0)
            bx, by = _local_xy(sp.b[0], sp.b[1], lon0, lat0)
            vx, vy = float(bx - ax), float(by - ay)
            L2 = vx * vx + vy * vy or 1.0
            t = ((px - ax) * vx + (py - ay) * vy) / L2
            inside = (t >= 0) & (t <= 1)
            sd = ((px - ax) * vy - (py - ay) * vx) / math.sqrt(L2)  # signed lateral, m
            dist = np.where(inside, np.abs(sd), np.inf)
            better = dist < best_d
            best_d[better] = dist[better]
            best_span[better] = k
            best_t[better] = t[better]
            best_sd[better] = sd[better]
        keep = np.nonzero((best_span >= 0) & (best_d <= half_m))[0]
        if len(keep):
            tg = rasters.dem_ft(plon[keep], plat[keep])
        else:
            tg = []
        for sp in spans:
            a, b = st_by_id[sp.structure_from_id], st_by_id[sp.structure_to_id]
            geoms[sp.id] = span_geom(sp, ground[a.id], ground[b.id])
            # Trim history: Indiana utilities run roughly 4 to 6 year cycles.
            years = rng.uniform(0.2, 5.0)
            extra[sp.id] = {"years_since_trim": years, "terrain_ft": (ground[a.id] + ground[b.id]) / 2}
        for j, i in enumerate(keep):
            sp = spans[best_span[i]]
            g = geoms[sp.id]
            sg = pick_species(rng)
            tr = Tree(
                id=uid("tree", sp.id, round(float(plon[i]), 6), round(float(plat[i]), 6)),
                span_id=sp.id,
                t=float(best_t[i]),
                d_ft=float(best_sd[i] * C.FT_PER_M),
                ground_ft=float(tg[j]),
                height_ft=float(hts[i]),
                canopy_height_ft=float(hts[i]),
                species=sg.name,
                growth_ft_yr=rng.uniform(*sg.growth_ft_yr),
                mature_ft=rng.uniform(*sg.mature_ft),
                hazard=rng.random() < 0.004,
                lon=float(plon[i]),
                lat=float(plat[i]),
            )
            _apply_trim_history(g, tr, extra[sp.id]["years_since_trim"], sim_start_year)
            extra[sp.id]["canopy_trees"] = extra[sp.id].get("canopy_trees", 0) + 1
            # Keep only trees that can matter within a few years: close to the
            # wire zone, or tall enough to fall in. The rest are background.
            cl = clearance_ft(g, tr)
            if cl < C.ACTION_CLEARANCE_FT[g.kv] + 3 * tr.growth_ft_yr + 6 or (tr.hazard and can_fall_in(g, tr)):
                trees.append(tr)
    return geoms, trees, extra


def _apply_trim_history(g: SpanGeom, tr: Tree, years: float, year: int) -> None:
    """The canopy map shows trees as mapped; a utility has trimmed the ROW
    since. Cut anything inside the trim target back to the target at the
    last trim, then grow it forward to the simulation start."""
    target = C.TRIM_TARGET_FT[g.kv]
    if clearance_ft(g, tr) < target:
        cut = height_for_clearance(g, tr, target)
        tr.height_ft = cut
        tr.last_trim = f"{year - math.ceil(years)}"
        tr.height_ft = min(tr.mature_ft, cut + tr.growth_ft_yr * years)
    # Tall hazard trees outside the ROW stay as mapped.


def seasonal_weight(doy: int) -> float:
    """Share of a year's height growth on a given day of year. Indiana
    shoot growth runs mid-April to mid-August, peaking in late May/June."""
    if doy < 100 or doy > 240:
        return 0.0
    x = (doy - 155) / 30.0
    return math.exp(-0.5 * x * x)


_SW_TOTAL = sum(seasonal_weight(d) for d in range(1, 366))


def daily_growth_ft(tree: Tree, doy: int) -> float:
    slow = max(0.0, 1 - tree.height_ft / tree.mature_ft) ** 0.5
    return tree.growth_ft_yr * slow * seasonal_weight(doy) / _SW_TOTAL
