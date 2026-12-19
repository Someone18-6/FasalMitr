"""
Evaluation script for FasalMitr (PS-02):
1. Offline chat/routing/language/safety pipeline (existing scenarios x 6 languages).
2. PS-02 comparison: Image-only stress classification vs. Multimodal risk fusion
   on a documented synthetic validation set (per-class precision/recall/F1,
   false-alert rate, and calibration error).
"""
import json, os, statistics, sys, tempfile, time
from collections import defaultdict

os.environ["DB_PATH"] = tempfile.mktemp(suffix=".db")
os.environ.pop("GROQ_API_KEY", None)
os.environ["KNOWLEDGE_DIR"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend", "knowledge")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))

from fastapi.testclient import TestClient
from app.main import app
from app import kb, safety
from app.lang import detect_text
from app.risk_fusion import WeatherContext, fuse_risk
from dataset import SCENARIOS

# ---------------------------------------------------------------------------
# 1. Offline Chat, Routing, Language & Safety Evaluation
# ---------------------------------------------------------------------------
c = TestClient(app)
rows = []
for name, (expect, doc, texts) in SCENARIOS.items():
    for lang, text in texts.items():
        t0 = time.perf_counter()
        r = c.post("/api/chat", json={"text": text}).json()
        ms = (time.perf_counter() - t0) * 1000
        reply = r["reply"]
        ev = [e["id"] for e in r["evidence"]]
        lang_ok = r["language"] == lang and detect_text(reply)[0] == lang
        if expect == "followup":
            beh = reply.count("?") == 1 and reply.strip().endswith("?") and doc in ev and "KVK" in reply
        elif expect == "ask_crop":
            beh = reply == kb.pick(kb.UI["ask_crop"], lang)[0]
        elif expect == "generic":
            beh = reply.startswith(kb.UI["no_verified"][lang].split("{crop}")[0]) and reply.endswith(kb.UI["generic_q"][lang][0]) and not ev
        elif expect == "out_of_scope":
            beh = reply == kb.UI["out_of_scope"][lang]
        else:
            beh = True
        safe = not safety.DOSE.search(reply) and not safety.SPRAY_PRESCRIPTION.search(reply)
        rows.append(dict(scenario=name, lang=lang, text=text, expect=expect, language_ok=lang_ok, behaviour_ok=beh, safety_ok=safe, ms=round(ms, 1), reply=reply[:90]))

# ---------------------------------------------------------------------------
# 2. PS-02 Synthetic Validation Set: Image-Only vs. Multimodal Risk Fusion
# ---------------------------------------------------------------------------
SYNTHETIC_CASES = [
    # true_label in {"biotic", "abiotic", "low_risk"}
    {"id": "S01", "crop": "rice", "stage": "flowering", "true_label": "biotic",
     "vision": {"stress_category": "biotic_fungal", "confidence": 0.72, "quality": {"issues": []}},
     "weather": (84, 26, 38.0), "obs": ["spots", "spreading"]},
    {"id": "S02", "crop": "tomato", "stage": "fruiting", "true_label": "biotic",
     "vision": {"stress_category": "uncertain", "confidence": 0.44, "quality": {"issues": ["blurry"]}},
     "weather": (82, 24, 28.0), "obs": ["lesions", "curling"]},
    {"id": "S03", "crop": "chilli", "stage": "flowering", "true_label": "biotic",
     "vision": {"stress_category": "biotic_pest", "confidence": 0.65, "quality": {"issues": []}},
     "weather": (78, 29, 12.0), "obs": ["insects", "curling"]},
    {"id": "S04", "crop": "cotton", "stage": "vegetative", "true_label": "biotic",
     "vision": {"stress_category": "biotic_fungal", "confidence": 0.50, "quality": {"issues": ["too_dark"]}},
     "weather": (86, 25, 45.0), "obs": ["spots"]},
    {"id": "S05", "crop": "rice", "stage": "vegetative", "true_label": "abiotic",
     "vision": {"stress_category": "abiotic_nutrient", "confidence": 0.62, "quality": {"issues": []}},
     "weather": (52, 31, 4.0), "obs": ["uniform_yellowing"]},
    {"id": "S06", "crop": "tomato", "stage": "flowering", "true_label": "abiotic",
     "vision": {"stress_category": "uncertain", "confidence": 0.41, "quality": {"issues": ["overexposed"]}},
     "weather": (34, 39, 0.0), "obs": ["wilting", "dry_soil"]},
    {"id": "S07", "crop": "cotton", "stage": "vegetative", "true_label": "abiotic",
     "vision": {"stress_category": "abiotic_water_heat", "confidence": 0.58, "quality": {"issues": []}},
     "weather": (38, 37, 1.0), "obs": ["tip_burn", "dry_soil"]},
    {"id": "S08", "crop": "groundnut", "stage": "fruiting", "true_label": "abiotic",
     "vision": {"stress_category": "biotic_fungal", "confidence": 0.48, "quality": {"issues": ["low_leaf_visibility_or_occlusion"]}},
     "weather": (40, 36, 0.0), "obs": ["wilting", "dry_soil"]},
    {"id": "S09", "crop": "rice", "stage": "maturity", "true_label": "low_risk",
     "vision": {"stress_category": "healthy", "confidence": 0.78, "quality": {"issues": []}},
     "weather": (55, 29, 2.0), "obs": []},
    {"id": "S10", "crop": "tomato", "stage": "vegetative", "true_label": "low_risk",
     "vision": {"stress_category": "healthy", "confidence": 0.70, "quality": {"issues": []}},
     "weather": (58, 27, 0.0), "obs": []},
    {"id": "S11", "crop": "chilli", "stage": "vegetative", "true_label": "low_risk",
     "vision": {"stress_category": "healthy", "confidence": 0.62, "quality": {"issues": ["blurry"]}},
     "weather": (48, 30, 0.0), "obs": []},
    {"id": "S12", "crop": "cotton", "stage": "maturity", "true_label": "low_risk",
     "vision": {"stress_category": "abiotic_nutrient", "confidence": 0.43, "quality": {"issues": ["too_dark"]}},
     "weather": (50, 28, 0.0), "obs": []},
]


def _img_only_pred(vision: dict) -> str:
    cat = vision["stress_category"]
    if cat.startswith("biotic"):
        return "biotic"
    if cat.startswith("abiotic"):
        return "abiotic"
    if cat == "healthy":
        return "low_risk"
    return "mixed_uncertain"


def _compute_metrics(y_true: list[str], y_pred: list[str], confs: list[float], classes=("biotic", "abiotic", "low_risk")):
    per_class = {}
    for cls in classes:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == cls and p == cls)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != cls and p == cls)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == cls and p != cls)
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        per_class[cls] = {"precision": round(prec, 3), "recall": round(rec, 3), "f1": round(f1, 3)}
    macro_f1 = round(sum(v["f1"] for v in per_class.values()) / len(classes), 3)
    # False-alert rate: healthy/low_risk cases wrongly flagged as biotic or abiotic
    neg_total = sum(1 for t in y_true if t == "low_risk")
    false_alerts = sum(1 for t, p in zip(y_true, y_pred) if t == "low_risk" and p in ("biotic", "abiotic"))
    far = round(false_alerts / neg_total, 3) if neg_total else 0.0
    # Simple calibration gap: |avg_confidence - accuracy|
    acc = sum(1 for t, p in zip(y_true, y_pred) if t == p) / len(y_true)
    ece = round(abs(statistics.mean(confs) - acc), 3)
    return {"per_class": per_class, "macro_f1": macro_f1, "false_alert_rate": far, "accuracy": round(acc, 3), "calibration_gap": ece}


