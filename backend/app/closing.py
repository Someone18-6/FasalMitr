"""Conversation closing (typed, tapped or SPOKEN answers all take the same path). At a natural end of the conversation Annadaatha asks whether the question was answered, and only on a clear YES speaks the signature closing.

Deterministic on purpose (no LLM call): it must work offline, cost no latency, and never 'assume satisfaction'. Flow, kept in the per-conversation context under "closing":
  farmer wraps up ("thanks", "that's all", ...) after at least one answer  ->  ASK   (state "ask")
  state ask + YES      ->  CONFIRM + SIGNATURE (state "closed")
  state ask + NO       ->  ask what is still unclear, keep helping (state cleared)
  state ask + unclear  ->  one clarifying yes/no question (state "clarify"); a second unclear answer goes to the normal pipeline
  state ask + a real farming question -> state cleared, answered normally
Word lists are AI-written and NOT reviewed by native speakers: extend them from real conversations."""
import os, re

SIGNATURE = {"en": "Annadaatha Sukheebhava 🙏", "hi": "अन्नदाता सुखीभव 🙏", "te": "అన్నదాత సుఖీభవ 🙏", "ta": "அன்னதாதா சுகீபவ 🙏", "kn": "ಅನ್ನದಾತ ಸುಖೀಭವ 🙏", "ml": "അന്നദാതാ സുഖീഭവ 🙏", "pa": "ਅੰਨਦਾਤਾ ਸੁਖੀਭਵ 🙏"}
ASK = {"en": "Did I answer your question?", "hi": "क्या आपके सवाल का जवाब मिल गया?", "te": "మీ ప్రశ్నకు సమాధానం దొరికిందా?",
       "ta": "உங்கள் கேள்விக்கு பதில் கிடைத்ததா?", "kn": "ನಿಮ್ಮ ಪ್ರಶ್ನೆಗೆ ಉತ್ತರ ಸಿಕ್ಕಿತೇ?", "ml": "നിങ്ങളുടെ ചോദ്യത്തിന് ഉത്തരം കിട്ടിയോ?",
       "pa": "ਕੀ ਤੁਹਾਡੇ ਸਵਾਲ ਦਾ ਜਵਾਬ ਮਿਲ ਗਿਆ?"}
CONFIRM = {"en": "I am glad I could help.", "hi": "मुझे खुशी है कि मैं आपकी मदद कर सका।", "te": "మీకు సహాయం చేయగలిగినందుకు సంతోషంగా ఉంది.",
           "ta": "உங்களுக்கு உதவ முடிந்ததில் மகிழ்ச்சி.", "kn": "ನಿಮಗೆ ಸಹಾಯ ಮಾಡಲು ಸಾಧ್ಯವಾಗಿದ್ದಕ್ಕೆ ಸಂತೋಷ.", "ml": "നിങ്ങളെ സഹായിക്കാൻ കഴിഞ്ഞതിൽ സന്തോഷം.",
           "pa": "ਮੈਨੂੰ ਖੁਸ਼ੀ ਹੈ ਕਿ ਮੈਂ ਤੁਹਾਡੀ ਮਦਦ ਕਰ ਸਕਿਆ।"}
