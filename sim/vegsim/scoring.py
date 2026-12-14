"""Segment risk score, per the design doc "Risk scoring" table.

score = (clearance up to 50 + fall-in up to 20 + defect severity up to 20)
        x confidence multiplier (0.5 to 1.0)
        + line criticality up to 10
        + a small count weight (2 per extra open finding, up to 10)
capped at 100.

Two overrides: any finding already inside minimum clearance is critical
regardless of score (design doc), and a tree under 30 days from violation is
at least high (added here: with clearance capped at 50 points, a pure
vegetation segment could otherwise never rank above medium).
"""

from __future__ import annotations

from . import config as C

CRITICALITY = {69: 3, 115: 4, 138: 5, 161: 6, 230: 7, 345: 9, 500: 10, 765: 10}


def level_for(score: float) -> str:
    if score >= 85:
        return "critical"
    if score >= 65:
        return "high"
    if score >= 40:
        return "medium"
    return "low"


def clearance_points(f: dict, kv: int) -> float:
    cl = f.get("clearance_ft")
    req = f.get("required_clearance_ft") or C.MVCD_FT[kv]
    if cl is None:
        return 0.0
    action = C.ACTION_CLEARANCE_FT[kv]
    proximity = min(1.0, max(0.0, (action - cl) / max(action - req, 0.1)))
    dtv = f.get("days_to_violation")
    urgency = 0.0 if dtv is None else min(1.0, max(0.0, 1 - dtv / 365))
    return 50 * max(proximity, urgency)


def score_segment(open_findings: list[dict], kv: int) -> tuple[float, str, int | None]:
    real = [f for f in open_findings if f["status"] != "dismissed"]
    crit = CRITICALITY.get(kv, 5)
    if not real:
        return float(crit), level_for(crit), None
    veg = [f for f in real if f["category"] == "vegetation_encroachment"]
    fall = [f for f in real if f["category"] == "vegetation_fall_in"]
    dfx = [f for f in real if not f["category"].startswith("vegetation")]
    c_clear = max((clearance_points(f, kv) for f in veg), default=0.0)
    c_fall = max((f["severity"] / 5 * 20 for f in fall), default=0.0)
    c_def = max((f["severity"] / 5 * 20 for f in dfx), default=0.0)
    worst = max(real, key=lambda f: f["severity"])
    conf = 0.5 + 0.5 * float(worst.get("ai_confidence") or 0.5)
    count = min(10, 2 * (len(real) - 1))
    score = min(100.0, (c_clear + c_fall + c_def) * conf + crit + count)
    dtvs = [f["days_to_violation"] for f in veg if f.get("days_to_violation") is not None]
    dtv = min(dtvs) if dtvs else None
    level = level_for(score)
    inside = any(
        f.get("clearance_ft") is not None and f["clearance_ft"] <= (f.get("required_clearance_ft") or 0) for f in veg
    )
    if inside:
        score, level = max(score, 85.0), "critical"
    elif dtv is not None and dtv <= 30 and level in ("low", "medium"):
        score, level = max(score, 65.0), "high"
    return round(score, 1), level, dtv
