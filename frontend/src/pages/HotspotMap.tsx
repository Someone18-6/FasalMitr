import { useEffect, useState } from "react";
import type { LanguageCode } from "../lang";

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

const UI: Record<
  LanguageCode,
  {
    title: string;
    subtitle: string;
    loading: string;
    loadError: string;
    empty: string;
    crops: string;
    reports: string;
    highRisk: string;
    peakRisk: string;
    avgRisk: string;
    pendingReview: string;
    priority: Record<Hotspot["scouting_priority"], string>;
  }
> = {
  en: {
    title: "Village & Plot Hotspot View",
    subtitle: "Prioritizes scouting based on multimodal risk scores, high-risk case counts, and pending expert reviews.",
    loading: "Loading hotspots…",
    loadError: "Could not load hotspots:",
    empty: "No field reports logged yet. Run a leaf screen to populate scouting hotspots.",
    crops: "Crops",
    reports: "Reports",
    highRisk: "High Risk",
    peakRisk: "Peak Risk",
    avgRisk: "Avg risk",
    pendingReview: "Pending review",
    priority: { urgent: "urgent", moderate: "moderate", low: "low" },
  },
  hi: {
    title: "गाँव और प्लॉट हॉटस्पॉट दृश्य",
    subtitle: "जोखिम स्कोर, उच्च-जोखिम मामलों और लंबित विशेषज्ञ समीक्षाओं के आधार पर निरीक्षण को प्राथमिकता देता है।",
    loading: "हॉटस्पॉट लोड हो रहे हैं…",
    loadError: "हॉटस्पॉट लोड नहीं हो सके:",
    empty: "अभी तक कोई खेत रिपोर्ट दर्ज नहीं है। हॉटस्पॉट देखने के लिए पत्ती की जाँच करें।",
    crops: "फसलें",
    reports: "रिपोर्ट",
    highRisk: "उच्च जोखिम",
    peakRisk: "अधिकतम जोखिम",
    avgRisk: "औसत जोखिम",
    pendingReview: "लंबित समीक्षा",
    priority: { urgent: "तत्काल", moderate: "मध्यम", low: "कम" },
  },
  te: {
    title: "గ్రామం & ప్లాట్ హాట్‌స్పాట్ వీక్షణ",
    subtitle: "ప్రమాద స్కోర్లు, అధిక-ప్రమాద కేసులు మరియు పెండింగ్ నిపుణుల సమీక్షల ఆధారంగా పరిశీలనకు ప్రాధాన్యం ఇస్తుంది.",
    loading: "హాట్‌స్పాట్‌లు లోడ్ అవుతున్నాయి…",
    loadError: "హాట్‌స్పాట్‌లను లోడ్ చేయలేకపోయాము:",
    empty: "ఇంకా ఎలాంటి పొలం నివేదికలు నమోదు కాలేదు. హాట్‌స్పాట్‌లను చూడటానికి ఆకు తనిఖీ చేయండి.",
    crops: "పంటలు",
    reports: "నివేదికలు",
    highRisk: "అధిక ప్రమాదం",
    peakRisk: "గరిష్ట ప్రమాదం",
    avgRisk: "సగటు ప్రమాదం",
    pendingReview: "పెండింగ్ సమీక్ష",
    priority: { urgent: "తక్షణం", moderate: "మధ్యస్థం", low: "తక్కువ" },
  },
  ta: {
    title: "கிராமம் & நிலம் ஹாட்ஸ்பாட் காட்சி",
    subtitle: "அபாய மதிப்பெண்கள், அதிக அபாய வழக்குகள் மற்றும் நிலுவையில் உள்ள மதிப்பாய்வுகளின் அடிப்படையில் முன்னுரிமை அளிக்கிறது.",
    loading: "ஹாட்ஸ்பாட்கள் ஏற்றப்படுகின்றன…",
    loadError: "ஹாட்ஸ்பாட்களை ஏற்ற முடியவில்லை:",
    empty: "இன்னும் வயல் அறிக்கைகள் பதிவு செய்யப்படவில்லை. ஹாட்ஸ்பாட்களைப் பார்க்க இலை பரிசோதனை செய்யவும்.",
    crops: "பயிர்கள்",
    reports: "அறிக்கைகள்",
    highRisk: "அதிக அபாயம்",
    peakRisk: "உச்ச அபாயம்",
    avgRisk: "சராசரி அபாயம்",
    pendingReview: "நிலுவை மதிப்பாய்வு",
    priority: { urgent: "அவசரம்", moderate: "மிதமானது", low: "குறைவு" },
  },
  kn: {
    title: "ಗ್ರಾಮ ಮತ್ತು ಪ್ಲಾಟ್ ಹಾಟ್‌ಸ್ಪಾಟ್ ನೋಟ",
    subtitle: "ಅಪಾಯ ಸ್ಕೋರ್, ಹೆಚ್ಚು-ಅಪಾಯ ಪ್ರಕರಣಗಳು ಮತ್ತು ಬಾಕಿ ಇರುವ ವಿಮರ್ಶೆಗಳ ಆಧಾರದಲ್ಲಿ ಆದ್ಯತೆ ನೀಡುತ್ತದೆ.",
    loading: "ಹಾಟ್‌ಸ್ಪಾಟ್‌ಗಳು ಲೋಡ್ ಆಗುತ್ತಿವೆ…",
    loadError: "ಹಾಟ್‌ಸ್ಪಾಟ್‌ಗಳನ್ನು ಲೋಡ್ ಮಾಡಲು ಆಗಲಿಲ್ಲ:",
    empty: "ಇನ್ನೂ ಯಾವುದೇ ಹೊಲದ ವರದಿಗಳಿಲ್ಲ. ಹಾಟ್‌ಸ್ಪಾಟ್ ನೋಡಲು ಎಲೆ ಪರೀಕ್ಷೆ ಮಾಡಿ.",
    crops: "ಬೆಳೆಗಳು",
    reports: "ವರದಿಗಳು",
    highRisk: "ಹೆಚ್ಚು ಅಪಾಯ",
    peakRisk: "ಗರಿಷ್ಠ ಅಪಾಯ",
    avgRisk: "ಸರಾಸರಿ ಅಪಾಯ",
    pendingReview: "ಬಾಕಿ ವಿಮರ್ಶೆ",
    priority: { urgent: "ತುರ್ತು", moderate: "ಮಧ್ಯಮ", low: "ಕಡಿಮೆ" },
  },
  ml: {
    title: "ഗ്രാമം & പ്ലോട്ട് ഹോട്ട്‌സ്പോട്ട് കാഴ്ച",
    subtitle: "അപകടസാധ്യത സ്കോർ, ഉയർന്ന അപകട കേസുകൾ, ബാക്കിയുള്ള വിദഗ്ധ അവലോകനങ്ങൾ എന്നിവയുടെ അടിസ്ഥാനത്തിൽ മുൻഗണന നൽകുന്നു.",
    loading: "ഹോട്ട്‌സ്പോട്ടുകൾ ലോഡ് ചെയ്യുന്നു…",
    loadError: "ഹോട്ട്‌സ്പോട്ടുകൾ ലോഡ് ചെയ്യാനായില്ല:",
    empty: "ഇതുവരെ പാടത്തെ റിപ്പോർട്ടുകളൊന്നുമില്ല. ഹോട്ട്‌സ്പോട്ടുകൾ കാണാൻ ഇല പരിശോധന നടത്തുക.",
    crops: "വിളകൾ",
    reports: "റിപ്പോർട്ടുകൾ",
    highRisk: "ഉയർന്ന അപകടം",
    peakRisk: "പരമാവധി അപകടം",
    avgRisk: "ശരാശരി അപകടം",
    pendingReview: "ബാക്കി അവലോകനം",
    priority: { urgent: "അടിയന്തരം", moderate: "മിതമായത്", low: "കുറവ്" },
  },
};

