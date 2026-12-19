"""STT wrapper: 2-tier fallback chain:
1. Groq Whisper (whisper-large-v3) — primary cloud STT for en/hi/te/ta/kn/ml
2. Local faster-whisper — offline edge fallback
Includes punctuation-only and syllable/stem-repetition hallucination guards."""
import math, os, re, tempfile, threading, time
import requests
from .lang import SUPPORTED, script_counts, script_ok
from . import timing

ENGINE = os.getenv("STT_ENGINE", "groq").split("#")[0].strip().lower()

GROQ_STT_URL = os.getenv("GROQ_STT_URL", "https://api.groq.com/openai/v1/audio/transcriptions")
GROQ_STT_MODEL = os.getenv("GROQ_STT_MODEL", "whisper-large-v3").split("#")[0].strip()
GROQ_STT_TIMEOUT = float(os.getenv("GROQ_STT_TIMEOUT", "25"))

BEAM = int(os.getenv("WHISPER_BEAM", "5"))
AUTO_MIN = float(os.getenv("WHISPER_AUTO_MIN", "0.6")); AUTO_MARGIN = float(os.getenv("WHISPER_AUTO_MARGIN", "0.2"))
MIN_TRANSCRIPT_CONF = float(os.getenv("WHISPER_MIN_TRANSCRIPT_CONF", "0.40"))
MAX_NO_SPEECH = float(os.getenv("WHISPER_MAX_NO_SPEECH", "0.6"))
DIAG_DETECT = os.getenv("WHISPER_DIAG_DETECT", "false").lower() == "true"
DIAG_MISMATCH_P = float(os.getenv("WHISPER_DIAG_MISMATCH_P", "0.7"))
MAX_SECONDS = float(os.getenv("MAX_AUDIO_SECONDS", "90"))
MAX_CONCURRENT = max(1, int(os.getenv("STT_MAX_CONCURRENT", "4")))
SCRIPT_RETRY = os.getenv("WHISPER_SCRIPT_RETRY", "true").lower() != "false"
USE_PROMPT = os.getenv("WHISPER_INITIAL_PROMPT", "false").lower() == "true"
TEMPERATURES = tuple(float(x) for x in os.getenv("WHISPER_TEMPERATURES", "0,0.4").split(",") if x.strip() != "") or (0.0,)
NO_TIMESTAMPS = os.getenv("WHISPER_WITHOUT_TIMESTAMPS", "true").lower() != "false"
VAD_SILENCE_MS = int(os.getenv("WHISPER_VAD_MIN_SILENCE_MS", "500")); VAD_PAD_MS = int(os.getenv("WHISPER_VAD_SPEECH_PAD_MS", "200"))
NORMALIZE = os.getenv("AUDIO_NORMALIZE", "true").lower() != "false"
NORM_TARGET = float(os.getenv("AUDIO_NORMALIZE_PEAK", "0.7")); NORM_MAX_GAIN = float(os.getenv("AUDIO_NORMALIZE_MAX_GAIN", "12"))
HOTWORDS = os.getenv("WHISPER_HOTWORDS", "false").lower() == "true"
_slots = threading.BoundedSemaphore(MAX_CONCURRENT)

def _groq_key() -> str:
    return os.getenv("GROQ_API_KEY", "").split("#")[0].strip().strip("\"'")

def _use_groq() -> bool:
    return ENGINE in ("groq", "groq_whisper") and bool(_groq_key())

def _is_garbage(text: str) -> bool:
    """Detect punctuation-only output (', , ,') or syllable/word-repetition hallucinations ('మారు మారు...')."""
    if not text or not text.strip():
        return True
    alnum = re.sub(r"[\W_]+", "", text, flags=re.UNICODE)
    if not alnum:
        return True
    compact = re.sub(r"\s+", "", text)
    if len(compact) >= 8 and re.search(r"(.{1,6}?)\1{4,}", compact):
        return True
    words = [re.sub(r"[^\w]", "", w, flags=re.UNICODE).lower() for w in text.split()]
    words = [w for w in words if len(w) >= 2]
    if len(words) >= 5:
        stems = [w[:4] for w in words]
        most_common = max(stems.count(s) for s in set(stems))
        if most_common >= 4 and most_common / len(stems) >= 0.5:
            return True
    return False

