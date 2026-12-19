"""Script-based text language detection for the six supported languages."""
import unicodedata

RANGES = {"te": (0x0C00, 0x0C7F), "kn": (0x0C80, 0x0CFF), "ml": (0x0D00, 0x0D7F),
          "ta": (0x0B80, 0x0BFF), "hi": (0x0900, 0x097F)}
LANGUAGES = {"en": "English", "hi": "Hindi", "te": "Telugu", "ta": "Tamil",
             "kn": "Kannada", "ml": "Malayalam"}
SPEECH_TAGS = {"en": "en-IN", "hi": "hi-IN", "te": "te-IN", "ta": "ta-IN",
               "kn": "kn-IN", "ml": "ml-IN"}

def detect_text(text: str) -> tuple[str | None, float]:
    """Return (lang, confidence). Mixed text (Indic + English terms) follows the Indic script.
    Romanised Indian-language text cannot be told apart from English: treated as English."""
    counts = {k: 0 for k in RANGES}; latin = 0
    for ch in text:
        o = ord(ch)
        for k, (a, b) in RANGES.items():
            if a <= o <= b: counts[k] += 1
        if ch.isascii() and ch.isalpha(): latin += 1
    best = max(counts, key=counts.get)
    indic = counts[best]
    if indic == 0 and latin == 0: return None, 0.0
    if indic > 0: return best, indic / (indic + latin * 0.3)
    return "en", 0.8

# A letter is accepted only if it belongs to Latin or one of the five
# Indic scripts supported by this app. This is safer than maintaining a short
# blacklist: Sinhala, Hebrew, Greek, Myanmar, etc. must not slip through.
SUPPORTED = tuple(LANGUAGES)

def _is_latin_letter(ch: str) -> bool:
    return unicodedata.category(ch).startswith("L") and unicodedata.name(ch, "").startswith("LATIN ")

def _script_for_letter(ch: str) -> str | None:
    if not unicodedata.category(ch).startswith("L"):
        return None
    if _is_latin_letter(ch):
        return "en"
    codepoint = ord(ch)
    for lang, (start, end) in RANGES.items():
        if start <= codepoint <= end:
            return lang
    return "unsupported"

def has_foreign_script(text: str) -> bool:
    """True when text contains a letter outside Latin and our five Indic scripts."""
    return any(_script_for_letter(ch) == "unsupported" for ch in text)

def script_counts(text: str) -> dict:
    """Letters per script ('en' = Latin, 'unsupported' = anything else). Used for diagnostics: WHICH script did the recogniser write?"""
    out: dict = {}
    for ch in text:
        sc = _script_for_letter(ch)
        if sc: out[sc] = out.get(sc, 0) + 1
    return out

def script_ok(text: str, lang: str, strict: bool = False) -> bool:
    """Validate every letter's script.

    Latin words are allowed in an Indic transcript (e.g. crop names). Other
    scripts are rejected even if detect_text() does not know how to classify
    them. strict=True additionally requires at least one letter in `lang`'s
    own script; this is used by automatic detection before a forced re-decode.
    """
    if lang not in LANGUAGES or has_foreign_script(text):
        return False
    seen_target = False
    for ch in text:
        script = _script_for_letter(ch)
        if script is None or script == "en":
            continue
        if script != lang:
            return False
        seen_target = True
    if strict:
        return seen_target
    detected, _ = detect_text(text)
    return detected in (None, "en", lang)

def resolve_language(selected: str | None, text: str, speech_detected: str | None = None) -> dict:
    """ONE place that decides which language a chat turn uses.
- A manual selection ALWAYS wins. Detection (speech or script) can never change it; if typed text looks like another language it is only reported as `mismatch` so the UI can ask.
- Auto (selected is None): script evidence wins; Whisper's spoken-language guess only breaks ties for Latin-script text.
    Returns {language, source, detected, mismatch}: `language` = used for the reply, `detected` = what automatic detection said (script or speech), `mismatch` = another language the text seems to be in."""
    text_lang, conf = detect_text(text)
    if speech_detected not in LANGUAGES: speech_detected = None
    detected = text_lang if text_lang and (text_lang != "en" or not speech_detected) else speech_detected
    if selected in LANGUAGES:
        mismatch = text_lang if text_lang and text_lang not in ("en", selected) and conf >= 0.6 else None
        return {"language": selected, "source": "selected", "detected": detected, "mismatch": mismatch, "confidence": conf}
    return {"language": detected, "source": "script" if text_lang and detected == text_lang else "speech", "detected": detected, "mismatch": None, "confidence": conf}