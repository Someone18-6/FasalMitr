import { useEffect, useState } from "react";
import type { LanguageCode } from "../lang";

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

const UI: Record<
  LanguageCode,
  {
    title: string;
    subtitle: string;
    loading: string;
    empty: string;
    caseLabel: string;
    nextCheckIn: string;
    reCheck: string;
    risk: string;
    stress: string;
    uncertain: string;
    uncertainty: string;
    signals: string;
    confirmedLabel: string;
    followUpHistory: string;
    labelPlaceholder: string;
    notesPlaceholder: string;
    fuNotesPlaceholder: string;
    save: string;
    saving: string;
    logFollowUp: string;
    nextCheckInOptional: string;
    status: Record<string, string>;
    outcome: Record<"improving" | "stable" | "worsening" | "resolved", string>;
  }
> = {
  en: {
    title: "Agronomist Review & Follow-Up Queue",
    subtitle: "Human-in-the-loop confirmation, check-in scheduling, and follow-up monitoring for crop stress reports.",
    loading: "Loading cases…",
    empty: "No cases waiting for review.",
    caseLabel: "Case",
    nextCheckIn: "Next check-in",
    reCheck: "Re-check",
    risk: "Risk",
    stress: "Stress",
    uncertain: "Uncertain",
    uncertainty: "Uncertainty:",
    signals: "Signals:",
    confirmedLabel: "Confirmed label:",
    followUpHistory: "Follow-up History",
    labelPlaceholder: "Confirmed label (e.g. rice_blast)",
    notesPlaceholder: "Agronomist notes / action",
    fuNotesPlaceholder: "Follow-up observation (e.g. lesions drying after drainage)",
    save: "Save",
    saving: "Saving…",
    logFollowUp: "Log Follow-Up",
    nextCheckInOptional: "Next check-in date (optional):",
    status: { pending_review: "pending review", auto_logged: "auto logged", monitoring: "monitoring", confirmed: "confirmed", resolved: "resolved" },
    outcome: { improving: "Improving", stable: "Stable", worsening: "Worsening", resolved: "Resolved" },
  },
  hi: {
    title: "कृषि विशेषज्ञ समीक्षा एवं फॉलो-अप",
    subtitle: "फसल तनाव रिपोर्टों की पुष्टि, अगली जाँच की तिथि और निगरानी के लिए।",
    loading: "मामले लोड हो रहे हैं…",
    empty: "समीक्षा के लिए कोई मामला लंबित नहीं है।",
    caseLabel: "केस",
    nextCheckIn: "अगली जाँच",
    reCheck: "पुनः जाँच",
    risk: "जोखिम",
    stress: "तनाव",
    uncertain: "अनिश्चित",
    uncertainty: "अनिश्चितता:",
    signals: "संकेत:",
    confirmedLabel: "पुष्ट लेबल:",
    followUpHistory: "फॉलो-अप इतिहास",
    labelPlaceholder: "पुष्ट लेबल (जैसे rice_blast)",
    notesPlaceholder: "विशेषज्ञ टिप्पणी / सुझाव",
    fuNotesPlaceholder: "फॉलो-अप अवलोकन (जैसे जल निकासी के बाद धब्बे सूख रहे हैं)",
    save: "सहेजें",
    saving: "सहेज रहा है…",
    logFollowUp: "फॉलो-अप दर्ज करें",
    nextCheckInOptional: "अगली जाँच की तारीख (वैकल्पिक):",
    status: { pending_review: "समीक्षा लंबित", auto_logged: "स्वतः दर्ज", monitoring: "निगरानी में", confirmed: "पुष्ट", resolved: "सुलझा हुआ" },
    outcome: { improving: "सुधार हो रहा है", stable: "स्थिर", worsening: "बिगड़ रहा है", resolved: "सुलझा हुआ" },
  },
  te: {
    title: "వ్యవసాయ నిపుణుల సమీక్ష & ఫాలో-అప్",
    subtitle: "పంట ఒత్తిడి నివేదికల నిర్ధారణ, తదుపరి తనిఖీ తేదీ మరియు ఫాలో-అప్ పర్యవేక్షణ.",
    loading: "కేసులు లోడ్ అవుతున్నాయి…",
    empty: "సమీక్ష కోసం ఏ కేసులూ లేవు.",
    caseLabel: "కేసు",
    nextCheckIn: "తదుపరి తనిఖీ",
    reCheck: "మళ్లీ తనిఖీ",
    risk: "ప్రమాదం",
    stress: "ఒత్తిడి",
    uncertain: "అనిశ్చితం",
    uncertainty: "అనిశ్చితి:",
    signals: "సంకేతాలు:",
    confirmedLabel: "నిర్ధారించిన లేబుల్:",
    followUpHistory: "ఫాలో-అప్ చరిత్ర",
    labelPlaceholder: "నిర్ధారించిన లేబుల్ (ఉదా: rice_blast)",
    notesPlaceholder: "నిపుణుల గమనికలు / చర్య",
    fuNotesPlaceholder: "ఫాలో-అప్ పరిశీలన (ఉదా: నీరు తొలగించిన తర్వాత మచ్చలు తగ్గుతున్నాయి)",
    save: "సేవ్",
    saving: "సేవ్ అవుతోంది…",
    logFollowUp: "ఫాలో-అప్ నమోదు",
    nextCheckInOptional: "తదుపరి తనిఖీ తేదీ (ఐచ్ఛికం):",
    status: { pending_review: "సమీక్ష పెండింగ్", auto_logged: "ఆటో నమోదు", monitoring: "పర్యవేక్షణలో", confirmed: "నిర్ధారించబడింది", resolved: "పరిష్కారమైంది" },
    outcome: { improving: "మెరుగుపడుతోంది", stable: "స్థిరంగా ఉంది", worsening: "పెరుగుతోంది", resolved: "పరిష్కారమైంది" },
  },
  ta: {
    title: "வேளாண் நிபுணர் மதிப்பாய்வு & பின்தொடர்தல்",
    subtitle: "பயிர் அழுத்த அறிக்கைகளை உறுதிப்படுத்துதல், அடுத்த சோதனை தேதி மற்றும் பின்தொடர்தல்.",
    loading: "வழக்குகள் ஏற்றப்படுகின்றன…",
    empty: "மதிப்பாய்விற்காக வழக்குகள் எதுவும் இல்லை.",
    caseLabel: "வழக்கு",
    nextCheckIn: "அடுத்த சோதனை",
    reCheck: "மீண்டும் சோதனை",
    risk: "அபாயம்",
    stress: "அழுத்தம்",
    uncertain: "நிச்சயமற்றது",
    uncertainty: "நிச்சயமற்ற தன்மை:",
    signals: "அறிகுறிகள்:",
    confirmedLabel: "உறுதிப்படுத்தப்பட்ட பெயர்:",
    followUpHistory: "பின்தொடர்தல் வரலாறு",
    labelPlaceholder: "உறுதிப்படுத்தப்பட்ட பெயர் (எ.கா. rice_blast)",
    notesPlaceholder: "நிபுணர் குறிப்புகள் / நடவடிக்கை",
    fuNotesPlaceholder: "பின்தொடர்தல் குறிப்பு",
    save: "சேமி",
    saving: "சேமிக்கிறது…",
    logFollowUp: "பின்தொடர்தல் பதிவு",
    nextCheckInOptional: "அடுத்த சோதனை தேதி (விருப்பத்திற்குரியது):",
    status: { pending_review: "மதிப்பாய்வு நிலுவை", auto_logged: "தானாகப் பதிவு", monitoring: "கண்காணிப்பில்", confirmed: "உறுதிசெய்யப்பட்டது", resolved: "தீர்க்கப்பட்டது" },
    outcome: { improving: "முன்னேற்றம்", stable: "நிலையானது", worsening: "மோசமடைகிறது", resolved: "தீர்க்கப்பட்டது" },
  },
  kn: {
    title: "ಕೃಷಿ ತಜ್ಞರ ವಿಮರ್ಶೆ ಮತ್ತು ಫಾಲೋ-ಅಪ್",
    subtitle: "ಬೆಳೆ ಒತ್ತಡ ವರದಿಗಳ ದೃಢೀಕರಣ, ಮುಂದಿನ ಪರಿಶೀಲನೆ ದಿನಾಂಕ ಮತ್ತು ಫಾಲೋ-ಅಪ್ ಮೇಲ್ವಿಚಾರಣೆ.",
    loading: "ಪ್ರಕರಣಗಳು ಲೋಡ್ ಆಗುತ್ತಿವೆ…",
    empty: "ವಿಮರ್ಶೆಗಾಗಿ ಯಾವುದೇ ಪ್ರಕರಣಗಳಿಲ್ಲ.",
    caseLabel: "ಪ್ರಕರಣ",
    nextCheckIn: "ಮುಂದಿನ ಪರಿಶೀಲನೆ",
    reCheck: "ಮರು ಪರಿಶೀಲನೆ",
    risk: "ಅಪಾಯ",
    stress: "ಒತ್ತಡ",
    uncertain: "ಅನಿಶ್ಚಿತ",
    uncertainty: "ಅನಿಶ್ಚಿತತೆ:",
    signals: "ಸೂಚನೆಗಳು:",
    confirmedLabel: "ದೃಢೀಕೃತ ಲೇಬಲ್:",
    followUpHistory: "ಫಾಲೋ-ಅಪ್ ಇತಿಹಾಸ",
    labelPlaceholder: "ದೃಢೀಕೃತ ಲೇಬಲ್ (ಉದಾ: rice_blast)",
    notesPlaceholder: "ತಜ್ಞರ ಟಿಪ್ಪಣಿ / ಕ್ರಮ",
    fuNotesPlaceholder: "ಫಾಲೋ-ಅಪ್ ವೀಕ್ಷಣೆ",
    save: "ಉಳಿಸಿ",
    saving: "ಉಳಿಸಲಾಗುತ್ತಿದೆ…",
    logFollowUp: "ಫಾಲೋ-ಅಪ್ ದಾಖಲಿಸಿ",
    nextCheckInOptional: "ಮುಂದಿನ ಪರಿಶೀಲನೆ ದಿನಾಂಕ (ಐಚ್ಛಿಕ):",
    status: { pending_review: "ವಿಮರ್ಶೆ ಬಾಕಿ", auto_logged: "ಸ್ವಯಂ ದಾಖಲು", monitoring: "ಮೇಲ್ವಿಚಾರಣೆ", confirmed: "ದೃಢೀಕೃತ", resolved: "ಪರಿಹಾರವಾಗಿದೆ" },
    outcome: { improving: "ಸುಧಾರಿಸುತ್ತಿದೆ", stable: "ಸ್ಥಿರ", worsening: "ಹದಗೆಡುತ್ತಿದೆ", resolved: "ಪರಿಹಾರವಾಗಿದೆ" },
  },
  ml: {
    title: "കാർഷിക വിദഗ്ധ അവലോകനവും ഫോളോ-അപ്പും",
    subtitle: "വിള സമ്മർദ്ദ റിപ്പോർട്ടുകളുടെ സ്ഥിരീകരണം, അടുത്ത പരിശോധനാ തീയതി, ഫോളോ-അപ്പ് നിരീക്ഷണം.",
    loading: "കേസുകൾ ലോഡ് ചെയ്യുന്നു…",
    empty: "അവലോകനത്തിനായി കേസുകളൊന്നുമില്ല.",
    caseLabel: "കേസ്",
    nextCheckIn: "അടുത്ത പരിശോധന",
    reCheck: "വീണ്ടും പരിശോധന",
    risk: "അപകടസാധ്യത",
    stress: "സമ്മർദ്ദം",
    uncertain: "അനിശ്ചിതം",
    uncertainty: "അനിശ്ചിതത്വം:",
    signals: "സൂചനകൾ:",
    confirmedLabel: "സ്ഥിരീകരിച്ച ലേബൽ:",
    followUpHistory: "ഫോളോ-അപ്പ് ചരിത്രം",
    labelPlaceholder: "സ്ഥിരീകരിച്ച ലേബൽ (ഉദാ: rice_blast)",
    notesPlaceholder: "വിദഗ്ധ കുറിപ്പുകൾ / നടപടി",
    fuNotesPlaceholder: "ഫോളോ-അപ്പ് നിരീക്ഷണം",
    save: "സേവ്",
    saving: "സേവ് ചെയ്യുന്നു…",
    logFollowUp: "ഫോളോ-അപ്പ് രേഖപ്പെടുത്തുക",
    nextCheckInOptional: "അടുത്ത പരിശോധനാ തീയതി (ഐച്ഛികം):",
    status: { pending_review: "അവലോകനം ബാക്കി", auto_logged: "സ്വയം രേഖപ്പെടുത്തിയത്", monitoring: "നിരീക്ഷണത്തിൽ", confirmed: "സ്ഥിരീകരിച്ചു", resolved: "പരിഹരിച്ചു" },
    outcome: { improving: "മെച്ചപ്പെടുന്നു", stable: "സ്ഥിരം", worsening: "മോശമാകുന്നു", resolved: "പരിഹരിച്ചു" },
  },
};

