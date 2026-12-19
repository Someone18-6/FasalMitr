import { useEffect, useState } from "react";

interface Hotspot {
  village: string;
  case_count: number;
  high_risk_count: number;
  pending_review_count: number;
  max_risk_score: number;
  avg_risk_score: number;
  lat: number | null;
  lon: number | null;
  top_crops: string[];
  scouting_priority: "urgent" | "moderate" | "low";
}

const PRIORITY_STYLE: Record<Hotspot["scouting_priority"], string> = {
  urgent: "bg-red-100 text-red-800 border-red-300",
  moderate: "bg-amber-100 text-amber-800 border-amber-300",
  low: "bg-emerald-100 text-emerald-800 border-emerald-300",
};

export default function HotspotMap() {
  const [hotspots, setHotspots] = useState<Hotspot[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/hotspots")
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((d) => setHotspots(d.hotspots ?? []))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="max-w-4xl mx-auto p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Village &amp; Plot Hotspot View</h1>
        <p className="text-sm text-gray-600">
          Prioritizes scouting based on multimodal risk scores, high-risk case counts, and pending expert reviews.
        </p>
      </div>

      {loading && <p className="text-sm text-gray-500">Loading hotspots…</p>}
      {error && <p className="text-sm text-red-600">Could not load hotspots: {error}</p>}

      {!loading && !error && hotspots.length === 0 && (
        <div className="rounded-lg border border-dashed p-8 text-center text-gray-500">
          No field reports logged yet. Run a leaf screen to populate scouting hotspots.
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        {hotspots.map((h) => (
          <div key={h.village} className="rounded-xl border bg-white p-4 shadow-sm space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="font-semibold text-lg">{h.village}</h2>
                <p className="text-xs text-gray-500">
                  Crops: {h.top_crops.join(", ")}
                </p>
              </div>
              <span
                className={`px-2.5 py-0.5 rounded-full text-xs font-medium border uppercase ${PRIORITY_STYLE[h.scouting_priority]}`}
              >
                {h.scouting_priority}
              </span>
            </div>

            <div className="grid grid-cols-3 gap-2 text-center text-sm">
              <div className="rounded-lg bg-gray-50 p-2">
                <div className="font-semibold">{h.case_count}</div>
                <div className="text-[11px] text-gray-500">Reports</div>
              </div>
              <div className="rounded-lg bg-gray-50 p-2">
                <div className="font-semibold text-red-700">{h.high_risk_count}</div>
                <div className="text-[11px] text-gray-500">High Risk</div>
              </div>
              <div className="rounded-lg bg-gray-50 p-2">
                <div className="font-semibold">{(h.max_risk_score * 100).toFixed(0)}%</div>
                <div className="text-[11px] text-gray-500">Peak Risk</div>
              </div>
            </div>

            <div className="w-full h-2 rounded-full bg-gray-100 overflow-hidden">
              <div
                className={`h-full ${
                  h.scouting_priority === "urgent"
                    ? "bg-red-500"
                    : h.scouting_priority === "moderate"
                    ? "bg-amber-500"
                    : "bg-emerald-500"
                }`}
                style={{ width: `${Math.min(100, Math.round(h.max_risk_score * 100))}%` }}
              />
            </div>

            <div className="flex justify-between text-xs text-gray-500">
              <span>Avg risk: {(h.avg_risk_score * 100).toFixed(0)}%</span>
              <span>Pending review: {h.pending_review_count}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}