export default function HotspotMap({ language = "en" }: { language?: LanguageCode }) {
  const t = UI[language] ?? UI.en;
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
        <h1 className="text-2xl font-semibold">{t.title}</h1>
        <p className="text-sm text-gray-600">{t.subtitle}</p>
      </div>

      {loading && <p className="text-sm text-gray-500">{t.loading}</p>}
      {error && (
        <p className="text-sm text-red-600">
          {t.loadError} {error}
        </p>
      )}

      {!loading && !error && hotspots.length === 0 && (
        <div className="rounded-lg border border-dashed p-8 text-center text-gray-500">
          {t.empty}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        {hotspots.map((h) => (
          <div key={h.village} className="rounded-xl border bg-white p-4 shadow-sm space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="font-semibold text-lg">{h.village}</h2>
                <p className="text-xs text-gray-500">
                  {t.crops}: {h.top_crops.join(", ")}
                </p>
              </div>
              <span
                className={`px-2.5 py-0.5 rounded-full text-xs font-medium border uppercase ${PRIORITY_STYLE[h.scouting_priority]}`}
              >
                {t.priority[h.scouting_priority]}
              </span>
            </div>

            <div className="grid grid-cols-3 gap-2 text-center text-sm">
              <div className="rounded-lg bg-gray-50 p-2">
                <div className="font-semibold">{h.case_count}</div>
                <div className="text-[11px] text-gray-500">{t.reports}</div>
              </div>
              <div className="rounded-lg bg-gray-50 p-2">
                <div className="font-semibold text-red-700">{h.high_risk_count}</div>
                <div className="text-[11px] text-gray-500">{t.highRisk}</div>
              </div>
              <div className="rounded-lg bg-gray-50 p-2">
                <div className="font-semibold">{(h.max_risk_score * 100).toFixed(0)}%</div>
                <div className="text-[11px] text-gray-500">{t.peakRisk}</div>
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
              <span>
                {t.avgRisk}: {(h.avg_risk_score * 100).toFixed(0)}%
              </span>
              <span>
                {t.pendingReview}: {h.pending_review_count}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}