def preprocess(audio):
    info = {"gain": 1.0, "peak": None}
    if not NORMALIZE or not hasattr(audio, "shape") or not getattr(audio, "size", 0): return audio, info
    try:
        audio = audio - float(audio.mean()); peak = float(abs(audio).max()); info["peak"] = round(peak, 4)
        if SILENCE_PEAK <= peak < NORM_TARGET / 2:
            gain = min(NORM_TARGET / peak, NORM_MAX_GAIN); audio = (audio * gain).astype("float32"); info["gain"] = round(gain, 2)
    except Exception: pass
    return audio, info

_hot_cache: dict = {}
def hotwords(lang: str | None) -> str | None:
    if not HOTWORDS or not lang: return None
    if lang not in _hot_cache:
        try:
            from . import cropkb
            names = [c.name_in(lang) for c in cropkb.crops().values() if c.names.get(lang)]
            _hot_cache[lang] = " ".join(dict.fromkeys(n for n in names if n))[:400] or None
        except Exception: _hot_cache[lang] = None
    return _hot_cache[lang]

def _decode_options(language, prompt) -> dict:
    kw = {"temperature": TEMPERATURES, "without_timestamps": NO_TIMESTAMPS, "vad_parameters": {"min_silence_duration_ms": VAD_SILENCE_MS, "speech_pad_ms": VAD_PAD_MS}}
    if prompt: kw["initial_prompt"] = prompt
    hw = hotwords(language)
    if hw and not prompt: kw["hotwords"] = hw
    return kw

PROMPTS = {"en": "My paddy leaves are turning yellow. Cotton, wheat, pests, fertilizer, irrigation.",
           "hi": "मेरे धान के पत्ते पीले हो रहे हैं। कपास, गेहूं, कीट, खाद, सिंचाई।",
           "te": "నా వరి ఆకులు పసుపు రంగులోకి మారుతున్నాయి. పత్తి, గోధుమ, పురుగులు, ఎరువు, నీటి పారుదల.",
           "ta": "என் நெல் இலைகள் மஞ்சளாகின்றன. பருத்தி, கோதுமை, பூச்சிகள், உரம், நீர்ப்பாசனம்.",
           "kn": "ನನ್ನ ಭತ್ತದ ಎಲೆಗಳು ಹಳದಿ ಆಗುತ್ತಿವೆ. ಹತ್ತಿ, ಗೋಧಿ, ಕೀಟ, ಗೊಬ್ಬರ, ನೀರಾವರಿ.",
           "ml": "എന്റെ നെല്ലിന്റെ ഇലകൾ മഞ്ഞയാകുന്നു. പരുത്തി, ഗോതമ്പ്, കീടം, വളം, ജലസേചനം."}
class Busy(Exception): """All speech-recognition slots are taken; the caller should retry shortly."""
_model = None; _lock = threading.Lock(); _error = None; _load_ms = None; _tl = threading.local()

def get_model():
    global _model, _error, _load_ms
    with _lock:
        if _model is None:
            try:
                t = time.perf_counter()
                from faster_whisper import WhisperModel
                _model = WhisperModel(os.getenv("WHISPER_MODEL", "base"), device="cpu", compute_type="int8", cpu_threads=int(os.getenv("WHISPER_THREADS", "0").split("#")[0].strip() or "0"))
                _load_ms = round((time.perf_counter() - t) * 1000); _error = None
                timing.emit("whisper_load", ms=_load_ms, model=os.getenv("WHISPER_MODEL", "base"))
            except Exception as e:
                _error = str(e); raise
    return _model

def status():
    if _use_groq():
        return {"loaded": True, "error": None, "engine": "groq", "model": GROQ_STT_MODEL, "fallback": "whisper", "load_ms": 0, "max_concurrent": MAX_CONCURRENT}
    return {"loaded": _model is not None, "error": _error, "engine": ENGINE, "model": os.getenv("WHISPER_MODEL", "base"), "load_ms": _load_ms, "max_concurrent": MAX_CONCURRENT, "script_retry": SCRIPT_RETRY, "initial_prompt": USE_PROMPT,
            "decode": {"beam": BEAM, "temperatures": list(TEMPERATURES), "without_timestamps": NO_TIMESTAMPS, "normalize": NORMALIZE, "hotwords": HOTWORDS, "threads": os.getenv("WHISPER_THREADS", "0")}}