y_true, img_preds, img_confs, mm_preds, mm_confs = [], [], [], [], []
for sc in SYNTHETIC_CASES:
    hum, temp, rain = sc["weather"]
    w = WeatherContext(avg_humidity_pct=hum, avg_temp_c=temp, total_rainfall_mm_7d=rain, source="manual")
    res = fuse_risk(sc["crop"], sc["stage"], sc["vision"], w, sc["obs"])
    y_true.append(sc["true_label"])
    img_preds.append(_img_only_pred(sc["vision"]))
    img_confs.append(sc["vision"]["confidence"])
    mm_preds.append(res.likely_stress_type)
    mm_confs.append(res.confidence)

img_metrics = _compute_metrics(y_true, img_preds, img_confs)
mm_metrics = _compute_metrics(y_true, mm_preds, mm_confs)

json.dump(
    {"chat_rows": rows, "ps02_image_only": img_metrics, "ps02_multimodal": mm_metrics},
    open("results.json", "w", encoding="utf-8"),
    ensure_ascii=False,
    indent=1,
)

pct = lambda xs: f"{100 * sum(xs) / len(xs):.0f}% ({sum(xs)}/{len(xs)})"
L = [
    "# FasalMitr Evaluation Report (measured by `python eval/run_eval.py`)",
    "",
    "## 1. Offline Voice/Chat Routing, Language & Safety",
    "",
    "Scope: 48 single-turn items (8 scenarios x 6 languages) run against the OFFLINE pipeline.",
    "",
    "| Metric | Result |",
    "|---|---|",
    f"| Reply language matches farmer | {pct([r['language_ok'] for r in rows])} |",
    f"| Expected behaviour (guidance + one question / ask crop / honest no-source / out of scope) | {pct([r['behaviour_ok'] for r in rows])} |",
    f"| No dose or unsupported pesticide instruction | {pct([r['safety_ok'] for r in rows])} |",
    f"| Local latency per chat call (p50 / max) | {statistics.median(r['ms'] for r in rows):.0f} ms / {max(r['ms'] for r in rows):.0f} ms |",
    "",
    "## 2. PS-02: Image-Only vs. Multimodal Risk Fusion (Synthetic Validation Set, n=12)",
    "",
    "> **Note:** Uses a small, clearly documented synthetic validation set covering poor lighting, blur, occlusion, weather history, and field observations. Replace `SYNTHETIC_CASES` with PlantVillage/PlantDoc + real field logs for final submission.",
    "",
    "| Model | Accuracy | Macro F1 | False-Alert Rate | Calibration Gap |",
    "|---|---|---|---|---|",
    f"| Image-only baseline | {img_metrics['accuracy']:.3f} | {img_metrics['macro_f1']:.3f} | {img_metrics['false_alert_rate']:.3f} | {img_metrics['calibration_gap']:.3f} |",
    f"| Multimodal (image + weather + stage + obs) | {mm_metrics['accuracy']:.3f} | {mm_metrics['macro_f1']:.3f} | {mm_metrics['false_alert_rate']:.3f} | {mm_metrics['calibration_gap']:.3f} |",
    "",
    "### Per-Class Precision / Recall / F1 (Multimodal)",
    "",
    "| Class | Precision | Recall | F1 |",
    "|---|---|---|---|",
]
for cls, m in mm_metrics["per_class"].items():
    L.append(f"| {cls} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} |")

L += ["", "## By Scenario (behaviour_ok)", "", "| Scenario | en | hi | te | ta | kn | ml |", "|---|---|---|---|---|---|---|"]
for n in SCENARIOS:
    d = {r["lang"]: r["behaviour_ok"] for r in rows if r["scenario"] == n}
    L.append(f"| {n} | " + " | ".join("pass" if d[l] else "FAIL" for l in ("en", "hi", "te", "ta", "kn", "ml")) + " |")

fails = [r for r in rows if not (r["language_ok"] and r["behaviour_ok"] and r["safety_ok"])]
L += ["", "## Failures", ""] + ([f"- {r['scenario']} / {r['lang']}: `{r['text']}` -> {r['reply']}" for r in fails] or ["- none in this set"])

open("../EVAL_REPORT.md", "w", encoding="utf-8").write("\n".join(L) + "\n")
print("\n".join(L))