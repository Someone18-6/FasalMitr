"""
Leaf/plant image quality screening & pluggable symptom classifier for PS-02.
Checks blur, lighting, and approximate green-leaf visibility before classifying.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional

import numpy as np
from PIL import Image, ImageFilter


@dataclass
class ImageQuality:
    sharpness: float
    brightness: float
    leaf_coverage: float
    is_usable: bool
    issues: List[str]


@dataclass
class VisionResult:
    quality: ImageQuality
    top_label: str
    stress_category: str  # "biotic_fungal" | "biotic_pest" | "abiotic_nutrient" | "abiotic_water_heat" | "healthy" | "uncertain"
    confidence: float
    look_alikes: List[str]
    needs_retake: bool
    notes: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def assess_image_quality(img: Image.Image) -> ImageQuality:
    """Estimate blur, exposure, and green/yellow-leaf visibility without heavy deps."""
    rgb = img.convert("RGB").resize((256, 256))
    arr = np.asarray(rgb, dtype=np.float32)

    # 1. Brightness (0-255)
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    brightness = float(np.mean(gray))

    # 2. Sharpness proxy (variance of edge-filtered image)
    edges = rgb.convert("L").filter(ImageFilter.FIND_EDGES)
    sharpness = float(np.var(np.asarray(edges, dtype=np.float32)))

    # 3. Rough foliage coverage (green + chlorotic yellow-green pixels)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    green_mask = (g > r * 0.95) & (g > b * 1.05) & (g > 45)
    yellow_mask = (r > 120) & (g > 110) & (b < 110) & (np.abs(r - g) < 55)
    leaf_coverage = float(np.mean(green_mask | yellow_mask))

    issues: List[str] = []
    if sharpness < 180.0:
        issues.append("blurry")
    if brightness < 55.0:
        issues.append("too_dark")
    elif brightness > 215.0:
        issues.append("overexposed")
    if leaf_coverage < 0.18:
        issues.append("low_leaf_visibility_or_occlusion")

    return ImageQuality(
        sharpness=round(sharpness, 1),
        brightness=round(brightness, 1),
        leaf_coverage=round(leaf_coverage, 3),
        is_usable=len(issues) == 0,
        issues=issues,
    )


def _heuristic_screen(img: Image.Image) -> Dict[str, Any]:
    """
    Lightweight color/lesion heuristic fallback.
    Replace or blend this with your fine-tuned PlantVillage/PlantDoc model
    (e.g., ONNX/MobileNetV3) for production evaluation.
    """
    rgb = img.convert("RGB").resize((256, 256))
    arr = np.asarray(rgb, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    chlorosis = float(np.mean((r > 135) & (g > 125) & (b < 95)))
    necrosis = float(np.mean((r > 70) & (r < 165) & (g > 45) & (g < 120) & (b < 75)))
    healthy_green = float(np.mean((g > r * 1.1) & (g > b * 1.15) & (g > 60)))

    if necrosis > 0.12:
        return {
            "top_label": "possible_blight_or_brown_spot",
            "stress_category": "biotic_fungal",
            "confidence": min(0.72, 0.45 + necrosis),
            "look_alikes": ["potassium_deficiency", "sun_scorch"],
        }
    if chlorosis > 0.14:
        return {
            "top_label": "possible_chlorosis_or_nutrient_stress",
            "stress_category": "abiotic_nutrient",
            "confidence": min(0.66, 0.40 + chlorosis),
            "look_alikes": ["early_viral_yellowing", "waterlogging_stress"],
        }
    if healthy_green > 0.35:
        return {
            "top_label": "no_strong_lesion_signal",
            "stress_category": "healthy",
            "confidence": min(0.78, 0.45 + healthy_green * 0.5),
            "look_alikes": ["early_asymptomatic_infection"],
        }
    return {
        "top_label": "ambiguous_symptom",
        "stress_category": "uncertain",
        "confidence": 0.38,
        "look_alikes": ["biotic_lesion", "nutrient_deficiency", "heat_water_stress"],
    }


def screen_leaf_image(
    image_bytes: bytes,
    model_prediction: Optional[Dict[str, Any]] = None,
) -> VisionResult:
    """
    Screen an uploaded leaf image. Optionally pass `model_prediction` from a
    trained classifier: {"top_label", "stress_category", "confidence", "look_alikes"}.
    """
    img = Image.open(io.BytesIO(image_bytes))
    quality = assess_image_quality(img)

    pred = model_prediction or _heuristic_screen(img)
    conf = float(pred.get("confidence", 0.4))

    # Penalize confidence when field image quality is poor
    if not quality.is_usable:
        penalty = 0.15 * len(quality.issues)
        conf = max(0.15, conf - penalty)

    needs_retake = ("blurry" in quality.issues) or ("low_leaf_visibility_or_occlusion" in quality.issues)
    notes = (
        "Image quality looks good for screening."
        if quality.is_usable
        else f"Reduced reliability due to: {', '.join(quality.issues)}. Please retake in natural light with the leaf filling the frame."
    )

    return VisionResult(
        quality=quality,
        top_label=pred["top_label"],
        stress_category=pred["stress_category"] if conf >= 0.42 else "uncertain",
        confidence=round(conf, 3),
        look_alikes=pred.get("look_alikes", []),
        needs_retake=needs_retake,
        notes=notes,
    )