CONTINUE = {"en": "All right, let us continue. Which part is still not clear? Tell me and I will explain it again simply.",
            "hi": "ठीक है, आगे बात करते हैं। कौन सी बात अभी साफ़ नहीं है? बताइए, मैं फिर से आसान शब्दों में समझाऊँगा।",
            "te": "సరే, కొనసాగిద్దాం. ఏ విషయం ఇంకా స్పష్టంగా లేదు? చెప్పండి, మళ్లీ సులభంగా వివరిస్తాను.",
            "ta": "சரி, தொடரலாம். எந்தப் பகுதி இன்னும் தெளிவாக இல்லை? சொல்லுங்கள், மீண்டும் எளிமையாக விளக்குகிறேன்.",
            "kn": "ಸರಿ, ಮುಂದುವರಿಸೋಣ. ಯಾವ ವಿಷಯ ಇನ್ನೂ ಸ್ಪಷ್ಟವಾಗಿಲ್ಲ? ಹೇಳಿ, ಮತ್ತೆ ಸರಳವಾಗಿ ವಿವರಿಸುತ್ತೇನೆ.",
            "ml": "ശരി, തുടരാം. ഏത് കാര്യമാണ് ഇനിയും വ്യക്തമല്ലാത്തത്? പറയൂ, വീണ്ടും ലളിതമായി വിശദീകരിക്കാം.",
            "pa": "ਠੀਕ ਹੈ, ਅੱਗੇ ਗੱਲ ਕਰਦੇ ਹਾਂ। ਕਿਹੜੀ ਗੱਲ ਅਜੇ ਸਾਫ਼ ਨਹੀਂ ਹੈ? ਦੱਸੋ, ਮੈਂ ਫਿਰ ਤੋਂ ਸੌਖੇ ਸ਼ਬਦਾਂ ਵਿੱਚ ਸਮਝਾਵਾਂਗਾ।"}
CLARIFY = {"en": "I want to be sure. Please say yes if your question was answered, or no if you still need help.",
           "hi": "मैं पक्का करना चाहता हूँ। अगर जवाब मिल गया तो हाँ कहिए, और मदद चाहिए तो नहीं कहिए।",
           "te": "నేను నిర్ధారించుకోవాలనుకుంటున్నాను. సమాధానం దొరికితే అవును అనండి, ఇంకా సహాయం కావాలంటే కాదు అనండి.",
           "ta": "உறுதி செய்ய விரும்புகிறேன். பதில் கிடைத்திருந்தால் ஆம் என்றும், இன்னும் உதவி வேண்டுமானால் இல்லை என்றும் சொல்லுங்கள்.",
           "kn": "ನಾನು ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಬೇಕು. ಉತ್ತರ ಸಿಕ್ಕಿದ್ದರೆ ಹೌದು ಎನ್ನಿ, ಇನ್ನೂ ಸಹಾಯ ಬೇಕಿದ್ದರೆ ಇಲ್ಲ ಎನ್ನಿ.",
           "ml": "ഉറപ്പാക്കാൻ ആഗ്രഹിക്കുന്നു. ഉത്തരം കിട്ടിയെങ്കിൽ അതെ എന്നും, ഇനിയും സഹായം വേണമെങ്കിൽ ഇല്ല എന്നും പറയൂ.",
           "pa": "ਮੈਂ ਪੱਕਾ ਕਰਨਾ ਚਾਹੁੰਦਾ ਹਾਂ। ਜੇ ਜਵਾਬ ਮਿਲ ਗਿਆ ਤਾਂ ਹਾਂ ਕਹੋ, ਅਤੇ ਜੇ ਹੋਰ ਮਦਦ ਚਾਹੀਦੀ ਹੈ ਤਾਂ ਨਹੀਂ ਕਹੋ।"}
# What the Yes / No buttons send (so a tap and a spoken answer take the same path).
YES_WORD = {"en": "Yes", "hi": "हाँ", "te": "అవును", "ta": "ஆம்", "kn": "ಹೌದು", "ml": "അതെ", "pa": "ਹਾਂ"}
NO_WORD = {"en": "No", "hi": "नहीं", "te": "కాదు", "ta": "இல்லை", "kn": "ಇಲ್ಲ", "ml": "ഇല്ല", "pa": "ਨਹੀਂ"}

