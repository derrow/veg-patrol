import type { Database } from "./supabase/database.types";

type Tables = Database["public"]["Tables"];
export type Row<T extends keyof Tables> = Tables[T]["Row"];

export type Utility = Row<"utilities">;
export type Profile = Row<"profiles">;
export type Circuit = Row<"circuits">;
export type Structure = Row<"structures">;
export type Span = Row<"spans">;
export type Patrol = Row<"patrols">;
export type Crew = Row<"crews">;
export type WorkOrder = Row<"work_orders">;
export type Media = Row<"media">;
export type Finding = Row<"findings">;
export type AgentAction = Row<"agent_actions">;

/** GeoJSON LineString as PostgREST returns a PostGIS geometry column. */
export type LineString = { type: "LineString"; coordinates: [number, number][] };
export type Segment = Omit<Row<"segments">, "geometry"> & { geometry: LineString | null };

// Enumerations, kept in step with the CHECK constraints in supabase/migrations.
export const APP_ROLES = ["admin", "hq_reviewer", "dispatcher", "crew", "viewer"] as const;
export type AppRole = (typeof APP_ROLES)[number];

export const RISK_LEVELS = ["low", "medium", "high", "critical"] as const;
export type RiskLevel = (typeof RISK_LEVELS)[number];

export const FINDING_CATEGORIES = [
  "vegetation_encroachment",
  "vegetation_fall_in",
  "hardware_damage",
  "insulator",
  "conductor",
  "structure",
  "row_access",
  "other",
] as const;
export type FindingCategory = (typeof FINDING_CATEGORIES)[number];

export const FINDING_STATUSES = ["new", "triaged", "assigned", "in_progress", "resolved", "dismissed"] as const;
export type FindingStatus = (typeof FINDING_STATUSES)[number];

export const WORK_ORDER_STATUSES = [
  "draft",
  "approved",
  "dispatched",
  "in_progress",
  "submitted",
  "verified",
  "rejected",
] as const;
export type WorkOrderStatus = (typeof WORK_ORDER_STATUSES)[number];

export const CREW_TYPES = ["veg_trim", "tline", "climbing"] as const;
export type CrewType = (typeof CREW_TYPES)[number];

/** Risk bands from the design doc: 0-39 low, 40-64 medium, 65-84 high, 85-100 critical. */
export function riskLevelFor(score: number, insideMinClearance = false): RiskLevel {
  if (insideMinClearance || score >= 85) return "critical";
  if (score >= 65) return "high";
  if (score >= 40) return "medium";
  return "low";
}

export const RISK_COLORS: Record<RiskLevel, string> = {
  low: "#3f8f5a",
  medium: "#d4a72c",
  high: "#e0702b",
  critical: "#c93636",
};

/** Which crew type a finding category routes to. */
export function crewTypeFor(category: FindingCategory): CrewType {
  if (category === "vegetation_encroachment" || category === "vegetation_fall_in" || category === "row_access") {
    return "veg_trim";
  }
  if (category === "insulator" || category === "hardware_damage") return "climbing";
  return "tline";
}

export const CATEGORY_LABELS: Record<FindingCategory, string> = {
  vegetation_encroachment: "Vegetation encroachment",
  vegetation_fall_in: "Fall-in risk",
  hardware_damage: "Hardware damage",
  insulator: "Insulator",
  conductor: "Conductor",
  structure: "Structure",
  row_access: "ROW access",
  other: "Other",
};
