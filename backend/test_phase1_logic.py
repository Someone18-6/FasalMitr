"""Phase 1 tests that need NO web framework (they import only app.speech / app.lang / app.kb / app.retrieval / app.engine), so they also run on a bare Python install.
Everything here is a REAL run of our own code. Where Whisper appears it is a MOCK (a fake model object) unless stated; the real-model tests live in tests_real/."""
import os, sys, types
os.environ["KNOWLEDGE_DIR"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge")
os.environ.pop("GROQ_API_KEY", None)
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import engine, kb, retrieval, speech
from app.lang import LANGUAGES, detect_text, resolve_language
from app.retrieval import find_key, has, match
LANGS = list(LANGUAGES)
PADDY = {"en": "my paddy leaves are turning yellow", "hi": "मेरे धान के पत्ते पीले हो रहे हैं", "te": "నా వరి ఆకులు పసుపు రంగులోకి మారుతున్నాయి",
         "ta": "என் நெல் இலைகள் மஞ்சளாகின்றன", "kn": "ನನ್ನ ಭತ್ತದ ಎಲೆಗಳು ಹಳದಿ ಆಗುತ್ತಿವೆ", "ml": "എന്റെ നെല്ലിന്റെ ഇലകൾ മഞ്ഞയാകുന്നു"}

# ---------- manual selection always wins ----------
@pytest.mark.parametrize("sel", LANGS)
@pytest.mark.parametrize("typed", LANGS)
def test_selected_language_always_wins_and_mismatch_is_only_a_warning(sel, typed):
    r = resolve_language(sel, PADDY[typed], speech_detected="ta")
    assert r["language"] == sel and r["source"] == "selected"
    assert r["mismatch"] == (typed if typed not in ("en", sel) else None)
def test_wrong_whisper_guess_cannot_override_selection():
    r = resolve_language("te", "my paddy leaves are yellow", speech_detected="ta"); assert r["language"] == "te"
def test_auto_mode_still_follows_script_and_speech_tiebreak():
    assert resolve_language(None, PADDY["te"], "ta")["language"] == "te"          # script beats a wrong speech label
    assert resolve_language(None, "paddy leaves yellow", "te")["language"] == "te"  # Latin text: speech label breaks the tie
    assert resolve_language(None, "???")["language"] is None
def test_invalid_selection_is_ignored_as_auto():
    assert resolve_language("ur", PADDY["ta"])["language"] == "ta"

# ---------- silence / empty audio ----------
class _Boom:
    def transcribe(self, *a, **k): raise AssertionError("Whisper must not be called on silence")
def _setup(monkeypatch, audio, model=None):
    monkeypatch.setattr(speech, "get_model", lambda: model or _Boom()); monkeypatch.setattr(speech, "_decode", lambda p: audio)
@pytest.mark.parametrize("audio,reason", [(np.zeros(0, "float32"), "empty"), (np.zeros(16000, "float32"), "silence"), (np.full(16000, 0.001, "float32"), "silence"), (np.full(1000, 0.5, "float32"), "too_short")])
@pytest.mark.parametrize("lang", [None, "te", "ta", "en"])
def test_silence_and_empty_audio_give_friendly_result_without_running_whisper(monkeypatch, audio, reason, lang):
    _setup(monkeypatch, audio); r = speech.transcribe(b"x" * 2000, language=lang)
    assert r["text"] == "" and r["reason"] == reason and r["message"] and r["uncertain"] is True and r["selected_language"] == lang
def test_model_empty_sequence_error_becomes_no_speech(monkeypatch):      # the real error from the Docker logs, raised by a fake model
    def boom(*a, **k): raise ValueError("max() arg is an empty sequence")
    for lang in (None, "te"):
        _setup(monkeypatch, np.full(16000, 0.2, "float32"), types.SimpleNamespace(transcribe=boom))
        r = speech.transcribe(b"x" * 2000, language=lang); assert r["text"] == "" and r["reason"] == "no_speech" and r["message"]
def test_other_value_errors_are_not_swallowed(monkeypatch):
    def boom(*a, **k): raise ValueError("something else")
    _setup(monkeypatch, np.full(16000, 0.2, "float32"), types.SimpleNamespace(transcribe=boom))
    with pytest.raises(ValueError): speech.transcribe(b"x" * 2000)
def test_forced_language_reports_selected_and_no_detection(monkeypatch):
    info = types.SimpleNamespace(language="ta", language_probability=0.9, all_language_probs=[("ta", 0.9), ("te", 0.1)])
    m = types.SimpleNamespace(transcribe=lambda *a, **k: ([types.SimpleNamespace(text=PADDY["te"])], info)); _setup(monkeypatch, np.full(16000, 0.2, "float32"), m)
    r = speech.transcribe(b"x" * 2000, language="te")
    assert r["language"] == "te" and r["selected_language"] == "te" and r["detected_language"] is None and r["forced"] and r["text"] == PADDY["te"]
def test_auto_reports_detected_language(monkeypatch):
    info = types.SimpleNamespace(language="te", language_probability=0.95, all_language_probs=[("te", 0.95), ("ta", 0.02), ("hi", 0.01), ("kn", 0.01), ("ml", 0.005), ("en", 0.005)])
    m = types.SimpleNamespace(transcribe=lambda *a, **k: ([types.SimpleNamespace(text=PADDY["te"])], info)); _setup(monkeypatch, np.full(16000, 0.2, "float32"), m)
    r = speech.transcribe(b"x" * 2000); assert r["selected_language"] is None and r["detected_language"] == "te" and r["language"] == "te" and not r["uncertain"]

# ---------- Romanised crop and symptom names ----------
KANNADA = "Nanna bhattada elegalu haladi bannakke tiruguttive. Idakke kaaranavenu?"
def test_kannada_romanised_paddy_question_is_understood():
    assert find_key(KANNADA, kb.CROPS) == "paddy" and find_key(KANNADA, kb.SYMPTOMS) == "yellow" and has(KANNADA, kb.WHY)
@pytest.mark.parametrize("text,crop", [("bhattada elegalu", "paddy"), ("naa vari aakulu pasupu", "paddy"), ("dhaan ke patte peele", "paddy"), ("nellu ilai manjal", "paddy"),
    ("gehun mein peela rust", "wheat"), ("kapas mein keeda", "cotton"), ("hatti ge keeta", "cotton"), ("tamatar ke patte", "tomato"), ("thakkali ilai", "tomato"), ("mirchi mein dhabbe", "chilli"), ("aloo ke patte", "potato"), ("ulli ge", "onion")])
def test_romanised_crop_names(text, crop): assert find_key(text, kb.CROPS) == crop
@pytest.mark.parametrize("text", ["thank you, dhanyavad", "various problems", "we have many varieties", "the price of seed", "I am not sure what happened", "patience please"])
def test_romanised_aliases_do_not_fire_inside_unrelated_words(text): assert find_key(text, kb.CROPS) is None
def test_exact_word_marker_returns_clean_alias():
    assert match("dhan ke patte", ["dhan$"]) == "dhan" and match("dhanyavad", ["dhan$"]) is None
def test_native_script_aliases_still_work_for_all_six():
    for l, t in PADDY.items(): assert find_key(t, kb.CROPS) == "paddy" and find_key(t, kb.SYMPTOMS) == "yellow", l
def test_kannada_romanised_question_reaches_retrieval_and_gets_kannada_guidance():
    out = engine.respond_full([], KANNADA, "kn", 0)
    assert out["evidence"] and out["mode"] in ("fallback", "guide") and out["fallback_reason"] == "no_api_key" and detect_text(out["reply"])[0] == "kn"
def test_romanised_kannada_with_llm_configured_would_call_the_llm(monkeypatch):     # MOCK LLM: proves the crop gate no longer blocks the LLM path
    from app import llm
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real"); seen = {}
    monkeypatch.setattr(llm, "complete", lambda msgs: seen.setdefault("m", msgs) and "ಭತ್ತದ ಎಲೆಗಳು ಹಳದಿಯಾಗಲು ಪೋಷಕಾಂಶಗಳ ಕೊರತೆ ಕಾರಣವಾಗಬಹುದು. ಸ್ಥಳೀಯ ಕೃಷಿ ಅಧಿಕಾರಿಯನ್ನು ಸಂಪರ್ಕಿಸಿ.")
    out = engine.respond_full([], KANNADA, "kn", 0); assert out["mode"] == "llm" and "kn" in seen["m"][0]["content"]
