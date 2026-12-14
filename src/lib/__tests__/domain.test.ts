import { describe, expect, it } from "vitest";
import { buildDemoDataset } from "../demo-data";
import { FINDING_CATEGORIES, crewTypeFor, riskLevelFor } from "../domain";

describe("riskLevelFor", () => {
  it("uses the design doc bands", () => {
    expect(riskLevelFor(0)).toBe("low");
    expect(riskLevelFor(39)).toBe("low");
    expect(riskLevelFor(40)).toBe("medium");
    expect(riskLevelFor(64)).toBe("medium");
    expect(riskLevelFor(65)).toBe("high");
    expect(riskLevelFor(84)).toBe("high");
    expect(riskLevelFor(85)).toBe("critical");
  });
  it("is critical inside minimum clearance regardless of score", () => {
    expect(riskLevelFor(10, true)).toBe("critical");
  });
});

describe("crewTypeFor", () => {
  it("routes vegetation to tree crews and hardware to line crews", () => {
    expect(crewTypeFor("vegetation_encroachment")).toBe("veg_trim");
    expect(crewTypeFor("insulator")).toBe("climbing");
    expect(crewTypeFor("conductor")).toBe("tline");
  });
});

describe("demo dataset", () => {
  const d = buildDemoDataset();
  it("is deterministic", () => {
    expect(buildDemoDataset()).toEqual(d);
  });
  it("respects schema enums and references", () => {
    const segIds = new Set(d.segments.map((s) => s.id));
    for (const s of d.segments) {
      expect(s.risk_level).toBe(riskLevelFor(s.risk_score));
      expect(s.geometry?.coordinates.length).toBeGreaterThan(1);
    }
    for (const f of d.findings) {
      expect(segIds.has(f.segment_id)).toBe(true);
      expect(FINDING_CATEGORIES).toContain(f.category);
      expect(f.severity).toBeGreaterThanOrEqual(1);
      expect(f.severity).toBeLessThanOrEqual(5);
    }
    expect(d.findings.length).toBeGreaterThan(5);
  });
});