def preload() -> None:
    if _use_groq():
        timing.emit("stt_groq_ready", model=GROQ_STT_MODEL)
        return
    try:
        import numpy as np
        m = get_model(); t = time.perf_counter()
        list(m.transcribe(np.zeros(16000, dtype="float32"), language="en")[0]); timing.emit("whisper_warmup", ms=round((time.perf_counter() - t) * 1000))
    except Exception as e: timing.emit("whisper_preload_failed", error=str(e)[:200])

def _decode(path: str):
    from faster_whisper.audio import decode_audio
    return decode_audio(path, sampling_rate=16000)

def _run(model, audio, language, prompt=None):
    kw = _decode_options(language, prompt)
    try: segs, info = model.transcribe(audio, language=language, task="transcribe", vad_filter=True, beam_size=BEAM, condition_on_previous_text=False, **kw)
    except TypeError:
        segs, info = model.transcribe(audio, language=language, task="transcribe", vad_filter=True, beam_size=BEAM, condition_on_previous_text=False, **({"initial_prompt": prompt} if prompt else {}))
    segs = list(segs)
    _tl.stats = segment_stats(segs)
    return " ".join(s.text.strip() for s in segs).strip(), info

def segment_stats(segs) -> dict:
    def _num(name):
        vals = []
        for s in segs:
            v = s.get(name) if isinstance(s, dict) else getattr(s, name, None)
            if isinstance(v, (int, float)): vals.append(v)
        return vals
    lp, ns = _num("avg_logprob"), _num("no_speech_prob")
    return {"avg_logprob": round(sum(lp) / len(lp), 3) if lp else None, "no_speech_prob": round(max(ns), 3) if ns else None, "segments": len(segs)}

def transcript_confidence(stats: dict) -> float | None:
    lp = stats.get("avg_logprob")
    return None if lp is None else round(math.exp(min(0.0, lp)), 3)

def doubtful(stats: dict) -> bool:
    tc, ns = transcript_confidence(stats), stats.get("no_speech_prob")
    return (tc is not None and tc < MIN_TRANSCRIPT_CONF) or (ns is not None and ns > MAX_NO_SPEECH)

def _language_probs(model, audio):
    if hasattr(model, "detect_language"):
        res = model.detect_language(audio); allp = res[-1] if isinstance(res, (list, tuple)) and res else None
        if isinstance(allp, dict): allp = list(allp.items())
        return [(str(l), float(p)) for l, p in allp] if allp else ([(res[0], float(res[1]))] if res and res[0] else [])
    feats = model.feature_extractor(audio)
    enc = model.encode(feats[:, : model.feature_extractor.nb_max_frames])
    return [(tok[2:-2], float(p)) for tok, p in model.model.detect_language(enc)[0]]

def diag_detect(model, audio) -> tuple[str | None, float | None]:
    try:
        allp = dict(_language_probs(model, audio))
        if not allp: return None, None
        best = max(SUPPORTED, key=lambda l: allp.get(l, 0.0))
        return (best, round(allp[best], 3)) if allp.get(best, 0.0) > 0 else (None, None)
    except Exception as e:
        timing.emit("diag_detect_failed", error=str(e)[:120]); return None, None

def ranked(info) -> list:
    allp = dict(getattr(info, "all_language_probs", None) or [])
    if not allp:
        if info.language not in SUPPORTED:
            return []
        probability = float(getattr(info, "language_probability", 0.0) or 0.0)
        return [(info.language, probability)]
    sub = [(lang, float(allp.get(lang, 0.0) or 0.0)) for lang in SUPPORTED]
    if not any(probability > 0 for _, probability in sub):
        return []
    return sorted(sub, key=lambda item: -item[1])

class AudioError(Exception): pass

SILENCE_PEAK = float(os.getenv("SILENCE_PEAK", "0.01"))
MIN_SECONDS = float(os.getenv("MIN_AUDIO_SECONDS", "0.3"))
MESSAGES = {"empty": "I did not receive any sound. Please tap the microphone and speak again.",
            "too_short": "That recording was too short. Please tap the microphone and speak again.",
            "silence": "I could not hear any speech. Please check your microphone, tap it and speak again, or type your question.",
            "no_speech": "I could not hear any words in that recording. Please try again, or type your question.",
            "wrong_script": "I could not write down your speech in the language you selected, so I did not use it. Your language has not been changed. Please speak again a little slower, or type your question.",
            "too_long": "That recording is too long. Please ask one question at a time (under a minute and a half).",
            "language_uncertain": "I could not identify a supported language clearly. Please choose the language you spoke, or try again."}

