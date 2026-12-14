"""Engineering and simulation constants.

Every number here is a planning assumption for simulated data, not a utility
standard, unless a source is named. Tune them against a pilot utility's real
standards and history once there is data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

FT_PER_M = 3.28084
M_PER_MI = 1609.344

# Overture Maps release that carries OpenStreetMap power infrastructure and
# admin boundaries as GeoParquet on a public S3 bucket.
OVERTURE_RELEASE = "2026-11-18.0"
OVERTURE_BUCKET = "overturemaps-us-west-2"

# Meta / WRI global 1 m canopy height map (CC BY 4.0), EPSG:3857 COG tiles.
META_CHM_BASE = "https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float"
# USGS 3DEP 1/3 arc-second DEM (public domain), 1x1 degree COG tiles.
DEP_DEM_URL = (
    "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/"
    "{tile}/USGS_13_{tile}.tif"
)

INDIANA_BBOX = (-88.10, 37.77, -84.78, 41.77)

# Default pilot area: Monroe County around Bloomington, Duke Energy Indiana
# territory with heavy hardwood canopy (Hoosier National Forest to the south).
DEFAULT_PILOT_BBOX = (-86.66, 39.05, -86.40, 39.25)

MIN_KV = 69

# Nominal voltage classes the model knows about. A line's OSM voltage is
# snapped to the nearest class at or above it.
KV_CLASSES = (69, 115, 138, 161, 230, 345, 500, 765)

# NERC FAC-003-5 Table 2 MVCD (ft), "over 500 ft to 1000 ft" altitude column,
# which covers most of Indiana. 69-161 kV lines are usually not FAC-003 covered;
# the values still give a floor for the clearance check.
MVCD_FT = {69: 1.1, 115: 1.9, 138: 2.3, 161: 2.7, 230: 4.1, 345: 5.3, 500: 7.1, 765: 11.7}

# Utility "action" clearance: when a tree is closer than this to the outer
# conductor a trim is warranted. Planning assumption (MVCD plus buffer).
ACTION_CLEARANCE_FT = {69: 10, 115: 12, 138: 12, 161: 13, 230: 15, 345: 18, 500: 20, 765: 25}
# Post-trim clearance target the crew cuts back to.
TRIM_TARGET_FT = {69: 20, 115: 22, 138: 22, 161: 24, 230: 27, 345: 30, 500: 35, 765: 40}

# Typical structure geometry by voltage (planning values for H-frame / lattice).
ATTACH_HEIGHT_FT = {69: 55, 115: 65, 138: 75, 161: 80, 230: 95, 345: 115, 500: 130, 765: 140}
OUTER_PHASE_OFFSET_FT = {69: 8, 115: 11, 138: 12, 161: 14, 230: 16, 345: 22, 500: 32, 765: 45}
ROW_WIDTH_FT = {69: 60, 115: 75, 138: 100, 161: 100, 230: 125, 345: 150, 500: 175, 765: 200}
TYPICAL_SPAN_FT = {69: 400, 115: 600, 138: 750, 161: 800, 230: 900, 345: 1100, 500: 1200, 765: 1300}
MIN_GROUND_CLEARANCE_FT = {69: 22, 115: 24, 138: 25, 161: 26, 230: 28, 345: 30, 500: 35, 765: 45}

# How far past the ROW edge to look for fall-in trees.
FALL_IN_BUFFER_FT = 60

TARGET_SEGMENT_MI = 1.0

# Indiana species groups. Height growth in ft/yr for a healthy, unsuppressed
# tree under a powerline, and typical mature height. Shares are rough
# proportions of re-growth stems seen on Indiana ROW edges.
@dataclass(frozen=True)
class SpeciesGroup:
    name: str
    examples: str
    growth_ft_yr: tuple[float, float]
    mature_ft: tuple[float, float]
    share: float


SPECIES_GROUPS = (
    SpeciesGroup("fast", "silver maple, cottonwood, box elder, sycamore, black locust", (3.0, 6.0), (70, 100), 0.30),
    SpeciesGroup("medium", "red maple, tulip poplar, sweetgum, hackberry, ash", (1.8, 3.0), (60, 100), 0.45),
    SpeciesGroup("slow", "white/red oak, hickory, beech, black walnut", (0.8, 1.6), (60, 90), 0.25),
)

# Patrol cadence by risk level, in days (design doc "Plan the sweep").
CADENCE_DAYS = {"critical": 1, "high": 3, "medium": 7, "low": 14}

# Chance a sweep day is grounded (wind, rain, low ceiling) by month, Indiana.
GROUNDED_P_BY_MONTH = {1: 0.40, 2: 0.38, 3: 0.35, 4: 0.33, 5: 0.28, 6: 0.22,
                       7: 0.20, 8: 0.20, 9: 0.20, 10: 0.25, 11: 0.33, 12: 0.40}

# Daily non-vegetation defect hazards per structure (or per span for
# conductor / row_access). Planning values sized so a 50-100 mile pilot sees
# a handful of defects a month.
DEFECT_HAZARDS = {
    # category: (per-day probability, unit, typical severity range, fix, crew type)
    "insulator": (1 / 9000, "structure", (2, 4), "repair", "tline"),
    "hardware_damage": (1 / 7000, "structure", (1, 4), "repair", "climbing"),
    "structure": (1 / 30000, "structure", (3, 5), "repair", "tline"),
    "conductor": (1 / 25000, "span", (3, 5), "repair", "tline"),
    "row_access": (1 / 12000, "span", (1, 3), "mow", "veg_trim"),
}


@dataclass
class SimConfig:
    start: date = date(2026, 6, 1)
    days: int = 197  # through 2026-12-14
    seed: int = 7
    docks: int = 4
    miles_per_dock_day: float = 18.0
    veg_trim_crews: int = 2
    tline_crews: int = 1
    climbing_crews: int = 1
    owner_utility: str | None = None  # falls back to OSM operator tag
    lidar_sd_ft: float = 0.6
    rgb_sd_ft: float = 3.0
    false_positive_rate: float = 0.003  # per span patrolled with canopy nearby
    detection_margin_ft: float = 8.0  # detect trees within action + margin
    hq_review_days: tuple[int, int] = (0, 2)
    closeout_fail_p: float = 0.08
    extra: dict = field(default_factory=dict)


def kv_class(kv: float) -> int:
    for c in KV_CLASSES:
        if kv <= c + 1e-6:
            return c
    return KV_CLASSES[-1]
