"use client";

import "maplibre-gl/dist/maplibre-gl.css";
import * as maplibregl from "maplibre-gl";
import { useEffect, useRef } from "react";
import type { Finding, Segment } from "@/lib/domain";
import { RISK_COLORS } from "@/lib/domain";

const STYLE_URL = process.env.NEXT_PUBLIC_MAP_STYLE_URL ?? "https://tiles.openfreemap.org/styles/positron";

type Props = {
  segments: Segment[];
  findings: Finding[];
  selectedSegmentId?: string | null;
  onSelectSegment?: (id: string) => void;
};

/** Transmission segments colored by risk level, with open findings as points. */
export default function RiskMap({ segments, findings, selectedSegmentId, onSelectSegment }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const onSelect = useRef(onSelectSegment);
  useEffect(() => {
    onSelect.current = onSelectSegment;
  }, [onSelectSegment]);

  useEffect(() => {
    if (!container.current) return;
    const m = new maplibregl.Map({ container: container.current, style: STYLE_URL, center: [-86.15, 39.8], zoom: 7.3 });
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.current = m;

    m.on("load", () => {
      m.addSource("segments", { type: "geojson", data: segmentsGeoJson(segments), promoteId: "id" });
      m.addSource("findings", { type: "geojson", data: findingsGeoJson(findings) });
      m.addLayer({
        id: "segments-casing",
        type: "line",
        source: "segments",
        paint: {
          "line-color": "#111",
          "line-width": ["case", ["boolean", ["feature-state", "selected"], false], 9, 6],
          "line-opacity": 0.25,
        },
        layout: { "line-cap": "round" },
      });
      m.addLayer({
        id: "segments",
        type: "line",
        source: "segments",
        paint: {
          "line-color": [
            "match",
            ["get", "risk_level"],
            "critical", RISK_COLORS.critical,
            "high", RISK_COLORS.high,
            "medium", RISK_COLORS.medium,
            RISK_COLORS.low,
          ],
          "line-width": ["case", ["boolean", ["feature-state", "selected"], false], 6, 4],
        },
        layout: { "line-cap": "round" },
      });
      m.addLayer({
        id: "findings",
        type: "circle",
        source: "findings",
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["get", "severity"], 1, 3, 5, 7],
          "circle-color": "#fff",
          "circle-stroke-color": "#222",
          "circle-stroke-width": 1.5,
        },
      });
      m.on("click", "segments", (e: maplibregl.MapLayerMouseEvent) => {
        const id = e.features?.[0]?.properties?.id;
        if (typeof id === "string") onSelect.current?.(id);
      });
      m.on("mouseenter", "segments", () => (m.getCanvas().style.cursor = "pointer"));
      m.on("mouseleave", "segments", () => (m.getCanvas().style.cursor = ""));
    });

    return () => {
      m.remove();
      map.current = null;
    };
    // Data changes are pushed into the sources below; the map is created once.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    const apply = () => {
      (m.getSource("segments") as maplibregl.GeoJSONSource | undefined)?.setData(segmentsGeoJson(segments));
      (m.getSource("findings") as maplibregl.GeoJSONSource | undefined)?.setData(findingsGeoJson(findings));
    };
    if (m.isStyleLoaded()) apply();
    else m.once("load", apply);
  }, [segments, findings]);

  useEffect(() => {
    const m = map.current;
    if (!m || !m.getSource("segments")) return;
    m.removeFeatureState({ source: "segments" });
    if (selectedSegmentId) m.setFeatureState({ source: "segments", id: selectedSegmentId }, { selected: true });
  }, [selectedSegmentId]);

  return <div ref={container} className="h-full w-full" aria-label="Segment risk map" role="region" />;
}

function segmentsGeoJson(segments: Segment[]): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: segments
      .filter((s) => s.geometry)
      .map((s) => ({
        type: "Feature",
        geometry: s.geometry!,
        properties: { id: s.id, name: s.name, risk_score: s.risk_score, risk_level: s.risk_level },
      })),
  };
}

function findingsGeoJson(findings: Finding[]): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: findings
      .filter((f) => f.lat !== null && f.lon !== null)
      .map((f) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [f.lon!, f.lat!] },
        properties: { id: f.id, category: f.category, severity: f.severity },
      })),
  };
}
