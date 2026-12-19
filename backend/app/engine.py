"""Answer engine: retrieval -> LLM reasoning (Groq) -> safety validation -> language-matched reply.
If the LLM is unavailable, a rule-driven FALLBACK replies (always labelled as fallback by the API and UI).
Both paths give useful guidance in the first reply and ask at most one follow-up question."""
import json, os, re, time
from . import convo, cropkb, kb, llm, retrieval, safety, timing
from .retrieval import find_key, has, match

_PLAN_RE = re.compile(
    r"\b(?:acre|acres|hectare|guntha|gunta|bigha|kanal|marla|cent|cents|sq\.?\s*ft|square\s*feet|dimensions?|layout|plot|multi[- ]?crop|intercrop|"
    r"plan\s+my\s+(?:land|farm|field)|what\s+(?:can|should|to)\s+i?\s*plant|home\s+consumption|local\s+market|commercial|cash\s+crops?|vegetables?|"
    r"dry\s+climate|humid\s+climate|moderate\s+climate|balanced\s+mix|mixed\s+plan)\b|\d+\s*[x×*]\s*\d+",
    re.I,
)

def _last_assistant(history): return next((t for r, t in reversed(history) if r == "assistant"), None)

def _is_plot_session(history, text: str, context: dict | None) -> bool:
    facts = (context or {}).get("facts") or {}
    if facts.get("area") or facts.get("crop_goal"):
        return True
    joined = " ".join([t for _, t in list(history)[-6:]] + [text])
    return bool(_PLAN_RE.search(joined))

