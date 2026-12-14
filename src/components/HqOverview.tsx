"use client";

import dynamic from "next/dynamic";
import { useMemo, useState } from "react";
import type { HqSnapshot } from "@/lib/data";
import { CATEGORY_LABELS, RISK_COLORS, type FindingCategory, type RiskLevel } from "@/lib/domain";

const RiskMap = dynamic(() => import("./RiskMap"), { ssr: false });

export default function HqOverview({ data }: { data: Omit<HqSnapshot, "user" | "source"> }) {
  const [selected, setSelected] = useState<string | null>(null);
  const segById = useMemo(() => new Map(data.segments.map((s) => [s.id, s])), [data.segments]);

  const queue = useMemo(
    () =>
      [...data.findings].sort((a, b) => {
        const sa = segById.get(a.segment_id)?.risk_score ?? 0;
        const sb = segById.get(b.segment_id)?.risk_score ?? 0;
        return sb - sa || b.severity - a.severity;
      }),
    [data.findings, segById],
  );
  const visible = selected ? queue.filter((f) => f.segment_id === selected) : queue;

  const counts = (["critical", "high", "medium", "low"] as RiskLevel[]).map((lvl) => ({
    lvl,
    n: data.segments.filter((s) => s.risk_level === lvl).length,
  }));
  const openWork = data.workOrders.filter((w) => w.status !== "verified" && w.status !== "rejected").length;

  return (
    <div className="flex flex-1 flex-col gap-4 p-4 lg:flex-row">
      <section className="flex min-h-[420px] flex-1 flex-col overflow-hidden rounded-lg border border-stone-200 bg-white">
        <div className="flex flex-wrap items-center gap-3 border-b border-stone-200 px-4 py-2 text-sm">
          <h2 className="font-semibold">Segment risk</h2>
          {counts.map(({ lvl, n }) => (
            <span key={lvl} className="flex items-center gap-1">
              <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: RISK_COLORS[lvl] }} />
              {n} {lvl}
            </span>
          ))}
          <span className="ml-auto text-stone-500">{openWork} open work orders</span>
        </div>
        <div className="relative flex-1">
          <RiskMap
            segments={data.segments}
            findings={data.findings}
            selectedSegmentId={selected}
            onSelectSegment={setSelected}
          />
        </div>
      </section>

      <section className="flex w-full flex-col overflow-hidden rounded-lg border border-stone-200 bg-white lg:w-[400px]">
        <div className="flex items-center border-b border-stone-200 px-4 py-2 text-sm">
          <h2 className="font-semibold">Findings queue</h2>
          {selected && (
            <button className="ml-auto text-stone-500 underline" onClick={() => setSelected(null)}>
              Show all segments
            </button>
          )}
        </div>
        <ol className="flex-1 divide-y divide-stone-100 overflow-y-auto text-sm">
          {visible.map((f) => {
            const seg = segById.get(f.segment_id);
            return (
              <li key={f.id}>
                <button
                  className="w-full px-4 py-2 text-left hover:bg-stone-50"
                  onClick={() => setSelected(f.segment_id)}
                >
                  <div className="flex items-center gap-2">
                    <span
                      className="inline-block h-2.5 w-2.5 rounded-full"
                      style={{ background: RISK_COLORS[(seg?.risk_level ?? "low") as RiskLevel] }}
                    />
                    <span className="font-medium">{CATEGORY_LABELS[f.category as FindingCategory] ?? f.category}</span>
                    <span className="text-stone-500">· {seg?.name ?? "segment"}</span>
                    <span className="ml-auto tabular-nums text-stone-500">sev {f.severity}</span>
                  </div>
                  <div className="mt-0.5 text-stone-500">
                    {f.clearance_ft !== null && f.required_clearance_ft !== null
                      ? `${f.clearance_ft} ft clearance (needs ${f.required_clearance_ft} ft)`
                      : (f.suggested_fix ?? "review")}
                    {f.days_to_violation !== null && ` · ${f.days_to_violation} days to violation`}
                    {f.ai_confidence !== null && ` · ${Math.round(f.ai_confidence * 100)}% conf.`}
                  </div>
                </button>
              </li>
            );
          })}
          {visible.length === 0 && <li className="px-4 py-6 text-stone-500">No open findings.</li>}
        </ol>
      </section>
    </div>
  );
}
