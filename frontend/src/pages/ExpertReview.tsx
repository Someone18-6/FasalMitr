import { useEffect, useState } from "react";

interface FollowUp {
  id: string;
  created_at: string;
  outcome: "improving" | "stable" | "worsening" | "resolved";
  notes: string;
}

interface RiskCase {
  id: string;
  created_at: string;
  village: string;
  plot_id: string;
  crop: string;
  growth_stage: string;
  risk_score: number;
  risk_level: "low" | "moderate" | "high";
  likely_stress_type: string;
  confidence: number;
  uncertainty_flag: boolean;
  status: string;
  expert_label?: string | null;
  expert_notes?: string | null;
  next_check_in?: string | null;
  follow_ups?: FollowUp[];
  assessment: {
    uncertainty_reasons: string[];
    primary_signals: string[];
    next_verification_steps: string[];
    ipm_actions: string[];
  };
}

const STATUS_STYLE: Record<string, string> = {
  pending_review: "bg-amber-100 text-amber-800",
  auto_logged: "bg-gray-100 text-gray-700",
  monitoring: "bg-blue-100 text-blue-800",
  confirmed: "bg-emerald-100 text-emerald-800",
  resolved: "bg-slate-200 text-slate-700",
};

const OUTCOME_STYLE: Record<string, string> = {
  improving: "bg-emerald-100 text-emerald-800",
  stable: "bg-blue-100 text-blue-800",
  worsening: "bg-red-100 text-red-800",
  resolved: "bg-slate-200 text-slate-800",
};