# A leading '~' = may be glued to another word (negative verb endings: కాలేదు, புரியவில்லை, ಗೊತ್ತಾಗಲಿಲ್ಲ). Otherwise the token must stand alone.
_DONE = ["nothing else", "no more question", "no other question", "no further question", "no problem", "no doubt", "that's all", "that is all", "thats all",
         "और कुछ नहीं", "कोई सवाल नहीं", "कोई दिक्कत नहीं", "बस इतना",
         "ఇంకేమీ లేదు", "వేరే ఏమీ లేదు", "ఇంకేం లేదు", "ఏమీ లేదు", "ఏం లేదు", "ఇంకేమీ వద్దు",
         "வேறு எதுவும் இல்லை", "வேறு ஒன்றும் இல்லை", "வேறொന്നുമில்லை",
         "ಬೇರೆ ಏನೂ ಇಲ್ಲ", "ಇನ್ನೇನೂ ಇಲ್ಲ", "വേറെ ഒന്നുമില്ല", "വേറൊന്നുമില്ല",
         "ਹੋਰ ਕੁਝ ਨਹੀਂ", "ਕੋਈ ਸਵਾਲ ਨਹੀਂ", "ਬਸ ਇੰਨਾ ਹੀ",
         "aur kuch nahi", "inkem ledu", "emi ledu", "em ledu", "vere edhuvum illai", "bere enu illa", "hor kujh nahi", "bas inna hi"]
_YES = ["yes", "yeah", "yep", "yup", "ok", "okay", "sure", "got it", "understood", "clear", "it did", "answered", "correct", "right", "fine", "done",
        "हाँ", "हां", "जी", "ठीक है", "ठीक", "समझ गया", "समझ गई", "समझ आ गया", "मिल गया", "हो गया", "haan", "han", "ha", "ji", "theek hai", "thik hai", "samajh gaya", "mil gaya",
        "అవును", "సరే", "అర్థమైంది", "అర్థం అయింది", "దొరికింది", "అయింది", "avunu", "sare", "ardhamaindi", "arthamaindi", "dorikindi",
        "ஆம்", "ஆமாம்", "ஆமா", "சரி", "புரிந்தது", "கிடைத்தது", "aam", "aama", "aamam", "amam", "sari", "purinjathu", "purinjidhu", "kidaithathu",
        "ಹೌದು", "ಸರಿ", "ಅರ್ಥವಾಯಿತು", "ಅರ್ಥ ಆಯ್ತು", "ಆಯ್ತು", "ಗೊತ್ತಾಯಿತು", "ಸಿಕ್ಕಿತು", "houdu", "haudu", "aaytu", "gottaytu",
        "അതെ", "ഉവ്വ്", "ശരി", "മനസ്സിലായി", "കിട്ടി", "athe", "sheri", "shari", "manassilayi", "kitti",
        "ਹਾਂ", "ਹਾਂਜੀ", "ਹਾਂ ਜੀ", "ਜੀ", "ਠੀਕ ਹੈ", "ਠੀਕ", "ਸਮਝ ਗਿਆ", "ਸਮਝ ਗਈ", "ਮਿਲ ਗਿਆ", "ਹੋ ਗਿਆ", "hanji", "haan ji",
        # spoken variants a speech recogniser commonly writes
        "yea", "yes please", "हाँ जी", "जी हाँ", "हा", "बिल्कुल", "ఔను", "అవునండి", "అవునండీ", "అవునూ", "ஆமாங்க", "ஆமாம்ங்க", "ಹೌದ್ರಿ", "ಹೂಂ", "ಹೌದು ಸರ್", "അതേ", "ഉവ്വ", "ഉണ്ട്"]
_NO = ["no", "nope", "not", "didn't", "didnt", "don't", "dont", "still", "confused", "unclear",
       "~नहीं", "~नही", "ना", "नहि", "अभी भी", "nahi", "nahin", "nai", "nahee",
       "~లేదు", "కాదు", "ఇంకా", "ledu", "kaadu", "kadu",
       "~இல்லை", "~வில்லை", "இன்னும்", "~புரியல", "illai", "illa", "puriyala", "puriyavillai",
       "~ಇಲ್ಲ", "~ಲಿಲ್ಲ", "ಇನ್ನೂ", "alla",
       "~ഇല്ല", "~യില്ല", "അല്ല", "ഇനിയും", "లేదండి", "కాదండి", "இல்லங்க", "இல்லைங்க", "ಇಲ್ರಿ", "ಇಲ್ಲಾ", "नहीं जी",
       "ਨਹੀਂ", "ਨਹੀਂ ਜੀ", "ਅਜੇ ਵੀ", "ਸਮਝ ਨਹੀਂ ਆਇਆ", "nahi ji"]
