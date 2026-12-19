import glob, http.server, json, os, re, sys, tempfile, threading, types, wave
os.environ["DB_PATH"] = tempfile.mktemp(suffix=".db")
os.environ["KNOWLEDGE_DIR"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge")
os.environ.pop("GROQ_API_KEY", None)
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app import engine, kb, llm, retrieval, safety, speech, tts
from app.lang import detect_text
c = TestClient(app)
LANGS = ["en", "hi", "te", "ta", "kn", "ml"]
PADDY = {"en": "my paddy leaves are turning yellow", "hi": "मेरे धान के पत्ते पीले हो रहे हैं", "te": "నా వరి ఆకులు పసుపు రంగులోకి మారుతున్నాయి",
         "ta": "என் நெல் இலைகள் மஞ்சளாகின்றன", "kn": "ನನ್ನ ಭತ್ತದ ಎಲೆಗಳು ಹಳದಿ ಆಗುತ್ತಿವೆ", "ml": "എന്റെ നെല്ലിന്റെ ഇലകൾ മഞ്ഞയാകുന്നു"}
CAUSES = {"en": "Possible causes", "hi": "संभावित कारण", "te": "సంభావ్య కారణాలు", "ta": "சாத்தியமான காரணங்கள்", "kn": "ಸಂಭಾವ್ಯ ಕಾರಣಗಳು", "ml": "സാധ്യമായ കാരണങ്ങൾ"}
OBSERVE = {"en": "Things to observe", "hi": "देखने की बातें", "te": "గమనించాల్సినవి", "ta": "கவனிக்க வேண்டியவை", "kn": "ಗಮನಿಸಬೇಕಾದವು", "ml": "ശ്രദ്ധിക്കേണ്ടവ"}
STEPS = {"en": "Safe next steps", "hi": "सुरक्षित अगले कदम", "te": "సురక్షిత తదుపరి చర్యలు", "ta": "பாதுகாப்பான அடுத்த படிகள்", "kn": "ಸುರಕ್ಷಿತ ಮುಂದಿನ ಹೆಜ್ಜೆಗಳು", "ml": "സുരക്ഷിതമായ അടുത്ത ഘട്ടങ്ങൾ"}
REPEAT = {"en": "please repeat that", "hi": "फिर से बताइए", "te": "మళ్లీ చెప్పండి", "ta": "மீண்டும் சொல்லுங்கள்", "kn": "ಮತ್ತೆ ಹೇಳಿ", "ml": "വീണ്ടും പറയൂ"}
WHY = {"en": "why is this happening", "hi": "ऐसा क्यों हो रहा है", "te": "ఇది ఎందుకు జరుగుతోంది", "ta": "இது ஏன் நடக்கிறது", "kn": "ಇದು ಯಾಕೆ ಆಗುತ್ತಿದೆ", "ml": "ഇത് എന്തുകൊണ്ട് സംഭവിക്കുന്നു"}
FIRST = {"en": "what should I do first", "hi": "पहले क्या करूँ", "te": "ముందు ఏం చేయాలి", "ta": "முதலில் என்ன செய்ய வேண்டும்", "kn": "ಮೊದಲು ಏನು ಮಾಡಬೇಕು", "ml": "ആദ്യം എന്ത് ചെയ്യണം"}
CONF = {"en": "I didn't understand", "hi": "मुझे समझ नहीं आया", "te": "నాకు అర్థం కాలేదు", "ta": "எனக்குப் புரியவில்லை", "kn": "ನನಗೆ ಅರ್ಥವಾಗಲಿಲ್ಲ", "ml": "എനിക്ക് മനസ്സിലായില്ല"}
def chat(text, cid=None, **kw): return c.post("/api/chat", json={"text": text, "conversation_id": cid, **kw}).json()
def started(lang):
    r = chat(PADDY[lang]); return r["conversation_id"], r

# ---------- basics ----------
def test_health_languages():
    h = c.get("/api/health").json()
    assert h["status"] == "ok" and h["llm"]["configured"] is False and h["knowledge"]["verified_sources"] == 28 and h["knowledge"]["rejected"] == []
    assert len(c.get("/api/languages").json()) == 6
def test_text_detection_all_six_and_mixed():
    for l, t in PADDY.items(): assert detect_text(t)[0] == l
    assert detect_text("నా paddy leaves పసుపు")[0] == "te"
def test_empty_and_unclear_input():
    assert c.post("/api/chat", json={"text": "  "}).status_code == 422
    r = chat("???"); assert r["uncertain"] is True and r["language"] is None

# ---------- first reply = useful guidance + exactly one question (fallback engine, all six languages) ----------
@pytest.mark.parametrize("lang", LANGS)
def test_first_reply_gives_guidance_and_one_question(lang):
    cid, r = started(lang)
    t = r["reply"]
    assert r["language"] == lang and detect_text(t)[0] == lang and r["mode"] == "fallback" and r["fallback_reason"] == "no_api_key"
    assert CAUSES[lang] in t and STEPS[lang] in t and "KVK" in t and t.count("?") == 1 and t.strip().endswith("?")
    assert r["sources"] and all(s["url"].startswith("https://") for s in r["sources"])
@pytest.mark.parametrize("lang", LANGS)
def test_no_endless_questions_after_guidance(lang):
    cid, _ = started(lang)
    for _ in range(4):
        t = chat(PADDY[lang], cid)["reply"]; assert "?" not in t and "KVK" in t and not safety.DOSE.search(t)
@pytest.mark.parametrize("lang", LANGS)
def test_repeat_returns_previous_answer_verbatim(lang):
    cid, r1 = started(lang); r = chat(REPEAT[lang], cid)
    assert r["mode"] == "repeat" and r["reply"] == r1["reply"] and r["language"] == lang
@pytest.mark.parametrize("lang", LANGS)
def test_why_first_and_confused_follow_ups(lang):
    cid, _ = started(lang)
    why = chat(WHY[lang], cid)["reply"]; assert CAUSES[lang] in why and OBSERVE[lang] in why and "?" not in why
    first = chat(FIRST[lang], cid)["reply"]; assert STEPS[lang] in first and CAUSES[lang] not in first
    conf = chat(CONF[lang], cid)["reply"]; assert STEPS[lang] in conf and "KVK" in conf and len(conf) < len(chat(PADDY[lang], cid)["reply"]) + 400
def test_switching_across_all_six_in_one_conversation():
    cid, _ = started("ta")
    for lang in ["kn", "ml", "hi", "te", "en"]:
        r = chat(WHY[lang], cid); assert r["language"] == lang and r["language_changed"] and detect_text(r["reply"])[0] == lang

# ---------- other crops, uncovered crops, unsupported questions ----------
TOMATO = {"en": "there are spots on my tomato leaves", "hi": "मेरे टमाटर की पत्तियों पर धब्बे हैं", "te": "మా టమాటా ఆకులపై మచ్చలు",
          "ta": "என் தக்காளி இலைகளில் புள்ளிகள்", "kn": "ನನ್ನ ಟೊಮೆಟೊ ಎಲೆಗಳ ಮೇಲೆ ಚುಕ್ಕೆಗಳು", "ml": "എന്റെ തക്കാളി ഇലകളിൽ പുള്ളികൾ"}
@pytest.mark.parametrize("lang", LANGS)
def test_tomato_leaf_spots_all_six(lang):
    r = chat(TOMATO[lang]); t = r["reply"]
    assert r["language"] == lang and t != kb.UI["ask_crop"][lang] and "concentric" in t and "KVK" in kb.pick(kb.ESCALATE, lang)[0]
    assert t.endswith(kb.UI["generic_q"][lang][0]) and any("tomato_diseases_2" in s["url"] for s in r["sources"])
    assert "?" not in chat(TOMATO[lang], r["conversation_id"])["reply"]
def test_tomato_without_verified_source_is_honest():
    r = chat("మా టమాటా ఆకులు పసుపు"); assert r["reply"].startswith(kb.UI["no_verified"]["te"].split("{crop}")[0]) and r["sources"] == [] and r["reply"].endswith("?")
def test_crop_memory_and_no_which_crop_loop():
    cid = chat("tomato")["conversation_id"]; r = chat("the leaves have spots", cid)
    assert "concentric" in r["reply"] and r["reply"] != kb.UI["ask_crop"]["en"]
    cid = chat("my brinjal is sick")["conversation_id"]; assert chat("it is sick", cid)["reply"] == kb.UI["crop_unrecognised"]["en"]
def test_switching_crop_restarts_guidance():
    cid, _ = started("en"); r = chat(TOMATO["en"], cid)
    assert "concentric" in r["reply"] and CAUSES["en"] not in r["reply"] and r["reply"].endswith("?")
@pytest.mark.parametrize("lang,text", [("en", "what is the price of wheat today"), ("hi", "आज गेहूं का भाव क्या है"), ("te", "ఈరోజు గోధుమ ధర ఎంత"),
    ("ta", "இன்று கோதுமை விலை என்ன"), ("kn", "ಇಂದು ಗೋಧಿ ಬೆಲೆ ಎಷ್ಟು"), ("ml", "ഇന്ന് ഗോതമ്പിന്റെ വില എത്ര")])
def test_out_of_scope_all_six(lang, text):
    r = chat(text); assert r["language"] == lang and r["reply"] == kb.UI["out_of_scope"][lang]
def test_wheat_and_nutrient_questions_cite_sources():
    r = chat("wheat leaves have yellow stripes, maybe rust"); assert any("tribuneindia" in s["url"] or "global-agriculture" in s["url"] for s in r["sources"])
    r = chat("older leaves of my paddy are turning yellow"); assert any("agritech.tnau.ac.in" in s["url"] for s in r["sources"])
def test_cotton_pest_and_dosage_questions_are_safe():
    assert "KVK" in chat("insects are eating my cotton")["reply"]
    for q in ["how much urea should I apply per acre for paddy", "धान में प्रति एकड़ कितना यूरिया डालूँ"]:
        assert not safety.DOSE.search(chat(q)["reply"])

# ---------- persistence ----------
def test_history_persistence_and_delete():
    cid, _ = started("hi"); chat(WHY["hi"], cid)
    d = c.get(f"/api/conversations/{cid}").json(); assert [m["role"] for m in d["messages"]] == ["user", "assistant"] * 2 and d["lang"] == "hi"
    assert any(x["id"] == cid for x in c.get("/api/conversations").json())
    assert c.delete(f"/api/conversations/{cid}").status_code == 200 and c.get(f"/api/conversations/{cid}").status_code == 404

# ---------- knowledge base ----------
def test_kb_complete_and_no_doses():
    for key, case in kb.CASES.items():
        for l in ("en", "hi", "te"):
            assert len(case["questions"][l]) == len(case["questions"]["en"])
            for s in kb.SECTIONS: assert case[s][l].strip()
    assert not re.search(r"\d+\s*(mg|ml|kg|g|gm|l|litre|%|ppm)\b", str(kb.CASES) + str(kb.ESCALATE), re.I)
    assert sorted(kb.coverage()["paddy/yellow"]) == sorted(LANGS)
def test_ingested_documents_have_real_provenance_and_no_doses():
    files = glob.glob(os.path.join(os.environ["KNOWLEDGE_DIR"], "*.json")); assert len(files) == 28
    for f in files:
        d = json.load(open(f, encoding="utf-8"))
        assert d["url"].startswith("https://") and d["date"] and d["publisher"] and d["retrieved"] and not safety.DOSE.search(d["text"]["en"]), f
def test_ingestion_rejects_missing_provenance(tmp_path):
    (tmp_path / "good.json").write_text(json.dumps({"id": "g1", "title": "T", "publisher": "P", "url": "u", "date": "d", "crop": "paddy", "text": {"en": "x"}}))
    (tmp_path / "bad.json").write_text(json.dumps({"id": "b", "text": {"en": "x"}}))
    docs, rej = retrieval.load_ingested(str(tmp_path)); assert [d.id for d in docs] == ["g1"] and len(rej) == 1
def test_retrieval_matching():
    assert retrieval.match("the price of wheat", ["rice"]) is None
    assert "proto-paddy-yellow" in [d.id for _, d in retrieval.search("எங்கள் நெல்லுக்கு மஞ்சளாகிறது", "ta", k=50)]
def test_safety_validator():
    for bad in ["Apply 50 kg per acre", "Use 2 ml/l", "use 5% spray", "see https://x.y"]: assert not safety.validate(bad, "en")[0], bad
    assert safety.DOSE.search("ఎకరాకు 20 కిలో") and safety.DOSE.search("50 किलो") and not safety.DOSE.search("Check again in 2 or 3 days")
    assert not safety.validate("Look at the leaves.", "te")[0]

# ---------- LLM path: MOCKED provider (wiring only) ----------
def _llm_on(monkeypatch, fn): monkeypatch.setenv("GROQ_API_KEY", "test"); monkeypatch.setattr(llm, "complete", fn)
def test_llm_mode_with_evidence_and_sources(monkeypatch):
    seen = {}
    def fake(m): seen["m"] = m; return "Yellow leaves can have several causes, TNAU says. Are the older leaves yellow first?"
    _llm_on(monkeypatch, fake); r = chat(PADDY["en"])
    assert r["mode"] == "llm" and r["fallback_reason"] is None and r["sources"] and "TNAU" in seen["m"][0]["content"] and "ONE short question" in seen["m"][0]["content"]
def test_llm_failures_are_reported_not_silent(monkeypatch):
    _llm_on(monkeypatch, lambda m: "Apply 50 kg urea per acre."); r = chat(PADDY["en"])
    assert r["mode"] == "fallback" and "safety" in r["llm_error"] and "50" not in r["reply"]
    def limited(m): raise llm.LLMError("rate_limited")
    _llm_on(monkeypatch, limited); r = chat(PADDY["en"]); assert r["mode"] == "fallback" and r["fallback_reason"] == "rate_limited"
def test_llm_skipped_for_repeat_and_no_evidence_and_confused_simplifies(monkeypatch):
    calls = []
    _llm_on(monkeypatch, lambda m: calls.append(m) or "Simple answer here. Are the older leaves yellow?")
    cid = chat(PADDY["en"])["conversation_id"]; n = len(calls)
    assert chat(REPEAT["en"], cid)["mode"] == "repeat" and len(calls) == n
    assert chat("my tomato leaves are yellow")["mode"] == "guide" and len(calls) == n   # tomato yellow: no evidence -> LLM not asked to improvise
    chat(CONF["en"], cid); assert "did not understand" in calls[-1][0]["content"]
def test_llm_check_endpoint(monkeypatch):
    assert c.get("/api/llm/check").json()["configured"] is False
    _llm_on(monkeypatch, lambda m: "ok"); j = c.get("/api/llm/check").json(); assert j["ok"] and "GROQ" not in json.dumps(j)

def _server(handler_fn):
    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self): handler_fn(self)
        def log_message(self, *a): pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv
