"""REAL logic, no mocks unless marked: the structured crop reference (53 crops), crop identification in six languages, retrieval for real farmer questions,
agricultural safety of every record, the conversation closing, and the speech-path changes that can be tested without model weights.
What this file can NOT show: that the agronomy text is correct (it is general reference text, not source-verified) or that any model is fast."""
import os, re, threading, time
os.environ["KNOWLEDGE_DIR"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge"); os.environ.pop("GROQ_API_KEY", None)
import pytest
from app import closing, cropkb, engine, kb, retrieval, safety, speech, tts

REQUESTED = {   # the crop list from the product brief, by category
 "cereals": ["paddy", "wheat", "maize", "sorghum", "pearl_millet", "finger_millet", "barley", "small_millets"],
 "pulses": ["chickpea", "pigeon_pea", "lentil", "mungbean", "urad", "peas", "cowpea"],
 "oilseeds": ["groundnut", "mustard", "soybean", "sunflower", "sesame", "safflower"],
 "cash": ["cotton", "sugarcane", "jute", "tea"],
 "plantation": ["coconut", "arecanut", "coffee", "rubber", "pepper", "cardamom", "turmeric", "ginger", "chilli"],
 "fruits": ["mango", "banana", "citrus", "guava", "grapes", "apple", "papaya", "pineapple", "pomegranate", "watermelon"],
 "vegetables": ["tomato", "potato", "onion", "brinjal", "cabbage", "cauliflower", "okra", "gourds", "leafy_vegetables"]}
CORE = ("regions", "climate", "soil", "season", "seed", "planting", "stages", "water", "nutrient", "weeds", "ipm", "weather", "harvest", "postharvest", "lowyield", "sustainable")

@pytest.fixture(scope="module", autouse=True)
def _kb(): cropkb.reload(); retrieval.reload(); yield

class TestCoverage:
    def test_every_requested_crop_exists_in_its_category(self):
        crops = cropkb.crops(); assert len(crops) == 53 and cropkb.stats()["problems"] == []
        for cat, keys in REQUESTED.items():
            for k in keys: assert k in crops and crops[k].category == cat, k
    def test_every_crop_has_the_core_topics_pests_and_diseases(self):
        for k in cropkb.crops():
            topics = {r.topic for r in cropkb.records(k)}
            assert not [t for t in CORE if t not in topics], k
            assert "pest" in topics and "disease" in topics, k
            assert cropkb.crops()[k].scientific and cropkb.crops()[k].authority, k
    def test_crop_specific_topics_from_the_brief(self):
        want = {"paddy": ["Nursery management", "Direct seeding"], "cotton": ["Boll development", "Shedding", "Pink bollworm", "Whitefly"], "sugarcane": ["Planting methods", "Ratoon management", "Maturity"],
                "groundnut": ["Pegging and pod development"], "mango": ["Flowering", "Fruit setting", "Fruit drop"], "tomato": ["Nursery management", "Blossom end rot", "Fruit cracking"], "chilli": ["Nursery management", "Leaf curl", "Flower and fruit drop"]}
        for k, names in want.items():
            have = " | ".join(r.name + " " + r.text[:60] for r in cropkb.records(k))
            for n in names: assert n.lower() in have.lower(), (k, n)
    def test_names_in_all_six_languages(self):
        missing = {k: [l for l in cropkb.LANGS if not c.names.get(l)] for k, c in cropkb.crops().items()}
        assert {k: v for k, v in missing.items() if v} == {"safflower": ["ml"]}       # one honest gap: no Malayalam name was known with confidence, so none was invented
    def test_records_are_never_presented_as_verified_sources(self):
        for r in cropkb.records(): assert r.verified is False and r.url == "" and "not source-verified" in r.source and r.evidence_note

class TestAgriculturalSafety:
    CHEM = re.compile(r"\b(imidacloprid|chlorpyrifos|mancozeb|carbendazim|monocrotophos|profenofos|emamectin|thiamethoxam|acephate|glyphosate|paraquat|2,4-d|endosulfan|cypermethrin|"
                      r"chlorantraniliprole|hexaconazole|propiconazole|tricyclazole|copper oxychloride|bordeaux|quinalphos|dimethoate|fipronil|spinosad|atrazine|pendimethalin)\b", re.I)
    def test_no_record_contains_a_dose_or_amount(self):
        bad = [(r.id, m.group(0)) for r in cropkb.records() for m in [safety.DOSE.search(r.text) or safety.PCT_DOSE.search(r.text) or safety.DOSE_WORDS.search(r.text) or safety.DOSE_SPOON.search(r.text)] if m]
        assert bad == []
    def test_no_record_names_a_pesticide_active_ingredient_or_gives_a_link(self):
        assert [(r.id, m.group(0)) for r in cropkb.records() for m in [self.CHEM.search(r.text)] if m] == []
        assert not [r.id for r in cropkb.records() if re.search(r"https?://|www\.", r.text)]
    def test_ingested_source_documents_have_no_doses_either(self):
        for d in retrieval._state["docs"]:
            if d.verified: assert not safety.DOSE.search(d.passage("en")) and not safety.PCT_DOSE.search(d.passage("en")), d.id
    def test_percent_of_a_field_is_allowed_but_percent_of_a_spray_is_blocked(self):
        for ok in ["Harvest when about 80% of the pods have turned brown.", "If more than 30 percent of the field is affected, call the KVK."]: assert safety.validate(ok, "en")[0], ok
        for bad in ["use 5% spray", "a 1 % solution of it", "spray 0.5% neem oil", "2 percent urea", "imidacloprid 70% WS", "5% NSKE", "Apply 50 kg per acre", "2 ml/l"]: assert not safety.validate(bad, "en")[0], bad

class TestCropIdentification:
    def test_every_alias_of_every_crop_identifies_that_crop(self):      # no collisions between 53 crops x 6 languages + Romanised spellings
        bad = [(k, a, cropkb.identify(a.rstrip("$"))) for k, c in cropkb.crops().items() for names in list(c.names.values()) + [c.roman] for a in names if cropkb.identify(a.rstrip("$"))[:1] != [k]]
        assert bad == []
    @pytest.mark.parametrize("text,crop", [
        ("மக்காச்சோளத்தில் புழு", "maize"), ("சோளம் பயிரில் பூச்சி", "sorghum"), ("ಮೆಕ್ಕೆಜೋಳದಲ್ಲಿ ಹುಳು", "maize"), ("ಜೋಳದ ಬೆಳೆ", "sorghum"),
        ("मूंगफली में फली नहीं बन रही", "groundnut"), ("मूँग की पत्तियां पीली", "mungbean"), ("काली मिर्च की बेल सूख रही है", "pepper"), ("मिर्च के पत्ते मुड़ रहे हैं", "chilli"),
        ("ಕಡಲೆಕಾಯಿ ಬೆಳೆ", "groundnut"), ("ಕಡಲೆ ಬೆಳೆ ಒಣಗುತ್ತಿದೆ", "chickpea"), ("കുരുമുളക് വള്ളി വാടുന്നു", "pepper"), ("മുളക് ഇല ചുരുളുന്നു", "chilli"),
        ("వేరుశనగలో కాయలు రావడం లేదు", "groundnut"), ("శనగ పంట ఎండిపోతోంది", "chickpea"), ("నువ్వుల పంటలో వెర్రి తెగులు", "sesame"), ("green gram yellow mosaic", "mungbean"),
        ("pineapple sunburn", "pineapple"), ("tur dal crop flower drop", "pigeon_pea"), ("मेरे आम के पेड़ से फल गिर रहे हैं", "mango"), ("पत्ता गोभी में कीड़े", "cabbage"), ("फूल गोभी छोटी", "cauliflower")])
    def test_longest_name_wins_and_inflected_forms_match(self, text, crop): assert cropkb.identify(text)[:1] == [crop]
    @pytest.mark.parametrize("text", ["सूचना चाहिए", "आम तौर पर ऐसा होता है", "నువ్వు ఎలా ఉన్నావు", "ನನ್ನ ಹೆಸರು ರವಿ", "my teaspoon", "orange powder on the leaves", "apply lime to the soil",
                                      "what is the price", "thank you very much", "எனக்கு தெரியவில்லை", "I can see pests", "ఈ రోజు వర్షం పడింది"])
    def test_everyday_words_are_not_mistaken_for_crops(self, text): assert cropkb.identify(text) == []       # 'आम' = common, 'నువ్వు' = you, 'ಹೆಸರು' = name, 'orange' = a colour

class TestFarmerQuestions:
    """The example questions from the brief (and the same need in other languages): the right KIND of record must come back, with more than one candidate cause."""
    CASES = [("My paddy leaves are turning yellow. What could be wrong?", "paddy", "deficiency", "Nitrogen"), ("Why are my cotton flowers falling?", "cotton", "disorder", "Shedding"),
             ("My chilli plants have curled leaves.", "chilli", "disorder", "Leaf curl"), ("My mango tree is flowering but fruits are falling.", "mango", "disorder", "Fruit drop"),
             ("Why is my groundnut crop not developing pods?", "groundnut", "deficiency", "Calcium"), ("How do I manage pests in my tomato crop?", "tomato", "pest", "Fruit borer"),
             ("నా వరి ఆకులు పసుపు రంగులోకి మారుతున్నాయి", "paddy", "deficiency", "Nitrogen"), ("मेरे कपास के फूल झड़ रहे हैं", "cotton", "disorder", "Shedding"),
             ("மாமரம் பூக்கிறது ஆனால் காய் உதிர்கிறது", "mango", "disorder", "Fruit drop"), ("ಮೆಣಸಿನಕಾಯಿ ಎಲೆ ಮುದುಡುತ್ತಿದೆ", "chilli", "disorder", "Leaf curl"),
             ("തക്കാളിയിൽ കീടങ്ങളെ എങ്ങനെ നിയന്ത്രിക്കാം", "tomato", "pest", ""), ("when to sow ragi", "finger_millet", "season", ""), ("how to store onion after harvest", "onion", "postharvest", ""),
             ("sugarcane ratoon management", "sugarcane", "special", "Ratoon"), ("banana leaves yellow at the edges", "banana", "deficiency", "Potassium"), ("irrigation for wheat", "wheat", "water", "")]
    @pytest.mark.parametrize("q,crop,topic,name", CASES)
    def test_top_result_is_the_right_crop_and_topic(self, q, crop, topic, name):
        hits = cropkb.search(q, k=4); assert hits and all(h["doc"].crop == crop for h in hits)
        top = [h["doc"] for h in hits[:2]]; assert any(d.topic == topic and name.lower() in d.name.lower() for d in top), [(d.topic, d.name) for d in top]
    def test_a_symptom_returns_several_candidate_causes_not_one_diagnosis(self):
        for q in ["My paddy leaves are turning yellow", "My chilli plants have curled leaves", "Why are my cotton flowers falling?"]:
            assert len({h["doc"].name for h in cropkb.search(q, k=4)}) >= 3
    def test_unknown_crop_gets_no_crop_specific_records_and_the_offline_guide_asks(self):
        assert cropkb.identify("my dragon fruit plant is yellow") == []
        reply, _ = engine.respond(["my dragon fruit plant is yellow"], "en", 0); assert reply in set(kb.UI["ask_crop"].values())
    def test_offline_answer_is_labelled_general_and_refers_to_the_kvk(self):
        reply, asked = engine.respond(["ಕಡಲೆಕಾಯಿ ಬೆಳೆಯಲ್ಲಿ ಕಾಯಿ ಆಗುತ್ತಿಲ್ಲ"], "kn", 0)
        assert asked == 1 and "KVK" in reply and not safety.DOSE.search(reply) and ("ಸಾಮಾನ್ಯ ಮಾರ್ಗದರ್ಶನ" in reply or "TNAU" in reply)
    def test_semantic_search_puts_source_backed_documents_before_general_records(self):
        hits = retrieval.search_semantic("chilli leaf curl upward thrips mites", "chilli")
        kinds = [bool(h["doc"].verified) for h in hits]; assert kinds[0] is True and kinds == sorted(kinds, reverse=True) and any(h.get("general") for h in hits)
    def test_retrieval_is_fast_enough_to_be_invisible(self):                 # generous bound for a slow CI machine; the measured median is ~1-2 ms (scripts/bench_kb.py)
        t = time.perf_counter()
        for q, *_ in self.CASES * 5: cropkb.search(q, k=4)
        assert (time.perf_counter() - t) / (len(self.CASES) * 5) < 0.05

class TestClosing:
    @pytest.mark.parametrize("lang", list(closing.SIGNATURE))
    def test_yes_gives_confirmation_and_the_signature_closing(self, lang):
        ctx = {}; ask = closing.step(ctx, {"en": "thank you", "hi": "धन्यवाद", "te": "ధన్యవాదాలు", "ta": "நன்றி", "kn": "ಧನ್ಯವಾದಗಳು", "ml": "നന്ദി"}[lang], lang, True)
        assert ask["state"] == "ask" and ask["reply"] == closing.ASK[lang] and ctx["closing"] == "ask"
        end = closing.step(ctx, closing.YES_WORD[lang], lang, True)
        assert end["state"] == "closed" and end["signature"] == closing.SIGNATURE[lang] and end["reply"].endswith(closing.SIGNATURE[lang]) and end["speech_chunks"][-1] == closing.SIGNATURE[lang]
    @pytest.mark.parametrize("lang", list(closing.SIGNATURE))
    def test_no_continues_helping_and_never_speaks_the_signature(self, lang):
        ctx = {"closing": "ask"}; r = closing.step(ctx, closing.NO_WORD[lang], lang, True)
        assert r["state"] == "continue" and r["reply"] == closing.CONTINUE[lang] and closing.SIGNATURE[lang] not in r["reply"] and "closing" not in ctx
    def test_signature_texts_are_exactly_the_owner_supplied_ones(self):
        assert closing.SIGNATURE == {"en": "Annadaatha Sukheebhava 🙏", "hi": "अन्नदाता सुखीभव 🙏", "te": "అన్నదాత సుఖీభవ 🙏", "ta": "அன்னதாதா சுகீபவ 🙏", "kn": "ಅನ್ನದಾತ ಸುಖೀಭವ 🙏", "ml": "അന്നദാതാ സുഖീഭവ 🙏"}
    def test_uncertain_answer_is_clarified_once_then_handed_to_the_normal_pipeline(self):
        ctx = {"closing": "ask"}; r = closing.step(ctx, "hmm", "en", True); assert r["state"] == "clarify" and ctx["closing"] == "clarify"
        assert closing.step(ctx, "hmm", "en", True) is None and "closing" not in ctx
    def test_a_new_question_is_never_swallowed_by_the_closing(self):
        for q in ["what about the fertilizer for my cotton?", "మరి పత్తికి ఎరువు ఎప్పుడు వేయాలి", "my tomato leaves are also curling and I do not know why"]:
            ctx = {"closing": "ask"}; assert closing.step(ctx, q, "en", True) is None and "closing" not in ctx
    def test_mixed_yes_and_no_is_treated_as_no(self): assert closing.classify("yes but I still do not understand") == "no" and closing.classify("समझ नहीं आया") == "no" and closing.classify("అర్థం కాలేదు") == "no"
    def test_no_closing_question_before_any_answer_or_on_a_thanks_with_a_question(self):
        assert closing.step({}, "thank you", "en", False) is None and closing.step({}, "thanks, but what about water?", "en", True) is None
    def test_llm_detected_wrap_up_adds_the_question(self):
        ctx, out = {}, {"reply": "Happy to help.", "mode": "llm", "analysis": {"intent": "greeting_or_thanks"}}
        closing.after_answer(ctx, out, "chala santosham anna", "te", True); assert out["reply"].endswith(closing.ASK["te"]) and ctx["closing"] == "ask"
        ctx, out = {}, {"reply": "Namaste!", "mode": "llm", "analysis": {"intent": "greeting_or_thanks"}}
        closing.after_answer(ctx, out, "namaste", "te", True); assert "closing" not in ctx                      # a greeting is not a goodbye

class TestSpeechPath:
    def test_quiet_recording_is_lifted_and_loud_one_left_alone(self):      # [REAL] numpy only
        np = pytest.importorskip("numpy"); t = np.arange(16000, dtype="float32") / 16000
        quiet = (0.03 * np.sin(2 * np.pi * 220 * t) + 0.01).astype("float32"); out, info = speech.preprocess(quiet)
        assert info["gain"] > 1 and info["gain"] <= speech.NORM_MAX_GAIN and abs(float(out.mean())) < 1e-3 and 0.3 < float(abs(out).max()) <= speech.NORM_TARGET + 0.01 and out.dtype == np.float32
        loud = (0.6 * np.sin(2 * np.pi * 220 * t)).astype("float32"); out, info = speech.preprocess(loud); assert info["gain"] == 1.0
    def test_decode_options_cap_the_temperature_ladder(self):
        kw = speech._decode_options("te", None); assert kw["without_timestamps"] is True and len(kw["temperature"]) <= 3 and kw["temperature"][0] == 0.0 and "hotwords" not in kw
    def test_hotwords_come_from_the_crop_registry_in_the_selected_language(self, monkeypatch):
        monkeypatch.setattr(speech, "HOTWORDS", True); speech._hot_cache.clear(); hw = speech.hotwords("te"); assert "వరి" in hw and "పత్తి" in hw and len(hw) <= 400
        assert speech._decode_options("te", None)["hotwords"] == hw and "hotwords" not in speech._decode_options("te", "a prompt")
    def test_older_whisper_without_the_new_arguments_still_works(self, monkeypatch):        # [MOCK]
        class Seg: text = "hello"; avg_logprob = -0.2; no_speech_prob = 0.1
        class Old:
            def transcribe(self, audio, language=None, task=None, vad_filter=True, beam_size=5, condition_on_previous_text=False, initial_prompt=None): return iter([Seg()]), object()
        assert speech._run(Old(), object(), "en")[0] == "hello"

class TestTtsOverhead:
    def test_health_is_asked_once_not_three_times_per_chunk(self, monkeypatch):               # [MOCK] fake IndicF5 transport
        calls = {"health": 0, "synth": 0}; import io, struct, wave
        b = io.BytesIO(); w = wave.open(b, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(struct.pack("<h", 9000) * 12000); w.close(); WAV = b.getvalue()
        def remote(method="GET", payload=None, timeout=3):
            if method == "POST": calls["synth"] += 1; return WAV
            calls["health"] += 1; return {"ok": True, "model_loaded": True, "languages": {l: {"available": True} for l in tts.INDIC}}
        monkeypatch.setattr(tts, "ENGINE", "indicf5_local"); monkeypatch.setattr(tts, "_indicf5_remote", remote); tts._cache.clear()
        for i in range(5): tts.synthesize_ex(f"వాక్యం {i}", "te")
        assert calls["synth"] == 5 and calls["health"] == 1
    def test_a_slow_health_probe_during_our_own_synthesis_is_not_an_outage(self, monkeypatch):  # [MOCK]
        state = {"fail": False}
        def remote(method="GET", payload=None, timeout=3):
            if state["fail"]: raise TimeoutError()
            return {"ok": True, "model_loaded": True, "languages": {"te": {"available": True}}}
        monkeypatch.setattr(tts, "_indicf5_remote", remote); assert tts._indicf5_health(fresh=True)["ok"]
        state["fail"] = True; monkeypatch.setattr(tts, "_remote_busy", 1); assert tts._indicf5_health(fresh=True)["ok"]           # busy synthesising for us: keep the last good answer
        monkeypatch.setattr(tts, "_remote_busy", 0); assert tts._indicf5_health(fresh=True)["ok"] is False                        # idle and unreachable: really down
    def test_fixed_phrases_are_prewarmed_per_language(self, monkeypatch):                      # [MOCK]
        said = []; monkeypatch.setattr(tts, "availability", lambda: {l: {"available": l in ("te", "hi")} for l in tts.SIX}); monkeypatch.setattr(tts, "synthesize", lambda text, lang, warm=False: said.append((lang, text, warm)) or b"")
        r = tts.prewarm_static(); assert r == {"done": 10, "failed": 0, "yielded": False} and ("te", closing.SIGNATURE["te"], True) in said and all(l in ("te", "hi") for l, _, _ in said)

class TestSpokenClosing:
    """The farmer SAYS yes / no. [REAL] logic on transcripts as a recogniser writes them; the recogniser itself is not exercised here."""
    SPOKEN = {"en": ("Yes.", "No."), "hi": ("हाँ जी।", "नहीं।"), "te": ("అవునండి.", "లేదండి"), "ta": ("ஆமாம்.", "இல்லை."), "kn": ("ಹೌದು.", "ಇಲ್ಲ"), "ml": ("അതേ.", "ഇല്ല.")}
    @pytest.mark.parametrize("lang", list(SPOKEN))
    def test_full_spoken_sequence_in_each_language(self, lang):
        yes, no = self.SPOKEN[lang]
        r = closing.apply_to_transcript({"text": no, "uncertain": True, "uncertain_reasons": ["low_transcript_confidence"], "transcript_confidence": 0.1, "reason": None})
        assert r["closing_answer"] == "no" and r["uncertain"] is False                                       # NO is always taken: it only means "keep helping"
        ctx = {"closing": "ask"}; out = closing.step(ctx, r["text"], lang, True); assert out["state"] == "continue" and closing.SIGNATURE[lang] not in out["reply"]
        r = closing.apply_to_transcript({"text": yes, "uncertain": True, "uncertain_reasons": ["low_transcript_confidence"], "transcript_confidence": 0.33, "reason": None})
        assert r["closing_answer"] == "yes" and r["uncertain"] is False
        ctx = {"closing": "ask"}; out = closing.step(ctx, r["text"], lang, True); assert out["state"] == "closed" and out["reply"].endswith(closing.SIGNATURE[lang])
    def test_a_mumbled_yes_still_goes_to_the_review_box(self):
        r = closing.apply_to_transcript({"text": "Yes.", "uncertain": True, "uncertain_reasons": ["low_transcript_confidence"], "transcript_confidence": 0.1, "reason": None})
        assert r["closing_answer"] == "yes" and r["uncertain"] is True and r["closing_answer_accepted"] is False
    def test_ambiguous_speech_is_clarified_not_accepted(self):
        r = closing.apply_to_transcript({"text": "hmm", "uncertain": False, "transcript_confidence": 0.8, "reason": None}); assert r["closing_answer"] is None
        ctx = {"closing": "ask"}; assert closing.step(ctx, "hmm", "en", True)["state"] == "clarify"
    def test_a_spoken_farming_question_is_not_swallowed(self):
        for q in ["yes but my cotton leaves are turning red now", "అవును కానీ నా పత్తి ఆకులు ఎర్రగా అవుతున్నాయి", "no what about irrigation for wheat?"]:
            r = closing.apply_to_transcript({"text": q, "uncertain": True, "uncertain_reasons": ["x"], "transcript_confidence": 0.2, "reason": None})
            assert r["closing_answer"] is None and r["uncertain"] is True                                    # long speech keeps the normal review rules
            ctx = {"closing": "ask"}; out = closing.step(ctx, q, "en", True); assert out is None or out["state"] != "closed"
    def test_rejected_or_empty_transcripts_are_never_an_answer(self):
        r = closing.apply_to_transcript({"text": "", "uncertain": True, "reason": "no_speech"}); assert r["closing_answer"] is None and r["uncertain"] is True
    def test_stt_hint_is_off_by_default(self): assert closing.USE_HINT is False and closing.HINT["te"] == "అవును. కాదు."
