import logging, os, re, threading, time
from typing import Literal, Optional
from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException
from pydantic import BaseModel, Field
from fastapi.responses import Response
from . import closing, cropkb, db, engine, kb, llm, retrieval, speech, timing, tts
from .lang import LANGUAGES, SPEECH_TAGS, resolve_language
from .vision import screen_leaf_image
from .risk_fusion import fetch_weather_history, fuse_risk, WeatherContext
from .agronomist import (
    add_follow_up,
    confirm_case,
    get_case,
    get_hotspots,
    list_cases,
    save_case,
)

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(message)s")
log = logging.getLogger("fasalmitr")
app = FastAPI(title="FasalMitr")
MAX_UPLOAD = int(float(os.getenv("MAX_UPLOAD_MB", "15")) * 1024 * 1024)
_EXT = {".webm", ".mp4", ".m4a", ".ogg", ".oga", ".wav", ".mp3", ".aac", ".flac", ".opus"}
if os.getenv("CORS_ORIGINS"):
    from fastapi.middleware.cors import CORSMiddleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in os.environ["CORS_ORIGINS"].split(",") if o.strip()],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Client-Id"],
    )

_LEAKED_SCRIPT_RE = re.compile(
    r"[\u0400-\u04ff\u0600-\u06ff\u0e00-\u0e7f"
    r"\u1100-\u11ff\u2e80-\u2eff\u3000-\u30ff\u3130-\u318f\u31f0-\u31ff"
    r"\u3400-\u4dbf\u4e00-\u9fff\ua960-\ua97f\uac00-\ud7ff\uf900-\ufaff]+"
    r"[\u0900-\u0903\u093a-\u094f\u0951-\u0957\u0962-\u0963"
    r"\u0b82\u0bbe-\u0bcd\u0bd7"
    r"\u0c00-\u0c04\u0c3e-\u0c56\u0c62-\u0c63"
    r"\u0c81-\u0c83\u0cbc\u0cbe-\u0cd6\u0ce2-\u0ce3"
    r"\u0d00-\u0d03\u0d3b-\u0d4e\u0d57\u0d62-\u0d63]*"
)

def _clean_reply(text: str) -> str:
    """Strip leaked Hangul/CJK/foreign subword tokens and any orphaned Indic vowel marks."""
    if not text:
        return text
    cleaned = _LEAKED_SCRIPT_RE.sub("", text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r" +([,.;:!?।॥])", r"\1", cleaned)
    return cleaned.strip() or text

def _safe(fn, default=None):
    """Optional diagnostic fields must never turn an endpoint into HTTP 500."""
    try: return fn()
    except Exception as e:
        log.warning("diagnostic field failed: %s", type(e).__name__); return default

def _owner(x_client_id: str | None):
    if x_client_id and not db.valid_owner(x_client_id): raise HTTPException(422, "Invalid client id")
    return x_client_id

@app.on_event("startup")
def _preload():
    if os.getenv("WHISPER_PRELOAD", "true") != "false":
        threading.Thread(target=speech.preload, daemon=True).start()

    if os.getenv("TTS_PRELOAD", "false") == "true":
        threading.Thread(target=tts.preload, daemon=True).start()
    elif os.getenv("TTS_BACKGROUND_INIT", "true") == "true" and tts.ENGINE == "mithi":
        threading.Thread(target=tts._ensure_mithi_loaded, daemon=True).start()

    if os.getenv("TTS_PREWARM_STATIC", "true") == "true":
        threading.Thread(target=lambda: _safe(tts.prewarm_static), daemon=True).start()
    threading.Thread(target=lambda: _safe(retrieval.stats), daemon=True).start()

class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = None
    detected_language: str | None = None
    language: str | None = None

class ExpertReviewPayload(BaseModel):
    expert_label: str = Field(min_length=1, max_length=120)
    expert_notes: str = Field(default="", max_length=1000)
    reviewed_by: str = Field(default="agronomist", max_length=120)
    status: Literal["pending_review", "auto_logged", "monitoring", "confirmed", "resolved"] = "confirmed"
    next_check_in: Optional[str] = Field(default=None, max_length=20)

class FollowUpPayload(BaseModel):
    outcome: Literal["improving", "stable", "worsening", "resolved"]
    notes: str = Field(default="", max_length=1000)
    next_check_in: Optional[str] = Field(default=None, max_length=20)

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "speech": _safe(speech.status, {"error": "unavailable"}),
        "llm": {"configured": _safe(llm.configured, False)},
        "knowledge": _safe(retrieval.stats, {"error": "unavailable"}),
        "tts": _safe(lambda: {"engine": tts.ENGINE, "model_loaded": tts.status()["model_loaded"]}, {"error": "unavailable"}),
    }