CONF_NOTE = "transcript_confidence = exp(mean Whisper segment avg_logprob): the model's own self-estimate for its words. It is NOT calibrated, NOT a probability of being correct and says nothing about the language."

def _fields(sel, detected=None, forced=False, tconf=None, lconf=None, mismatch=None, stats=None) -> dict:
    stats = stats or {}
    return {"selected_language": sel, "detected_language": detected, "language_forced": forced, "transcript_confidence": tconf, "language_confidence": lconf,
            "language_mismatch": mismatch, "avg_logprob": stats.get("avg_logprob"), "no_speech_prob": stats.get("no_speech_prob")}

def empty_result(reason: str, language: str | None = None, **timings) -> dict:
    forced = language in SUPPORTED
    return {"text": "", "language": language, "confidence": None, "uncertain": True, "forced": forced, "candidates": [], "reason": reason, "uncertain_reasons": [reason],
            "confidence_kind": None, "confidence_calibrated": False,
            "message": MESSAGES.get(reason, MESSAGES["no_speech"]), "timings": timings, **_fields(language, forced=forced, tconf=None, lconf=None)}

def _audio_problem(audio) -> str | None:
    if not hasattr(audio, "shape"): return None
    if audio.size == 0: return "empty"
    if audio.size < MIN_SECONDS * 16000: return "too_short"
    return "silence" if float(abs(audio).max()) < SILENCE_PEAK else None

def _run_guarded(model, audio, language, prompt=None):
    try: return _run(model, audio, language, prompt)
    except ValueError as e:
        if "empty sequence" in str(e): return None
        raise

def _slot():
    if not _slots.acquire(timeout=float(os.getenv("STT_QUEUE_WAIT", "20"))): raise Busy()

# ---- Tier 1: Groq Whisper ----
def _groq_call(data: bytes, suffix: str, language: str | None, prompt: str | None) -> dict:
    ext = suffix if suffix.startswith(".") else f".{suffix or 'webm'}"
    form = {"model": GROQ_STT_MODEL, "response_format": "verbose_json", "temperature": "0"}
    if language in SUPPORTED: form["language"] = language
    if prompt: form["prompt"] = prompt
    r = requests.post(
        GROQ_STT_URL,
        headers={"Authorization": f"Bearer {_groq_key()}"},
        files={"file": (f"audio{ext}", data)},
        data=form,
        timeout=GROQ_STT_TIMEOUT,
    )
    if r.status_code != 200:
        raise RuntimeError(f"Groq STT HTTP {r.status_code}: {r.text[:160]}")
    return r.json()