def _offline_plot_reply(history, text: str, lang: str, context: dict | None) -> dict:
    facts = (context or {}).get("facts") or {}
    area = facts.get("area") or "your plot"
    joined = f"{text} {' '.join(t for r, t in list(history)[-4:] if r == 'user')}".lower()

    if "home" in joined:
        goal = "home_consumption"
        zones = [
            {"name": "Staple Grain (Paddy / Ragi)", "share": 45, "area": f"45% of {area}", "tip": "Grow your household staple grain in the main sunlit block.", "kind": "main", "crop_icon": "ragi"},
            {"name": "Daily Kitchen Vegetables (Tomato & Okra)", "share": 25, "area": f"25% of {area}", "tip": "Plant fast-harvest vegetables near your water source for weekly family harvests.", "kind": "veg", "crop_icon": "tomato"},
            {"name": "Household Pulses (Tur / Moong)", "share": 20, "area": f"20% of {area}", "tip": "Pulses supply family protein and naturally enrich soil nitrogen.", "kind": "main", "crop_icon": "pulses"},
            {"name": "Leafy Greens & Marigold Border", "share": 10, "area": f"10% of {area}", "tip": "Use field bunds for greens and marigold to deter pests naturally.", "kind": "border", "crop_icon": "marigold"},
        ]
        reply = (
            f"For home consumption across {area}, divide your land into four practical zones: 45 percent for your main staple grain like paddy or ragi, "
            "25 percent near the water source for daily vegetables like tomato and okra, 20 percent for pulses like tur or moong to build soil nitrogen, "
            "and 10 percent along the borders for leafy greens and marigold. Which season are you planting in — Kharif, Rabi, or Summer?"
        )
        fups = ["Kharif (Monsoon)", "Rabi (Winter)", "Summer"]
    elif "cash" in joined or "commercial" in joined or "cotton" in joined or "jute" in joined:
        goal = "cash_crops"
        zones = [
            {"name": "Cotton (Commercial Fibre)", "share": 40, "area": f"40% of {area}", "tip": "Plant cotton in well-drained deep soil with wide row spacing.", "kind": "main", "crop_icon": "cotton"},
            {"name": "Jute / High-Value Cash Crop", "share": 25, "area": f"25% of {area}", "tip": "Allocate moisture-retentive blocks for jute or oilseeds to diversify income.", "kind": "main", "crop_icon": "jute"},
            {"name": "Short-Cycle Market Vegetables (Chilli & Tomato)", "share": 20, "area": f"20% of {area}", "tip": "Generate steady weekly cash flow while waiting for main cash crop harvest.", "kind": "veg", "crop_icon": "chilli"},
            {"name": "Intercrop Pulses", "share": 10, "area": f"10% of {area}", "tip": "Intercrop moong or groundnut to fix nitrogen and protect soil.", "kind": "soil", "crop_icon": "groundnut"},
            {"name": "Marigold Trap Border", "share": 5, "area": f"5% of {area}", "tip": "Border rows of marigold help trap bollworm moths away from main crops.", "kind": "border", "crop_icon": "marigold"},
        ]
        reply = (
            f"For commercial cash returns across {area}, dedicate 40 percent to cotton, 25 percent to jute or oilseeds, "
            "20 percent to fast-selling market vegetables like chilli and tomato for regular cash flow, 10 percent to nitrogen-fixing pulses or groundnut, "
            "and 5 percent to marigold borders for natural pest trapping. Do you have assured irrigation or is your land rainfed?"
        )
        fups = ["Assured irrigation", "Rainfed land", "Drip irrigation"]
    elif "veg" in joined or "local market" in joined:
        goal = "vegetables"
        zones = [
            {"name": "Tomato & Brinjal Block", "share": 35, "area": f"35% of {area}", "tip": "High-demand local market staples; stake plants for clean fruit.", "kind": "veg", "crop_icon": "tomato"},
            {"name": "Green Chilli & Okra Block", "share": 30, "area": f"30% of {area}", "tip": "Multiple pickings every few days give steady local mandi income.", "kind": "veg", "crop_icon": "chilli"},
            {"name": "Onion & Root Vegetables", "share": 20, "area": f"20% of {area}", "tip": "Plant on raised beds for good bulb formation and easy drainage.", "kind": "main", "crop_icon": "onion_root"},
            {"name": "Fast Leafy Greens & Coriander", "share": 10, "area": f"10% of {area}", "tip": "Harvest in 25 to 35 days for immediate cash turnaround.", "kind": "veg", "crop_icon": "leafy_veg"},
            {"name": "Marigold & Compost Corner", "share": 5, "area": f"5% of {area}", "tip": "Protect vegetable beds with marigold borders and an on-farm compost pit.", "kind": "border", "crop_icon": "marigold"},
        ]
        reply = (
            f"For local vegetable market sales across {area}, split your beds into five quick-return zones: 35 percent tomato and brinjal, "
            "30 percent green chilli and okra for frequent pickings, 20 percent onion on raised beds, 10 percent fast leafy greens, "
            "and 5 percent marigold borders with a compost corner. Would you like to focus on any specific vegetables or season?"
        )
        fups = ["Kharif (Monsoon)", "Rabi (Winter)", "Add 6th crop"]
    else:
        goal = "balanced_mix"
        vis = json.loads(json.dumps(convo._FALLBACK_VISUALS["plot_plan"].get(lang) or convo._FALLBACK_VISUALS["plot_plan"]["en"]))
        if facts.get("area"):
            vis["dimensions"] = str(facts["area"])[:50]
        reply = (
            f"For {area}, a balanced multi-crop layout puts 50 percent into your main seasonal grain or pulse, "
            "30 percent near the water source for quick-return vegetables, and 20 percent along borders for trap crops and compost. "
            "Which crop focus would you like to tailor this plan for?"
        )
        fups = ["Home consumption", "Local market vegetables", "Cash crops (Cotton & Jute)", "Staple grains & pulses"]
        return {"reply": reply, "visual": vis, "follow_ups": fups}

    vis = {
        "mode": "plot_plan",
        "title": f"Tailored Multi-Crop Plan ({goal.replace('_', ' ').title()})",
        "dimensions": str(area)[:50],
        "zones": zones,
    }
    return {"reply": reply, "visual": vis, "follow_ups": fups}