export default function ExpertReview() {
  const [cases, setCases] = useState<RiskCase[]>([]);
  const [loading, setLoading] = useState(true);
  const [labelDraft, setLabelDraft] = useState<Record<string, string>>({});
  const [notesDraft, setNotesDraft] = useState<Record<string, string>>({});
  const [statusDraft, setStatusDraft] = useState<Record<string, string>>({});
  const [checkInDraft, setCheckInDraft] = useState<Record<string, string>>({});
  const [fuOutcome, setFuOutcome] = useState<Record<string, string>>({});
  const [fuNotes, setFuNotes] = useState<Record<string, string>>({});
  const [fuCheckIn, setFuCheckIn] = useState<Record<string, string>>({});
  const [savingId, setSavingId] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    fetch("/api/cases")
      .then((r) => r.json())
      .then((d) => setCases(d.cases ?? []))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const submitReview = async (id: string) => {
    setSavingId(id);
    try {
      await fetch(`/api/cases/${id}/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          expert_label: labelDraft[id] || "verified_observation",
          expert_notes: notesDraft[id] || "",
          reviewed_by: "KVK Agronomist",
          status: statusDraft[id] || "confirmed",
          next_check_in: checkInDraft[id] || null,
        }),
      });
      load();
    } finally {
      setSavingId(null);
    }
  };

  const submitFollowUp = async (id: string) => {
    setSavingId(id);
    try {
      await fetch(`/api/cases/${id}/followup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          outcome: fuOutcome[id] || "monitoring",
          notes: fuNotes[id] || "",
          next_check_in: fuCheckIn[id] || null,
        }),
      });
      setFuNotes((p) => ({ ...p, [id]: "" }));
      setFuCheckIn((p) => ({ ...p, [id]: "" }));
      load();
    } finally {
      setSavingId(null);
    }
  };

  return (
    <div className="max-w-4xl mx-auto p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Agronomist Review & Follow-Up Queue</h1>
        <p className="text-sm text-gray-600">
          Human-in-the-loop confirmation, check-in scheduling, and follow-up monitoring for crop stress reports.
        </p>
      </div>

      {loading && <p className="text-sm text-gray-500">Loading cases…</p>}
      {!loading && cases.length === 0 && (
        <div className="rounded-lg border border-dashed p-8 text-center text-gray-500">
          No cases waiting for review.
        </div>
      )}

      <div className="space-y-4">
        {cases.map((c) => {
          const isReviewed = ["confirmed", "monitoring", "resolved"].includes(c.status);
          return (
            <div key={c.id} className="rounded-xl border bg-white p-5 shadow-sm space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="font-semibold">
                    {c.crop} · {c.growth_stage} ({c.plot_id})
                  </h2>
                  <p className="text-xs text-gray-500">
                    {c.village} · Case #{c.id}
                    {c.next_check_in ? ` · Next check-in: ${c.next_check_in}` : ""}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs font-medium">
                  <span className={`px-2 py-0.5 rounded-full ${STATUS_STYLE[c.status] ?? "bg-gray-100 text-gray-700"}`}>
                    {c.status.replace("_", " ")}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-gray-100">
                    Risk: {(c.risk_score * 100).toFixed(0)}% ({c.risk_level})
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-gray-100">
                    Stress: {c.likely_stress_type}
                  </span>
                  {c.uncertainty_flag && (
                    <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                      Uncertain
                    </span>
                  )}
                </div>
              </div>

              {c.assessment.uncertainty_reasons?.length > 0 && (
                <div className="rounded-lg bg-amber-50 p-3 text-xs text-amber-900">
                  <strong>Uncertainty:</strong> {c.assessment.uncertainty_reasons.join(" ")}
                </div>
              )}

              {c.assessment.primary_signals?.length > 0 && (
                <p className="text-xs text-gray-700">
                  <strong>Signals:</strong> {c.assessment.primary_signals.join(" ")}
                </p>
              )}

              {isReviewed ? (
                <div className="space-y-3">
                  <div className="rounded-lg bg-emerald-50 p-3 text-xs text-emerald-900 flex flex-wrap justify-between gap-2">
                    <div>
                      <strong>Confirmed label:</strong> {c.expert_label}
                      {c.expert_notes ? ` — ${c.expert_notes}` : ""}
                    </div>
                    {c.next_check_in && (
                      <span className="font-medium">Re-check: {c.next_check_in}</span>
                    )}
                  </div>

                  {c.follow_ups && c.follow_ups.length > 0 && (
                    <div className="rounded-lg bg-slate-50 p-3 space-y-1.5">
                      <p className="text-xs font-semibold text-slate-700">Follow-up History</p>
                      {c.follow_ups.map((fu) => (
                        <div key={fu.id} className="flex flex-wrap items-center gap-2 text-xs text-slate-700">
                          <span className={`px-2 py-0.5 rounded-full font-medium ${OUTCOME_STYLE[fu.outcome] ?? "bg-gray-100"}`}>
                            {fu.outcome}
                          </span>
                          <span className="text-slate-500">
                            {new Date(fu.created_at).toLocaleDateString()}
                          </span>
                          {fu.notes && <span>— {fu.notes}</span>}
                        </div>
                      ))}
                    </div>
                  )}

                  {c.status !== "resolved" && (
                    <div className="flex flex-col sm:flex-row gap-2 pt-1">
                      <select
                        className="border rounded-lg px-2.5 py-1.5 text-sm bg-white"
                        value={fuOutcome[c.id] ?? "improving"}
                        onChange={(e) => setFuOutcome((p) => ({ ...p, [c.id]: e.target.value }))}
                      >
                        <option value="improving">Improving</option>
                        <option value="stable">Stable</option>
                        <option value="worsening">Worsening</option>
                        <option value="resolved">Resolved</option>
                      </select>
                      <input
                        className="border rounded-lg px-3 py-1.5 text-sm flex-1"
                        placeholder="Follow-up observation (e.g. lesions drying after drainage)"
                        value={fuNotes[c.id] ?? ""}
                        onChange={(e) => setFuNotes((p) => ({ ...p, [c.id]: e.target.value }))}
                      />
                      <input
                        type="date"
                        className="border rounded-lg px-2.5 py-1.5 text-sm"
                        title="Next check-in date"
                        value={fuCheckIn[c.id] ?? ""}
                        onChange={(e) => setFuCheckIn((p) => ({ ...p, [c.id]: e.target.value }))}
                      />
                      <button
                        onClick={() => submitFollowUp(c.id)}
                        disabled={savingId === c.id}
                        className="rounded-lg bg-blue-700 text-white px-4 py-1.5 text-sm font-medium hover:bg-blue-800 disabled:opacity-50"
                      >
                        {savingId === c.id ? "Saving…" : "Log Follow-Up"}
                      </button>
                    </div>
                  )}
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-12 gap-2 pt-1">
                  <input
                    className="border rounded-lg px-3 py-1.5 text-sm sm:col-span-4"
                    placeholder="Confirmed label (e.g. rice_blast)"
                    value={labelDraft[c.id] ?? ""}
                    onChange={(e) => setLabelDraft((p) => ({ ...p, [c.id]: e.target.value }))}
                  />
                  <input
                    className="border rounded-lg px-3 py-1.5 text-sm sm:col-span-4"
                    placeholder="Agronomist notes / action"
                    value={notesDraft[c.id] ?? ""}
                    onChange={(e) => setNotesDraft((p) => ({ ...p, [c.id]: e.target.value }))}
                  />
                  <select
                    className="border rounded-lg px-2 py-1.5 text-sm bg-white sm:col-span-2"
                    value={statusDraft[c.id] ?? "monitoring"}
                    onChange={(e) => setStatusDraft((p) => ({ ...p, [c.id]: e.target.value }))}
                  >
                    <option value="monitoring">Monitoring</option>
                    <option value="confirmed">Confirmed</option>
                    <option value="resolved">Resolved</option>
                  </select>
                  <button
                    onClick={() => submitReview(c.id)}
                    disabled={savingId === c.id}
                    className="rounded-lg bg-emerald-700 text-white px-3 py-1.5 text-sm font-medium hover:bg-emerald-800 disabled:opacity-50 sm:col-span-2"
                  >
                    {savingId === c.id ? "Saving…" : "Save"}
                  </button>
                  <div className="sm:col-span-12 flex items-center gap-2 text-xs text-gray-600">
                    <label htmlFor={`checkin-${c.id}`}>Next check-in date (optional):</label>
                    <input
                      id={`checkin-${c.id}`}
                      type="date"
                      className="border rounded-lg px-2.5 py-1 text-xs"
                      value={checkInDraft[c.id] ?? ""}
                      onChange={(e) => setCheckInDraft((p) => ({ ...p, [c.id]: e.target.value }))}
                    />
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}