_WRAP = ["thank", "thanks", "thank you", "thankyou", "bye", "goodbye", "see you", "that's all", "that is all", "thats all", "nothing else", "i am done", "i'm done",
         "धन्यवाद", "शुक्रिया", "बस इतना", "अलविदा", "dhanyavad", "dhanyawad", "dhanyavaad", "shukriya",
         "ధన్యవాదాలు", "ధన్యవాదములు", "థాంక్స్", "కృతజ్ఞతలు", "అంతే", "ఇక చాలు", "ఏమీ లేదు", "ఏం లేదు", "ఇంకేమీ లేదు", "ఇంకేమీ వద్దు", "dhanyavadalu", "thanks andi", "emi ledu", "em ledu",
         "நன்றி", "அவ்வளவுதான்", "போதும்", "வேறொന്നുമில்லை", "nandri", "avvalavuthan", "podhum",
         "ಧನ್ಯವಾದ", "ಧನ್ಯವಾದಗಳು", "ಅಷ್ಟೇ", "ಸಾಕು", "ಇನ್ನೇನೂ ಇಲ್ಲ", "dhanyavada", "dhanyavadagalu", "ashte", "saaku",
         "നന്ദി", "അത്രയേ ഉള്ളൂ", "അത്ര മതി", "മതി", "വേറൊന്നുമില്ല", "nanni", "mathi",
         "ਧੰਨਵਾਦ", "ਸ਼ੁਕਰੀਆ", "ਬਸ ਇੰਨਾ ਹੀ", "ਅਲਵਿਦਾ", "dhanwad", "dhannwad"]
_GREET = ["hello", "hi", "hey", "namaste", "namaskar", "namaskaram", "vanakkam", "good morning", "good evening",
          "नमस्ते", "नमस्कार", "నమస్తే", "నమస్కారం", "வணக்கம்", "ನಮಸ್ಕಾರ", "നമസ്കാരം", "നമസ്തേ", "ਸਤ ਸ੍ਰੀ ਅਕਾਲ", "ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ", "sat sri akal"]
_IND = "ऀ-ൿ"

def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "").lower().replace("‌", "").replace("‍", "").replace("ँ", "ं").replace("़", "").replace("’", "'")).strip()

def _rx(words) -> re.Pattern:
    parts = []
    for w in sorted(words, key=len, reverse=True):
        glued = w.startswith("~"); w = _norm(w.lstrip("~"))
        if w.isascii(): parts.append(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])")
        elif glued: parts.append(re.escape(w))
        else: parts.append(f"(?<![{_IND}])" + re.escape(w) + f"(?![{_IND}])")
    return re.compile("|".join(parts))
_RX = {"done": _rx(_DONE), "yes": _rx(_YES), "no": _rx(_NO), "wrap": _rx(_WRAP), "greet": _rx(_GREET)}

def _farming(text: str) -> bool:
    """Does the message itself talk about a crop or a farm problem? Then it is a question, not an answer to 'did that help?'."""
    try:
        from . import cropkb
        return bool(cropkb.identify(text)) or len(cropkb.concepts(text)) > 0
    except Exception:
        return False

def classify(text: str) -> str:
    """'yes' | 'no' | 'unclear' | 'question'. Never guesses YES: a message with both yes- and no-words is 'no' (keep helping), and anything else is not 'yes'."""
    t = _norm(text); words = len(t.split())
    if not t: return "unclear"
    if _RX["done"].search(t) and not _farming(t): return "yes"           # "nothing else", "no problem": negative words, positive meaning
    has_no, has_yes = bool(_RX["no"].search(t)), bool(_RX["yes"].search(t))
    if "?" in t or (_farming(t) and not (words <= 3 and (has_yes or has_no))): return "question" if not has_no or "?" in t or words > 6 else "no"
    if has_no: return "no"
    if has_yes and words <= 8: return "yes"
    if _RX["wrap"].search(t) and words <= 6: return "yes"                # "thank you" in reply to "did I answer your question?"
    return "question" if words > 6 else "unclear"