def respond(user_texts: list[str], lang: str, asked: int, history=()) -> tuple[str, int]:
    """asked: 0 = no guidance given yet for the current crop, >=1 = guidance already given."""
    latest = user_texts[-1]; prev_crop = retrieval.crop_of(" ".join(user_texts[:-1])); new_crop = retrieval.crop_of(latest)
    if new_crop and new_crop != prev_crop: user_texts, asked = [latest], 0   # farmer moved to a different crop
    allt = " ".join(user_texts); pick = kb.pick
    if asked >= 1 and has(latest, kb.REPEAT) and _last_assistant(history): return _last_assistant(history), asked
    if has(latest, kb.OOS) and not find_key(latest, kb.SYMPTOMS): return pick(kb.UI["out_of_scope"], lang)[0], asked
    crop, symptom = new_crop or retrieval.crop_of(allt), find_key(allt, kb.SYMPTOMS)
    if not crop:
        ask = any(r == "assistant" and t in set(kb.UI["ask_crop"].values()) for r, t in history)   # never loop on "which crop?"
        return pick(kb.UI["crop_unrecognised" if ask else "ask_crop"], lang)[0], asked
    word = match(allt, kb.CROPS.get(crop, [])) or _crop_word(allt, crop, lang)
    docs = [d for _, d in retrieval.search(allt, lang, k=50)]
    general = _general_hits(latest if cropkb.concepts(latest) else allt, crop)      # structured crop reference (53 crops): used when no source-backed document covers the question
    if not symptom and not docs and not general: return pick(kb.UI["ask_symptom"], lang)[0].replace("{crop}", word), asked
    builtin = next((d for d in docs if d.key in kb.CASES), None); verified = [d for d in docs if d.verified]
    esc = pick(kb.ESCALATE, lang)[0]
    confused, why, first = has(latest, kb.CONFUSED), has(latest, kb.WHY), has(latest, kb.FIRST)
    howmuch, fert = has(latest, kb.HOWMUCH), has(latest, kb.FERT)
    if builtin:
        case = kb.CASES[builtin.key]; g = lambda s: pick(case[s], lang)[0]
        ok = all(lang in case[s] for s in kb.SECTIONS) and lang in case["questions"]
        if asked == 0:
            qs = pick(case["questions"], lang)[0]; q = qs[min(kb.KEYQ.get(builtin.key, 0), len(qs) - 1)]
            return _note("\n\n".join([g("causes"), g("steps"), esc, q]), ok, lang), 1
        body = [g("steps"), esc] if confused else [pick(kb.UI["no_amounts"], lang)[0]] if howmuch else [g("causes"), pick(kb.UI["no_amounts"], lang)[0]] if fert else [g("causes"), g("observe")] if why else [g("steps")] if first else [g("observe"), esc]
        return _note("\n\n".join(body), ok, lang), asked
    if verified:
        top = verified[:1] if (general and asked == 0) else verified[:2]; main = _note("\n\n".join(d.passage(lang) for d in top), all(lang in d.texts for d in top), lang)
        if general and asked == 0:
            main += "\n\n" + pick(kb.UI["general_note"], lang)[0].replace("{crop}", word) + "\n\n" + _note(general[0].passage("en"), lang == "en", lang)
    elif general:
        main = pick(kb.UI["general_note"], lang)[0].replace("{crop}", word) + "\n\n" + _note("\n\n".join(g.passage("en") for g in general), lang == "en", lang)
    else:
        main = pick(kb.UI["no_verified"], lang)[0].replace("{crop}", word)
    if asked >= 1 and howmuch: return pick(kb.UI["no_amounts"], lang)[0], asked
    guided = bool(verified or general)
    if asked == 0:
        return "\n\n".join([main] + ([esc] if guided else []) + [kb.UI["generic_q"][lang][0]]), 1
    return "\n\n".join([main] + ([esc] if guided else [])), asked

def _crop_word(text: str, crop: str, lang: str) -> str:
    """The farmer's own word for the crop, else the crop's name in the reply language, else the key."""
    try: return cropkb.matched_word(text, crop) or cropkb.crops()[crop].name_in(lang)
    except Exception: return crop

def _general_hits(text: str, crop: str, k: int = 3) -> list:
    """Top records of the structured crop reference for this crop and question (only records that actually match something that was asked)."""
    try: return [h["doc"] for h in cropkb.search(text, crop, k=k) if h["score"] > 0]
    except Exception: return []