def _transcribe_groq(data: bytes, suffix: str = ".webm", language: str | None = None, hint: str | None = None) -> dict:
    if not data:
        return empty_result("empty", language if language in SUPPORTED else None)
    t0 = time.perf_counter()
    sel = language if language in SUPPORTED else None
    passes = 1; reason = None; retried = False; seen_scripts = None; why = []
    prompt = hint or (PROMPTS[sel] if (sel and USE_PROMPT) else None)
    res = _groq_call(data, suffix, sel, prompt)
    text = (res.get("text") or "").strip()
    segs = res.get("segments") or []
    stats = segment_stats(segs)
    dur = round(float(res.get("duration") or 0.0), 2) or None
    if dur is not None and dur < MIN_SECONDS:
        return empty_result("too_short", sel, total_ms=round((time.perf_counter() - t0) * 1000))
    if _is_garbage(text):
        text, reason = "", "no_speech"
    if sel:
        lang, forced = sel, True
        if text and not script_ok(text, sel):
            seen_scripts = script_counts(text)
            text, reason = "", "wrong_script"
        tconf, lconf = transcript_confidence(stats), None
        conf, cands, detected, mismatch = tconf, [], None, None
        if tconf is not None and tconf < MIN_TRANSCRIPT_CONF: why.append("low_transcript_confidence")
        if (stats.get("no_speech_prob") or 0) > MAX_NO_SPEECH: why.append("high_no_speech_probability")
        if reason: why.append(reason)
        uncertain = (not text) or doubtful(stats) or retried
    else:
        raw_lang = (res.get("language") or "").lower()
        name_map = {"english": "en", "hindi": "hi", "telugu": "te", "tamil": "ta", "kannada": "kn", "malayalam": "ml"}
        lang = name_map.get(raw_lang, raw_lang if raw_lang in SUPPORTED else None)
        forced = False
        if not lang:
            text, reason, conf, cands = "", "language_uncertain", 0.0, []
        else:
            if text and not script_ok(text, lang): text, reason = "", "wrong_script"
            conf = transcript_confidence(stats)
            cands = [{"language": lang, "p": conf or 0.9}]
        tconf, lconf, detected, mismatch = transcript_confidence(stats), conf, lang, None
        uncertain = (lang is None) or (not text) or doubtful(stats)
    if not text and not reason: reason = "no_speech"
    total_ms = round((time.perf_counter() - t0) * 1000)
    timings = {"model_ms": 0, "decode_ms": 0, "preprocess_ms": 0, "whisper_ms": total_ms, "passes": passes, "total_ms": total_ms,
               "audio_s": dur, "rtf": round(total_ms / 1000 / dur, 3) if dur else None, "gain": 1.0, "detect_ms": None}
    timing.emit("transcribe", engine="groq", language=lang, forced=forced, confidence=conf, transcript_confidence=tconf, avg_logprob=stats.get("avg_logprob"), no_speech_prob=stats.get("no_speech_prob"), uncertain=uncertain, reason=reason, script_retry=retried, **timings)
    diag = {"audio_seconds": dur, "segments": stats.get("segments"), "script_retry_used": retried, "rejected_script_letters": seen_scripts if reason == "wrong_script" else None}
    return {"text": text, "language": lang, "confidence": None if conf is None else round(conf, 3), "uncertain": uncertain, "forced": forced,
            "candidates": cands, "reason": reason, "message": MESSAGES.get(reason) if reason else None, "timings": {"engine": "groq", **timings},
            "uncertain_reasons": why if uncertain else [], "confidence_kind": "transcript_self_estimate" if tconf is not None else None, "confidence_calibrated": False, "diagnostics": diag,
            **_fields(sel, detected=detected, forced=forced, tconf=tconf, lconf=lconf, mismatch=mismatch, stats=stats)}

def transcribe(data: bytes, suffix: str = ".webm", language: str | None = None, prompt: str | None = None) -> dict:
    _slot()
    try:
        if _use_groq():
            try:
                return _transcribe_groq(data, suffix, language, prompt)
            except Exception as e:
                timing.emit("groq_stt_fallback", error=str(e)[:160])
        return _transcribe(data, suffix, language, prompt) if prompt else _transcribe(data, suffix, language)
    finally: _slots.release()