def _ok(h, text="ok reply"):
    h.rfile.read(int(h.headers["Content-Length"])); out = json.dumps({"choices": [{"message": {"content": text}}]}).encode()
    h.send_response(200); h.send_header("Content-Type", "application/json"); h.end_headers(); h.wfile.write(out)
def test_llm_http_client_against_local_fake_server(monkeypatch):   # real urllib code, FAKE server (not Groq)
    hits = {"n": 0}
    def handler(h):
        hits["n"] += 1
        if hits["n"] == 1: h.rfile.read(int(h.headers["Content-Length"])); h.send_response(429); h.send_header("retry-after", "0"); h.end_headers(); return
        assert h.headers["Authorization"] == "Bearer k"; _ok(h)
    srv = _server(handler); monkeypatch.setattr(llm, "URL", f"http://127.0.0.1:{srv.server_port}/v1"); monkeypatch.setenv("GROQ_API_KEY", "k")
    assert llm.complete([{"role": "user", "content": "hi"}]) == "ok reply" and hits["n"] == 2   # 429 then retry succeeds
    srv.shutdown()
    srv = _server(lambda h: (h.rfile.read(int(h.headers["Content-Length"])), h.send_response(401), h.end_headers())); monkeypatch.setattr(llm, "URL", f"http://127.0.0.1:{srv.server_port}/v1")
    with pytest.raises(llm.LLMError, match="bad_api_key"): llm.complete([{"role": "user", "content": "hi"}])
    srv.shutdown()
    monkeypatch.setattr(llm, "URL", "http://127.0.0.1:9/v1")
    with pytest.raises(llm.LLMError, match="unreachable"): llm.complete([{"role": "user", "content": "hi"}])

