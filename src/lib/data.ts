import "server-only";
import { buildDemoDataset, type DemoDataset } from "./demo-data";
import type { Segment } from "./domain";
import { createClient } from "./supabase/server";

export type HqSnapshot = DemoDataset & {
  source: "demo" | "supabase";
  user: { email: string | null; role: string | null } | null;
};

/**
 * Everything the veg HQ overview needs. Reads Supabase as the signed-in user
 * (RLS scopes it to their utility). Falls back to the demo dataset when
 * Supabase is not configured or nobody is signed in.
 */
export async function getHqSnapshot(): Promise<HqSnapshot> {
  const supabase = await createClient();
  if (!supabase) return { ...buildDemoDataset(), source: "demo", user: null };

  const { data: auth } = await supabase.auth.getUser();
  if (!auth.user) return { ...buildDemoDataset(), source: "demo", user: null };

  const [profile, circuits, segments, findings, crews, workOrders] = await Promise.all([
    supabase.from("profiles").select("role").eq("id", auth.user.id).maybeSingle(),
    supabase.from("circuits").select("*").order("name"),
    supabase.from("segments").select("*").order("risk_score", { ascending: false }).limit(2000),
    supabase
      .from("findings")
      .select("*")
      .not("status", "in", "(resolved,dismissed)")
      .order("severity", { ascending: false })
      .limit(2000),
    supabase.from("crews").select("*").order("name"),
    supabase.from("work_orders").select("*").neq("status", "verified").order("due_by"),
  ]);

  for (const r of [circuits, segments, findings, crews, workOrders]) {
    if (r.error) throw new Error(`Supabase query failed: ${r.error.message}`);
  }

  return {
    source: "supabase",
    user: { email: auth.user.email ?? null, role: profile.data?.role ?? null },
    circuits: circuits.data ?? [],
    segments: (segments.data ?? []) as unknown as Segment[],
    findings: findings.data ?? [],
    crews: crews.data ?? [],
    workOrders: workOrders.data ?? [],
  };
}