@app.get("/api/llm/check")
def llm_check():
    if not llm.configured(): return {"configured": False, "ok": False, "error": "GROQ_API_KEY is not set"}
    import time as _t; t = _t.perf_counter()
    try:
        out = llm.complete([{"role": "user", "content": "Reply with the single word: ok"}])
        return {"configured": True, "ok": True, "model": llm.model(), "latency_ms": round((_t.perf_counter() - t) * 1000), "sample": out[:40]}
    except Exception as e:
        return {"configured": True, "ok": False, "model": llm.model(), "error": str(e) or type(e).__name__}

@app.get("/api/languages")
def languages():
    return [{"code": k, "name": v, "speech_tag": SPEECH_TAGS[k]} for k, v in LANGUAGES.items()]

@app.get("/api/crops")
def get_crops():
    all_crops = cropkb.crops()
    items = [
        {
            "key": c.key,
            "category": c.category,
            "names": {lang: c.name_in(lang) for lang in cropkb.LANGS},
        }
        for c in all_crops.values()
    ]
    items.sort(key=lambda x: x["names"]["en"].lower())
    return {"crops": items}

@app.post("/api/transcribe")
def transcribe(audio: UploadFile = File(...), language: str | None = Form(None), expect: str | None = Form(None)):
    if language in ("", "auto"): language = None
    if language is not None and language not in LANGUAGES: raise HTTPException(422, "Unsupported language")
    data = audio.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD: raise HTTPException(413, "That recording is too large. Please record a shorter question.")
    if len(data) < 500: return speech.empty_result("empty", language)
    ext = os.path.splitext(audio.filename or "")[1].lower(); ext = ext if ext in _EXT else ".webm"
    try:
        if expect == "yes_no" and language:
            hint = closing.HINT[language] if closing.USE_HINT else None
            return closing.apply_to_transcript(speech.transcribe(data, ext, language, prompt=hint) if hint else speech.transcribe(data, ext, language))
        return speech.transcribe(data, ext, language)
    except speech.Busy:
        raise HTTPException(503, "The speech service is busy. Please try again in a moment.")
    except speech.AudioError:
        raise HTTPException(422, "I could not read that recording. Please try again.")
    except ValueError as e:
        if "empty sequence" in str(e): return speech.empty_result("no_speech", language)
        log.exception("transcribe failed"); raise HTTPException(503, "Speech model unavailable (download or load failed). Please type your message.")
    except ImportError:
        raise HTTPException(503, "Speech model not installed. Please type your message.")
    except Exception:
        log.exception("transcribe failed")
        raise HTTPException(503, "Speech model unavailable (download or load failed). Please type your message.")

