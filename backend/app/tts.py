"""Pluggable server-side TTS. TTS_ENGINE=edge (6-language Edge neural Indian voices + Sarvam pa-IN) | mithi | indicf5_local | indicf5.
Falls back cleanly to Mithi or device browser voice if offline."""
import array, asyncio, base64, hashlib, io, json, os, re, struct, subprocess, sys, tempfile, threading, time, wave, urllib.request, urllib.error
from collections import OrderedDict
from importlib.util import find_spec
from . import timing

ENGINE = os.getenv("TTS_ENGINE", "mithi").split("#")[0].strip().lower()
INDICF5_URL = os.getenv("INDICF5_URL", "http://host.docker.internal:8765").rstrip("/")
INDICF5_TOKEN = os.getenv("INDICF5_API_TOKEN", "").split("#")[0].strip()
INDICF5_TIMEOUT = float(os.getenv("INDICF5_TIMEOUT", "240"))
MITHI_DIR = os.getenv("MITHI_DIR", "/models/mithi"); MITHI_VOICE = os.getenv("MITHI_VOICE", "charvi")
REF_DIR = os.getenv("TTS_REF_DIR", "/srv/tts_refs")
EDGE_VOICES = {
    "en": os.getenv("EDGE_VOICE_EN", "en-IN-NeerjaNeural"),
    "hi": os.getenv("EDGE_VOICE_HI", "hi-IN-SwaraNeural"),
    "te": os.getenv("EDGE_VOICE_TE", "te-IN-ShrutiNeural"),
    "ta": os.getenv("EDGE_VOICE_TA", "ta-IN-PallaviNeural"),
    "kn": os.getenv("EDGE_VOICE_KN", "kn-IN-SapnaNeural"),
    "ml": os.getenv("EDGE_VOICE_ML", "ml-IN-SobhanaNeural"),
}
EDGE_RATE = os.getenv("EDGE_TTS_RATE", "+0%").strip()
SARVAM_TTS_URL = os.getenv("SARVAM_TTS_URL", "https://api.sarvam.ai/text-to-speech").strip()
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v2").split("#")[0].strip()
SARVAM_TTS_SPEAKER = os.getenv("SARVAM_TTS_SPEAKER", "anushka").split("#")[0].strip()
SARVAM_TTS_LANG = {"en": "en-IN", "hi": "hi-IN", "te": "te-IN", "ta": "ta-IN", "kn": "kn-IN", "ml": "ml-IN", "pa": "pa-IN"}
SIX = ["en", "hi", "te", "ta", "kn", "ml", "pa"]; INDIC = ["hi", "te", "ta", "kn", "ml", "pa"]
MAX_CHARS = 1500
_model = None; _lock = threading.Lock(); _err = None; _init_ms = None
_gen_lock = threading.Lock(); _cache: OrderedDict = OrderedDict(); _CACHE_MAX = int(os.getenv("TTS_CACHE_MAX", "120"))
MIN_PROBE_SECONDS = 0.15
_cache_lock = threading.Lock(); _inflight: dict = {}; _waiting = 0; _cancelled: OrderedDict = OrderedDict(); _probe: dict = {}
_samples: list = []

def _sarvam_key() -> str:
    return os.getenv("SARVAM_API_KEY", "").split("#")[0].strip().strip("\"'")

def _use_sarvam_for(lang: str) -> bool:
    return ENGINE in ("edge", "edge_tts") and lang not in EDGE_VOICES and lang in SARVAM_TTS_LANG and bool(_sarvam_key())

def latency_model() -> dict | None:
    pts = list(_samples)[-30:]
    if len(pts) < 4 or max(c for c, _ in pts) < 2 * max(min(c for c, _ in pts), 1): return None
    n = len(pts); sx = sum(c for c, _ in pts); sy = sum(m for _, m in pts); sxx = sum(c * c for c, _ in pts); sxy = sum(c * m for c, m in pts)
    den = n * sxx - sx * sx
    if den == 0: return None
    slope = (n * sxy - sx * sy) / den; fixed = (sy - slope * sx) / n
    return {"samples": n, "fixed_ms": round(max(fixed, 0.0)), "ms_per_char": round(max(slope, 0.0), 2)}

class Cancelled(Exception): """The browser cancelled this speech session before synthesis started."""

def cancel(session: str | None) -> None:
    if not session: return
    with _cache_lock:
        _cancelled[session] = time.time()
        while len(_cancelled) > 500: _cancelled.popitem(last=False)

def _check(session) -> None:
    if session and session in _cancelled: raise Cancelled()