export default function ExpertReview({ language = "en" }: { language?: LanguageCode }) {
  const t = UI[language] ?? UI.en;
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
          outcome: fuOutcome[id] || "improving",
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
        <h1 className="text-2xl font-semibold">{t.title}</h1>
        <p className="text-sm text-gray-600">{t.subtitle}</p>
      </div>

      {loading && <p className="text-sm text-gray-500">{t.loading}</p>}
      {!loading && cases.length === 0 && (
        <div className="rounded-lg border border-dashed p-8 text-center text-gray-500">
          {t.empty}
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
                    {c.village} · {t.caseLabel} #{c.id}
                    {c.next_check_in ? ` · ${t.nextCheckIn}: ${c.next_check_in}` : ""}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs font-medium">
                  <span className={`px-2 py-0.5 rounded-full ${STATUS_STYLE[c.status] ?? "bg-gray-100 text-gray-700"}`}>
                    {t.status[c.status] ?? c.status.replace("_", " ")}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-gray-100">
                    {t.risk}: {(c.risk_score * 100).toFixed(0)}% ({c.risk_level})
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-gray-100">
                    {t.stress}: {c.likely_stress_type}
                  </span>
                  {c.uncertainty_flag && (
                    <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                      {t.uncertain}
                    </span>
                  )}
                </div>
              </div>

              {c.assessment.uncertainty_reasons?.length > 0 && (
                <div className="rounded-lg bg-amber-50 p-3 text-xs text-amber-900">
                  <strong>{t.uncertainty}</strong> {c.assessment.uncertainty_reasons.join(" ")}
                </div>
              )}

              {c.assessment.primary_signals?.length > 0 && (
                <p className="text-xs text-gray-700">
                  <strong>{t.signals}</strong> {c.assessment.primary_signals.join(" ")}
                </p>
              )}

              {isReviewed ? (
                <div className="space-y-3">
                  <div className="rounded-lg bg-emerald-50 p-3 text-xs text-emerald-900 flex flex-wrap justify-between gap-2">
                    <div>
                      <strong>{t.confirmedLabel}</strong> {c.expert_label}
                      {c.expert_notes ? ` — ${c.expert_notes}` : ""}
                    </div>
                    {c.next_check_in && (
                      <span className="font-medium">
                        {t.reCheck}: {c.next_check_in}
                      </span>
                    )}
                  </div>

                  {c.follow_ups && c.follow_ups.length > 0 && (
                    <div className="rounded-lg bg-slate-50 p-3 space-y-1.5">
                      <p className="text-xs font-semibold text-slate-700">{t.followUpHistory}</p>
                      {c.follow_ups.map((fu) => (
                        <div key={fu.id} className="flex flex-wrap items-center gap-2 text-xs text-slate-700">
                          <span className={`px-2 py-0.5 rounded-full font-medium ${OUTCOME_STYLE[fu.outcome] ?? "bg-gray-100"}`}>
                            {t.outcome[fu.outcome] ?? fu.outcome}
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
                        <option value="improving">{t.outcome.improving}</option>
                        <option value="stable">{t.outcome.stable}</option>
                        <option value="worsening">{t.outcome.worsening}</option>
                        <option value="resolved">{t.outcome.resolved}</option>
                      </select>
                      <input
                        className="border rounded-lg px-3 py-1.5 text-sm flex-1"
                        placeholder={t.fuNotesPlaceholder}
                        value={fuNotes[c.id] ?? ""}
                        onChange={(e) => setFuNotes((p) => ({ ...p, [c.id]: e.target.value }))}
                      />
                      <input
                        type="date"
                        className="border rounded-lg px-2.5 py-1.5 text-sm"
                        title={t.nextCheckIn}
                        value={fuCheckIn[c.id] ?? ""}
                        onChange={(e) => setFuCheckIn((p) => ({ ...p, [c.id]: e.target.value }))}
                      />
                      <button
                        onClick={() => submitFollowUp(c.id)}
                        disabled={savingId === c.id}
                        className="rounded-lg bg-blue-700 text-white px-4 py-1.5 text-sm font-medium hover:bg-blue-800 disabled:opacity-50"
                      >
                        {savingId === c.id ? t.saving : t.logFollowUp}
                      </button>
                    </div>
                  )}
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-12 gap-2 pt-1">
                  <input
                    className="border rounded-lg px-3 py-1.5 text-sm sm:col-span-4"
                    placeholder={t.labelPlaceholder}
                    value={labelDraft[c.id] ?? ""}
                    onChange={(e) => setLabelDraft((p) => ({ ...p, [c.id]: e.target.value }))}
                  />
                  <input
                    className="border rounded-lg px-3 py-1.5 text-sm sm:col-span-4"
                    placeholder={t.notesPlaceholder}
                    value={notesDraft[c.id] ?? ""}
                    onChange={(e) => setNotesDraft((p) => ({ ...p, [c.id]: e.target.value }))}
                  />
                  <select
                    className="border rounded-lg px-2 py-1.5 text-sm bg-white sm:col-span-2"
                    value={statusDraft[c.id] ?? "monitoring"}
                    onChange={(e) => setStatusDraft((p) => ({ ...p, [c.id]: e.target.value }))}
                  >
                    <option value="monitoring">{t.status.monitoring}</option>
                    <option value="confirmed">{t.status.confirmed}</option>
                    <option value="resolved">{t.status.resolved}</option>
                  </select>
                  <button
                    onClick={() => submitReview(c.id)}
                    disabled={savingId === c.id}
                    className="rounded-lg bg-emerald-700 text-white px-3 py-1.5 text-sm font-medium hover:bg-emerald-800 disabled:opacity-50 sm:col-span-2"
                  >
                    {savingId === c.id ? t.saving : t.save}
                  </button>
                  <div className="sm:col-span-12 flex items-center gap-2 text-xs text-gray-600">
                    <label htmlFor={`checkin-${c.id}`}>{t.nextCheckInOptional}</label>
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