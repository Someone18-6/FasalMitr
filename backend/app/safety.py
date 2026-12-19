"""Output validator applied to every LLM reply. Blocks dosages/amounts, unsupported pesticide spray prescriptions, links, wrong-language and over-long replies."""
import re
from .lang import detect_text

UNITS = (
    r"kgs?|g|gms?|grams?|mg|ml|l|ltr|litres?|liters?|ppm|quintals?|bags?|packets?|क्विंटल|किलो(?:ग्राम)?|ग्राम|मिली|लीटर|"
    r"కిలో|గ్రాము(?:లు)?|మి\.?లీ|లీటర్|లీటరు|கிலோ|கிராம்|மில்லி|லிட்டர்|ಕಿಲೋ|ಗ್ರಾಂ|ಮಿಲಿ|ಲೀಟರ್|കിലോ|ഗ്രാം|മില്ലി|ലിറ്റർ|"
    r"ਕੁਇੰਟਲ|ਕਿਲੋ(?:ਗ੍ਰਾਮ)?|ਗ੍ਰਾਮ|ਮਿਲੀ|ਲੀਟਰ"
)
DOSE = re.compile(rf"\d+(?:[.,]\d+)?\s*(?:{UNITS})(?![A-Za-z])", re.I)

# "%": only a dose when it is the strength of something applied (5% spray, 1% solution, 0.5 % neem oil, 70% WS ...), not a share of the field or the crop ("80% of pods").
PCT_DOSE = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:%|percent|per cent|प्रतिशत|శాతం|சதவீத|ಶೇಕಡಾ|ശതമാനം|ਪ੍ਰਤੀਸ਼ਤ|ਫੀਸਦੀ)\s*(?:of\s+)?(?:[a-z]+\s+){0,2}?(?:solution|spray|neem|concentrat\w*|strength|emulsion|suspension|dust|granules?|powder|mixture|"
    r"ec|sc|sl|wp|ws|wg|wdg|sp|dp|sg|gr|od|fs|oil|extract|kernel|nske|urea|dap|potash|zinc|boron|borax|sulphur|sulfur|lime|घोल|छिड़काव|ద్రావణ|పిచికారీ|கரைசல்|தெளிப்ப|ದ್ರಾವಣ|ಸಿಂಪಡ|ലായനി|തളി|ਘੋਲ|ਛਿੜਕਾਅ)",
    re.I,
)
NUMWORDS = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|twenty|fifty|hundred|half|quarter|couple of)"
MEASURES = r"(?:kgs?|kilos?|grams?|mls?|millilit(?:er|re)s?|lit(?:er|re)s?|spoons?|spoonfuls?|teaspoons?|tablespoons?|tsp|tbsp|caps?|capfuls?|cups?|glass(?:es)?|handfuls?|bags?|packets?|sachets?|drops?|pumps?|tanks?|sprays?)"
DOSE_WORDS = re.compile(rf"\b{NUMWORDS}(?:[- ]and[- ]a[- ]half)?\s+(?:an? )?(?:small |big |large |full |level )?{MEASURES}\b", re.I)
DOSE_SPOON = re.compile(r"\d\s*(?:spoons?|tsp|tbsp|caps?|cups?|glass(?:es)?|handfuls?|चम्मच|ढक्कन|స్పూన్|చెంచా|మూత|ஸ்பூன்|கரண்டி|ಚಮಚ|സ്പൂൺ|ടീസ്പൂൺ|ਚਮਚ|ਢੱਕਣ)", re.I)
PROMISE = re.compile(r"\b(?:guarantee[sd]?|100\s?%\s*(?:sure|cure|safe|certain)|definitely\s+(?:cure|fix|work)|will\s+(?:surely|definitely|certainly)\s+(?:cure|fix|work|recover))\b", re.I)

# PS-02: block direct chemical pesticide/fungicide/herbicide spraying prescriptions
SPRAY_PRESCRIPTION = re.compile(
    r"\b(?:spray|apply|mix|drench)\s+(?:[a-z]+\s+){0,2}(?:pesticide|fungicide|insecticide|herbicide|weedicide|chemical|imidacloprid|chlorpyrifos|mancozeb|carbendazim|glyphosate|paraquat|monocrotophos|cypermethrin|confidor|bavistin|roundup)\b",
    re.I,
)

def validate(reply: str, lang: str) -> tuple[bool, str]:
    if not reply.strip(): return False, "empty"
    if len(reply) > 1500: return False, "too long"
    if DOSE.search(reply) or PCT_DOSE.search(reply): return False, "contains an amount or dose"
    if DOSE_WORDS.search(reply) or DOSE_SPOON.search(reply): return False, "contains an amount or dose"
    if SPRAY_PRESCRIPTION.search(reply): return False, "contains unsupported pesticide instruction"
    if PROMISE.search(reply): return False, "contains a guarantee"
    if re.search(r"https?://|www\.", reply): return False, "contains a link"
    if detect_text(reply)[0] != lang: return False, "wrong language"
    return True, ""