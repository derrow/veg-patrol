"""Fetch public source data: OSM power lines (via Overture Maps), the Indiana
boundary, Meta canopy height tiles and USGS 3DEP DEM tiles.

Everything is cached under the cache directory so a re-run is offline.
"""

from __future__ import annotations

import json
import math
import os
import urllib.request
from pathlib import Path

import shapely
from shapely import wkt

from . import config as C


def _gdal_env() -> None:
    # Remote COG reads through /vsicurl/ without listing the bucket.
    os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
    os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif")
    os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "3")
    os.environ.setdefault("GDAL_HTTP_RETRY_DELAY", "1")
    ca = Path.home() / ".ccr" / "ca-bundle.crt"
    if ca.exists():
        os.environ.setdefault("CURL_CA_BUNDLE", str(ca))


def _s3():
    import pyarrow.fs as pafs

    return pafs.S3FileSystem(anonymous=True, region="us-west-2")


def fetch_power(cache: Path, bbox=C.INDIANA_BBOX, release=C.OVERTURE_RELEASE) -> Path:
    """OSM power lines, towers and poles in bbox, from Overture base/infrastructure."""
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    import pyarrow.parquet as pq

    out = cache / f"power_{release}.parquet"
    if out.exists():
        return out
    cache.mkdir(parents=True, exist_ok=True)
    d = ds.dataset(
        f"{C.OVERTURE_BUCKET}/release/{release}/theme=base/type=infrastructure/",
        filesystem=_s3(),
        format="parquet",
    )
    xmin, ymin, xmax, ymax = bbox
    f = (
        (pc.field("bbox", "xmax") > xmin)
        & (pc.field("bbox", "xmin") < xmax)
        & (pc.field("bbox", "ymax") > ymin)
        & (pc.field("bbox", "ymin") < ymax)
        & (pc.field("subtype") == "power")
        & pc.field("class").isin(["power_line", "power_tower", "power_pole", "substation"])
    )
    tbl = d.to_table(filter=f, columns=["id", "class", "names", "source_tags", "geometry"])
    pq.write_table(tbl, out)
    return out


def fetch_indiana(cache: Path, release=C.OVERTURE_RELEASE) -> shapely.Geometry:
    import pyarrow.compute as pc
    import pyarrow.dataset as ds

    out = cache / "indiana.wkt"
    if not out.exists():
        cache.mkdir(parents=True, exist_ok=True)
        d = ds.dataset(
            f"{C.OVERTURE_BUCKET}/release/{release}/theme=divisions/type=division_area/",
            filesystem=_s3(),
            format="parquet",
        )
        t = d.to_table(
            filter=(pc.field("subtype") == "region") & (pc.field("region") == "US-IN"),
            columns=["geometry"],
        )
        g = shapely.unary_union(shapely.from_wkb(t["geometry"].to_pylist()))
        out.write_text(g.wkt)
    return wkt.loads(out.read_text())


def chm_tiles(cache: Path) -> list[tuple[str, shapely.Geometry]]:
    out = cache / "chm_tiles.geojson"
    if not out.exists():
        cache.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(f"{C.META_CHM_BASE}/tiles.geojson", out)
    feats = json.loads(out.read_text())["features"]
    return [(f["properties"]["tile"], shapely.geometry.shape(f["geometry"])) for f in feats]


def chm_url(tile: str) -> str:
    _gdal_env()
    return f"/vsicurl/{C.META_CHM_BASE}/chm/{tile}.tif"


def dem_url(lon: float, lat: float) -> str:
    _gdal_env()
    tile = f"n{math.ceil(lat):02d}w{math.ceil(-lon):03d}"
    return "/vsicurl/" + C.DEP_DEM_URL.format(tile=tile)
