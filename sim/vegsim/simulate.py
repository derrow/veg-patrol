"""Daily sweep simulator: trees grow, defects appear, docks fly due segments,
the Detection, Triage, Dispatch and Segment agents do their jobs, a simulated
HQ reviewer approves, crews work and close out with photos.

Output is one row dict per table in the design-doc data model.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone

from . import config as C
from .canopy import (
    SpanGeom,
    Tree,
    can_fall_in,
    clearance_ft,
    daily_growth_ft,
    height_for_clearance,
)
from .network import Circuit, uid
from .scoring import score_segment

UTC = timezone.utc
EASTERN = timezone(timedelta(hours=-5))  # Indiana (EST); exact DST is not modelled


def ts(d: date, hour: float) -> str:
    h = int(hour)
    m = int((hour - h) * 60)
    return datetime.combine(d, time(h, m), EASTERN).astimezone(UTC).isoformat().replace("+00:00", "Z")


@dataclass
class Defect:
    id: str
    category: str
    span_id: str
    structure_id: str | None
    lon: float
    lat: float
    severity: int
    fix: str
    crew_type: str
    onset: date
    fixed: bool = False


@dataclass
class World:
    circuits: list[Circuit]
    geoms: dict[str, SpanGeom]
    trees: list[Tree]
    span_extra: dict[str, dict]
    cfg: C.SimConfig
    rows: dict[str, list[dict]] = field(default_factory=dict)


class Simulator:
    def __init__(self, w: World):
        self.w = w
        self.cfg = w.cfg
        self.rng = random.Random(w.cfg.seed)
        self.circuit = {c.id: c for c in w.circuits}
        self.segments = {s.id: s for c in w.circuits for s in c.segments}
        self.spans = {sp.id: sp for c in w.circuits for sp in c.spans}
        self.structures = {st.id: st for c in w.circuits for st in c.structures}
        self.seg_of_span = {sp.id: sp.segment_id for sp in self.spans.values()}
        self.trees_by_span: dict[str, list[Tree]] = {}
        for t in w.trees:
            self.trees_by_span.setdefault(t.span_id, []).append(t)
        self.defects: list[Defect] = []
        # Mutable state
        self.seg_state = {
            sid: {
                "risk_score": 0.0,
                "risk_level": "low",
                "days_to_violation": None,
                "last_patrol_at": None,
                "next_patrol_due": self.cfg.start + timedelta(days=self.rng.randrange(0, C.CADENCE_DAYS["low"])),
            }
            for sid in self.segments
        }
        self.span_state = {sid: {"clearance_ft": None, "days_to_violation": None} for sid in self.spans}
        self.findings: dict[str, dict] = {}
        self.finding_key: dict[tuple, str] = {}
        self.wo: dict[str, dict] = {}
        self.patrols: list[dict] = []
        self.media: list[dict] = []
        self.actions: list[dict] = []
        self.crews = self._make_crews()
        self.crew_queue: dict[str, list[str]] = {c["id"]: [] for c in self.crews}
        self.crew_busy_until: dict[str, date] = {c["id"]: self.cfg.start for c in self.crews}
        self.measure_hist: dict[str, list[tuple[date, float]]] = {}
        self.history: list[dict] = []

    # ------------------------------------------------------------ setup
    def _make_crews(self):
        bases = ["Bloomington", "Ellettsville", "Bedford", "Martinsville", "Spencer", "Nashville IN", "Bloomfield"]
        crews = []
        spec = [("veg_trim", self.cfg.veg_trim_crews, "Trim"), ("tline", self.cfg.tline_crews, "T-line"),
                ("climbing", self.cfg.climbing_crews, "Climbing")]
        n = 0
        for typ, count, label in spec:
            for i in range(count):
                crews.append({
                    "id": uid("crew", typ, i),
                    "name": f"{label} crew {chr(65 + i)}",
                    "type": typ,
                    "base_location": bases[n % len(bases)],
                    "contractor": f"Contractor {1 + i % 2} (simulated)" if typ == "veg_trim" else "Utility T-line (simulated)",
                    "status": "available",
                })
                n += 1
        return crews

    def log(self, d: date, hour: float, agent: str, table: str, target: str, action: str, reason: str,
            confidence: float | None = None, human: str | None = None):
        self.actions.append({
            "id": uid("action", len(self.actions), table, target, action),
            "agent": agent,
            "target_table": table,
            "target_id": target,
            "action": action,
            "reason": reason,
            "confidence": None if confidence is None else round(confidence, 3),
            "human_decision": human,
            "at": ts(d, hour),
        })

    # ------------------------------------------------------------ world
    def grow(self, d: date):
        doy = d.timetuple().tm_yday
        for t in self.w.trees:
            if t.height_ft > 0:
                t.height_ft = min(t.mature_ft, t.height_ft + daily_growth_ft(t, doy))
        # Storm days lean or break a few trees near the line.
        storm_p = 0.06 if d.month in (4, 5, 6, 7, 8) else 0.025
        if self.rng.random() < storm_p:
            cands = [t for t in self.w.trees if not t.hazard and t.height_ft > 30]
            for t in self.rng.sample(cands, k=min(len(cands), self.rng.randint(1, 6))):
                if can_fall_in(self.w.geoms[t.span_id], t):
                    t.hazard = True

    def spawn_defects(self, d: date):
        for cat, (p, unit, sev, fix, crew) in C.DEFECT_HAZARDS.items():
            pool = list(self.structures.values()) if unit == "structure" else list(self.spans.values())
            n = sum(1 for _ in pool if self.rng.random() < p)
            for _ in range(n):
                obj = self.rng.choice(pool)
                if unit == "structure":
                    sp = next((s for s in self.spans.values() if s.structure_from_id == obj.id or s.structure_to_id == obj.id), None)
                    if sp is None:
                        continue
                    lon, lat, stid = obj.lon, obj.lat, obj.id
                else:
                    sp = obj
                    lon, lat, stid = (sp.a[0] + sp.b[0]) / 2, (sp.a[1] + sp.b[1]) / 2, None
                self.defects.append(Defect(uid("defect", cat, len(self.defects)), cat, sp.id, stid, lon, lat,
                                           self.rng.randint(*sev), fix, crew, d))

    # ------------------------------------------------------------ sweep
    def plan(self, d: date) -> list[list[str]]:
        due = [sid for sid, s in self.seg_state.items() if s["next_patrol_due"] <= d]
        due.sort(key=lambda sid: (-self.seg_state[sid]["risk_score"], self.seg_state[sid]["next_patrol_due"]))
        cap = self.cfg.miles_per_dock_day
        docks: list[list[str]] = [[] for _ in range(self.cfg.docks)]
        used = [0.0] * self.cfg.docks
        # Keep a circuit's segments on one dock where possible.
        by_circuit: dict[str, int] = {}
        for sid in due:
            seg = self.segments[sid]
            k = by_circuit.get(seg.circuit_id)
            if k is None or used[k] + seg.length_mi > cap:
                k = min(range(self.cfg.docks), key=lambda i: used[i])
            if used[k] + seg.length_mi > cap:
                continue  # over capacity: stays due, flown tomorrow
            docks[k].append(sid)
            used[k] += seg.length_mi
            by_circuit[seg.circuit_id] = k
        return docks

    def fly(self, d: date, last_day: bool):
        docks = self.plan(d)
        grounded = self.rng.random() < C.GROUNDED_P_BY_MONTH[d.month]
        for k, segs in enumerate(docks):
            if not segs:
                continue
            pid = uid("patrol", d.isoformat(), k)
            thermal_day = (d.toordinal() + k) % 14 == 0
            needs_lidar = any(self.seg_state[s]["risk_level"] in ("high", "critical") for s in segs) or d.weekday() == 1
            sensor = "thermal" if thermal_day else ("lidar" if needs_lidar else "rgb")
            row = {
                "id": pid,
                "drone_id": f"dock-{k + 1}",
                "pilot_id": f"rpic-{1 + k % 2}",
                "segment_ids": segs,
                "flown_at": ts(d, 7.5 + k * 0.5),
                "sensor": sensor,
                "coverage_pct": 0.0,
                "status": "failed",
            }
            self.patrols.append(row)
            if grounded:
                self.log(d, 6.0, "segment", "patrols", pid, "hold_flight", "Weather hold: wind, rain or low ceiling at launch time")
                continue
            if self.rng.random() < 0.03:
                row["coverage_pct"] = round(self.rng.uniform(5, 60), 1)
                self.log(d, 8.0, "segment", "patrols", pid, "request_refly", "Flight aborted (battery or link); segments re-planned for tomorrow")
                continue
            row["coverage_pct"] = round(self.rng.uniform(92, 100), 1)
            row["status"] = "flown" if last_day else "processed"
            for sid in segs:
                st = self.seg_state[sid]
                st["last_patrol_at"] = row["flown_at"]
                self.detect_segment(d, row, sid, sensor)

    def detect_segment(self, d: date, patrol: dict, sid: str, sensor: str):
        seg = self.segments[sid]
        kv = self.circuit[seg.circuit_id].voltage_kv
        action = C.ACTION_CLEARANCE_FT[kv]
        req = C.MVCD_FT[kv]
        sd = self.cfg.lidar_sd_ft if sensor == "lidar" else self.cfg.rgb_sd_ft
        for spid in seg.span_ids:
            g = self.w.geoms[spid]
            trees = self.trees_by_span.get(spid, [])
            worst, worst_cl = None, math.inf
            for t in trees:
                if t.height_ft <= 0:
                    continue
                cl = clearance_ft(g, t)
                if cl < worst_cl:
                    worst, worst_cl = t, cl
                if t.hazard and can_fall_in(g, t) and sensor != "thermal":
                    self._veg_finding(d, patrol, sid, spid, t, cl, "vegetation_fall_in", req, sensor, sd)
            if worst is not None and worst_cl < action + self.cfg.detection_margin_ft and sensor != "thermal":
                self._veg_finding(d, patrol, sid, spid, worst, worst_cl, "vegetation_encroachment", req, sensor, sd)
            elif worst is not None and trees and self.rng.random() < self.cfg.false_positive_rate * (0.5 if sensor == "lidar" else 1):
                self._false_positive(d, patrol, sid, spid, worst)
            # span roll-up from what was measured this pass
            if worst is not None:
                meas = max(0.0, worst_cl + self.rng.gauss(0, sd))
                self.span_state[spid]["clearance_ft"] = round(meas, 1)
                rate = max(worst.growth_ft_yr, 0.5)
                self.span_state[spid]["days_to_violation"] = max(0, int((meas - req) / rate * 365))
            for df in self.defects:
                if df.span_id != spid or df.fixed or df.onset > d:
                    continue
                p = 0.9 if (sensor == "thermal" and df.category == "insulator") else (0.25 if sensor == "thermal" else 0.7)
                if self.rng.random() < p:
                    self._defect_finding(d, patrol, sid, df, sensor)

    def _media(self, d, patrol, sid, spid, lon, lat, kinds, hour):
        ids = []
        for kind in kinds:
            mid = uid("media", patrol["id"], spid, kind, lon, lat)
            if any(m["id"] == mid for m in self.media[-20:]):
                ids.append(mid)
                continue
            ext = {"photo": "jpg", "lidar_tile": "laz", "video": "mp4", "thermal": "jpg"}[kind]
            self.media.append({
                "id": mid,
                "patrol_id": patrol["id"],
                "work_order_id": None,
                "segment_id": sid,
                "span_id": spid,
                "kind": "photo" if kind == "thermal" else kind,
                "url": f"sim://patrols/{patrol['id']}/{spid}/{mid[:8]}.{ext}",
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "captured_at": ts(d, hour),
                "heading": self.rng.randrange(0, 360),
            })
            ids.append(mid)
        return ids

    def _upsert(self, key, d, base: dict) -> dict:
        fid = self.finding_key.get(key)
        f = self.findings.get(fid) if fid else None
        if f and f["status"] not in ("resolved", "dismissed"):
            first = f["first_seen_at"]
            media = f["media_ids"]
            f.update({k: v for k, v in base.items() if k not in ("id", "first_seen_at", "status", "media_ids")})
            f["first_seen_at"] = first
            f["media_ids"] = media + [m for m in base["media_ids"] if m not in media]
            return f
        n = sum(1 for k in self.finding_key if k[:2] == key[:2])
        base["id"] = uid("finding", *key, n, d.isoformat())
        base["first_seen_at"] = base["detected_at"]
        base["status"] = "new"
        base["reviewed_by"] = None
        base["dismissed_reason"] = None
        self.findings[base["id"]] = base
        self.finding_key[key] = base["id"]
        base["_new"] = d
        base["_last_media"] = d
        return base

    def _veg_finding(self, d, patrol, sid, spid, t: Tree, true_cl, cat, req, sensor, sd):
        meas = max(0.0, true_cl + self.rng.gauss(0, sd))
        hist = self.measure_hist.setdefault(t.id, [])
        if sensor == "lidar":
            hist.append((d, meas))
        # Growth estimate: species prior from the crown signature, refined by the
        # LiDAR closing rate once two LiDAR passes are 45+ days apart. RGB range
        # is too noisy to difference.
        prior = max(0.5, t.growth_ft_yr * self.rng.uniform(0.8, 1.2))
        rate = prior
        if len(hist) >= 2 and (hist[-1][0] - hist[0][0]).days >= 45:
            days = (hist[-1][0] - hist[0][0]).days
            closing = (hist[0][1] - hist[-1][1]) / days * 365
            rate = 0.5 * prior + 0.5 * min(8.0, max(0.5, closing))
        margin = meas - req
        dtv = 0 if margin <= 0 else int(margin / rate * 365)
        conf = self.rng.uniform(0.86, 0.99) if sensor == "lidar" else self.rng.uniform(0.6, 0.92)
        g = self.w.geoms[spid]
        if cat == "vegetation_fall_in":
            sev = 4 if abs(t.d_ft) < g.offset_ft + t.height_ft * 0.8 else 3
            fix = "remove"
        else:
            action = C.ACTION_CLEARANCE_FT[g.kv]
            sev = 5 if margin <= 0 else 4 if meas < action * 0.5 or dtv <= 30 else 3 if meas < action else 2 if meas < action + 4 else 1
            fix = "remove" if (t.height_ft > g.conductor_elev(t.t) - t.ground_ft and abs(t.d_ft) < g.offset_ft + 5) else "trim"
        key = (cat, spid) if cat == "vegetation_encroachment" else (cat, t.id)
        prev = self.findings.get(self.finding_key.get(key, ""))
        if prev and prev["status"] not in ("resolved", "dismissed") and (d - prev["_last_media"]).days < 7 \
                and not (sensor == "lidar" and prev.get("_sensor") != "lidar"):
            media = []  # re-sighting within a week: measurement updates, no new frames kept
        else:
            media = self._media(d, patrol, sid, spid, t.lon, t.lat,
                                ["photo"] + (["lidar_tile"] if sensor == "lidar" else []), 8 + self.rng.random() * 4)
        base = {
            "segment_id": sid,
            "span_id": spid,
            "patrol_id": patrol["id"],
            "category": cat,
            "severity": sev,
            "clearance_ft": round(meas, 1),
            "required_clearance_ft": req,
            "growth_ft_per_yr": round(rate, 2),
            "days_to_violation": dtv,
            "suggested_fix": fix,
            "lat": round(t.lat, 6),
            "lon": round(t.lon, 6),
            "media_ids": media,
            "ai_confidence": round(conf, 3),
            "detected_at": ts(d, 13),
            "_tree": t.id,
            "_crew_type": "veg_trim",
        }
        f = self._upsert(key, d, base)
        f["_tree"] = t.id
        if media:
            f["_last_media"] = d
            f["_sensor"] = sensor

    def _false_positive(self, d, patrol, sid, spid, t: Tree):
        media = self._media(d, patrol, sid, spid, t.lon, t.lat, ["photo"], 9)
        req = self.w.geoms[spid]
        base = {
            "segment_id": sid, "span_id": spid, "patrol_id": patrol["id"], "category": "vegetation_encroachment",
            "severity": 3, "clearance_ft": round(self.rng.uniform(4, 9), 1),
            "required_clearance_ft": C.MVCD_FT[req.kv], "growth_ft_per_yr": 2.0, "days_to_violation": None,
            "suggested_fix": "trim", "lat": round(t.lat, 6), "lon": round(t.lon, 6), "media_ids": media,
            "ai_confidence": round(self.rng.uniform(0.32, 0.58), 3), "detected_at": ts(d, 13),
            "_false": True, "_crew_type": "veg_trim",
        }
        self._upsert(("fp", spid, d.isoformat()), d, base)

    def _defect_finding(self, d, patrol, sid, df: Defect, sensor):
        prev = self.findings.get(self.finding_key.get((df.category, df.id), ""))
        if prev and prev["status"] not in ("resolved", "dismissed") and (d - prev["_last_media"]).days < 7:
            media = []
        else:
            media = self._media(d, patrol, sid, df.span_id, df.lon, df.lat, ["photo"], 10)
        base = {
            "segment_id": sid, "span_id": df.span_id, "patrol_id": patrol["id"], "category": df.category,
            "severity": df.severity, "clearance_ft": None, "required_clearance_ft": None, "growth_ft_per_yr": None,
            "days_to_violation": None, "suggested_fix": df.fix, "lat": round(df.lat, 6), "lon": round(df.lon, 6),
            "media_ids": media, "ai_confidence": round(self.rng.uniform(0.7, 0.97), 3), "detected_at": ts(d, 13),
            "_defect": df.id, "_crew_type": df.crew_type,
        }
        f = self._upsert((df.category, df.id), d, base)
        if media:
            f["_last_media"] = d

    # ------------------------------------------------------------ agents
    def triage(self, d: date):
        open_by_seg: dict[str, list[dict]] = {}
        for f in self.findings.values():
            if f["status"] in ("resolved", "dismissed"):
                continue
            open_by_seg.setdefault(f["segment_id"], []).append(f)
            if f["status"] == "new":
                f["status"] = "triaged"
                pr = _priority(f)
                self.log(d, 14, "triage", "findings", f["id"], "triage_finding",
                         _reason(f) + f"; recommended {pr}", f["ai_confidence"])
        for sid, st in self.seg_state.items():
            kv = self.circuit[self.segments[sid].circuit_id].voltage_kv
            score, level, dtv = score_segment(open_by_seg.get(sid, []), kv)
            if level != st["risk_level"]:
                self.log(d, 14.5, "triage", "segments", sid, "rescore",
                         f"Risk {st['risk_level']} to {level} (score {score:.0f})", None)
            st.update(risk_score=score, risk_level=level, days_to_violation=dtv)
            # Segment agent: next sweep follows the cadence for the new level.
            cadence = timedelta(days=C.CADENCE_DAYS[level])
            if st["last_patrol_at"] and st["last_patrol_at"].startswith(d.isoformat()):
                st["next_patrol_due"] = d + cadence
            elif st["last_patrol_at"]:
                last = date.fromisoformat(st["last_patrol_at"][:10])
                st["next_patrol_due"] = min(st["next_patrol_due"], max(d + timedelta(days=1), last + cadence))

    def hq_review(self, d: date):
        lo, hi = self.cfg.hq_review_days
        for f in self.findings.values():
            if f["status"] != "triaged" or f["reviewed_by"]:
                continue
            wait = 0 if f["severity"] >= 5 else self.rng.randint(lo, hi)
            if (d - f["_new"]).days < wait:
                continue
            reviewer = f"hq-reviewer-{1 + int(f['id'][:8], 16) % 3}"
            if f.get("_false") or f["ai_confidence"] < 0.6:
                if f.get("_false"):
                    f["status"] = "dismissed"
                    f["dismissed_reason"] = self.rng.choice([
                        "Shadow on ROW floor, not a tree", "Distance misread on RGB-only frame",
                        "Already trimmed, imagery predates work", "Fence row brush, below wire zone"])
                    f["reviewed_by"] = reviewer
                    self.log(d, 15, "triage", "findings", f["id"], "flag_low_confidence",
                             f"Below confidence floor, needs human check; {reviewer} dismissed: {f['dismissed_reason']}", f["ai_confidence"], "rejected")
                else:
                    # Real but blurry: ask the Segment agent for a LiDAR re-fly.
                    self.seg_state[f["segment_id"]]["next_patrol_due"] = d + timedelta(days=1)
                    f["ai_confidence"] = max(f["ai_confidence"], 0.61)
                    self.log(d, 15, "segment", "findings", f["id"], "request_refly",
                             f"Low-confidence frame; re-fly with LiDAR tomorrow ({reviewer} agreed)", None, "approved")
                continue
            f["reviewed_by"] = reviewer
            self.log(d, 15.5, "triage", "findings", f["id"], "confirm", _reason(f) + f"; confirmed by {reviewer}",
                     f["ai_confidence"], "approved")

    def dispatch(self, d: date):
        groups: dict[tuple, list[dict]] = {}
        for f in self.findings.values():
            if f["status"] == "triaged" and f["reviewed_by"] and f["severity"] >= 3 and not f.get("_wo"):
                groups.setdefault((f["segment_id"], f["_crew_type"]), []).append(f)
        for (sid, ctype), fs in groups.items():
            pr = min(_priority(f) for f in fs)
            due_days = {"P1": 2, "P2": 10, "P3": 45, "P4": 90}[pr]
            crews = [c for c in self.crews if c["type"] == ctype] or self.crews
            crew = min(crews, key=lambda c: (len(self.crew_queue[c["id"]]), self.crew_busy_until[c["id"]]))
            wid = uid("work_order", sid, ctype, d.isoformat())
            before = [m for f in fs for m in f["media_ids"][-2:]]
            self.wo[wid] = {
                "id": wid,
                "finding_ids": [f["id"] for f in fs],
                "segment_ids": [sid],
                "crew_id": crew["id"],
                "priority": pr,
                "due_by": (d + timedelta(days=due_days)).isoformat(),
                "status": "draft",
                "created_by_agent": "dispatch",
                "approved_by": None,
                "before_media_ids": before,
                "after_media_ids": [],
                "closed_at": None,
                "closeout_check": None,
                "_created": d,
                "_start": None,
                "_end": None,
            }
            for f in fs:
                f["_wo"] = wid
            self.log(d, 16, "dispatch", "work_orders", wid, "draft_work_order",
                     f"{len(fs)} finding(s) on segment bundled for {crew['name']}, {pr}, due in {due_days} days", None, "pending")

    def work(self, d: date, last_day: bool):
        for wid, w in sorted(self.wo.items(), key=lambda kv: (kv[1]["priority"], kv[1]["_created"])):
            st = w["status"]
            if st == "draft":
                lag = 0 if w["priority"] == "P1" else 1
                if (d - w["_created"]).days >= lag and d.weekday() < 5 or w["priority"] == "P1":
                    approver = f"hq-supervisor-{1 + int(wid[:8], 16) % 2}"
                    w["status"] = "dispatched"
                    w["approved_by"] = approver
                    self.crew_queue[w["crew_id"]].append(wid)
                    for fid in w["finding_ids"]:
                        self.findings[fid]["status"] = "assigned"
                    for a in reversed(self.actions):
                        if a["target_id"] == wid and a["action"] == "draft_work_order":
                            a["human_decision"] = "approved"
                            break
                    self.log(d, 8.5, "dispatch", "work_orders", wid, "dispatch", f"Approved by {approver} and sent to crew", None,
                             "approved")
            elif st in ("dispatched", "rejected"):
                cid = w["crew_id"]
                q = self.crew_queue[cid]
                if q and q[0] == wid and self.crew_busy_until[cid] <= d and (d.weekday() < 5 or w["priority"] == "P1"):
                    dur = 1 + (len(w["finding_ids"]) - 1) // 3
                    if self.crews_by_id[cid]["type"] == "tline":
                        dur += 1
                    w["status"] = "in_progress"
                    w["_start"] = d
                    w["_end"] = d + timedelta(days=dur - 1)
                    self.crew_busy_until[cid] = d + timedelta(days=dur)
                    for fid in w["finding_ids"]:
                        self.findings[fid]["status"] = "in_progress"
            elif st == "in_progress" and w["_end"] <= d:
                w["status"] = "submitted"
                w["after_media_ids"] = self._after_photos(d, w)
            elif st == "submitted":
                ok = self.rng.random() >= self.cfg.closeout_fail_p
                w["closeout_check"] = "pass" if ok else "fail"
                if ok:
                    w["status"] = "verified"
                    w["closed_at"] = ts(d, 11)
                    self._apply_fix(d, w)
                    self.crew_queue[w["crew_id"]].remove(wid)
                    self.log(d, 11, "detection", "work_orders", wid, "closeout_check",
                             "After photos match span; clearance back above target", round(self.rng.uniform(0.88, 0.98), 3))
                else:
                    w["status"] = "rejected"
                    self.log(d, 11, "detection", "work_orders", wid, "closeout_check",
                             "After photos miss part of the span or clearance still short; returned to crew",
                             round(self.rng.uniform(0.7, 0.9), 3), "approved")
            if w["status"] in ("dispatched", "in_progress") and d.isoformat() > w["due_by"] and d.weekday() == 0:
                self.log(d, 9, "segment", "work_orders", wid, "nag_overdue", f"Work order past due ({w['due_by']})")
        busy = {w["crew_id"] for w in self.wo.values() if w["status"] == "in_progress"}
        for c in self.crews:
            c["status"] = "on_job" if c["id"] in busy else ("off" if d.weekday() >= 5 else "available")

    def _after_photos(self, d, w):
        ids = []
        for fid in w["finding_ids"]:
            f = self.findings[fid]
            mid = uid("media", "after", w["id"], fid, d.isoformat())
            self.media.append({
                "id": mid, "patrol_id": None, "work_order_id": w["id"], "segment_id": f["segment_id"],
                "span_id": f["span_id"], "kind": "photo", "url": f"sim://work_orders/{w['id']}/{mid[:8]}.jpg",
                "lat": f["lat"], "lon": f["lon"], "captured_at": ts(d, 15.5), "heading": self.rng.randrange(0, 360),
            })
            ids.append(mid)
        return ids

    def _apply_fix(self, d, w):
        for fid in w["finding_ids"]:
            f = self.findings[fid]
            f["status"] = "resolved"
            if f.get("_tree"):
                trees = self.trees_by_span.get(f["span_id"], [])
                g = self.w.geoms[f["span_id"]]
                target = C.TRIM_TARGET_FT[g.kv]
                for t in trees:
                    if t.id == f["_tree"] and f["suggested_fix"] == "remove":
                        t.height_ft = 0.0
                        t.hazard = False
                    elif clearance_ft(g, t) < target:
                        t.height_ft = height_for_clearance(g, t, target)
                    t.last_trim = d.isoformat()
                self.measure_hist.pop(f["_tree"], None)
            if f.get("_defect"):
                for df in self.defects:
                    if df.id == f["_defect"]:
                        df.fixed = True

    # ------------------------------------------------------------ run
    def run(self):
        self.crews_by_id = {c["id"]: c for c in self.crews}
        for i in range(self.cfg.days):
            d = self.cfg.start + timedelta(days=i)
            last = i == self.cfg.days - 1
            self.grow(d)
            self.spawn_defects(d)
            self.work(d, last)
            self.fly(d, last)
            self.triage(d)
            self.hq_review(d)
            self.dispatch(d)
            self.snapshot(d)
        end = self.cfg.start + timedelta(days=self.cfg.days)
        # Tomorrow's plan, so the dashboard shows planned flights.
        for k, segs in enumerate(self.plan(end)):
            if segs:
                self.patrols.append({
                    "id": uid("patrol", end.isoformat(), k), "drone_id": f"dock-{k + 1}", "pilot_id": f"rpic-{1 + k % 2}",
                    "segment_ids": segs, "flown_at": ts(end, 7.5 + k * 0.5), "sensor": "lidar", "coverage_pct": 0.0,
                    "status": "planned",
                })
        return self.export_rows()

    def snapshot(self, d: date):
        levels = {lv: 0 for lv in ("low", "medium", "high", "critical")}
        for st in self.seg_state.values():
            levels[st["risk_level"]] += 1
        open_f = [f for f in self.findings.values() if f["status"] not in ("resolved", "dismissed")]
        self.history.append({
            "date": d.isoformat(),
            "segments_by_risk": levels,
            "open_findings": len(open_f),
            "open_work_orders": sum(1 for w in self.wo.values() if w["status"] not in ("verified",)),
            "mean_tree_height_ft": round(sum(t.height_ft for t in self.w.trees) / max(1, len(self.w.trees)), 2),
            "flown_patrols": sum(1 for p in self.patrols if p["flown_at"].startswith(d.isoformat()) and p["status"] != "failed"),
        })

    def export_rows(self) -> dict[str, list[dict]]:
        rows: dict[str, list[dict]] = {}
        rows["circuits"] = [{
            "id": c.id, "name": c.name, "voltage_kv": c.voltage_kv,
            "owner_utility": self.cfg.owner_utility or c.owner_utility or "Pilot utility (simulated)",
            "segment_group_id": c.segment_group_id,
        } for c in self.w.circuits]
        rows["structures"] = [{
            "id": s.id, "circuit_id": s.circuit_id, "number": str(s.number), "type": s.type,
            "lat": round(s.lat, 6), "lon": round(s.lon, 6),
        } for c in self.w.circuits for s in c.structures]
        rows["segments"] = []
        for c in self.w.circuits:
            for s in c.segments:
                st = self.seg_state[s.id]
                terr = [self.w.span_extra[x]["terrain_ft"] for x in s.span_ids]
                relief = max(terr) - min(terr)
                rows["segments"].append({
                    "id": s.id, "circuit_id": c.id, "name": f"{c.name} seg {c.segments.index(s) + 1:02d}",
                    "structure_from": s.structure_from, "structure_to": s.structure_to,
                    "geometry": {"type": "LineString", "coordinates": [[round(x, 6), round(y, 6)] for x, y in s.coords]},
                    "length_mi": round(s.length_mi, 2), "row_width_ft": s.row_width_ft,
                    "terrain": "flat" if relief < 20 else "rolling" if relief < 80 else "hilly",
                    "risk_score": round(st["risk_score"]), "risk_level": st["risk_level"],
                    "days_to_violation": st["days_to_violation"], "last_patrol_at": st["last_patrol_at"],
                    "next_patrol_due": st["next_patrol_due"].isoformat(),
                })
        rows["spans"] = [{
            "id": sp.id, "segment_id": sp.segment_id, "structure_from_id": sp.structure_from_id,
            "structure_to_id": sp.structure_to_id, "length_ft": round(sp.length_ft),
            "clearance_ft": self.span_state[sp.id]["clearance_ft"],
            "days_to_violation": self.span_state[sp.id]["days_to_violation"],
        } for c in self.w.circuits for sp in c.spans]
        rows["patrols"] = self.patrols
        rows["media"] = self.media
        rows["findings"] = []
        for f in self.findings.values():
            r = {k: v for k, v in f.items() if not k.startswith("_")}
            r["reviewed_by"] = None  # auth.users uuid in the app; who reviewed is in agent_actions.reason
            r["est_cost_avoided_usd"] = cost_avoided(r, self.circuit[self.segments[r["segment_id"]].circuit_id].voltage_kv)
            rows["findings"].append(r)
        rows["crews"] = self.crews
        rows["work_orders"] = []
        for w in self.wo.values():
            r = {k: v for k, v in w.items() if not k.startswith("_")}
            r["notes"] = f"Approved by {w['approved_by']} (simulated)" if w["approved_by"] else None
            r["approved_by"] = None  # auth.users uuid in the app
            rows["work_orders"].append(r)
        rows["agent_actions"] = self.actions
        return rows


def cost_avoided(f: dict, kv: int) -> float | None:
    """Planning estimate of what acting on this finding saves the utility
    (outage, emergency call-out, equipment damage), by category and severity,
    scaled up for higher-voltage lines. Not sourced; tune with pilot data."""
    if f["status"] == "dismissed":
        return None
    base = {
        "vegetation_encroachment": {1: 500, 2: 2_000, 3: 9_000, 4: 30_000, 5: 85_000},
        "vegetation_fall_in": {3: 25_000, 4: 60_000, 5: 90_000},
        "insulator": 18_000, "hardware_damage": 12_000, "structure": 150_000,
        "conductor": 110_000, "row_access": 4_000, "other": 5_000,
    }[f["category"]]
    v = base.get(f["severity"], 5_000) if isinstance(base, dict) else base * (0.6 + 0.1 * f["severity"])
    scale = {69: 0.6, 115: 0.8, 138: 1.0, 161: 1.1, 230: 1.6, 345: 2.2, 500: 2.8, 765: 3.5}.get(kv, 1.0)
    return round(v * scale, -2)


def _priority(f: dict) -> str:
    return {5: "P1", 4: "P2", 3: "P3"}.get(f["severity"], "P4")


def _reason(f: dict) -> str:
    if f["category"] == "vegetation_encroachment":
        dtv = f["days_to_violation"]
        return (f"Tree {f['clearance_ft']} ft from conductor (min {f['required_clearance_ft']} ft), "
                f"growing ~{f['growth_ft_per_yr']} ft/yr" + (f", ~{dtv} days to violation" if dtv is not None else ""))
    if f["category"] == "vegetation_fall_in":
        return "Dead or leaning tree outside ROW tall enough to reach the line"
    return f"{f['category'].replace('_', ' ')} defect, severity {f['severity']}"