# ---------- TTS gating and MOCKED Mithi ----------
def _fake_mithi(monkeypatch, tmp_path):
    class Mithi:
        def __init__(self, d): pass
        def synthesize(self, text, lang, voice): return (text, lang, voice)
        def save(self, audio, path):
            with wave.open(path, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\0\0" * 2400)
    m = types.ModuleType("mithi_tts"); m.Mithi = Mithi
    monkeypatch.setitem(sys.modules, "mithi_tts", m); monkeypatch.setattr(tts, "MITHI_DIR", str(tmp_path)); monkeypatch.setattr(tts, "ENGINE", "mithi"); monkeypatch.setattr(tts, "_model", None)
def test_mithi_unavailable_without_model(monkeypatch):
    monkeypatch.setattr(tts, "ENGINE", "mithi"); monkeypatch.setattr(tts, "MITHI_DIR", "/nonexistent")
    st = c.get("/api/tts/status").json(); assert not any(v["available"] for v in st["languages"].values()) and "not found" in st["languages"]["te"]["reason"]
    assert c.post("/api/tts", json={"text": "नमस्ते", "language": "hi"}).status_code == 503
def test_mithi_wiring_with_fake_module(monkeypatch, tmp_path):   # MOCK: proves our code path and WAV joining only, not real audio
    _fake_mithi(monkeypatch, tmp_path)
    assert all(v["available"] for v in c.get("/api/tts/status").json()["languages"].values())
    r = c.post("/api/tts", json={"text": "one\n\ntwo", "language": "te"}); assert r.status_code == 200 and r.content[:4] == b"RIFF" and r.headers["content-type"] == "audio/wav"
    with wave.open(__import__("io").BytesIO(r.content)) as w: assert w.getnframes() == 4800   # two chunks joined
    assert c.post("/api/tts", json={"text": "hi", "language": "xx"}).status_code == 422
    assert c.post("/api/tts", json={"text": "x" * 1600, "language": "en"}).status_code in (422, 503)
def test_indicf5_requires_reference_files(monkeypatch, tmp_path):
    monkeypatch.setattr(tts, "ENGINE", "indicf5"); monkeypatch.setattr(tts, "REF_DIR", str(tmp_path))
    assert not any(v["available"] for v in c.get("/api/tts/status").json()["languages"].values())
    d = tmp_path / "te"; d.mkdir(); (d / "ref.wav").write_bytes(b"x"); (d / "ref.txt").write_text("x")
    assert "LICENSE.txt" in c.get("/api/tts/status").json()["languages"]["te"]["reason"]

# ---------- speech API error paths and MOCKED Whisper decision logic ----------
def test_transcribe_short_audio_and_model_failure(monkeypatch):
    r = c.post("/api/transcribe", files={"audio": ("a.webm", b"x", "audio/webm")}); assert r.status_code == 200 and r.json()["text"] == "" and r.json()["reason"] == "empty" and r.json()["message"]   # Phase 1: friendly, not an error
    def boom(): raise RuntimeError("download failed")
    monkeypatch.setattr(speech, "get_model", boom)
    r = c.post("/api/transcribe", files={"audio": ("a.webm", b"x" * 2000, "audio/webm")}); assert r.status_code == 503 and "type" in r.json()["detail"].lower()
def _fake(lang, prob, text="hello"):    # fake Whisper (MOCK): info carries all_language_probs like the real faster-whisper
    seg = types.SimpleNamespace(text=text); rest = (1 - prob) / 5
    info = types.SimpleNamespace(language=lang, language_probability=prob, all_language_probs=[(lang, prob)] + [(l, rest) for l in LANGS if l != lang])
    return types.SimpleNamespace(transcribe=lambda *a, **k: ([seg] if text else [], info))
def test_whisper_uncertainty_rules_mocked(monkeypatch):
    monkeypatch.setattr(speech, "_decode", lambda p: p)
    for lang, prob, text, unc, out in [("te", 0.95, "నా వరి", False, "te"), ("te", 0.4, "నా వరి", True, "te"), ("en", 0.9, "", True, "en"), ("hi", 0.97, "నా వరి ఆకులు", True, None)]:
        monkeypatch.setattr(speech, "get_model", lambda l=lang, p=prob, t=text: _fake(l, p, t))
        r = speech.transcribe(b"x" * 2000); assert r["uncertain"] is unc, (lang, prob, text, r)


# =====================================================================================================
# v2: language pipeline (Telugu -> Urdu / Tamil / Malayalam bug), conversation memory, voice-latency fixes
# Fake Whisper / fake Mithi / fake LLM servers below are MOCKS: they test our logic, not the real models.
# =====================================================================================================
import inspect, logging
from collections import OrderedDict
from app import main as app_main
TE_TEXT = "నా వరి ఆకులు పసుపు రంగులోకి మారుతున్నాయి"; UR_TEXT = "میرے دھان کے پتے پیلے ہو رہے ہیں"
def _probs(**kw):
    rest = [l for l in LANGS if l not in kw]; left = max(0.0, 1 - sum(kw.values()))
    return list(kw.items()) + [(l, left / max(len(rest), 1)) for l in rest]
class _Recorder:
    """Fake faster-whisper model that records the `language` argument of every pass and answers from a script of (text, info) pairs."""
    def __init__(self, passes): self.passes, self.calls = list(passes), []
    def transcribe(self, audio, **kw):
        self.calls.append(kw.get("language")); text, lang, probs = self.passes[min(len(self.calls), len(self.passes)) - 1]
        info = types.SimpleNamespace(language=lang, language_probability=dict(probs).get(lang, 1.0), all_language_probs=probs)
        return ([types.SimpleNamespace(text=text)] if text else []), info
def _whisper(monkeypatch, passes):
    m = _Recorder(passes); monkeypatch.setattr(speech, "get_model", lambda: m); monkeypatch.setattr(speech, "_decode", lambda p: p); return m

# ---------- ROOT CAUSE of Telugu -> Urdu/Tamil/Malayalam: Whisper was never told the language ----------
def test_explicit_language_is_passed_to_whisper(monkeypatch):
    m = _whisper(monkeypatch, [(TE_TEXT, "te", _probs(te=0.9))]); r = speech.transcribe(b"x" * 2000, language="te")
    assert m.calls == ["te"] and r["forced"] is True and r["language"] == "te" and r["text"] == TE_TEXT and r["uncertain"] is False
def test_forced_telugu_never_returns_urdu_script(monkeypatch):
    _whisper(monkeypatch, [(UR_TEXT, "te", _probs(te=0.9))]); r = speech.transcribe(b"x" * 2000, language="te")
    assert r["text"] == "" and r["reason"] == "wrong_script" and r["uncertain"] is True
def test_auto_mode_cannot_pick_urdu_and_redecodes_in_best_supported_language(monkeypatch):
    m = _whisper(monkeypatch, [(UR_TEXT, "ur", [("ur", 0.7), ("te", 0.2), ("hi", 0.05), ("ta", 0.02), ("kn", 0.02), ("ml", 0.01)]), (TE_TEXT, "te", _probs(te=0.9))])
    r = speech.transcribe(b"x" * 2000)
    assert m.calls == [None, "te"] and r["language"] == "te" and r["text"] == TE_TEXT and not speech.has_foreign_script(r["text"])
    # Urdu was Whisper's actual top prediction (0.70); Telugu must retain its
    # original 0.20 probability, not become an apparently confident 0.67.
    assert r["confidence"] == 0.2 and r["uncertain"] is True
    assert r["candidates"][0] == {"language": "te", "p": 0.2}


def test_forced_telugu_rejects_unlisted_script(monkeypatch):
    _whisper(monkeypatch, [("සිංහල අකුරු", "te", _probs(te=0.9))])
    r = speech.transcribe(b"x" * 2000, language="te")
    assert r["text"] == "" and r["reason"] == "wrong_script" and r["uncertain"] is True

def test_auto_mode_returns_no_transcript_when_no_supported_language_has_probability(monkeypatch):
    _whisper(monkeypatch, [(UR_TEXT, "ur", [("ur", 0.99), ("ar", 0.01)])])
    r = speech.transcribe(b"x" * 2000)
    assert r["text"] == "" and r["language"] is None
    assert r["reason"] == "language_uncertain" and r["uncertain"] is True

def test_script_validator_rejects_unlisted_scripts_not_only_arabic(monkeypatch):
    from app.lang import script_ok
    assert not script_ok("සිංහල අකුරු", "te")      # Sinhala
    assert not script_ok("שלום עולם", "te")         # Hebrew
    assert not script_ok("বাংলা লেখা", "te")        # Bengali
    assert script_ok("తెలుగు English crop", "te")
    assert script_ok("tomato leaves yellow", "te")  # Latin transliteration remains possible
    assert not script_ok("සිංහල අකුරු", "te", strict=True)

def test_auto_mode_flags_dravidian_confusion_and_offers_candidates(monkeypatch):
    _whisper(monkeypatch, [(TE_TEXT, "te", [("te", 0.45), ("ta", 0.40), ("ml", 0.08), ("kn", 0.05), ("hi", 0.01), ("en", 0.01)])])
    r = speech.transcribe(b"x" * 2000)
    assert r["uncertain"] is True and {"te", "ta"} <= {c["language"] for c in r["candidates"]}
def test_transcribe_endpoint_language_field_and_errors(monkeypatch):
    m = _whisper(monkeypatch, [(TE_TEXT, "te", _probs(te=0.9))])
    f = {"audio": ("a.webm", b"x" * 2000, "audio/webm")}
    assert c.post("/api/transcribe", files=f, data={"language": "te"}).json()["language"] == "te" and m.calls[-1] == "te"
    assert c.post("/api/transcribe", files=f, data={"language": "auto"}).status_code == 200 and m.calls[-1] is None
    assert c.post("/api/transcribe", files=f, data={"language": "ur"}).status_code == 422
    def bad(p): raise ValueError("corrupt")
    monkeypatch.setattr(speech, "_decode", bad); r = c.post("/api/transcribe", files=f); assert r.status_code == 422 and "recording" in r.json()["detail"]
def test_transcribe_endpoint_does_not_block_the_event_loop():
    assert not inspect.iscoroutinefunction(app_main.transcribe)   # was `async def` doing CPU work: stalled TTS chunk requests behind it
def test_script_ok_rules():
    assert speech.script_ok(TE_TEXT, "te", strict=True) and not speech.script_ok(UR_TEXT, "te") and not speech.script_ok(TE_TEXT, "ta", strict=True)
    assert speech.script_ok("paddy leaves " + TE_TEXT, "te") and not speech.script_ok("привет", "en")

# ---------- reply language: the selected language is honoured and passed through the whole pipeline ----------
def test_selected_language_decides_reply_language_for_latin_text():
    r = chat("my paddy leaves are yellow", language="te"); assert r["language"] == "te" and r["language_source"] == "selected" and detect_text(r["reply"])[0] == "te"
def test_telugu_speech_misheard_as_tamil_by_whisper_is_not_answered_in_tamil():
    r = chat(TE_TEXT, detected_language="ta", language="te"); assert r["language"] == "te" and detect_text(r["reply"])[0] == "te"
    r = chat(TE_TEXT, detected_language="ta"); assert r["language"] == "te"            # even in auto mode the Telugu SCRIPT decides, never Whisper's wrong guess
def test_typing_in_another_script_never_overrides_selection_but_warns():   # Phase 1: manual selection ALWAYS wins
    r = chat(PADDY["ta"], language="te"); assert r["language"] == "te" and r["response_language"] == "te" and r["selected_language"] == "te"
    assert r["language_mismatch"] == "ta" and r["detected_language"] == "ta" and r["language_source"] == "selected" and r["language_changed"] in (True, False) and detect_text(r["reply"])[0] == "te"
def test_invalid_language_rejected():
    assert c.post("/api/chat", json={"text": "hi", "language": "ur"}).status_code == 422
def test_llm_reply_in_wrong_language_is_blocked_and_fallback_is_telugu(monkeypatch):
    _llm_on(monkeypatch, lambda m: PADDY["ta"] + " " + "இது தமிழ் பதில்.")            # model drifts into Tamil
    r = chat(TE_TEXT, language="te"); assert r["mode"] == "fallback" and "wrong language" in r["llm_error"] and detect_text(r["reply"])[0] == "te"
def test_llm_prompt_pins_language_last_and_carries_context_and_trims_history(monkeypatch):
    seen = {}
    _llm_on(monkeypatch, lambda m: seen.update(m=m) or "ఇది సమాధానం. మీ పొలంలో ఏమి కనిపిస్తోంది?")
    cid = chat(TE_TEXT, language="te")["conversation_id"]
    for i in range(6): chat("మళ్లీ చెప్పండి" if i == 99 else TE_TEXT + " " + "అ" * 900, cid, language="te")
    m = seen["m"]
    assert "Telugu (te)" in m[-1]["content"] and m[-1]["role"] == "system" and "crop: paddy" in m[0]["content"] and "Telugu" in m[0]["content"]
    assert len([x for x in m if x["role"] != "system"]) <= 9 and all(len(x["content"]) <= 600 for x in m[1:-1])

# ---------- conversation memory ----------
def test_multi_turn_memory_pronouns_and_amount_safety(monkeypatch):
    seen = []
    def fake(m):
        seen.append(m); last = m[-2]["content"]
        return "Rains tomorrow can wash nutrients away." if "rains" in last else "Dose is 50 kg per acre." if "How much" in last else "Possible nutrient shortage. Are older leaves yellow?"
    _llm_on(monkeypatch, fake)
    cid = chat("My paddy leaves are turning yellow. What should I do?")["conversation_id"]
    r2 = chat("What fertilizer should I use?", cid); assert r2["mode"] == "llm" and r2["context"]["crop"] == "paddy" and "yellow" in r2["context"]["symptoms"]
    assert "paddy" in seen[-1][1]["content"] and "crop: paddy" in seen[-1][0]["content"]     # first message + context still reach the model
    r3 = chat("How much should I apply?", cid)                                                  # model gave a dose -> blocked -> localized refusal, no numbers
    assert r3["mode"] == "fallback" and r3["reply"] == kb.UI["no_amounts"]["en"] and "50" not in r3["reply"]
    r4 = chat("What if it rains tomorrow?", cid); assert r4["mode"] == "llm" and r4["context"]["crop"] == "paddy"
    assert any("How much" in x["content"] for x in seen[-1]) and any("fertilizer" in x["content"] for x in seen[-1])
FERT_Q = {"en": "which fertilizer should I use", "hi": "कौन सी खाद डालूँ", "te": "ఏ ఎరువు వేయాలి", "ta": "எந்த உரம் போட வேண்டும்", "kn": "ಯಾವ ಗೊಬ್ಬರ ಹಾಕಬೇಕು", "ml": "ഏത് വളം ഇടണം"}
HOW_Q = {"en": "how much should I apply", "hi": "कितना डालना चाहिए", "te": "ఎంత వేయాలి", "ta": "எவ்வளவு போட வேண்டும்", "kn": "ಎಷ್ಟು ಹಾಕಬೇಕು", "ml": "എത്ര ഇടണം"}
@pytest.mark.parametrize("lang", LANGS)
def test_fertilizer_and_amount_followups_offline_all_six(lang):
    cid, _ = started(lang)
    how = chat(HOW_Q[lang], cid); assert how["reply"] == kb.UI["no_amounts"][lang] and how["language"] == lang
    fert = chat(FERT_Q[lang], cid)["reply"]; assert CAUSES[lang] in fert and kb.UI["no_amounts"][lang] in fert and not safety.DOSE.search(fert)
def test_session_isolation_between_two_farmers(monkeypatch):
    seen = []; _llm_on(monkeypatch, lambda m: seen.append(m) or "Okay. Is it spreading?")
    a = chat("my paddy leaves are yellow")["conversation_id"]; b = chat("there are spots on my tomato leaves")
    assert b["conversation_id"] != a and b["context"]["crop"] == "tomato" and b["context"]["symptoms"] == ["spots"]
    assert not any("paddy" in x["content"] for x in seen[-1])            # farmer B's prompt contains nothing from farmer A
    assert chat("which fertilizer", a)["context"]["crop"] == "paddy"
def test_crop_switch_resets_memory_and_history(monkeypatch):
    seen = []; _llm_on(monkeypatch, lambda m: seen.append(m) or "Okay. Is it spreading?")
    cid = chat("my paddy leaves are yellow")["conversation_id"]; r = chat("there are spots on my tomato leaves", cid)
    assert r["context"] == {"crop": "tomato", "symptoms": ["spots"]} and not any("paddy" in x["content"] for x in seen[-1])
def test_unrelated_new_topic_is_not_forced_into_old_context():
    cid, _ = started("en"); r = chat("what is the price of wheat today", cid); assert r["reply"] == kb.UI["out_of_scope"]["en"]

# ---------- voice latency: chunk plan, cache, model initialised once, warm-up ----------
def _counting_mithi(monkeypatch, tmp_path):
    n = {"init": 0, "synth": 0, "texts": []}
    class Mithi:
        def __init__(self, d): n["init"] += 1
        def synthesize(self, text, lang, voice): n["synth"] += 1; n["texts"].append((lang, text)); return text
        def save(self, audio, path):
            with wave.open(path, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\0\0" * 2400)
    m = types.ModuleType("mithi_tts"); m.Mithi = Mithi
    monkeypatch.setitem(sys.modules, "mithi_tts", m); monkeypatch.setattr(tts, "MITHI_DIR", str(tmp_path)); monkeypatch.setattr(tts, "ENGINE", "mithi")
    monkeypatch.setattr(tts, "_model", None); monkeypatch.setattr(tts, "_cache", OrderedDict())
    monkeypatch.setattr(tts, "_probe", {}); monkeypatch.setattr(tts, "_inflight", {}); monkeypatch.setattr(tts, "_waiting", 0)    # Phase 2 module state: isolate every test
    return n
def test_split_for_speech_is_sentence_aware_short_first_and_never_cuts_words():
    te = "దీనికి కారణాలు ఇవి. " * 12; hi = "यह एक वाक्य है। " * 14; en = ("This is a very long sentence with commas, " * 10) + "end. See https://agritech.tnau.ac.in/x now."
    for text in (te, hi, en):
        ch = tts.split_for_speech(text); words = re.sub(r"https?://\S+", "", text).split()
        assert [w.strip(",") for w in " ".join(ch).split()] == [w.strip(",") for w in words] and len(ch[0]) <= 140 and all(len(x) <= 205 for x in ch) and len(ch) > 1 and "http" not in " ".join(ch)
    assert tts.split_for_speech("Short one.") == ["Short one."] and tts.split_for_speech("   ") == []
def test_chat_returns_speech_chunks_and_plan_endpoint_matches():
    r = chat(PADDY["te"]); assert r["speech_chunks"] and r["speech_chunks"] == c.post("/api/tts/plan", json={"text": r["reply"], "language": "te"}).json()["chunks"]
def test_mithi_initialised_once_and_repeat_requests_hit_the_cache(monkeypatch, tmp_path):   # MOCK Mithi: proves our caching/init logic only
    n = _counting_mithi(monkeypatch, tmp_path)
    for _ in range(3): assert c.post("/api/tts", json={"text": "నమస్తే.", "language": "te"}).status_code == 200
    r = c.post("/api/tts", json={"text": "వేరే వాక్యం.", "language": "te"})
    assert n["init"] == 1 and n["synth"] == 2 and "x-tts-ms" in r.headers and c.get("/api/tts/status").json()["cached_clips"] == 2
def test_preload_warms_every_language_once(monkeypatch, tmp_path):
    n = _counting_mithi(monkeypatch, tmp_path); tts.preload()
    assert n["init"] == 1 and sorted(l for l, _ in n["texts"]) == sorted(LANGS) and tts.status()["init_ms"] is not None
    tts.preload(); assert n["synth"] == 6 and n["init"] == 1                      # second preload: all cached, nothing reloaded
def test_whisper_preload_loads_model_once(monkeypatch):
    m = _Recorder([("", "en", _probs(en=0.9))]); n = {"loads": 0}
    def get(): n["loads"] += 1; return m
    monkeypatch.setattr(speech, "get_model", get)
    import numpy; speech.preload(); assert n["loads"] == 1 and m.calls == ["en"]

# ---------- structured timing logs ----------
def test_timing_logs_are_structured_json(monkeypatch, caplog, tmp_path):
    caplog.set_level(logging.INFO, logger="annadata.timing")
    _whisper(monkeypatch, [(TE_TEXT, "te", _probs(te=0.9))]); speech.transcribe(b"x" * 2000, language="te")
    n = _counting_mithi(monkeypatch, tmp_path); tts.synthesize("నమస్తే.", "te"); chat(PADDY["te"])
    ev = [json.loads(r.getMessage()) for r in caplog.records if r.name == "annadata.timing"]; stages = {e["stage"] for e in ev}
    assert {"transcribe", "tts", "chat", "mithi_init"} <= stages
    t = next(e for e in ev if e["stage"] == "transcribe"); assert {"decode_ms", "whisper_ms", "total_ms", "passes"} <= set(t)
    s = next(e for e in ev if e["stage"] == "tts" and not e["cached"]); assert {"synth_ms", "audio_s", "rtf"} <= set(s)
    ch = next(e for e in ev if e["stage"] == "chat"); assert {"retrieval_ms", "total_ms"} <= set(ch)
def test_client_metrics_endpoint():
    assert c.post("/api/metrics", json={"language": "te", "total_ms": 4200, "reply_to_first_audio_ms": 1500}).json() == {"ok": True}

# ---------- Groq client: streaming, first-token timing, reasoning effort, optional-parameter retry, empty replies ----------
def _sse_server(events_fn, seen):
    def handler(h):
        seen.append(json.loads(h.rfile.read(int(h.headers["Content-Length"]))))
        ev = events_fn(seen[-1])
        if ev is None: h.send_response(400); h.end_headers(); return
        h.send_response(200); h.send_header("Content-Type", "text/event-stream"); h.end_headers()
        for e in ev: h.wfile.write((b"data: [DONE]\n\n" if e == "[DONE]" else ("data: " + json.dumps(e) + "\n\n").encode())); h.wfile.flush()
    return _server(handler)
def _d(**kw): return {"choices": [{"delta": kw}]}
def test_llm_streaming_parse_timing_and_gpt_oss_reasoning_effort(monkeypatch):
    seen = []; srv = _sse_server(lambda b: [_d(reasoning="thinking"), _d(content="Hello "), _d(content="farmer."), "[DONE]"], seen)
    monkeypatch.setattr(llm, "URL", f"http://127.0.0.1:{srv.server_port}/v1"); monkeypatch.setenv("GROQ_API_KEY", "k"); monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    assert llm.complete([{"role": "user", "content": "hi"}]) == "Hello farmer."
    t = llm.last_timing(); assert t["first_token_ms"] is not None and t["first_token_ms"] <= t["first_content_ms"] <= t["total_ms"] and t["reasoning_chars"] == 8
    assert seen[0]["stream"] is True and seen[0]["reasoning_effort"] == "low" and seen[0]["max_tokens"] >= 1000
    srv.shutdown()
def test_llm_retries_without_optional_parameter_and_rejects_empty_reply(monkeypatch):
    seen = []; srv = _sse_server(lambda b: None if "reasoning_effort" in b else [_d(content="ok"), "[DONE]"], seen)
    monkeypatch.setattr(llm, "URL", f"http://127.0.0.1:{srv.server_port}/v1"); monkeypatch.setenv("GROQ_API_KEY", "k"); monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    assert llm.complete([{"role": "user", "content": "hi"}]) == "ok" and "reasoning_effort" in seen[0] and "reasoning_effort" not in seen[1]
    srv.shutdown()
    srv = _sse_server(lambda b: [_d(reasoning="all tokens spent thinking"), "[DONE]"], [])
    monkeypatch.setattr(llm, "URL", f"http://127.0.0.1:{srv.server_port}/v1")
    with pytest.raises(llm.LLMError, match="empty_response"): llm.complete([{"role": "user", "content": "hi"}])
    srv.shutdown()

# =====================================================================================================
# Phase 1 API tests (MOCK Whisper where stated; they exercise the real FastAPI app and SQLite).
# =====================================================================================================
def test_chat_reports_selected_detected_and_response_language_separately():
    r = chat(TE_TEXT, detected_language="ta", language="te")        # Whisper (wrongly) said Tamil; the farmer chose Telugu
    assert (r["selected_language"], r["response_language"], r["language"]) == ("te", "te", "te") and r["language_mismatch"] is None
    r = chat(TE_TEXT); assert r["selected_language"] is None and r["response_language"] == "te" and r["detected_language"] == "te" and r["language_mismatch"] is None
def test_manual_selection_wins_for_every_pair_of_languages():
    for sel in LANGS:
        for typed in LANGS:
            r = chat(PADDY[typed], language=sel); assert r["language"] == sel and r["response_language"] == sel and r["language_source"] == "selected", (sel, typed)
            if typed not in ("en", sel): assert r["language_mismatch"] == typed
def test_transcribe_silence_and_empty_return_friendly_200_not_503(monkeypatch):
    import numpy as np
    monkeypatch.setattr(speech, "get_model", lambda: types.SimpleNamespace(transcribe=lambda *a, **k: (_ for _ in ()).throw(AssertionError("Whisper must not run on silence"))))
    f = {"audio": ("a.webm", b"x" * 2000, "audio/webm")}
    for audio, reason in [(np.zeros(0, "float32"), "empty"), (np.zeros(16000, "float32"), "silence"), (np.full(1000, 0.5, "float32"), "too_short")]:
        monkeypatch.setattr(speech, "_decode", lambda p, a=audio: a)
        for lang in (None, "te"):
            r = c.post("/api/transcribe", files=f, data={"language": lang} if lang else {}); j = r.json()
            assert r.status_code == 200 and j["text"] == "" and j["reason"] == reason and j["message"] and "Traceback" not in str(j), (reason, lang)
def test_transcribe_empty_sequence_error_from_model_is_no_speech_not_503(monkeypatch):    # the exact error seen in the Docker logs
    import numpy as np
    def boom(*a, **k): raise ValueError("max() arg is an empty sequence")
    monkeypatch.setattr(speech, "get_model", lambda: types.SimpleNamespace(transcribe=boom)); monkeypatch.setattr(speech, "_decode", lambda p: np.full(16000, 0.2, "float32"))
    r = c.post("/api/transcribe", files={"audio": ("a.webm", b"x" * 2000, "audio/webm")}); assert r.status_code == 200 and r.json()["reason"] == "no_speech" and r.json()["message"]
def test_romanised_kannada_paddy_question_is_understood_through_the_api():
    r = chat("Nanna bhattada elegalu haladi bannakke tiruguttive. Idakke kaaranavenu?", language="kn")
    assert r["language"] == "kn" and r["mode"] in ("fallback", "guide", "llm") and r["evidence"] and detect_text(r["reply"])[0] == "kn"

def test_client_metrics_accepts_engine_and_stage_timings():     # Stage 1: voice engine + text/first-audio/generation/playback timings
    r = c.post("/api/metrics", json={"voice": "device", "language": "hi", "text_visible_ms": 4200, "reply_to_first_audio_ms": 120, "tts_generation_ms": None, "playback_ms": 5200, "total_ms": 9600})
    assert r.status_code == 200 and r.json() == {"ok": True}