def _parse_wav(b: bytes):
    if len(b) < 12 or b[:4] != b"RIFF" or b[8:12] != b"WAVE": raise ValueError("not a RIFF/WAVE file")
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(b):
        cid = b[pos:pos + 4]; size = struct.unpack("<I", b[pos + 4:pos + 8])[0]; body = pos + 8
        if cid == b"fmt ": fmt = struct.unpack("<HHIIHH", b[body:body + 16]); ext = b[body + 24:body + 26] if size >= 26 else b""
        elif cid == b"data":
            data = b[body:body + size] if size != 0xFFFFFFFF and body + size <= len(b) else b[body:]
            break
        pos = body + size + (size & 1)
    if not fmt or data is None: raise ValueError("missing fmt or data chunk")
    tag, ch, rate, _, _, bits = fmt
    if tag == 0xFFFE and len(ext) == 2: tag = struct.unpack("<H", ext)[0]
    if tag not in (1, 3) or ch < 1 or rate < 1 or bits not in (8, 16, 24, 32, 64): raise ValueError(f"unsupported WAV format tag={tag} bits={bits}")
    frames = len(data) // (ch * bits // 8)
    return {"tag": tag, "channels": ch, "rate": rate, "bits": bits, "frames": frames, "data": data[: frames * ch * bits // 8]}

def _peak(w: dict) -> float:
    d, bits, tag = w["data"], w["bits"], w["tag"]
    if not d: return 0.0
    if tag == 3: a = array.array("f" if bits == 32 else "d"); a.frombytes(d); return max((abs(x) for x in a), default=0.0)
    if bits == 8: return max((abs(x - 128) for x in d), default=0) / 128
    if bits == 16: a = array.array("h"); a.frombytes(d); return max((abs(x) for x in a), default=0) / 32768
    if bits == 32: a = array.array("i"); a.frombytes(d); return max((abs(x) for x in a), default=0) / 2147483648
    return max((abs(int.from_bytes(d[i:i + 3], "little", signed=True)) for i in range(0, len(d) - 2, 3)), default=0) / 8388608

def validate_wav(b: bytes, strict: bool = False) -> dict:
    if not b or len(b) < 44: return {"ok": False, "error": "empty audio"}
    if b[:4] != b"RIFF": return {"ok": False, "error": "output is not a WAV file"}
    try: w = _parse_wav(b)
    except Exception as e: return {"ok": not strict, "error": f"unreadable WAV: {e}" if strict else None, "seconds": None, "note": "format not checked"}
    n, rate = w["frames"], w["rate"]; sec = n / rate if rate else 0.0
    out = {"ok": n > 0, "error": None if n > 0 else "zero audio frames", "seconds": round(sec, 2), "rate": rate, "channels": w["channels"]}
    if strict and out["ok"]:
        if sec < MIN_PROBE_SECONDS: out.update(ok=False, error=f"audio too short ({sec:.2f}s)")
        else:
            peak = _peak(w); out["peak"] = round(peak, 3)
            if peak < 0.01: out.update(ok=False, error="audio is silent")
    return out

WARMUP = {"en": "Hello.", "hi": "नमस्ते।", "te": "నమస్తే.", "ta": "வணக்கம்.", "kn": "ನಮಸ್ಕಾರ.", "ml": "നമസ്കാരം.", "pa": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ।"}

def _has_module(n: str) -> bool:
    if n in sys.modules: return True
    try: return find_spec(n) is not None
    except (ImportError, ValueError): return False

def _mithi_problem() -> str:
    if not os.path.isdir(MITHI_DIR): return f"Mithi model folder not found at {MITHI_DIR} (build with WITH_MITHI=true or set MITHI_DIR)"
    if MITHI_DIR not in sys.path: sys.path.insert(0, MITHI_DIR)
    return "" if _has_module("mithi_tts") else "mithi_tts is not importable (its requirements are not installed)"

def _ref(lang: str):
    d = os.path.join(REF_DIR, lang); need = {n: os.path.join(d, n) for n in ("ref.wav", "ref.txt", "LICENSE.txt")}
    missing = [n for n, p in need.items() if not os.path.isfile(p)]
    return (None, missing) if missing else (need, [])

def _indicf5_remote(method="GET", payload=None, timeout=3):
    headers = {"Accept": "application/json"}
    if INDICF5_TOKEN: headers["Authorization"] = "Bearer " + INDICF5_TOKEN
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    if data is not None: headers["Content-Type"] = "application/json"
    req = urllib.request.Request(INDICF5_URL + ("/synthesize" if method == "POST" else "/health"), data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.read() if method == "POST" else json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try: code = str(json.loads(e.read().decode("utf-8")).get("code") or "")[:40]
        except Exception: code = ""
        raise RuntimeError(f"IndicF5 HTTP {e.code}" + (f" {code}" if code else "")) from None

def _speed() -> float:
    try: v = float(os.getenv("INDICF5_SPEED", "1.0"))
    except ValueError: v = 1.0
    return v if 0.5 <= v <= 2.0 else 1.0

def _remote_reason(remote: dict, lang: str) -> str:
    if not remote.get("ok"): return remote.get("error") or "IndicF5 service unreachable"
    if "languages" not in remote:
        return "The IndicF5 server at INDICF5_URL is the older single-reference version with no language support: start indicf5_service/server.py instead"
    return (remote["languages"].get(lang) or {}).get("reason") or "IndicF5 has no reference voice for this language"

HEALTH_TTL = float(os.getenv("INDICF5_HEALTH_TTL", "10")); HEALTH_FAIL_TTL = float(os.getenv("INDICF5_HEALTH_FAIL_TTL", "2"))
_health: dict = {"t": 0.0, "v": None, "fn": None, "calls": 0}; _remote_busy = 0

def _indicf5_health(fresh: bool = False):
    now = time.monotonic(); v = _health["v"]
    if not fresh and v is not None and _health["fn"] is _indicf5_remote and now - _health["t"] < (HEALTH_TTL if v.get("ok") else HEALTH_FAIL_TTL): return v
    try:
        _health["calls"] += 1; new = _indicf5_remote(timeout=2.5)
    except Exception as exc:
        if _remote_busy and v and v.get("ok") and _health["fn"] is _indicf5_remote: return v
        new = {"ok": False, "error": f"IndicF5 service unavailable: {type(exc).__name__}"}
    _health.update(t=now, v=new, fn=_indicf5_remote); return new

def availability() -> dict:
    langs = {}
    if ENGINE in ("edge", "edge_tts"):
        ok = _has_module("edge_tts")
        for l in SIX:
            if _use_sarvam_for(l):
                langs[l] = {"available": True, "engine": "sarvam", "reason": ""}
            elif l in EDGE_VOICES:
                langs[l] = {"available": ok, "engine": "edge" if ok else "device", "reason": "" if ok else "edge-tts package is not installed"}
            else:
                langs[l] = {"available": False, "engine": "device", "reason": "No Edge voice for this language and SARVAM_API_KEY is not set"}
        return langs
    mithi_why = _mithi_problem() if ENGINE in ("mithi", "indicf5_local") else ""
    if ENGINE == "mithi":
        for l in SIX: langs[l] = {"available": not mithi_why, "reason": mithi_why}
        return langs
    if ENGINE == "indicf5_local":
        remote = _indicf5_health(); remote_langs = remote.get("languages", {}) if remote.get("ok") else {}
        for l in SIX:
            local_ok = bool((remote_langs.get(l) or {}).get("available"))
            mithi_ok = l == "en" and not mithi_why or (l in INDIC and not mithi_why)
            langs[l] = {"available": local_ok or mithi_ok,
                        "engine": "indicf5_local" if local_ok else ("mithi_fallback" if mithi_ok else "device"),
                        "indicf5_reason": "" if local_ok else _remote_reason(remote, l),
                        "reason": "" if local_ok else (("Fallback voice (Mithi) in use. " if mithi_ok else "No natural voice available. ") + _remote_reason(remote, l))}
        return langs
    deps = all(_has_module(m) for m in ("torch", "transformers", "soundfile", "numpy"))
    for l in SIX:
        if l == "en": langs[l] = {"available": False, "reason": "IndicF5 does not list English; the device voice is used."}; continue
        _, missing = _ref(l); reason = ("missing reference files: " + ", ".join(missing)) if missing else ("" if deps else "IndicF5 dependencies not installed")
        langs[l] = {"available": not missing and deps, "reason": reason}
    return langs

def _torch_threads():
    try:
        torch = sys.modules.get("torch")
        if torch is None: return None
        spec = getattr(torch, "__spec__", None)
        if getattr(spec, "_initializing", False): return None
        fn = getattr(torch, "get_num_threads", None)
        return int(fn()) if callable(fn) else None
    except Exception:
        return None

def _guard(fn, default=None):
    try: return fn()
    except Exception: return default

_playback: dict = {}

def note_playback(lang: str) -> None:
    if lang in SIX:
        e = _playback.setdefault(lang, {"count": 0, "last": None}); e["count"] += 1; e["last"] = time.time()

def status() -> dict:
    remote = _indicf5_health() if ENGINE == "indicf5_local" else None
    if ENGINE in ("edge", "edge_tts"):
        loaded = _has_module("edge_tts")
    elif remote:
        loaded = bool(remote.get("model_loaded"))
    else:
        loaded = _model is not None
    langs = {l: dict(v) for l, v in (_guard(availability, {}) or {}).items()}
    for l in SIX:
        langs.setdefault(l, {"available": False, "reason": "status unavailable"})
        st = _probe.get(l) or {}; ok = st.get("state") == "verified"
        langs[l].update(verified=st.get("state", "unverified"), probe={k: st.get(k) for k in ("ms", "audio_s", "error", "peak")},
                        levels={"model_available": bool(langs[l].get("available")), "model_loaded": loaded, "synthesis_ok": ok, "audio_valid": ok,
                                "playback_reported": (_playback.get(l) or {}).get("count", 0) > 0})
    return {"engine": ENGINE, "voice": MITHI_VOICE if ENGINE == "mithi" else ("neural-indian" if ENGINE in ("edge", "edge_tts") else None), "model_loaded": loaded,
            "indicf5_service": remote, "init_ms": _init_ms, "cached_clips": len(_cache),
            "disk_cache": _guard(_disk_stats), "error": _err, "latency": _guard(latency_model),
            "threads": {"TTS_THREADS": os.getenv("TTS_THREADS"), "torch": _torch_threads(), "cpu_count": os.cpu_count()}, "languages": langs}

CACHE_DIR = os.getenv("TTS_CACHE_DIR") or os.path.join(os.path.dirname(os.getenv("DB_PATH", "/data/annadata.db")) or ".", "tts_cache")
DISK_ON = os.getenv("TTS_DISK_CACHE", "true").lower() != "false"; DISK_MAX = int(float(os.getenv("TTS_DISK_CACHE_MAX_MB", "200")) * 1024 * 1024)
CACHE_VERSION = os.getenv("TTS_CACHE_VERSION", "1")

def _disk_path(key: str) -> str: return os.path.join(CACHE_DIR, key + ".wav")

def _disk_get(key: str) -> bytes | None:
    if not DISK_ON: return None
    try:
        with open(_disk_path(key), "rb") as f: b = f.read()
        return b if validate_wav(b, strict=True)["ok"] else None
    except OSError: return None

def _disk_put(key: str, b: bytes) -> None:
    if not DISK_ON: return
    try:
        os.makedirs(CACHE_DIR, exist_ok=True); tmp = _disk_path(key) + ".tmp"
        with open(tmp, "wb") as f: f.write(b)
        os.replace(tmp, _disk_path(key))
        files = sorted((os.path.join(CACHE_DIR, n) for n in os.listdir(CACHE_DIR) if n.endswith(".wav")), key=os.path.getmtime)
        total = sum(os.path.getsize(x) for x in files)
        while files and total > DISK_MAX: x = files.pop(0); total -= os.path.getsize(x); os.unlink(x)
    except OSError: pass

def _disk_stats() -> dict | None:
    if not DISK_ON or not os.path.isdir(CACHE_DIR): return {"enabled": DISK_ON, "files": 0}
    fs = [n for n in os.listdir(CACHE_DIR) if n.endswith(".wav")]; return {"enabled": True, "files": len(fs), "bytes": sum(os.path.getsize(os.path.join(CACHE_DIR, n)) for n in fs)}

def _join_wav(parts: list[bytes]) -> bytes:
    if len(parts) == 1: return parts[0]
    out = io.BytesIO(); params = None; frames = []
    for p in parts:
        with wave.open(io.BytesIO(p)) as w:
            params = params or w.getparams(); frames.append(w.readframes(w.getnframes()))
    with wave.open(out, "wb") as w: w.setparams(params); [w.writeframes(f) for f in frames]
    return out.getvalue()

_stage = threading.local()

def _mp3_to_wav(mp3_bytes: bytes, rate: int = 24000) -> bytes:
    try:
        import av
        pcm = bytearray()
        resampler = av.AudioResampler(format="s16", layout="mono", rate=rate)
        with av.open(io.BytesIO(mp3_bytes), format="mp3") as container:
            for frame in container.decode(audio=0):
                for rframe in resampler.resample(frame):
                    pcm.extend(rframe.to_ndarray().tobytes())
            for rframe in resampler.resample(None):
                pcm.extend(rframe.to_ndarray().tobytes())
        samples = array.array("h")
        samples.frombytes(bytes(pcm))
        fade = min(int(rate * 0.015), len(samples) // 4)
        for i in range(fade):
            samples[i] = int(samples[i] * (i / fade))
            samples[-1 - i] = int(samples[-1 - i] * (i / fade))
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(samples.tobytes())
        return out.getvalue()
    except Exception:
        p = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-f", "wav", "-ac", "1", "-ar", str(rate), "pipe:1"], input=mp3_bytes, capture_output=True, check=True)
        return p.stdout

async def _edge_fetch(text: str, voice: str) -> bytes:
    import edge_tts
    comm = edge_tts.Communicate(text, voice=voice, rate=EDGE_RATE)
    buf = bytearray()
    async for chunk in comm.stream():
        if chunk.get("type") == "audio":
            buf.extend(chunk["data"])
    return bytes(buf)

def _edge(text: str, lang: str, session=None) -> bytes:
    _check(session)
    voice = EDGE_VOICES.get(lang, EDGE_VOICES["en"])
    t = time.perf_counter()
    loop = asyncio.new_event_loop()
    try:
        mp3 = loop.run_until_complete(_edge_fetch(text, voice))
    finally:
        loop.close()
    if not mp3:
        raise RuntimeError("Edge TTS returned empty audio")
    wav = _mp3_to_wav(mp3)
    _stage.v = {"init_ms": 0, "queue_ms": 0, "model_ms": round((time.perf_counter() - t) * 1000), "save_ms": 0}
    return wav

def _sarvam_tts_chunk(chunk: str, target_lang: str) -> bytes:
    key = _sarvam_key()
    if not key:
        raise RuntimeError("SARVAM_API_KEY is not configured")
    headers = {"api-subscription-key": key, "Content-Type": "application/json", "Accept": "application/json"}
    attempts = [
        {"inputs": [chunk], "target_language_code": target_lang, "speaker": SARVAM_TTS_SPEAKER, "model": SARVAM_TTS_MODEL, "speech_sample_rate": 24000},
        {"inputs": [chunk], "target_language_code": target_lang, "speech_sample_rate": 24000},
        {"inputs": [chunk], "target_language_code": target_lang},
    ]
    last_err = ""
    for payload in attempts:
        req = urllib.request.Request(SARVAM_TTS_URL, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                audios = body.get("audios") or []
                if not audios:
                    raise RuntimeError("Sarvam TTS returned empty audios list")
                return base64.b64decode(audios[0])
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="ignore")[:160]
            last_err = f"Sarvam TTS HTTP {e.code}: {detail}"
            if e.code not in (400, 422):
                break
    raise RuntimeError(last_err)

def _sarvam_tts(text: str, lang: str, session=None) -> bytes:
    _check(session)
    target_lang = SARVAM_TTS_LANG.get(lang, "pa-IN")
    t = time.perf_counter()
    parts = []
    for chunk in split_for_speech(text, first_max=200, max_len=450):
        _check(session)
        parts.append(_sarvam_tts_chunk(chunk, target_lang))
    wav = _join_wav(parts)
    _stage.v = {"init_ms": 0, "queue_ms": 0, "model_ms": round((time.perf_counter() - t) * 1000), "save_ms": 0}
    return wav

def _parse_threads() -> int | None:
    raw = (os.getenv("TTS_THREADS") or "").split("#")[0].strip()
    return int(raw) if raw.isdigit() and int(raw) > 0 else None

def _ensure_mithi_loaded() -> None:
    global _model, _err, _init_ms
    with _lock:
        if _model is not None: return
        try:
            t = time.perf_counter()
            th = _parse_threads()
            if th and _has_module("torch"):
                import torch; torch.set_num_threads(th)
            from mithi_tts import Mithi
            _model = Mithi(MITHI_DIR, **({"device": os.environ["MITHI_DEVICE"]} if os.getenv("MITHI_DEVICE") else {}))
            _err = None; _init_ms = round((time.perf_counter() - t) * 1000)
            timing.emit("mithi_init", ms=_init_ms)
        except Exception as e:
            _err = str(e); raise

def _mithi(text: str, lang: str, session=None) -> bytes:
    global _model, _err, _init_ms
    _stage.v = {"init_ms": 0, "queue_ms": 0, "model_ms": 0, "save_ms": 0}; stg = _stage.v; t_lock = time.perf_counter()
    with _lock:
        stg["init_ms"] = round((time.perf_counter() - t_lock) * 1000)
        if _model is None:
            try:
                t = time.perf_counter()
                th = _parse_threads()
                if th and _has_module("torch"):
                    import torch; torch.set_num_threads(th)
                from mithi_tts import Mithi
                _model = Mithi(MITHI_DIR, **({"device": os.environ["MITHI_DEVICE"]} if os.getenv("MITHI_DEVICE") else {})); _err = None; _init_ms = round((time.perf_counter() - t) * 1000)
                timing.emit("mithi_init", ms=_init_ms)
            except Exception as e: _err = str(e); raise
    parts = []
    for chunk in [c.strip() for c in text.split("\n\n") if c.strip()]:
        _check(session); tq = time.perf_counter()
        with _gen_lock:
            stg["queue_ms"] += round((time.perf_counter() - tq) * 1000)
            _check(session)
            t = time.perf_counter(); audio = _model.synthesize(chunk, lang=lang, voice=MITHI_VOICE); model_ms = round((time.perf_counter() - t) * 1000)
        t = time.perf_counter()
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f: path = f.name
        try: _model.save(audio, path); parts.append(open(path, "rb").read())
        finally: os.unlink(path)
        save_ms = round((time.perf_counter() - t) * 1000); stg["model_ms"] += model_ms; stg["save_ms"] += save_ms
        timing.emit("tts_chunk", lang=lang, chars=len(chunk), model_ms=model_ms, save_ms=save_ms)
    return _join_wav(parts)

def _indicf5_local(text: str, lang: str, session=None) -> bytes:
    global _remote_busy
    _check(session); t = time.perf_counter(); _remote_busy += 1
    try: return _indicf5_remote("POST", {"text": text, "language": lang, "speed": _speed()}, timeout=INDICF5_TIMEOUT)
    finally:
        _remote_busy -= 1; _stage.v = {**(getattr(_stage, "v", {}) or {}), "model_ms": round((time.perf_counter() - t) * 1000)}

def _indicf5(text: str, lang: str, session=None) -> bytes:
    global _model, _err
    import numpy as np, soundfile as sf
    refs, _ = _ref(lang); ref_text = open(refs["ref.txt"], encoding="utf-8").read().strip()
    with _lock:
        if _model is None:
            try:
                from transformers import AutoModel
                _model = AutoModel.from_pretrained("ai4bharat/IndicF5", trust_remote_code=True); _err = None
            except Exception as e: _err = str(e); raise
    parts = []
    for chunk in [p.strip() for p in text.split("\n\n") if p.strip()]:
        _check(session)
        a = _model(chunk, ref_audio_path=refs["ref.wav"], ref_text=ref_text)
        if getattr(a, "dtype", None) == np.int16: a = a.astype(np.float32) / 32768.0
        parts.append(np.array(a, dtype=np.float32))
    buf = io.BytesIO(); sf.write(buf, np.concatenate(parts), 24000, format="WAV"); return buf.getvalue()

def wav_seconds(b: bytes) -> float:
    try:
        with wave.open(io.BytesIO(b)) as w: return w.getnframes() / w.getframerate()
    except Exception: return 0.0

def split_for_speech(text: str, first_max: int = 110, max_len: int = 200) -> list[str]:
    text = re.sub(r"https?://\S+", "", text)
    sents = [x.strip() for x in re.split(r"(?<=[.!?।॥])\s+|\n+", text) if x.strip()]
    pieces = []
    for sn in sents:
        lim = max_len if pieces else first_max + 30
        while len(sn) > lim:
            cut = max(sn.rfind(sep, 0, lim) for sep in (", ", "، ", " "))
            cut = cut if cut > 40 else lim; pieces.append(sn[:cut].strip(" ,")); sn = sn[cut:].strip(); lim = max_len
        if sn: pieces.append(sn)
    chunks: list[str] = []
    for pc in pieces:
        if chunks and len(chunks) > 1 and len(chunks[-1]) + 1 + len(pc) <= max_len: chunks[-1] += " " + pc
        elif len(chunks) == 1 and len(chunks[0]) + 1 + len(pc) <= first_max: chunks[0] += " " + pc
        else: chunks.append(pc)
    return chunks or ([text.strip()] if text.strip() else [])

def synthesize(text: str, lang: str, session: str | None = None, warm: bool = False) -> bytes:
    return synthesize_ex(text, lang, session, warm)[0]

def _voice_tag(lang: str) -> str:
    if _use_sarvam_for(lang):
        return f"sarvam-{SARVAM_TTS_MODEL}-{SARVAM_TTS_SPEAKER}"
    return EDGE_VOICES.get(lang, "") if ENGINE in ("edge", "edge_tts") else MITHI_VOICE

def synthesize_ex(text: str, lang: str, session: str | None = None, warm: bool = False) -> tuple[bytes, dict]:
    global _waiting
    if not (availability().get(lang) or {}).get("available"): raise RuntimeError("Natural voice is not set up for this language.")
    if len(text) > MAX_CHARS: raise RuntimeError("Text too long for natural voice.")
    cache_engine = "sarvam" if _use_sarvam_for(lang) else ENGINE
    if ENGINE == "indicf5_local":
        remote_lang = (_indicf5_health().get("languages", {}).get(lang) or {})
        cache_engine = "indicf5_local" if remote_lang.get("available") else "mithi_fallback"
    voice_tag = _voice_tag(lang)
    key = hashlib.sha1(f"{CACHE_VERSION}|{cache_engine}|{voice_tag}|{lang}|{text}".encode()).hexdigest()
    with _cache_lock:
        if key in _cache: _cache.move_to_end(key); timing.emit("tts", cached=True, lang=lang, chars=len(text)); return _cache[key], {"cache": "memory", "engine": cache_engine}
        slot = _inflight.get(key); owner = slot is None
        if owner: slot = _inflight[key] = {"event": threading.Event(), "result": None, "error": None}
    if not owner:
        slot["event"].wait(timeout=float(os.getenv("TTS_DEDUP_WAIT", "300")))
        if isinstance(slot["error"], Cancelled): return synthesize_ex(text, lang, session, warm)
        if slot["error"]: raise slot["error"]
        if slot["result"] is None: raise RuntimeError("Natural voice timed out.")
        timing.emit("tts", cached=True, deduplicated=True, lang=lang, chars=len(text)); return slot["result"], {"cache": "dedup", "engine": slot.get("engine") or cache_engine, "fallback": slot.get("fallback")}
    if not warm:
        with _cache_lock: _waiting += 1
    try:
        disk = _disk_get(key)
        if disk is not None:
            with _cache_lock:
                _cache[key] = disk
                while len(_cache) > _CACHE_MAX: _cache.popitem(last=False)
            timing.emit("tts", cached=True, disk=True, lang=lang, chars=len(text)); slot["result"] = disk; slot["engine"] = cache_engine; return disk, {"cache": "disk", "engine": cache_engine}
        t = time.perf_counter(); first = (_model is None and ENGINE not in ("edge", "edge_tts")); _stage.v = {}
        used = cache_engine; fallback = None
        if cache_engine == "mithi_fallback": fallback = _remote_reason(_indicf5_health(), lang)
        if _use_sarvam_for(lang):
            out = _sarvam_tts(text, lang, session)
            used = "sarvam"
        elif ENGINE in ("edge", "edge_tts"):
            try:
                out = _edge(text, lang, session)
            except Exception as edge_err:
                mithi_problem = _mithi_problem()
                if mithi_problem: raise RuntimeError(f"Edge TTS failed: {edge_err}") from edge_err
                timing.emit("tts_fallback", from_engine="edge", to_engine="mithi", lang=lang, error=str(edge_err)[:100])
                out = _mithi(text, lang, session); used = "mithi_fallback"; fallback = str(edge_err)[:120]
        elif ENGINE == "mithi":
            out = _mithi(text, lang, session)
        elif ENGINE == "indicf5_local":
            remote_lang = (_indicf5_health().get("languages", {}).get(lang) or {})
            if remote_lang.get("available"):
                try:
                    out = _indicf5_local(text, lang, session)
                except Exception as indic_error:
                    mithi_problem = _mithi_problem()
                    if mithi_problem: raise RuntimeError(f"IndicF5 failed and Mithi fallback is unavailable: {mithi_problem}") from indic_error
                    timing.emit("tts_fallback", from_engine="indicf5_local", to_engine="mithi", lang=lang, error=type(indic_error).__name__, detail=str(indic_error)[:80])
                    out = _mithi(text, lang, session); used = "mithi_fallback"; fallback = (str(indic_error) or type(indic_error).__name__)[:120]
            else:
                out = _mithi(text, lang, session)
        else:
            out = _indicf5(text, lang, session)
        v = validate_wav(out, strict=True)
        if not v["ok"] and ENGINE == "indicf5_local":
            mithi_problem = _mithi_problem()
            if not mithi_problem:
                timing.emit("tts_fallback", from_engine="indicf5_local", to_engine="mithi", lang=lang, error="invalid_audio")
                out = _mithi(text, lang, session); v = validate_wav(out, strict=True); used = "mithi_fallback"; fallback = "IndicF5 returned silent or invalid audio"
        if not v["ok"]: raise RuntimeError("Natural voice produced silent or invalid audio." if v.get("error") else "Natural voice produced no audio.")
        ms = round((time.perf_counter() - t) * 1000); sec = wav_seconds(out) or (v.get("seconds") or 0.0); stages = dict(getattr(_stage, "v", {}) or {})
        timing.emit("tts", cached=False, engine=used, lang=lang, chars=len(text), synth_ms=ms, audio_s=round(sec, 2), rtf=round(ms / 1000 / sec, 2) if sec else None, included_model_init=first, **stages)
        with _cache_lock:
            if not first: _samples.append((len(text), ms)); del _samples[:-60]
            _cache[key] = out
            while len(_cache) > _CACHE_MAX: _cache.popitem(last=False)
            if (_probe.get(lang) or {}).get("state") != "verified" and sec >= MIN_PROBE_SECONDS: _probe[lang] = {"state": "verified", "ms": ms, "audio_s": round(sec, 2), "peak": v.get("peak"), "error": None, "via": "request"}
        if used != cache_engine:
            store = hashlib.sha1(f"{CACHE_VERSION}|{used}|{voice_tag}|{lang}|{text}".encode()).hexdigest()
            with _cache_lock:
                _cache.pop(key, None); _cache[store] = out
        else: store = key
        _disk_put(store, out); slot["result"] = out; slot["engine"] = used; slot["fallback"] = fallback
        return out, {"cache": "miss", "engine": used, "fallback": fallback, **stages}
    except BaseException as e:
        slot["error"] = e; raise
    finally:
        if not warm:
            with _cache_lock: _waiting -= 1
        slot["event"].set()
        with _cache_lock: _inflight.pop(key, None)

def probe(lang: str, force: bool = False) -> dict:
    st = _probe.get(lang)
    if st and st.get("state") == "verified" and not force: return dict(st)
    av = availability().get(lang, {})
    if not av.get("available"):
        _probe[lang] = {"state": "failed", "error": av.get("reason") or "unsupported language"}; return dict(st or _probe[lang])
    _probe[lang] = {"state": "running", "error": None}
    if force:
        cache_engine = "sarvam" if _use_sarvam_for(lang) else ENGINE
        voice_tag = _voice_tag(lang)
        k = hashlib.sha1(f"{CACHE_VERSION}|{cache_engine}|{voice_tag}|{lang}|{WARMUP[lang]}".encode()).hexdigest()
        with _cache_lock: _cache.pop(k, None)
        try: os.unlink(_disk_path(k))
        except OSError: pass
    t = time.perf_counter()
    try:
        wav = synthesize(WARMUP[lang], lang, warm=True); v = validate_wav(wav, strict=True); ms = round((time.perf_counter() - t) * 1000)
        _probe[lang] = {"state": "verified" if v["ok"] else "failed", "ms": ms, "audio_s": v.get("seconds"), "peak": v.get("peak"), "error": v.get("error")}
    except Exception as e:
        _probe[lang] = {"state": "failed", "ms": round((time.perf_counter() - t) * 1000), "error": (str(e) or type(e).__name__)[:200]}
    timing.emit("tts_probe", lang=lang, **{k: v for k, v in _probe[lang].items() if k != "error"}, error=_probe[lang].get("error"))
    return dict(_probe[lang])

def start_probe(lang: str) -> dict:
    st = _probe.get(lang) or {}
    if st.get("state") in ("running", "verified"): return dict(st)
    _probe[lang] = {"state": "running", "error": None}
    threading.Thread(target=probe, args=(lang, True), daemon=True).start()
    return dict(_probe[lang])

def _warm_langs() -> list[str]:
    v = os.getenv("TTS_WARMUP", "none").strip().lower()
    return [] if v in ("", "none", "false") else SIX if v in ("all", "true") else [
        x.strip() for x in v.split(",") if x.strip() in SIX
    ]

def static_phrases(lang: str) -> list[str]:
    from . import closing
    return [closing.ASK[lang], closing.CONFIRM[lang], closing.SIGNATURE[lang], closing.CONTINUE[lang], closing.CLARIFY[lang]]

def prewarm_static(langs=None) -> dict:
    done = failed = 0
    for lang in (langs or SIX):
        if not (availability().get(lang) or {}).get("available"): continue
        for phrase in static_phrases(lang):
            if _waiting: timing.emit("tts_prewarm_yielded", lang=lang, done=done); return {"done": done, "failed": failed, "yielded": True}
            try: synthesize(phrase, lang, warm=True); done += 1
            except Exception: failed += 1
    timing.emit("tts_prewarm", done=done, failed=failed); return {"done": done, "failed": failed, "yielded": False}

def preload() -> None:
    if ENGINE == "mithi" and not availability()["en"]["available"]: return
    for lang in _warm_langs():
        if _waiting: timing.emit("tts_warmup_yielded", lang=lang); break
        t = time.perf_counter(); st = probe(lang)
        timing.emit("tts_warmup" if st["state"] == "verified" else "tts_warmup_failed", lang=lang, ms=round((time.perf_counter() - t) * 1000), audio_s=st.get("audio_s"), error=st.get("error"))