@app.post("/api/chat")
def chat(body: ChatIn, x_client_id: str | None = Header(default=None)):
    owner = _owner(x_client_id)
    text = body.text.strip()
    if not text: raise HTTPException(422, "Empty message")
    if body.language not in (None, "", "auto") and body.language not in LANGUAGES: raise HTTPException(422, "Unsupported language")
    sel = body.language if body.language in LANGUAGES else None
    res = resolve_language(sel, text, body.detected_language); lang, source, conflict, conf = res["language"], res["source"], res["mismatch"], res["confidence"]; T = timing.Watch()
    c = db.conn()
    try:
        conv = db.get_or_create(c, body.conversation_id, lang or "en", owner)
        if not lang:
            reply = kb.UI["confirm"][conv["lang"] if conv["lang"] in LANGUAGES else "en"]
            return {"conversation_id": conv["id"], "reply": reply, "language": None, "uncertain": True}
        hist = db.history(c, conv["id"])
        ctx = engine.update_context(db.get_context(conv), text)
        answered = bool(conv["asked"]) and any(r == "assistant" for r, _ in hist)
        end = closing.step(ctx, text, lang, answered)
        if end:
            out = {"reply": end["reply"], "asked": conv["asked"], "mode": "closing", "evidence": [], "sources": [], "llm_error": None, "fallback_reason": None, "timings": {},
                   "closing": end["state"], "speech_chunks": end["speech_chunks"], "signature": end["signature"], "visual": None, "follow_ups": []}
        else:
            out = engine.respond_full(hist, text, lang, conv["asked"], ctx); closing.after_answer(ctx, out, text, lang, answered)
            out["reply"] = _clean_reply(out["reply"])
            if out.get("speech_chunks"):
                out["speech_chunks"] = [_clean_reply(ch) for ch in out["speech_chunks"] if _clean_reply(ch)]
        reply, asked = out["reply"], out["asked"]
        db.set_context(c, conv["id"], ctx)
        db.add(c, conv["id"], "user", text, lang); db.add(c, conv["id"], "assistant", reply, lang)
        c.execute("UPDATE conversations SET lang=?, asked=? WHERE id=?", (lang, asked, conv["id"]))
        c.commit()
        timing.emit("chat", lang=lang, mode=out["mode"], **out.get("timings", {}), total_ms=T.ms())
        return {
            "conversation_id": conv["id"], "reply": reply, "language": lang, "speech_tag": SPEECH_TAGS[lang],
            "confidence": conf, "uncertain": False, "language_changed": lang != conv["lang"],
            "language_source": source, "selected_language": sel, "detected_language": res["detected"],
            "response_language": lang, "language_mismatch": conflict, "context": ctx,
            "speech_chunks": out.get("speech_chunks") or tts.split_for_speech(reply),
            "closing": out.get("closing"), "signature": out.get("signature"),
            "closing_words": {"yes": closing.YES_WORD[lang], "no": closing.NO_WORD[lang]} if out.get("closing") in ("ask", "clarify") else None,
            "timings": {**out.get("timings", {}), "total_ms": T.ms()}, "mode": out["mode"],
            "evidence": out["evidence"], "sources": out["sources"], "llm_error": out["llm_error"],
            "fallback_reason": out["fallback_reason"], "analysis": out.get("analysis"),
            "visual": out.get("visual"), "follow_up_questions": out.get("follow_ups") or [],
        }
    finally:
        c.close()

# --- PS-02 Early Crop Stress, Risk Intelligence & Agronomist Workflow ---

@app.post("/api/screen")
async def screen_crop_risk(
    image: UploadFile = File(...),
    crop: str = Form(...),
    growth_stage: str = Form("vegetative"),
    observations: str = Form(""),
    village: str = Form("Unknown Village"),
    plot_id: str = Form(""),
    lat: float = Form(17.3850),
    lon: float = Form(78.4867),
    farmer_notes: str = Form(""),
    manual_humidity: Optional[float] = Form(None),
    manual_temp: Optional[float] = Form(None),
    manual_rainfall_7d: Optional[float] = Form(None),
):
    raw = await image.read(MAX_UPLOAD + 1)
    if not raw:
        raise HTTPException(400, "Empty image upload.")
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "Image is too large. Please upload a smaller photo.")
    try:
        vision = screen_leaf_image(raw).to_dict()
    except Exception:
        log.exception("image screening failed")
        raise HTTPException(422, "Could not read that image. Please upload a valid leaf photo (JPG/PNG/WebP).")

    if manual_humidity is not None or manual_temp is not None or manual_rainfall_7d is not None:
        weather = WeatherContext(
            avg_humidity_pct=manual_humidity if manual_humidity is not None else 65.0,
            avg_temp_c=manual_temp if manual_temp is not None else 28.0,
            total_rainfall_mm_7d=manual_rainfall_7d if manual_rainfall_7d is not None else 0.0,
            source="manual",
        )
    else:
        weather = fetch_weather_history(lat, lon)

    obs_list = [o.strip() for o in observations.split(",") if o.strip()]
    assessment = fuse_risk(
        crop=crop,
        growth_stage=growth_stage,
        vision_result=vision,
        weather=weather,
        observations=obs_list,
    ).to_dict()

    return save_case(
        crop=crop,
        growth_stage=growth_stage,
        vision=vision,
        assessment=assessment,
        village=village,
        plot_id=plot_id or None,
        lat=lat,
        lon=lon,
        farmer_notes=farmer_notes,
    )

@app.get("/api/cases")
def api_list_cases(status: Optional[str] = None, limit: int = 100):
    return {"cases": list_cases(status=status, limit=max(1, min(500, limit)))}

@app.get("/api/cases/{case_id}")
def api_get_case(case_id: str):
    case = get_case(case_id)
    if not case:
        raise HTTPException(404, "Case not found.")
    return case

@app.post("/api/cases/{case_id}/review")
def api_review_case(case_id: str, payload: ExpertReviewPayload):
    updated = confirm_case(
        case_id,
        expert_label=payload.expert_label,
        expert_notes=payload.expert_notes,
        reviewed_by=payload.reviewed_by,
        new_status=payload.status,
        next_check_in=payload.next_check_in,
    )
    if not updated:
        raise HTTPException(404, "Case not found.")
    return updated

