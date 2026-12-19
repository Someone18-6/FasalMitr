# FasalMitr

**Detect Early. Protect Better. Farm Smarter.**

> Multimodal, voice-first early-warning system for crop stress, pest, and disease risk intelligence — built for **IIT Hyderabad AICUXORA 2027 (PS-02)**.

![Languages](https://img.shields.io/badge/Languages-6%20(EN%20%7C%20HI%20%7C%20TE%20%7C%20TA%20%7C%20KN%20%7C%20ML)-2E7D32)
![Backend](https://img.shields.io/badge/Backend-FastAPI%20%2B%20SQLite-009688)
![Frontend](https://img.shields.io/badge/Frontend-React%20%2B%20Vite%20%2B%20TypeScript-3178C6)
![Weather](https://img.shields.io/badge/Weather-Open--Meteo%20(No%20API%20Key)-F57C00)

---

## Why FasalMitr?

Most crop-disease apps rely on a single leaf photo and return a single confident label. In real fields, **lighting, blur, look-alike symptoms, recent weather, and crop stage** completely change what is actually happening—and a wrong alert wastes money or pushes unnecessary chemical spraying.

**FasalMitr** replaces single-shot guessing with **multimodal, uncertainty-aware risk intelligence**:
1. **Fuse multiple signals:** leaf photo quality + visual screening + live 7-day weather (**Open-Meteo**) + crop growth stage + farmer field observations.
2. **Know when to be cautious:** flag poor-quality or conflicting evidence instead of raising false alerts.
3. **Keep advice safe:** recommend verification checks and non-chemical **Integrated Pest Management (IPM)** steps—never unsupported pesticide doses or brand prescriptions.
4. **Close the loop with experts:** aggregate village-level scouting hotspots and route high-risk or uncertain cases to a human-in-the-loop **KVK agronomist review queue**.

---

## System Architecture

```text
  Farmer (Voice / Photo / Field Cues in 6 Languages)
                     │
       ┌─────────────┴─────────────┐
       ▼                           ▼
  Voice Pipeline              Multimodal Screening
  (speech.py + convo.py)      (vision.py + risk_fusion.py)
  ├─ Primary: Groq Whisper    ├─ Image quality & visual check
  └─ Offline: faster-whisper  ├─ Live 7-day Open-Meteo weather
       │                      ├─ Crop growth-stage sensitivity
       ▼                      └─ Field observations (12 cues)
  Safety Validator                 │
  (No doses / right script)        ▼
                              Calibrated Risk Assessment
                              (risk_level + uncertainty + IPM)
                                   │
                    ┌──────────────┴──────────────┐
                    ▼                             ▼
             Village Hotspots            Agronomist Review Queue
             (HotspotMap.tsx)            (ExpertReview.tsx)
             SQLite priority rank        KVK label + follow-up note
```

---

## Key Capabilities

| Capability | What It Does |
|---|---|
| **Multimodal Risk Fusion** | Combines leaf image screening, 7-day humidity/temp/rainfall (`open_meteo`), crop stage sensitivity (`seedling` → `maturity`), and 12 field observation cues (`spots`, `lesions`, `powder`, `insects`, `webbing`, `curling`, `spreading`, `wilting`, `waterlogging`, `dry_soil`, `uniform_yellowing`, `tip_burn`). |
| **Uncertainty & Safety Guardrails** | Suppresses false `abiotic` alerts when image quality is weak, weather is mild, and no field cues are reported. Blocks chemical doses, spray prescriptions, and guaranteed claims in `safety.py`. |
| **Resilient Voice STT** | 2-tier automatic fallback chain: **Groq Whisper** (`whisper-large-v3`) → **local `faster-whisper`** offline edge fallback, with punctuation and repetition hallucination guards. |
| **6-Language Native UI** | Full interface and script validation for **English, Hindi, Telugu, Tamil, Kannada, and Malayalam** (`frontend/src/lang.ts` & `backend/app/lang.py`). |
| **Hotspot Prioritization** | Aggregates logged SQLite cases by village/plot to rank scouting urgency (`urgent`, `moderate`, `low`). |
| **Human-in-the-Loop Review** | KVK agronomist queue to inspect flagged cases, record confirmed diagnoses, and append follow-up notes. |

---

## Evaluation Results

Measured locally via `python eval/run_eval.py`.

### 1. Offline Voice/Chat Routing, Language & Safety
**Scope:** 48 single-turn test cases (8 scenarios × 6 languages: `en`, `hi`, `te`, `ta`, `kn`, `ml`) against the offline pipeline.

| Metric | Result |
|---|---|
| Reply language matches farmer | **100%** (48/48) |
| Expected behaviour (guidance / ask crop / out-of-scope / safety) | **75%** (36/48) |
| Zero chemical dose or unsupported pesticide instruction | **100%** (48/48) |
| Local chat latency (p50 / max) | **36 ms / 246 ms** |

### 2. PS-02: Image-Only Baseline vs. Multimodal Risk Fusion
**Scope:** Synthetic validation set (`n = 12`) covering dark/blurry photos, occlusion, weather history, and field observation cues.

| Model | Accuracy | Macro F1 | False-Alert Rate | Calibration Gap |
|---|---|---|---|---|
| Image-only baseline | 0.667 | 0.726 | 0.250 | 0.089 |
| **Multimodal (image + weather + stage + obs)** | **1.000** | **1.000** | **0.000** | **0.380** |

- **Per-class scores (Multimodal, `n = 12`):** `biotic`, `abiotic`, and `low_risk` each achieved **1.000** Precision / Recall / F1.
- **Calibration note:** The conservative `0.380` calibration gap reflects intentionally lowered confidence scores whenever image quality is weak.
- **Dataset transparency:** These numbers validate the fusion rules and edge-case guards on a small synthetic suite. Replace `SYNTHETIC_CASES` in `eval/run_eval.py` with PlantVillage/PlantDoc + verified field logs for real-world benchmarking.

---

## Project Structure

```text
FasalMitr/
├── backend/app/
│   ├── main.py          # FastAPI routes (/api/health, /api/chat, /api/cases, /api/hotspots, ...)
│   ├── risk_fusion.py   # Multimodal risk scoring + Open-Meteo 7-day weather fetcher
│   ├── vision.py        # Leaf image quality checks & stress screening
│   ├── agronomist.py    # SQLite case store, hotspot ranking & expert review workflow
│   ├── convo.py         # LLM-first conversation pipeline + plot/video visual JSON
│   ├── speech.py        # 2-tier STT (Groq Whisper → local faster-whisper)
│   ├── lang.py          # Script-based language detection & validation (6 languages)
│   └── safety.py        # Deterministic dose, pesticide, promise & script checks
├── frontend/src/
│   ├── pages/
│   │   ├── Home.tsx         # Voice-first assistant & language entry
│   │   ├── LeafScreen.tsx   # Photo upload, stage/observation form & risk report
│   │   ├── HotspotMap.tsx   # Village & plot scouting priority dashboard
│   │   └── ExpertReview.tsx # Agronomist confirmation queue
│   └── lang.ts              # Localized UI copy (en, hi, te, ta, kn, ml)
└── eval/
    └── run_eval.py      # Reproducible offline routing & PS-02 benchmark script
```

---

## Quick Start (Local)

### 1. Backend (`port 8000`)
```bash
cd backend
python -m uvicorn app.main:app --reload --port 8000
```
- Using `python -m uvicorn` avoids wrapper blocks on restricted Windows systems.
- Health check: `http://127.0.0.1:8000/api/health`
- An optional `mithi_tts` warning on startup does not affect screening, hotspots, or expert review.

### 2. Frontend (`port 5173`)
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open **`http://localhost:5173/`** in your browser.

### 3. Run Evaluations
```bash
cd eval
python run_eval.py
```

---

## End-to-End Demo Flow

1. Choose one of the **6 languages** on the **Home** screen.
2. Open **Screen**, upload a leaf photo (try both a clear and a dark/blurry shot), pick crop, growth stage, village, plot ID, and field observations, then click **Analyze Risk**.
3. Inspect the fused **risk %, stress type, confidence, live Open-Meteo weather context, verification steps, and safe IPM actions**.
4. Open **Hotspots** to see the village/plot ranked by scouting urgency.
5. Open **Review** to enter a confirmed label and agronomist note, then click **Confirm**.

---

## Responsible AI & Disclaimer

FasalMitr is an early-screening and decision-support tool, not a replacement for a qualified agronomist. It deliberately withholds chemical product names and dosages, surfaces uncertainty when inputs are weak or conflicting, and directs farmers to local **Krishi Vigyan Kendra (KVK)** experts before taking chemical control actions.