# ---- Tier 2: Local Faster-Whisper (offline fallback) ----
def _transcribe(data: bytes, suffix: str = ".webm", language: str | None = None, hint: str | None = None) -> dict:
    t0 = time.perf_counter(); model = get_model(); t_model = round((time.perf_counter() - t0) * 1000)
    with tempfile.NamedTemporaryFile(suffix=suffix or ".webm", delete=False) as f: f.write(data); p = f.name
    try:
        t = time.perf_counter()
        try: audio = _decode(p)
        except Exception as e: raise AudioError(str(e)[:120])
        t_decode = round((time.perf_counter() - t) * 1000)
        sel = language if language in SUPPORTED else None
        problem = _audio_problem(audio)
        if not problem and hasattr(audio, "size") and audio.size > MAX_SECONDS * 16000: problem = "too_long"
        if problem: timing.emit("transcribe", language=sel, forced=bool(sel), empty=problem); return empty_result(problem, sel, decode_ms=t_decode)
        tp = time.perf_counter(); audio, pre = preprocess(audio); t_pre = round((time.perf_counter() - tp) * 1000); t_detect = None
        dur = round(audio.size / 16000, 2) if hasattr(audio, "size") else None
        t = time.perf_counter(); passes = 1; reason = None; mismatch = None; _tl.stats = {}; why = []; retried = False; seen_scripts = None
        if sel:
            out = _run_guarded(model, audio, sel, hint or (PROMPTS[sel] if USE_PROMPT else None))
            if out is None: return empty_result("no_speech", sel, decode_ms=t_decode)
            text, info = out; stats = dict(getattr(_tl, "stats", {}) or {}); lang, forced = sel, True
            if _is_garbage(text):
                text, reason = "", "no_speech"
            if text and not script_ok(text, sel):
                seen_scripts = script_counts(text)
                if SCRIPT_RETRY and not USE_PROMPT:
                    out2 = _run_guarded(model, audio, sel, PROMPTS[sel]); passes = 2
                    if out2 and out2[0] and script_ok(out2[0], sel) and not _is_garbage(out2[0]): text, info = out2; stats = dict(getattr(_tl, "stats", {}) or {}); retried = True; why.append("script_retry")
                if not retried: text, reason = "", "wrong_script"
            tconf, lconf = transcript_confidence(stats), None
            td = time.perf_counter(); detected, dprob = diag_detect(model, audio) if DIAG_DETECT and text else (None, None)
            if DIAG_DETECT and text: t_detect = round((time.perf_counter() - td) * 1000)
            if detected and detected != sel and (dprob or 0) >= DIAG_MISMATCH_P: mismatch = detected
            conf, cands = tconf, []
            if tconf is not None and tconf < MIN_TRANSCRIPT_CONF: why.append("low_transcript_confidence")
            if (stats.get("no_speech_prob") or 0) > MAX_NO_SPEECH: why.append("high_no_speech_probability")
            if reason: why.append(reason)
            uncertain = (not text) or doubtful(stats) or retried
        else:
            out = _run_guarded(model, audio, None)
            if out is None: return empty_result("no_speech", None, decode_ms=t_decode)
            text, info = out; whisper_detected = info.language; rk = ranked(info); forced = False
            if not rk:
                lang, conf, cands, text = None, 0.0, [], ""
                reason = "language_uncertain"
            else:
                lang, conf = rk[0]
                second = rk[1][1] if len(rk) > 1 else 0.0
                cands = [{"language": l, "p": round(p, 3)} for l, p in rk[:3] if p > 0]
                if info.language != lang or not script_ok(text, lang, strict=True):
                    out = _run_guarded(model, audio, lang); passes = 2
                    if out is None: return empty_result("no_speech", None, decode_ms=t_decode)
                    text, info = out
                if _is_garbage(text): text, reason = "", "no_speech"
                elif text and not script_ok(text, lang): text, reason = "", "wrong_script"
            stats = dict(getattr(_tl, "stats", {}) or {}); tconf, lconf = transcript_confidence(stats), conf
            unsupported_won = bool(rk) and whisper_detected not in SUPPORTED
            uncertain = (lang is None or not text or conf < AUTO_MIN or
                         (len(rk) > 1 and conf - second < AUTO_MARGIN) or unsupported_won or doubtful(stats))
            detected, mismatch = lang, None
        if not text and not reason: reason = "no_speech"
        t_whisper = round((time.perf_counter() - t) * 1000)
    finally:
        os.unlink(p)
    timings = {"model_ms": t_model, "decode_ms": t_decode, "preprocess_ms": t_pre, "whisper_ms": t_whisper, "passes": passes, "total_ms": round((time.perf_counter() - t0) * 1000),
               "audio_s": dur, "rtf": round(t_whisper / 1000 / dur, 3) if dur else None, "gain": pre.get("gain"), "detect_ms": t_detect}
    timing.emit("transcribe", language=lang, forced=forced, confidence=conf, transcript_confidence=tconf, avg_logprob=stats.get("avg_logprob"), no_speech_prob=stats.get("no_speech_prob"), uncertain=uncertain, reason=reason, script_retry=retried, **timings)
    diag = {"audio_seconds": dur, "segments": stats.get("segments"), "script_retry_used": retried, "rejected_script_letters": seen_scripts if reason == "wrong_script" else None}
    return {"text": text, "language": lang, "confidence": None if conf is None else round(conf, 3), "uncertain": uncertain, "forced": forced,
            "candidates": cands, "reason": reason, "message": MESSAGES.get(reason) if reason else None, "timings": timings,
            "uncertain_reasons": why if uncertain else [], "confidence_kind": "transcript_self_estimate" if tconf is not None else None, "confidence_calibrated": False, "diagnostics": diag,
            **_fields(sel, detected=detected, forced=forced, tconf=tconf, lconf=lconf, mismatch=mismatch, stats=stats)}