@app.post("/api/cases/{case_id}/followup")
def api_add_followup(case_id: str, payload: FollowUpPayload):
    updated = add_follow_up(
        case_id,
        outcome=payload.outcome,
        notes=payload.notes,
        next_check_in=payload.next_check_in,
    )
    if not updated:
        raise HTTPException(404, "Case not found.")
    return updated

@app.get("/api/hotspots")
def api_hotspots():
    return {"hotspots": get_hotspots()}

# --- Conversations, TTS & Metrics ---

@app.get("/api/conversations")
def list_conv(x_client_id: str | None = Header(default=None)):
    with db.session() as c: return db.list_conversations(c, _owner(x_client_id))

@app.get("/api/conversations/{cid}")
def get_conv(cid: str, x_client_id: str | None = Header(default=None)):
    with db.session() as c: conv = db.get_conversation(c, cid, _owner(x_client_id))
    if not conv: raise HTTPException(404, "Conversation not found")
    return conv

@app.delete("/api/conversations/{cid}")
def del_conv(cid: str, x_client_id: str | None = Header(default=None)):
    with db.session() as c: ok = db.delete_conversation(c, cid, _owner(x_client_id))
    if not ok: raise HTTPException(404, "Conversation not found")
    return {"deleted": cid}

class TtsIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    language: str
    session: str | None = Field(default=None, max_length=64)

class ProbeIn(BaseModel):
    language: str
    wait: bool = False

class CancelIn(BaseModel):
    session: str = Field(min_length=1, max_length=64)

@app.get("/api/tts/status")
def tts_status(): return _safe(tts.status, {"engine": tts.ENGINE, "error": "status unavailable", "languages": {}})

@app.post("/api/tts/probe")
def tts_probe(body: ProbeIn):
    if body.language not in LANGUAGES: raise HTTPException(422, "Unsupported language")
    return tts.probe(body.language, force=True) if body.wait else tts.start_probe(body.language)

@app.post("/api/tts/cancel")
def tts_cancel(body: CancelIn):
    tts.cancel(body.session); return {"ok": True}

@app.post("/api/tts/plan")
def tts_plan(body: TtsIn):
    return {"chunks": tts.split_for_speech(body.text)}

@app.post("/api/tts")
def tts_speak(body: TtsIn):
    if body.language not in LANGUAGES: raise HTTPException(422, "Unsupported language")
    t = time.perf_counter()
    try:
        wav, info = tts.synthesize_ex(body.text, body.language, session=body.session)
        h = {"X-TTS-Ms": str(round((time.perf_counter() - t) * 1000)), "X-Audio-Seconds": str(round(tts.wav_seconds(wav), 2)), "X-TTS-Cache": str(info.get("cache", "")),
             **{f"X-TTS-{k.split('_')[0].title()}-Ms": str(v) for k, v in info.items() if k.endswith("_ms")}, "X-TTS-Engine": str(info.get("engine") or tts.ENGINE),
             **({"X-TTS-Fallback": "".join(c if 32 <= ord(c) < 127 else "?" for c in str(info["fallback"]))[:160]} if info.get("fallback") else {}),
             "Access-Control-Expose-Headers": "X-TTS-Ms,X-TTS-Cache,X-TTS-Queue-Ms,X-TTS-Model-Ms,X-TTS-Init-Ms,X-TTS-Engine,X-TTS-Fallback,X-Audio-Seconds"}
        return Response(wav, media_type="audio/wav", headers=h)
    except tts.Cancelled:
        raise HTTPException(409, "cancelled")
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    except Exception:
        log.exception("tts failed")
        raise HTTPException(503, "Natural voice failed. The device voice will be used instead.")

class ClientTimings(BaseModel):
    session: str | None = None; language: str | None = None
    record_end_to_transcript_ms: int | None = None; transcript_to_reply_ms: int | None = None
    reply_to_first_audio_ms: int | None = None; total_ms: int | None = None; voice: str | None = None
    text_visible_ms: int | None = None; tts_generation_ms: int | None = None; playback_ms: int | None = None

@app.post("/api/metrics")
def client_metrics(m: ClientTimings):
    timing.emit("client", **m.model_dump())
    if m.voice == "server" and m.language and m.playback_ms is not None: tts.note_playback(m.language)
    return {"ok": True}