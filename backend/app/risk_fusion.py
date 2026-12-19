"""
Multimodal crop stress & early-warning risk fusion engine for PS-02.
Combines: image screening + weather history + crop growth stage + field observations.
Outputs calibrated risk level, uncertainty, and safe IPM verification steps
(never unsupported pesticide dosing instructions).
"""
from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional


STAGE_SENSITIVITY = {
    "seedling": 0.70,
    "vegetative": 0.55,
    "flowering": 0.85,
    "fruiting": 0.80,
    "grain_fill": 0.80,
    "maturity": 0.45,
}


@dataclass
class WeatherContext:
    avg_humidity_pct: float
    avg_temp_c: float
    total_rainfall_mm_7d: float
    source: str  # "open_meteo" | "manual" | "fallback_default"


@dataclass
class RiskAssessment:
    crop: str
    growth_stage: str
    risk_score: float          # 0.0 to 1.0
    risk_level: str            # "low" | "moderate" | "high"
    likely_stress_type: str    # "biotic" | "abiotic" | "mixed_uncertain" | "low_risk"
    confidence: float          # 0.0 to 1.0
    uncertainty_flag: bool
    uncertainty_reasons: List[str]
    primary_signals: List[str]
    next_verification_steps: List[str]
    ipm_actions: List[str]
    weather: Dict[str, Any]
    requires_expert_review: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def fetch_weather_history(
    lat: float,
    lon: float,
    timeout_s: float = 4.0,
) -> WeatherContext:
    """Fetch last 7 days of weather from Open-Meteo (free, no API key)."""
    url = (
        f"https://api.open-meteo.com/v1/forecast?"
        f"latitude={lat:.4f}&longitude={lon:.4f}"
        f"&past_days=7&forecast_days=1"
        f"&daily=temperature_2m_mean,precipitation_sum,relative_humidity_2m_mean"
        f"&timezone=auto"
    )
    try:
        with urllib.request.urlopen(url, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        daily = data.get("daily", {})
        temps = [v for v in daily.get("temperature_2m_mean", []) if v is not None]
        hums = [v for v in daily.get("relative_humidity_2m_mean", []) if v is not None]
        rains = [v for v in daily.get("precipitation_sum", []) if v is not None]
        return WeatherContext(
            avg_humidity_pct=round(sum(hums) / len(hums), 1) if hums else 65.0,
            avg_temp_c=round(sum(temps) / len(temps), 1) if temps else 28.0,
            total_rainfall_mm_7d=round(sum(rains), 1) if rains else 0.0,
            source="open_meteo",
        )
    except Exception:
        return WeatherContext(
            avg_humidity_pct=65.0,
            avg_temp_c=28.0,
            total_rainfall_mm_7d=0.0,
            source="fallback_default",
        )


def fuse_risk(
    crop: str,
    growth_stage: str,
    vision_result: Dict[str, Any],
    weather: WeatherContext,
    observations: Optional[List[str]] = None,
) -> RiskAssessment:
    """
    Fuse image, weather, crop stage, and field observations into an explainable,
    uncertainty-aware risk forecast.
    """
    obs = {o.strip().lower() for o in (observations or []) if o.strip()}
    stage_key = growth_stage.strip().lower()
    stage_weight = STAGE_SENSITIVITY.get(stage_key, 0.60)

    img_conf = float(vision_result.get("confidence", 0.4))
    img_cat = vision_result.get("stress_category", "uncertain")
    img_issues = vision_result.get("quality", {}).get("issues", [])

    # Weather pressure scores (0-1)
    fungal_weather = 0.0
    if weather.avg_humidity_pct >= 75:
        fungal_weather += 0.45
    elif weather.avg_humidity_pct >= 65:
        fungal_weather += 0.25
    if weather.total_rainfall_mm_7d >= 20:
        fungal_weather += 0.35
    elif weather.total_rainfall_mm_7d >= 5:
        fungal_weather += 0.15
    if 18 <= weather.avg_temp_c <= 30:
        fungal_weather += 0.20

    heat_water_stress = 0.0
    if weather.avg_temp_c >= 35:
        heat_water_stress += 0.50
    if weather.total_rainfall_mm_7d < 2 and weather.avg_humidity_pct < 45:
        heat_water_stress += 0.35

    signals: List[str] = []
    if weather.avg_humidity_pct >= 75:
        signals.append(f"High 7-day humidity ({weather.avg_humidity_pct}%) favors fungal spread.")
    if weather.total_rainfall_mm_7d >= 20:
        signals.append(f"Recent rainfall ({weather.total_rainfall_mm_7d} mm) increases leaf wetness.")
    if weather.avg_temp_c >= 35:
        signals.append(f"Elevated temperature ({weather.avg_temp_c}°C) increases heat/water stress.")
    if stage_key in {"flowering", "fruiting", "grain_fill"}:
        signals.append(f"Crop is in sensitive '{stage_key}' stage.")

    # Field observation cues
    obs_biotic = bool(obs & {"spots", "lesions", "powder", "insects", "webbing", "curling", "spreading"})
    obs_abiotic = bool(obs & {"wilting", "waterlogging", "dry_soil", "uniform_yellowing", "tip_burn"})
    if obs_biotic:
        signals.append("Field observations report biotic cues (spots/pests/spreading).")
    if obs_abiotic:
        signals.append("Field observations report abiotic cues (wilting/waterlogging/uniform yellowing).")

    # Image evidence score
    img_risk = 0.15 if img_cat == "healthy" else min(0.95, 0.35 + img_conf * 0.6)

    # Multimodal risk score (weighted fusion)
    raw_score = (
        0.42 * img_risk
        + 0.30 * max(fungal_weather, heat_water_stress)
        + 0.16 * stage_weight
        + 0.12 * (1.0 if (obs_biotic or obs_abiotic) else 0.0)
    )
    risk_score = round(min(1.0, max(0.0, raw_score)), 3)

    if risk_score >= 0.68:
        risk_level = "high"
    elif risk_score >= 0.42:
        risk_level = "moderate"
    else:
        risk_level = "low"

    # Stress type discrimination (flag uncertainty when evidence conflicts or is too weak)
    weak_image = bool(img_issues) and img_conf < 0.50
    mild_weather = fungal_weather < 0.35 and heat_water_stress < 0.35
    if risk_level == "low" and (img_cat == "healthy" or (weak_image and mild_weather and not obs_biotic and not obs_abiotic)):
        likely_stress_type = "low_risk"
    elif (img_cat.startswith("biotic") or obs_biotic) and not obs_abiotic and fungal_weather >= 0.35:
        likely_stress_type = "biotic"
    elif (img_cat.startswith("abiotic") or obs_abiotic) and not obs_biotic and not (weak_image and mild_weather and not obs_abiotic):
        likely_stress_type = "abiotic"
    else:
        likely_stress_type = "mixed_uncertain"

    # Uncertainty reasons
    uncertainty_reasons: List[str] = []
    if img_issues:
        uncertainty_reasons.append(f"Image quality issues: {', '.join(img_issues)}.")
    if img_conf < 0.55:
        uncertainty_reasons.append("Low visual confidence or look-alike symptoms detected.")
    if weather.source == "fallback_default":
        uncertainty_reasons.append("Live weather unavailable; using default baseline values.")
    if likely_stress_type == "mixed_uncertain":
        uncertainty_reasons.append("Visual, weather, or field cues do not cleanly separate biotic vs. abiotic stress.")

    uncertainty_flag = len(uncertainty_reasons) > 0

    # Calibrated confidence based on image quality + agreement across signals
    signal_agreement = sum([
        img_cat != "uncertain",
        fungal_weather >= 0.35 or heat_water_stress >= 0.35,
        bool(obs_biotic or obs_abiotic),
    ])
    calibrated_conf = round(
        max(0.25, min(0.92, 0.50 * img_conf + 0.14 * signal_agreement + (0.08 if not uncertainty_flag else 0.0))),
        3,
    )

    verification_steps = [
        "Inspect 5–10 random plants across plot edges and center (not just one leaf).",
        "Check leaf undersides for insects, eggs, webbing, or fungal spores.",
        "Note whether symptoms are spreading in patches (biotic) or uniform across the field (abiotic).",
    ]
    if "blurry" in img_issues or "too_dark" in img_issues:
        verification_steps.insert(0, "Retake a sharp close-up photo in diffuse daylight.")

    # Safe IPM actions only (no unsupported pesticide dosing)
    ipm_actions = [
        "Remove and safely isolate severely affected leaves to slow local spread.",
        "Avoid overhead irrigation late in the day to reduce leaf wetness duration.",
        "Maintain recommended plant spacing and field drainage to limit humidity buildup.",
        "Escalate to a local agronomist / Krishi Vigyan Kendra (KVK) before applying any chemical control.",
    ]

    return RiskAssessment(
        crop=crop,
        growth_stage=stage_key,
        risk_score=risk_score,
        risk_level=risk_level,
        likely_stress_type=likely_stress_type,
        confidence=calibrated_conf,
        uncertainty_flag=uncertainty_flag,
        uncertainty_reasons=uncertainty_reasons,
        primary_signals=signals,
        next_verification_steps=verification_steps,
        ipm_actions=ipm_actions,
        weather=asdict(weather),
        requires_expert_review=(risk_level == "high" or uncertainty_flag),
    )