def is_greeting(text: str) -> bool: return bool(_RX["greet"].search(_norm(text))) and len(_norm(text).split()) <= 4

def is_wrapup(text: str) -> bool:
    """The farmer is ending the conversation (thanks / bye / that's all), with no new question in the same message."""
    t = _norm(text)
    return bool(_RX["wrap"].search(t)) and "?" not in t and len(t.split()) <= 8 and not _farming(t)

# ---- spoken answers ------------------------------------------------------------------------------------------------------------------------------------
YES_MIN_CONF = float(os.getenv("CLOSING_YES_MIN_CONF", "0.25"))
USE_HINT = os.getenv("CLOSING_STT_HINT", "false").lower() == "true"
HINT = {l: f"{YES_WORD[l]}. {NO_WORD[l]}." for l in SIGNATURE}

def spoken_answer(text: str) -> str | None:
    """'yes' / 'no' for a short spoken reply, else None (longer speech is a sentence and goes through the normal path)."""
    t = _norm(text).strip(" .!?,।॥"); v = classify(t) if t and len(t.split()) <= 5 else None
    return v if v in ("yes", "no") else None

def apply_to_transcript(r: dict) -> dict:
    """Annotate a /api/transcribe result that was recorded while the closing question was open. Adds `closing_answer`; lifts the review requirement only as described above."""
    ans = spoken_answer(r.get("text") or ""); r["closing_answer"] = ans
    if not ans or r.get("reason"): return r
    conf = r.get("transcript_confidence")
    if ans == "no" or conf is None or conf >= YES_MIN_CONF:
        r["uncertain"] = False; r["uncertain_reasons"] = []; r["closing_answer_accepted"] = True
    else: r["closing_answer_accepted"] = False
    return r

def _out(reply: str, state: str, lang: str, chunks=None) -> dict:
    return {"reply": reply, "state": state, "speech_chunks": chunks or [reply], "signature": SIGNATURE[lang] if state == "closed" else None}

def step(ctx: dict, text: str, lang: str, answered: bool) -> dict | None:
    """Run BEFORE the answer pipeline. Returns the closing turn {reply, state, speech_chunks, signature}, or None when the message should be answered normally."""
    st = ctx.get("closing")
    if st in ("ask", "clarify"):
        v = classify(text)
        if v == "yes":
            ctx["closing"] = "closed"
            return _out(CONFIRM[lang] + "\n" + SIGNATURE[lang], "closed", lang, [f"{CONFIRM[lang]} {SIGNATURE[lang]}"])
        if v == "no":
            ctx.pop("closing", None); return _out(CONTINUE[lang], "continue", lang)
        if v == "unclear" and st == "ask":
            ctx["closing"] = "clarify"; return _out(CLARIFY[lang], "clarify", lang)
        ctx.pop("closing", None); return None
    if st == "closed": ctx.pop("closing", None)
    if answered and is_wrapup(text):
        ctx["closing"] = "ask"; return _out(ASK[lang], "ask", lang)
    return None

def after_answer(ctx: dict, out: dict, text: str, lang: str, answered: bool) -> None:
    """Run AFTER the answer pipeline: the LLM understood a wrap-up that the word lists missed (dialect, code-mixing) -> add the question to its reply."""
    intent = (out.get("analysis") or {}).get("intent")
    if answered and intent == "greeting_or_thanks" and not ctx.get("closing") and not is_greeting(text) and out.get("mode") == "llm":
        ctx["closing"] = "ask"; out["closing"] = "ask"
        if ASK[lang] not in out["reply"]: out["reply"] = out["reply"].rstrip() + "\n" + ASK[lang]