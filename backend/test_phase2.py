"""Phase 2 regression tests.  Labels:  [MOCK] fake Whisper / fake Mithi / fake clock: tests OUR logic, not the real models.
[REAL-LIB] uses the real faster-whisper 1.0.3 package (real Silero VAD, real audio decoder) but NO model weights.   Nothing in this file runs real Whisper/Mithi inference or real speech."""
import importlib.util, io, os, struct, sys, tempfile, threading, time, types, wave
os.environ["DB_PATH"] = tempfile.mktemp(suffix=".db")
os.environ["KNOWLEDGE_DIR"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge")
os.environ.pop("GROQ_API_KEY", None)
from collections import OrderedDict
import numpy as np, pytest
from fastapi.testclient import TestClient
from app import speech, tts
from app.main import app
c = TestClient(app)
LANGS = ["en", "hi", "te", "ta", "kn", "ml"]
TEXT = {"en": "my paddy leaves are turning yellow", "hi": "मेरे धान के पत्ते पीले हो रहे हैं", "te": "నా వరి ఆకులు పసుపు రంగులోకి మారుతున్నాయి", "ta": "என் நெல் இலைகள் மஞ்சளாகின்றன", "kn": "ನನ್ನ ಭತ್ತದ ಎಲೆಗಳು ಹಳದಿ ಆಗುತ್ತಿವೆ", "ml": "എന്റെ നെല്ലിന്റെ ഇലകൾ മഞ്ഞയാകുന്നു"}
F = {"audio": ("a.webm", b"x" * 2000, "audio/webm")}

class FakeWhisper:
    """[MOCK] Records the `language` of every transcribe() call. segments carry real-style avg_logprob / no_speech_prob. detect_language mimics a (wrong) Tamil guess."""
    def __init__(self, text, lang="te", logprob=-0.2, no_speech=0.01, detect=None):
        self.calls, self.detect_calls, self.text, self.lp, self.ns, self.lang, self._detect = [], 0, text, logprob, no_speech, lang, detect
    def transcribe(self, audio, **kw):
        self.calls.append(kw.get("language")); seg = types.SimpleNamespace(text=self.text, avg_logprob=self.lp, no_speech_prob=self.ns)
        probs = [(self.lang, 0.9)] + [(l, 0.02) for l in LANGS if l != self.lang]
        return ([seg] if self.text else []), types.SimpleNamespace(language=self.lang, language_probability=0.9, all_language_probs=probs if kw.get("language") is None else None)
    def detect_language(self, audio):
        self.detect_calls += 1; l, p = self._detect; return l, p, [(l, p)] + [(x, (1 - p) / 5) for x in LANGS if x != l]
def whisper(monkeypatch, **kw):
    m = FakeWhisper(**kw); monkeypatch.setattr(speech, "get_model", lambda: m); monkeypatch.setattr(speech, "_decode", lambda p: np.full(16000, 0.2, "float32")); return m

# ============================ language routing (MOCK) ============================
@pytest.mark.parametrize("lang", LANGS)
def test_each_manual_language_reaches_whisper_and_is_echoed(monkeypatch, lang):
    m = whisper(monkeypatch, text=TEXT[lang], lang=lang); j = c.post("/api/transcribe", files=F, data={"language": lang}).json()
    assert m.calls == [lang] and j["language"] == lang and j["selected_language"] == lang and j["language_forced"] is True and j["text"] == TEXT[lang]

def test_manual_telugu_overrides_a_wrong_tamil_prediction(monkeypatch):
    monkeypatch.setattr(speech, "DIAG_DETECT", True); m = whisper(monkeypatch, text=TEXT["te"], lang="te", detect=("ta", 0.92))
    j = c.post("/api/transcribe", files=F, data={"language": "te"}).json()
    assert m.calls == ["te"] and j["language"] == "te" and j["selected_language"] == "te"            # selection untouched
    assert j["detected_language"] == "ta" and j["language_mismatch"] == "ta" and j["text"] == TEXT["te"]  # diagnostic recorded, never applied
def test_diagnostic_detection_is_off_by_default_and_costs_nothing(monkeypatch):
    monkeypatch.setattr(speech, "DIAG_DETECT", False); m = whisper(monkeypatch, text=TEXT["te"], detect=("ta", 0.9)); j = c.post("/api/transcribe", files=F, data={"language": "te"}).json()
    assert m.detect_calls == 0 and j["detected_language"] is None and j["language_mismatch"] is None
def test_weak_detector_disagreement_is_not_reported_as_mismatch(monkeypatch):
    monkeypatch.setattr(speech, "DIAG_DETECT", True); whisper(monkeypatch, text=TEXT["te"], detect=("ta", 0.45)); j = c.post("/api/transcribe", files=F, data={"language": "te"}).json()
    assert j["language"] == "te" and j["language_mismatch"] is None
def test_diag_detect_works_with_faster_whisper_103_internals(monkeypatch):    # [MOCK] 1.0.3 has no public detect_language: we use feature_extractor -> encode -> model.detect_language
    class Fx:
        nb_max_frames = 3000
        def __call__(self, a): return np.zeros((80, 5000), "float32")
    class Ct:
        def detect_language(self, enc): return [[("<|ta|>", 0.8), ("<|te|>", 0.15), ("<|ur|>", 0.05)]]
    m = types.SimpleNamespace(feature_extractor=Fx(), encode=lambda f: f.shape, model=Ct())
    assert speech.diag_detect(m, np.zeros(16000, "float32")) == ("ta", 0.8)
    assert speech.diag_detect(types.SimpleNamespace(), np.zeros(1, "float32")) == (None, None)     # unavailable -> never raises

# ============================ confidence honesty (MOCK) ============================
def test_forced_mode_never_reports_a_fabricated_confidence(monkeypatch):
    whisper(monkeypatch, text=TEXT["te"], logprob=-0.223); j = c.post("/api/transcribe", files=F, data={"language": "te"}).json()
    assert j["transcript_confidence"] == pytest.approx(0.8, abs=0.01) and j["confidence"] == j["transcript_confidence"] != 1.0
    assert j["language_confidence"] is None and j["candidates"] == [] and j["avg_logprob"] == pytest.approx(-0.223) and j["uncertain"] is False
def test_missing_whisper_signals_give_none_not_one(monkeypatch):
    m = types.SimpleNamespace(transcribe=lambda a, **k: ([types.SimpleNamespace(text=TEXT["te"])], types.SimpleNamespace(language="te", language_probability=1.0, all_language_probs=None)))
    monkeypatch.setattr(speech, "get_model", lambda: m); monkeypatch.setattr(speech, "_decode", lambda p: np.full(16000, 0.2, "float32"))
    j = c.post("/api/transcribe", files=F, data={"language": "te"}).json(); assert j["transcript_confidence"] is None and j["confidence"] is None and j["uncertain"] is False
def test_low_transcript_confidence_asks_for_review_and_keeps_text(monkeypatch):
    whisper(monkeypatch, text=TEXT["te"], logprob=-1.6); j = c.post("/api/transcribe", files=F, data={"language": "te"}).json()
    assert j["uncertain"] is True and j["text"] == TEXT["te"] and j["transcript_confidence"] < speech.MIN_TRANSCRIPT_CONF and j["language"] == "te"
def test_high_no_speech_probability_asks_for_review(monkeypatch):
    whisper(monkeypatch, text=TEXT["te"], logprob=-0.2, no_speech=0.93); assert c.post("/api/transcribe", files=F, data={"language": "te"}).json()["uncertain"] is True
def test_confidence_thresholds_are_configurable(monkeypatch):
    whisper(monkeypatch, text=TEXT["te"], logprob=-0.9); monkeypatch.setattr(speech, "MIN_TRANSCRIPT_CONF", 0.5); assert c.post("/api/transcribe", files=F, data={"language": "te"}).json()["uncertain"] is True
    monkeypatch.setattr(speech, "MIN_TRANSCRIPT_CONF", 0.3); assert c.post("/api/transcribe", files=F, data={"language": "te"}).json()["uncertain"] is False

# ============================ script validation (MOCK) ============================
def test_telugu_selected_but_tamil_script_returned_is_rejected_not_switched(monkeypatch):
    whisper(monkeypatch, text=TEXT["ta"], lang="te"); j = c.post("/api/transcribe", files=F, data={"language": "te"}).json()
    assert j["text"] == "" and j["reason"] == "wrong_script" and j["uncertain"] is True and j["language"] == "te" and j["selected_language"] == "te"
    assert "not been changed" in j["message"] and TEXT["ta"] not in str(j)                   # Tamil text is never shown or forwarded
@pytest.mark.parametrize("sel,wrong", [("ta", "te"), ("hi", "ta"), ("kn", "te"), ("ml", "kn"), ("te", "hi")])
def test_every_incompatible_script_pair_is_rejected(monkeypatch, sel, wrong):
    whisper(monkeypatch, text=TEXT[wrong], lang=sel); j = c.post("/api/transcribe", files=F, data={"language": sel}).json(); assert j["text"] == "" and j["reason"] == "wrong_script" and j["language"] == sel
def test_code_switching_and_english_crop_names_are_accepted(monkeypatch):
    for t in ("నా paddy leaves పసుపు రంగు", "tomato ఆకులు మచ్చలు", "paddy leaves are yellow"):
        whisper(monkeypatch, text=t, lang="te"); j = c.post("/api/transcribe", files=F, data={"language": "te"}).json(); assert j["text"] == t and j["reason"] is None, t
@pytest.mark.parametrize("lang", ["ta", "hi"])
def test_manual_tamil_and_hindi_stay_themselves(monkeypatch, lang):
    whisper(monkeypatch, text=TEXT[lang], lang=lang); j = c.post("/api/transcribe", files=F, data={"language": lang}).json(); assert j["language"] == lang and j["text"] == TEXT[lang] and j["uncertain"] is False

def test_auto_path_still_uses_original_probabilities_and_exposes_separate_fields(monkeypatch):    # the unreachable-from-UI path keeps working
    m = whisper(monkeypatch, text=TEXT["te"], lang="te"); j = c.post("/api/transcribe", files=F, data={"language": "auto"}).json()
    assert m.calls[0] is None and j["language_forced"] is False and j["language_confidence"] == 0.9 and j["selected_language"] is None and j["detected_language"] == "te"

# ============================ chat + TTS language (MOCK) ============================
@pytest.mark.parametrize("lang", LANGS)
def test_chat_answers_in_the_selected_language_and_tts_receives_it(monkeypatch, lang):
    seen = {}; monkeypatch.setattr(tts, "synthesize", lambda text, l, session=None, warm=False: seen.update(text=text, lang=l, session=session) or b"RIFF" + b"\0" * 80)
    monkeypatch.setattr(tts, "wav_seconds", lambda b: 1.0)
    r = c.post("/api/chat", json={"text": TEXT[lang], "language": lang, "detected_language": "ta" if lang != "ta" else "te"}).json()
    assert r["response_language"] == lang and r["selected_language"] == lang and r["language"] == lang and r["speech_chunks"]
    assert c.post("/api/tts", json={"text": r["speech_chunks"][0], "language": r["response_language"], "session": "s1"}).status_code == 200
    assert seen["lang"] == lang and seen["session"] == "s1"

# ============================ empty / silent / corrupt audio ============================
def test_zero_length_and_tiny_uploads_are_friendly_not_503(monkeypatch):
    for data in (b"", b"x"):
        r = c.post("/api/transcribe", files={"audio": ("a.webm", data, "audio/webm")}, data={"language": "te"}); assert r.status_code < 500, (data, r.status_code)
        if r.status_code == 200: assert r.json()["text"] == "" and r.json()["message"] and r.json()["language"] == "te"
@pytest.mark.parametrize("lang", [None, "te"])
def test_model_returning_no_segments_is_friendly(monkeypatch, lang):          # [MOCK] what a VAD-emptied recording looks like from the model's side
    whisper(monkeypatch, text=""); r = c.post("/api/transcribe", files=F, data={"language": lang} if lang else {}); j = r.json()
    assert r.status_code == 200 and j["text"] == "" and j["reason"] == "no_speech" and j["message"] and "Traceback" not in str(j)
def test_auto_mode_with_missing_language_probabilities_does_not_crash(monkeypatch):
    m = types.SimpleNamespace(transcribe=lambda a, **k: ([], types.SimpleNamespace(language="te", language_probability=0.9, all_language_probs=None)))
    monkeypatch.setattr(speech, "get_model", lambda: m); monkeypatch.setattr(speech, "_decode", lambda p: np.full(16000, 0.2, "float32"))
    r = c.post("/api/transcribe", files=F); assert r.status_code == 200 and r.json()["text"] == ""

fw = pytest.importorskip("faster_whisper", reason="[REAL-LIB] needs faster-whisper installed (it is in the Docker image)")
def _wav(samples):
    b = io.BytesIO()
    with wave.open(b, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return b.getvalue()
SR = 16000; RNG = np.random.RandomState(0)
SILENCE = np.zeros(SR * 3, "float32"); NOISE = RNG.uniform(-0.3, 0.3, SR * 3).astype("float32"); TONE = (0.3 * np.sin(np.arange(SR * 3) / 8)).astype("float32")

@pytest.mark.parametrize("name,audio", [("silence", SILENCE), ("loud white noise", NOISE), ("pure tone", TONE)])
def test_real_silero_vad_removes_all_audio_for_non_speech(name, audio):       # [REAL-LIB] the exact condition behind `max() arg is an empty sequence`
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    assert get_speech_timestamps(audio, VadOptions()) == []
def test_real_vad_emptied_audio_never_gives_503_even_if_the_library_raises_its_empty_max_error(monkeypatch):   # [REAL-LIB VAD + simulated model]
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    def transcribe(audio, language=None, vad_filter=True, **k):
        if vad_filter and not get_speech_timestamps(audio, VadOptions()) and language is None: raise ValueError("max() arg is an empty sequence")   # faster-whisper 1.0.3 detection block (language=None)
        return [], types.SimpleNamespace(language=language or "te", language_probability=1.0, all_language_probs=None)
    monkeypatch.setattr(speech, "get_model", lambda: types.SimpleNamespace(transcribe=transcribe)); monkeypatch.setattr(speech, "_audio_problem", lambda a: None)   # let the audio reach the model
    for audio in (NOISE, TONE):
        monkeypatch.setattr(speech, "_decode", lambda p, a=audio: a)
        for lang in (None, "te"):
            r = c.post("/api/transcribe", files=F, data={"language": lang} if lang else {}); assert r.status_code == 200 and r.json()["text"] == "" and r.json()["reason"] == "no_speech", (lang,)
def test_real_decoder_rejects_corrupt_bytes_with_422_not_503(monkeypatch):     # [REAL-LIB] real PyAV decode; the model is a tripwire (weights cannot be downloaded in CI)
    monkeypatch.setattr(speech, "get_model", lambda: types.SimpleNamespace(transcribe=lambda *a, **k: (_ for _ in ()).throw(AssertionError("Whisper must not run"))))
    r = c.post("/api/transcribe", files={"audio": ("a.webm", os.urandom(6000), "audio/webm")}, data={"language": "te"})
    assert r.status_code == 422 and "recording" in r.json()["detail"].lower()
def test_real_decoder_silence_and_short_audio_are_friendly_without_calling_whisper(monkeypatch):    # [REAL-LIB decode] whisper model is a tripwire
    monkeypatch.setattr(speech, "get_model", lambda: types.SimpleNamespace(transcribe=lambda *a, **k: (_ for _ in ()).throw(AssertionError("Whisper must not run"))))
    for audio, reason in ((SILENCE, "silence"), (TONE[:3000], "too_short"), (np.zeros(0, "float32")[:0], None)):
        if reason is None: continue
        r = c.post("/api/transcribe", files={"audio": ("a.wav", _wav(audio), "audio/wav")}, data={"language": "te"}); j = r.json()
        assert r.status_code == 200 and j["text"] == "" and j["reason"] == reason and j["message"], (reason, j)
def test_real_decoder_returns_16k_float_audio_for_valid_wav():
    p = tempfile.mktemp(suffix=".wav"); open(p, "wb").write(_wav(TONE)); a = speech._decode(p); os.unlink(p); assert a.dtype == np.float32 and abs(len(a) - SR * 3) < 200

# ============================ TTS: honest readiness, cancellation, dedup, chunks (MOCK Mithi) ============================
def _mithi(monkeypatch, tmp_path, frames=12000, amp=6000, delay=0.0, threads=None):
    n = {"init": 0, "synth": 0, "texts": [], "kw": None, "lock": threading.Lock()}
    class Mithi:
        def __init__(self, d, **kw): n["init"] += 1; n["kw"] = kw
        def synthesize(self, text, lang, voice):
            time.sleep(delay)
            with n["lock"]: n["synth"] += 1; n["texts"].append((lang, text))
            return text
        def save(self, audio, path):
            with wave.open(path, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(struct.pack("<h", amp) * frames)
    m = types.ModuleType("mithi_tts"); m.Mithi = Mithi; monkeypatch.setitem(sys.modules, "mithi_tts", m)
    for k, v in (("MITHI_DIR", str(tmp_path)), ("ENGINE", "mithi"), ("_model", None), ("_cache", OrderedDict()), ("_probe", {}), ("_inflight", {}), ("_waiting", 0), ("_cancelled", OrderedDict()), ("_samples", [])): monkeypatch.setattr(tts, k, v)
    return n

def test_validate_wav_catches_empty_garbage_short_and_silent():
    good = _wav(TONE[:8000]); assert tts.validate_wav(good, strict=True)["ok"]
    assert not tts.validate_wav(b"")["ok"] and not tts.validate_wav(b"x" * 100)["ok"]
    assert "silent" in tts.validate_wav(_wav(np.zeros(8000, "float32")), strict=True)["error"] and "short" in tts.validate_wav(_wav(TONE[:100]), strict=True)["error"]
    assert tts.validate_wav(_wav(np.zeros(8000, "float32")))["ok"]        # non-strict (every request) only needs non-empty

def test_available_is_not_verified_until_a_real_probe_succeeds(monkeypatch, tmp_path):
    _mithi(monkeypatch, tmp_path); s = tts.status()["languages"]["te"]; assert s["available"] is True and s["verified"] == "unverified"
    assert tts.probe("te")["state"] == "verified"; s = tts.status()["languages"]["te"]; assert s["verified"] == "verified" and s["probe"]["audio_s"] > 0.15
def test_probe_fails_honestly_for_silent_or_empty_audio(monkeypatch, tmp_path):
    _mithi(monkeypatch, tmp_path, amp=0); st = tts.probe("ta"); assert st["state"] == "failed" and "silent" in st["error"] and tts.status()["languages"]["ta"]["verified"] == "failed"
    _mithi(monkeypatch, tmp_path, frames=0); assert tts.probe("hi")["state"] == "failed"
def test_probe_endpoint_and_status(monkeypatch, tmp_path):
    _mithi(monkeypatch, tmp_path); assert c.post("/api/tts/probe", json={"language": "kn", "wait": True}).json()["state"] == "verified"
    assert c.get("/api/tts/status").json()["languages"]["kn"]["verified"] == "verified" and c.post("/api/tts/probe", json={"language": "xx"}).status_code == 422
def test_a_successful_real_request_also_verifies_the_language(monkeypatch, tmp_path):
    _mithi(monkeypatch, tmp_path); assert c.post("/api/tts", json={"text": "నమస్తే.", "language": "te"}).status_code == 200; assert tts.status()["languages"]["te"]["verified"] == "verified"
def test_every_language_generates_valid_audio_with_correct_format_mocked(monkeypatch, tmp_path):   # [MOCK] proves format/plumbing for six languages; NOT that real Mithi speaks them
    n = _mithi(monkeypatch, tmp_path)
    for l in LANGS:
        r = c.post("/api/tts", json={"text": TEXT[l], "language": l}); assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and tts.validate_wav(r.content, strict=True)["ok"] and "x-audio-seconds" in r.headers
    assert [l for l, _ in n["texts"]] == LANGS

def test_cancelled_session_is_dropped_before_generation(monkeypatch, tmp_path):
    n = _mithi(monkeypatch, tmp_path); assert c.post("/api/tts/cancel", json={"session": "old"}).json() == {"ok": True}
    r = c.post("/api/tts", json={"text": "నమస్తే.", "language": "te", "session": "old"}); assert r.status_code == 409 and n["synth"] == 0
    assert c.post("/api/tts", json={"text": "నమస్తే.", "language": "te", "session": "new"}).status_code == 200 and n["synth"] == 1
def test_queued_chunks_of_a_cancelled_session_never_start(monkeypatch, tmp_path):
    n = _mithi(monkeypatch, tmp_path, delay=0.3); res = {}
    def call(i, sess): 
        try: res[i] = tts.synthesize(f"వాక్యం {i}.", "te", session=sess)
        except tts.Cancelled: res[i] = "cancelled"
    ts = [threading.Thread(target=call, args=(i, "S")) for i in range(4)]; [t.start() for t in ts]; time.sleep(0.15); tts.cancel("S"); [t.join() for t in ts]
    assert n["synth"] <= 1 and list(res.values()).count("cancelled") >= 3        # only the one already inside the model finishes
def test_identical_concurrent_requests_share_one_synthesis(monkeypatch, tmp_path):
    n = _mithi(monkeypatch, tmp_path, delay=0.3); out = []
    ts = [threading.Thread(target=lambda: out.append(tts.synthesize("ఒకే వాక్యం.", "te"))) for _ in range(5)]; [t.start() for t in ts]; [t.join() for t in ts]
    assert n["synth"] == 1 and len(out) == 5 and len({bytes(o) for o in out}) == 1
def test_one_chunk_is_one_model_call_and_chunks_keep_order(monkeypatch, tmp_path):
    n = _mithi(monkeypatch, tmp_path); chunks = tts.split_for_speech("దీనికి కారణాలు ఇవి. " * 12)
    for ch in chunks: assert c.post("/api/tts", json={"text": ch, "language": "te"}).status_code == 200
    assert n["synth"] == len(chunks) and [t for _, t in n["texts"]] == chunks
def test_preload_yields_to_a_waiting_farmer(monkeypatch, tmp_path):
    n = _mithi(monkeypatch, tmp_path); monkeypatch.setattr(tts, "_waiting", 1); tts.preload(); assert n["synth"] == 0
    monkeypatch.setattr(tts, "_waiting", 0); monkeypatch.setenv("TTS_WARMUP", "te,ta"); tts.preload(); assert sorted(l for l, _ in n["texts"]) == ["ta", "te"]
    monkeypatch.setenv("TTS_WARMUP", "none"); before = n["synth"]; tts.preload(); assert n["synth"] == before
def test_tts_threads_and_device_are_applied_when_configured(monkeypatch, tmp_path):
    n = _mithi(monkeypatch, tmp_path); seen = []; ft = types.ModuleType("torch"); ft.set_num_threads = seen.append; ft.get_num_threads = lambda: 3
    monkeypatch.setitem(sys.modules, "torch", ft); monkeypatch.setenv("TTS_THREADS", "3"); monkeypatch.setenv("MITHI_DEVICE", "cpu")
    tts.synthesize("నమస్తే.", "te"); assert seen == [3] and n["kw"] == {"device": "cpu"} and tts.status()["threads"]["TTS_THREADS"] == "3"
def test_default_mithi_construction_has_no_extra_kwargs(monkeypatch, tmp_path):
    n = _mithi(monkeypatch, tmp_path); monkeypatch.delenv("MITHI_DEVICE", raising=False); monkeypatch.delenv("TTS_THREADS", raising=False); tts.synthesize("నమస్తే.", "te"); assert n["kw"] == {}
def test_latency_model_recovers_fixed_and_per_char_cost(monkeypatch):
    monkeypatch.setattr(tts, "_samples", []); assert tts.latency_model() is None
    monkeypatch.setattr(tts, "_samples", [(c_, 37000 + 113 * c_) for c_ in (40, 140, 600, 1100)]); m = tts.latency_model(); assert m["fixed_ms"] == pytest.approx(37000, abs=50) and m["ms_per_char"] == pytest.approx(113, abs=1)
    monkeypatch.setattr(tts, "_samples", [(100, 5000)] * 6); assert tts.latency_model() is None       # no spread of lengths: cannot separate fixed from per-char
def test_cold_call_is_excluded_from_the_latency_samples(monkeypatch, tmp_path):
    _mithi(monkeypatch, tmp_path); tts.synthesize("a b c d e f.", "te"); assert tts._samples == []; tts.synthesize("ఇంకో వాక్యం ఇది.", "te"); assert len(tts._samples) == 1
def test_preload_default_matches_docker_compose():                            # was "true" in main.py and "false" in docker-compose.yml
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); src = open(os.path.join(root, "backend", "app", "main.py"), encoding="utf-8").read(); dc = open(os.path.join(root, "docker-compose.yml"), encoding="utf-8").read()
    assert 'os.getenv("TTS_PRELOAD", "false") == "true"' in src and "TTS_PRELOAD=${TTS_PRELOAD:-false}" in dc and "TTS_THREADS=${TTS_THREADS" in dc

# ============================ diagnostic harness arithmetic (MOCK model) ============================
def _load_diag():
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "diag_tts.py"); spec = importlib.util.spec_from_file_location("diag_tts", p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
def test_diag_fit_and_rtf_arithmetic_and_chunk_verdict(tmp_path):
    d = _load_diag(); assert d.fit_cost([(40, 41.4), (140, 52.8), (600, 104.8), (1100, 161.3)]) == pytest.approx((36.9, 0.113), abs=0.1)
    class Fake:         # simulated per-call fixed cost 0.04 s + 0.0001 s/char (scaled-down 37 s + 113 ms/char); audio 0.5 s per 10 chars
        def synthesize(self, text, lang, voice): time.sleep(0.04 + 0.0001 * len(text)); return len(text)
        def save(self, audio, path):
            with wave.open(path, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\x10\x10" * int(24000 * audio / 20))
    r = d.synth_once(Fake(), "x" * 200, "te"); assert r["ok"] and r["audio_s"] == pytest.approx(10, abs=0.1) and r["rtf"] < 0.05
    ch = d.chunk_experiment(Fake(), "te", 60); assert ch["n_chunks"] > 1 and ch["chunks_total_s"] > ch["whole_s"] and "increases TOTAL" in ch["verdict"] and ch["first_chunk_s"] < ch["whole_s"]
    rows, fit = d.bench(Fake(), "te", 2, 60); assert len(rows) == 8 and fit and fit[0] == pytest.approx(0.04, abs=0.03)
    rep = {"env": {"cpu_flags": {}, "cgroup_cpu_max": None, "cpu_count": 8, "torch": {"threads": 8}}, "dtypes": {"m": {"torch.bfloat16": 10}}, "bench": {"te": {"rows": [{"text": "short", "repeat": 1, "gen_s": 40}, {"text": "short", "repeat": 2, "gen_s": 39}], "fit": (37, 0.1)}}}
    v = " ".join(d.verdicts(rep)); assert "bfloat16" in v and "PER CALL" in v
    rep["bench"]["te"]["rows"][1]["gen_s"] = 2; assert "COLD-START" in " ".join(d.verdicts(rep))