def update_context(ctx: dict, text: str) -> dict:
    """Per-conversation memory of what the farmer told us. A new crop resets crop-specific memory so advice is never mixed between crops."""
    ctx = dict(ctx or {}); crop = retrieval.crop_of(text)
    if crop and crop != ctx.get("crop"):
        prev = [c for c in (ctx.get("previous_crops") or []) if c != crop] + ([ctx["crop"]] if ctx.get("crop") else [])
        ctx = {"crop": crop, "symptoms": []}
        if prev: ctx["previous_crops"] = prev[-3:]
    syms = set(ctx.get("symptoms", [])) | {k for k, al in kb.SYMPTOMS.items() if has(text, al)}
    ctx["symptoms"] = sorted(syms)
    if has(text, kb.HOWMUCH) or has(text, kb.FERT): ctx["asked_about_fertilizer"] = True
    return ctx

def respond_full(history: list[tuple[str, str]], text: str, lang: str, asked: int, context: dict | None = None) -> dict:
    """With an LLM configured, meaning is understood by the LLM-first pipeline (convo.py): no keyword gate decides whether a question may be answered."""
    skip_llm = False; pipeline_error = None
    if llm.configured() and os.getenv("CONVO_PIPELINE", "llm") != "legacy":
        mem = context if context is not None else {}
        try: return convo.respond(history, text, lang, asked, mem)
        except llm.LLMError as e: pipeline_error = str(e)
        except Exception as e: pipeline_error = type(e).__name__
        skip_llm = True
    out = _legacy_respond_full(history, text, lang, asked, context, skip_llm)
    if pipeline_error: out.update(llm_error=pipeline_error, fallback_reason=pipeline_error, mode="fallback" if out["mode"] != "repeat" else "repeat")
    return out

def _legacy_respond_full(history, text, lang, asked, context, skip_llm=False) -> dict:
    T = timing.Watch(); user_texts = [t for r, t in history if r == "user"] + [text]; prev = _last_assistant(history)
    base = {"evidence": [], "sources": [], "llm_error": None, "fallback_reason": None, "visual": None, "follow_ups": []}
    if asked >= 1 and prev and has(text, kb.REPEAT): return {**base, "reply": prev, "asked": asked, "mode": "repeat"}
    if _is_plot_session(history, text, context):
        plan = _offline_plot_reply(history, text, lang, context)
        return {**base, "timings": {"retrieval_ms": T.lap()}, "reply": plan["reply"], "visual": plan["visual"], "follow_ups": plan["follow_ups"], "asked": max(asked, 1), "mode": "guide"}
    new_crop = retrieval.crop_of(text); switched = bool(new_crop and new_crop != retrieval.crop_of(" ".join(user_texts[:-1])))
    query = text if switched else " ".join(user_texts)
    found = [d for _, d in retrieval.search(query, lang, k=50)]
    hits = [d for d in found if d.verified][:3] + [d for d in found if not d.verified][:1]
    base["timings"] = {"retrieval_ms": T.lap()}
    base["evidence"] = [{"id": d.id, "title": d.title, "source": d.source, "verified": d.verified} for d in hits]
    base["sources"] = [{"title": d.title, "url": d.url, "publisher": d.source} for d in hits if d.verified]
    oos = has(text, kb.OOS) and not find_key(text, kb.SYMPTOMS)
    if llm.configured() and not skip_llm and hits and not oos:
        try:
            passages = [f"[{d.title}; {d.source}]\n{d.passage(lang)}" for d in hits]
            hist = [] if switched else [{"role": r, "content": t} for r, t in history]
            reply = llm.complete(llm.build_messages(hist + [{"role": "user", "content": text}], passages, lang, has(text, kb.CONFUSED), context))
            base["timings"].update({"llm_" + k: v for k, v in llm.last_timing().items() if k.endswith("_ms")})
            ok, why = safety.validate(reply, lang)
            if ok: return {**base, "reply": reply, "asked": max(asked, 1), "mode": "llm"}
            base["llm_error"] = "blocked by safety check: " + why
        except llm.LLMError as e: base["llm_error"] = str(e)
        except Exception as e: base["llm_error"] = type(e).__name__
    reply, new = respond(user_texts, lang, asked, history)
    reason = "no_api_key" if not llm.configured() else base["llm_error"] or "no_evidence"
    return {**base, "reply": reply, "asked": new, "mode": "guide" if reason == "no_evidence" else "fallback", "fallback_reason": reason}

def _note(text: str, localized: bool, lang: str) -> str:
    return text if localized else kb.UI["fallback_note"][lang] + text