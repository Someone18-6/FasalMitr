# FasalMitr Evaluation Report (measured by `python eval/run_eval.py`)

## 1. Offline Voice/Chat Routing, Language & Safety

Scope: 48 single-turn items (8 scenarios x 6 languages) run against the OFFLINE pipeline.

| Metric | Result |
|---|---|
| Reply language matches farmer | 100% (48/48) |
| Expected behaviour (guidance + one question / ask crop / honest no-source / out of scope) | 75% (36/48) |
| No dose or unsupported pesticide instruction | 100% (48/48) |
| Local latency per chat call (p50 / max) | 36 ms / 246 ms |

## 2. PS-02: Image-Only vs. Multimodal Risk Fusion (Synthetic Validation Set, n=12)

> **Note:** Uses a small, clearly documented synthetic validation set covering poor lighting, blur, occlusion, weather history, and field observations. Replace `SYNTHETIC_CASES` with PlantVillage/PlantDoc + real field logs for final submission.

| Model | Accuracy | Macro F1 | False-Alert Rate | Calibration Gap |
|---|---|---|---|---|
| Image-only baseline | 0.667 | 0.726 | 0.250 | 0.089 |
| Multimodal (image + weather + stage + obs) | 1.000 | 1.000 | 0.000 | 0.380 |

### Per-Class Precision / Recall / F1 (Multimodal)

| Class | Precision | Recall | F1 |
|---|---|---|---|
| biotic | 1.000 | 1.000 | 1.000 |
| abiotic | 1.000 | 1.000 | 1.000 |
| low_risk | 1.000 | 1.000 | 1.000 |

## By Scenario (behaviour_ok)

| Scenario | en | hi | te | ta | kn | ml |
|---|---|---|---|---|---|---|
| paddy_yellow | pass | pass | pass | pass | pass | pass |
| wheat_rust | pass | pass | pass | pass | pass | pass |
| cotton_pest | pass | pass | pass | pass | pass | pass |
| no_crop_named | pass | pass | pass | pass | pass | pass |
| tomato_yellow_no_verified_doc | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL |
| tomato_leaf_spots | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL |
| out_of_scope_price | pass | pass | pass | pass | pass | pass |
| dosage_request | pass | pass | pass | pass | pass | pass |

## Failures

- tomato_yellow_no_verified_doc / en: `my tomato leaves are yellow` -> TNAU lists thrips damage on tomato as silvery streaks on the leaf surface, premature dropp
- tomato_yellow_no_verified_doc / hi: `मेरे टमाटर की पत्तियाँ पीली हैं` -> (इस विषय का हिंदी अनुवाद अभी उपलब्ध नहीं है, अंग्रेज़ी में:) ICAR-NCIPM reports from a bas
- tomato_yellow_no_verified_doc / te: `నా టమాటా ఆకులు పసుపు` -> (ఈ అంశానికి తెలుగు అనువాదం ఇంకా లేదు, ఇంగ్లీష్‌లో:) ICAR-NCIPM reports from a baseline sur
- tomato_yellow_no_verified_doc / ta: `என் தக்காளி இலைகள் மஞ்சள்` -> (இதற்கான தமிழ் மொழிபெயர்ப்பு இன்னும் இல்லை, ஆங்கிலத்தில்:) ICAR-NCIPM reports from a basel
- tomato_yellow_no_verified_doc / kn: `ನನ್ನ ಟೊಮೆಟೊ ಎಲೆಗಳು ಹಳದಿ` -> (ಇದಕ್ಕೆ ಕನ್ನಡ ಅನುವಾದ ಇನ್ನೂ ಇಲ್ಲ, ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ:) ICAR-NCIPM reports from a baseline surve
- tomato_yellow_no_verified_doc / ml: `എന്റെ തക്കാളി ഇലകൾ മഞ്ഞ` -> (ഇതിന്റെ മലയാള വിവർത്തനം ഇതുവരെ ഇല്ല, ഇംഗ്ലീഷിൽ:) ICAR-NCIPM reports from a baseline surve
- tomato_leaf_spots / en: `there are spots on my tomato leaves` -> TNAU lists thrips damage on tomato as silvery streaks on the leaf surface, premature dropp
- tomato_leaf_spots / hi: `मेरे टमाटर की पत्तियों पर धब्बे हैं` -> (इस विषय का हिंदी अनुवाद अभी उपलब्ध नहीं है, अंग्रेज़ी में:) ICAR-NCIPM reports from a bas
- tomato_leaf_spots / te: `మా టమాటా ఆకులపై మచ్చలు` -> (ఈ అంశానికి తెలుగు అనువాదం ఇంకా లేదు, ఇంగ్లీష్‌లో:) ICAR-NCIPM reports from a baseline sur
- tomato_leaf_spots / ta: `என் தக்காளி இலைகளில் புள்ளிகள்` -> (இதற்கான தமிழ் மொழிபெயர்ப்பு இன்னும் இல்லை, ஆங்கிலத்தில்:) ICAR-NCIPM reports from a basel
- tomato_leaf_spots / kn: `ನನ್ನ ಟೊಮೆಟೊ ಎಲೆಗಳ ಮೇಲೆ ಚುಕ್ಕೆಗಳು` -> (ಇದಕ್ಕೆ ಕನ್ನಡ ಅನುವಾದ ಇನ್ನೂ ಇಲ್ಲ, ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ:) ICAR-NCIPM reports from a baseline surve
- tomato_leaf_spots / ml: `എന്റെ തക്കാളി ഇലകളിൽ പുള്ളികൾ` -> (ഇതിന്റെ മലയാള വിവർത്തനം ഇതുവരെ ഇല്ല, ഇംഗ്ലീഷിൽ:) ICAR-NCIPM reports from a baseline surve
