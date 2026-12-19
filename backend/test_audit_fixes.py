"""Audit-fix regression tests. Labels: [MOCK] fake Whisper/Mithi/clock (tests OUR logic, not the real models). [REAL] pure-Python logic with no fakes.
These tests import only the app modules (not FastAPI), so they run without the web framework installed. Nothing here runs real Whisper, Mithi, Groq or a browser."""
import io, os, struct, sys, tempfile, threading, types, wave, array, math
os.environ["DB_PATH"] = tempfile.mktemp(suffix=".db"); os.environ["TTS_CACHE_DIR"] = tempfile.mkdtemp()
os.environ["KNOWLEDGE_DIR"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge"); os.environ.pop("GROQ_API_KEY", None)
import pytest
from app import db, lang, llm, speech, tts

def wav16(seconds=0.5, amp=0.5, rate=24000):
    n = int(seconds * rate); b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(b"".join(struct.pack("<h", int(amp * 32767 * math.sin(i / 20))) for i in range(n)))
    return b.getvalue()

def wav_float(seconds=0.5, amp=0.5, rate=24000):
    n = int(seconds * rate); data = array.array("f", [amp * math.sin(i / 20) for i in range(n)]).tobytes()
    fmt = struct.pack("<HHIIHH", 3, 1, rate, rate * 4, 4, 32)
    return b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", len(data)) + data

# ---------- Issue 3: /api/tts/status must never fail because of torch ----------
class TestTtsStatusSurvivesTorch:
    def test_partially_initialised_torch_does_not_crash_status(self, monkeypatch):      # [REAL] the exact failure: module present in sys.modules but without get_num_threads
        half = types.ModuleType("torch"); monkeypatch.setitem(sys.modules, "torch", half)
        st = tts.status(); assert st["threads"]["torch"] is None and set(tts.SIX) <= set(st["languages"])
    def test_torch_still_importing_is_reported_as_unknown(self, monkeypatch):
        t = types.ModuleType("torch"); t.get_num_threads = lambda: 4; t.__spec__ = types.SimpleNamespace(_initializing=True); monkeypatch.setitem(sys.modules, "torch", t)
        assert tts.status()["threads"]["torch"] is None
    def test_working_torch_is_reported(self, monkeypatch):
        t = types.ModuleType("torch"); t.get_num_threads = lambda: 6; monkeypatch.setitem(sys.modules, "torch", t); assert tts.status()["threads"]["torch"] == 6
    def test_torch_that_raises_is_swallowed(self, monkeypatch):
        t = types.ModuleType("torch"); t.get_num_threads = lambda: (_ for _ in ()).throw(RuntimeError("boom")); monkeypatch.setitem(sys.modules, "torch", t); assert tts.status()["threads"]["torch"] is None
    def test_any_broken_optional_field_cannot_break_status(self, monkeypatch):
        monkeypatch.setattr(tts, "latency_model", lambda: 1 / 0); monkeypatch.setattr(tts, "_disk_stats", lambda: 1 / 0)
        st = tts.status(); assert st["latency"] is None and st["disk_cache"] is None
    def test_levels_are_distinct_and_honest(self, monkeypatch):
        monkeypatch.setattr(tts, "_probe", {}); monkeypatch.setattr(tts, "_playback", {}); l = tts.status()["languages"]["te"]["levels"]
        assert l["synthesis_ok"] is False and l["audio_valid"] is False and l["playback_reported"] is False      # nothing is claimed before something really happened
        tts.note_playback("te"); assert tts.status()["languages"]["te"]["levels"]["playback_reported"] is True

# ---------- audio validation ----------
class TestWavValidation:
    def test_pcm16_ok(self): v = tts.validate_wav(wav16(), strict=True); assert v["ok"] and v["peak"] > 0.3
    def test_float32_wav_is_parsed_not_called_unreadable(self): v = tts.validate_wav(wav_float(), strict=True); assert v["ok"] and v["seconds"] == pytest.approx(0.5, abs=0.01) and v["peak"] > 0.3
    def test_silent_pcm_rejected(self): assert tts.validate_wav(wav16(amp=0.0), strict=True) == {**tts.validate_wav(wav16(amp=0.0), strict=True), "ok": False, "error": "audio is silent"}
    def test_silent_float_rejected(self): assert tts.validate_wav(wav_float(amp=0.0), strict=True)["error"] == "audio is silent"
    def test_too_short_rejected(self): assert "too short" in tts.validate_wav(wav16(0.05), strict=True)["error"]
    def test_garbage_rejected(self): assert not tts.validate_wav(b"x" * 100)["ok"] and not tts.validate_wav(b"")["ok"]
    def test_unparseable_riff_is_not_assumed_good_in_strict(self): assert tts.validate_wav(b"RIFF" + b"\0" * 60, strict=True)["ok"] is False

# ---------- synthesis with a fake model: stages, silent audio, disk cache ----------
class FakeMithi:
    calls = 0
    def __init__(self, *a, **k): pass
    def synthesize(self, text, lang, voice): FakeMithi.calls += 1; return wav16(0.4, amp=FakeMithi.amp)
    def save(self, audio, path): open(path, "wb").write(audio)
    amp = 0.5

@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.setattr(tts, "ENGINE", "mithi"); monkeypatch.setattr(tts, "_mithi_problem", lambda: ""); monkeypatch.setattr(tts, "_model", FakeMithi())
    monkeypatch.setattr(tts, "_cache", tts.OrderedDict()); monkeypatch.setattr(tts, "_probe", {}); monkeypatch.setattr(tts, "CACHE_DIR", str(tmp_path)); monkeypatch.setattr(tts, "DISK_ON", True)
    FakeMithi.calls = 0; FakeMithi.amp = 0.5; return FakeMithi

class TestSynthesis:
    def test_stage_timings_reported(self, fake):                                          # [MOCK]
        wav, info = tts.synthesize_ex("నమస్కారం", "te"); assert info["cache"] == "miss" and {"init_ms", "queue_ms", "model_ms", "save_ms"} <= set(info) and tts.validate_wav(wav, strict=True)["ok"]
    def test_second_call_is_a_memory_hit(self, fake): tts.synthesize("a b", "te"); _, i = tts.synthesize_ex("a b", "te"); assert i["cache"] == "memory" and fake.calls == 1
    def test_disk_cache_survives_a_restart(self, fake, monkeypatch):                    # greeting audio is generated once, not once per restart
        tts.synthesize("greeting", "te"); monkeypatch.setattr(tts, "_cache", tts.OrderedDict()); _, i = tts.synthesize_ex("greeting", "te"); assert i["cache"] == "disk" and fake.calls == 1
    def test_silent_model_output_is_an_error_not_verified(self, fake):
        fake.amp = 0.0
        with pytest.raises(RuntimeError, match="silent|invalid"): tts.synthesize("hello there", "en")
        assert (tts._probe.get("en") or {}).get("state") != "verified"
    def test_real_request_marks_language_verified_with_peak(self, fake): tts.synthesize("hello", "en"); assert tts.status()["languages"]["en"]["verified"] == "verified" and tts._probe["en"]["peak"] > 0.3
    def test_corrupt_disk_file_is_ignored(self, fake):
        tts.synthesize("zzz", "te"); [open(os.path.join(tts.CACHE_DIR, f), "wb").write(b"junk") for f in os.listdir(tts.CACHE_DIR)]
        tts._cache.clear(); _, i = tts.synthesize_ex("zzz", "te"); assert i["cache"] == "miss"
    def test_disk_cache_is_bounded(self, fake, monkeypatch):
        monkeypatch.setattr(tts, "DISK_MAX", 60000)
        for i in range(8): tts.synthesize(f"text number {i}", "en")
        assert sum(os.path.getsize(os.path.join(tts.CACHE_DIR, f)) for f in os.listdir(tts.CACHE_DIR)) <= 60000

# ---------- speech: confidence honesty, script retry, limits ----------
class Seg:
    def __init__(self, text, lp=-0.4, ns=0.05): self.text, self.avg_logprob, self.no_speech_prob = text, lp, ns
class Info: language = "te"; language_probability = 1.0; all_language_probs = None
class FakeWhisper:
    def __init__(self, outputs): self.outputs = list(outputs); self.calls = []
    def transcribe(self, audio, **kw): self.calls.append(kw); o = self.outputs.pop(0) if len(self.outputs) > 1 else self.outputs[0]; return iter(o), Info()

@pytest.fixture
def stt(monkeypatch):
    import numpy as np
    monkeypatch.setattr(speech, "_decode", lambda p: (np.sin(np.arange(16000 * 2) / 30) * 0.3).astype("float32"))
    def use(model): monkeypatch.setattr(speech, "_model", model); monkeypatch.setattr(speech, "get_model", lambda: model)
    return use
TE = "నా వరి ఆకులు పసుపు రంగులోకి మారుతున్నాయి"; TA = "என் நெல் இலைகள் மஞ்சளாகின்றன"

class TestSpeech:
    def test_empty_result_reports_no_confidence(self): r = speech.empty_result("silence", "te"); assert r["confidence"] is None and r["confidence_calibrated"] is False and r["text"] == ""
    def test_forced_confidence_is_self_estimate_never_1(self, stt):
        stt(FakeWhisper([[Seg(TE, lp=-0.223)]])); r = speech.transcribe(b"x" * 600, ".webm", "te")
        assert r["confidence"] == pytest.approx(0.8, abs=0.01) and r["confidence_kind"] == "transcript_self_estimate" and r["confidence_calibrated"] is False and r["language_confidence"] is None
    def test_missing_logprob_gives_none_not_a_number(self, stt):
        s = types.SimpleNamespace(text=TE); stt(FakeWhisper([[s]])); r = speech.transcribe(b"x" * 600, ".webm", "te"); assert r["confidence"] is None and r["confidence_kind"] is None
    def test_low_confidence_keeps_text_and_says_why(self, stt):       # the 0.375 case from the field report: text must reach the farmer for review
        stt(FakeWhisper([[Seg(TE, lp=math.log(0.375))]])); r = speech.transcribe(b"x" * 600, ".webm", "te")
        assert r["text"] == TE and r["uncertain"] is True and "low_transcript_confidence" in r["uncertain_reasons"] and r["reason"] is None
    def test_wrong_script_retries_once_with_same_language_prompt_and_forces_review(self, stt):
        m = FakeWhisper([[Seg(TA)], [Seg(TE, lp=-0.3)]]); stt(m); r = speech.transcribe(b"x" * 600, ".webm", "te")
        assert r["text"] == TE and r["uncertain"] is True and "script_retry" in r["uncertain_reasons"] and m.calls[0].get("initial_prompt") is None and m.calls[1]["initial_prompt"] == speech.PROMPTS["te"]
        assert all(c["language"] == "te" for c in m.calls) and r["language"] == "te"                      # the language was never changed
    def test_wrong_script_after_retry_is_rejected_with_diagnostics_and_no_text_leak(self, stt):
        m = FakeWhisper([[Seg(TA)], [Seg(TA)]]); stt(m); r = speech.transcribe(b"x" * 600, ".webm", "te")
        assert r["text"] == "" and r["reason"] == "wrong_script" and r["diagnostics"]["rejected_script_letters"].get("ta") and TA not in repr(r) and r["language"] == "te"
    def test_retry_can_be_disabled(self, stt, monkeypatch):
        monkeypatch.setattr(speech, "SCRIPT_RETRY", False); m = FakeWhisper([[Seg(TA)]]); stt(m); r = speech.transcribe(b"x" * 600, ".webm", "te"); assert len(m.calls) == 1 and r["reason"] == "wrong_script"
    def test_code_switching_english_words_pass(self, stt):
        stt(FakeWhisper([[Seg("నా paddy ఆకులు పసుపు")]])); r = speech.transcribe(b"x" * 600, ".webm", "te"); assert r["text"] and r["reason"] is None
    def test_too_long_recording_refused(self, stt, monkeypatch):
        import numpy as np; monkeypatch.setattr(speech, "MAX_SECONDS", 1); stt(FakeWhisper([[Seg(TE)]])); r = speech.transcribe(b"x" * 600, ".webm", "te"); assert r["reason"] == "too_long" and r["text"] == ""
    def test_transcript_text_is_never_logged(self, stt, caplog):
        import logging; caplog.set_level(logging.INFO); stt(FakeWhisper([[Seg(TE)]])); speech.transcribe(b"x" * 600, ".webm", "te"); assert TE not in caplog.text
    def test_busy_when_all_slots_taken(self, stt, monkeypatch):
        monkeypatch.setattr(speech, "_slots", threading.BoundedSemaphore(1)); monkeypatch.setenv("STT_QUEUE_WAIT", "0.05"); speech._slots.acquire()
        with pytest.raises(speech.Busy): speech.transcribe(b"x" * 600, ".webm", "te")
    def test_slot_released_after_error(self, stt, monkeypatch):
        monkeypatch.setattr(speech, "_slots", threading.BoundedSemaphore(1)); stt(FakeWhisper([[Seg(TE)]]))
        monkeypatch.setattr(speech, "_decode", lambda p: (_ for _ in ()).throw(RuntimeError("bad audio")))
        with pytest.raises(speech.AudioError): speech.transcribe(b"x" * 600, ".webm", "te")
        assert speech._slots.acquire(blocking=False)          # would deadlock the service if the slot had leaked
    def test_temp_files_are_removed(self, stt):
        before = set(os.listdir(tempfile.gettempdir())); stt(FakeWhisper([[Seg(TE)]])); speech.transcribe(b"x" * 600, ".webm", "te"); assert set(os.listdir(tempfile.gettempdir())) - before <= {os.path.basename(os.environ["TTS_CACHE_DIR"])} | set()
    def test_all_six_languages_have_script_correct_prompts(self):
        for l, p in speech.PROMPTS.items(): assert lang.script_ok(p, l, strict=(l != "en")), l

# ---------- database: isolation, closing, bounded history ----------
class TestDb:
    def test_owner_isolation(self):
        a, b = "farmer-aaaa-1111", "farmer-bbbb-2222"
        with db.session() as c:
            conv = db.get_or_create(c, None, "te", a); db.add(c, conv["id"], "user", "నా వరి", "te"); c.commit()
            assert [x["id"] for x in db.list_conversations(c, a)] == [conv["id"]] and db.list_conversations(c, b) == []
            assert db.get_conversation(c, conv["id"], b) is None and db.get_conversation(c, conv["id"], a)["messages"][0]["text"] == "నా వరి"
            assert db.delete_conversation(c, conv["id"], b) is False and db.get_conversation(c, conv["id"], a) is not None
            other = db.get_or_create(c, conv["id"], "te", b); assert other["id"] != conv["id"]          # a foreign id silently starts a NEW conversation
            assert db.delete_conversation(c, conv["id"], a) is True
    def test_invalid_owner_falls_back_to_anonymous_bucket(self):
        assert not db.valid_owner("../x") and not db.valid_owner("short") and db.valid_owner("abcdefgh-1234")
    def test_legacy_rows_without_owner_belong_to_anonymous_only(self):
        with db.session() as c:
            c.execute("INSERT INTO conversations(id,lang,asked,created,updated) VALUES('legacy1','te',0,'x','x')"); db.add(c, "legacy1", "user", "old", "te"); c.commit()
            assert any(x["id"] == "legacy1" for x in db.list_conversations(c, None)) and not any(x["id"] == "legacy1" for x in db.list_conversations(c, "farmer-aaaa-1111"))
    def test_history_is_bounded_and_ordered(self):
        with db.session() as c:
            cv = db.get_or_create(c, None, "en", "farmer-hist-0001")
            for i in range(60): db.add(c, cv["id"], "user", f"m{i}", "en")
            h = db.history(c, cv["id"], 40); assert len(h) == 40 and h[0][1] == "m20" and h[-1][1] == "m59"
    def test_session_closes_connection(self):
        import sqlite3
        with db.session() as c: pass
        with pytest.raises(sqlite3.ProgrammingError): c.execute("select 1")
    def test_concurrent_writers_do_not_lock(self):
        errs = []
        def w(n):
            try:
                with db.session() as c:
                    cv = db.get_or_create(c, None, "en", f"farmer-conc-{n:04d}")
                    for i in range(20): db.add(c, cv["id"], "user", "x", "en"); c.commit()
            except Exception as e: errs.append(e)
        ts = [threading.Thread(target=w, args=(n,)) for n in range(8)]; [t.start() for t in ts]; [t.join() for t in ts]; assert not errs

# ---------- llm ----------
class TestLlm:
    def test_key_is_cleaned(self, monkeypatch): monkeypatch.setenv("GROQ_API_KEY", ' "gsk_abc"\r\n'); assert llm._key() == "gsk_abc" and llm.configured()
    def test_blank_key_is_not_configured(self, monkeypatch): monkeypatch.setenv("GROQ_API_KEY", "  \r\n"); assert not llm.configured()
    def test_prompt_uses_product_name(self): assert "Annadaatha AI" in llm.SYSTEM and "Annadata AI" not in llm.SYSTEM
    def test_prompt_pins_language_for_all_six(self):
        for l in lang.LANGUAGES: m = llm.build_messages([{"role": "user", "content": "x"}], ["e"], l); assert lang.LANGUAGES[l] in m[0]["content"] and lang.LANGUAGES[l] in m[-1]["content"]

# ---------- six-language offline conversation pipeline (retrieval + rule-based guide + memory). [REAL logic, NO LLM, NO audio] ----------
from app import engine, kb, retrieval, safety
LANGS = ["en", "hi", "te", "ta", "kn", "ml"]
PADDY = {"en": "my paddy leaves are turning yellow", "hi": "मेरे धान के पत्ते पीले हो रहे हैं", "te": "నా వరి ఆకులు పసుపు రంగులోకి మారుతున్నాయి",
         "ta": "என் நெல் இலைகள் மஞ்சளாகின்றன", "kn": "ನನ್ನ ಭತ್ತದ ಎಲೆಗಳು ಹಳದಿ ಆಗುತ್ತಿವೆ", "ml": "എന്റെ നെല്ലിന്റെ ഇലകൾ മഞ്ഞയാകുന്നു"}
FIRST = {"en": "what should I do first", "hi": "पहले क्या करूँ", "te": "ముందు ఏం చేయాలి", "ta": "முதலில் என்ன செய்ய வேண்டும்", "kn": "ಮೊದಲು ಏನು ಮಾಡಬೇಕು", "ml": "ആദ്യം എന്ത് ചെയ്യണം"}

def chat_turn(owner, cid, text, language):
    """Mirrors main.chat() without FastAPI: persistence, context memory, answer engine."""
    with db.session() as c:
        conv = db.get_or_create(c, cid, language, owner); hist = db.history(c, conv["id"]); ctx = engine.update_context(db.get_context(conv), text)
        out = engine.respond_full(hist, text, language, conv["asked"], ctx); db.set_context(c, conv["id"], ctx)
        db.add(c, conv["id"], "user", text, language); db.add(c, conv["id"], "assistant", out["reply"], language)
        c.execute("UPDATE conversations SET lang=?, asked=? WHERE id=?", (language, out["asked"], conv["id"])); c.commit(); return conv["id"], out, ctx

@pytest.mark.parametrize("l", LANGS)
def test_followup_keeps_crop_and_language_in_all_six_languages(l):
    cid, first, ctx1 = chat_turn("farmer-six-0001", None, PADDY[l], l)
    cid2, second, ctx2 = chat_turn("farmer-six-0001", cid, FIRST[l], l)
    assert cid2 == cid and ctx2["crop"] == "paddy" and "yellow" in ctx2["symptoms"]              # the follow-up knew it was still the paddy/yellow problem
    for out in (first, second):
        assert lang.detect_text(out["reply"])[0] == l, (l, out["reply"][:60])                       # answer stays in the selected language
        ok, why = safety.validate(out["reply"], l) if l != "en" else (True, ""); assert not safety.DOSE.search(out["reply"])
    assert second["reply"] != first["reply"] and out["mode"] in ("guide", "fallback", "llm")

def test_conversations_do_not_leak_between_farmers():
    cid, _, _ = chat_turn("farmer-iso-AAAA", None, PADDY["te"], "te")
    cid_b, _, ctx_b = chat_turn("farmer-iso-BBBB", cid, FIRST["te"], "te")          # B presents A's conversation id
    assert cid_b != cid and ctx_b.get("crop") is None                                # B got a brand-new conversation: nothing of A's context
    with db.session() as c: assert db.get_conversation(c, cid, "farmer-iso-BBBB") is None

def test_crop_switch_does_not_mix_advice():
    cid, _, _ = chat_turn("farmer-sw-0001", None, PADDY["en"], "en")
    _, out, ctx = chat_turn("farmer-sw-0001", cid, "now my cotton has pests", "en"); assert ctx["crop"] == "cotton" and "paddy" not in out["reply"].lower()

def test_unsupported_crop_is_honest_not_invented():
    _, out, _ = chat_turn("farmer-un-00001", None, "my dragon fruit has black spots", "en")
    assert out["sources"] == [] and not safety.DOSE.search(out["reply"])

def test_no_dose_ever_in_fallback_for_amount_questions():
    cid, _, _ = chat_turn("farmer-dose-001", None, PADDY["en"], "en"); _, out, _ = chat_turn("farmer-dose-001", cid, "how much urea should I apply", "en")
    assert not safety.DOSE.search(out["reply"]) and ("KVK" in out["reply"] or "agricultural officer" in out["reply"].lower() or "label" in out["reply"].lower() or "soil" in out["reply"].lower())

def test_retrieval_all_sources_have_provenance():
    st = retrieval.stats(); assert st["verified_sources"] >= 10 and st["rejected"] == []
    for d in retrieval._state["docs"]:
        if d.verified: assert d.url.startswith("http") and d.source
