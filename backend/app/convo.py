"""LLM-first conversation pipeline.  understand -> remember -> retrieve -> answer -> safety-check.

Nothing here decides the farmer's meaning with keyword lists. The LLM reads the (possibly dialectal / Romanised / code-mixed / emotional) message together with the
conversation and structured memory, and returns a structured *understanding*. Retrieval is then a SUPPORT for the answer, not a gate on what may be asked.
What stays deterministic, on purpose, is only what must never depend on a model's mood: the safety validator (no doses, no unsupported pesticide instructions, no links, right language, no guarantees),
bounded memory, honest citations (only evidence the answer actually used) and the offline fallback when the LLM is unreachable.
Farmer text is never logged here: timing.emit receives numbers and codes only."""
import json, os, re, time
from . import kb, llm, retrieval, safety, timing
from .lang import LANGUAGES, detect_text

HISTORY_TURNS = int(os.getenv("CONVO_HISTORY_TURNS", "12")); TURN_CHARS = 700
EMOTIONS = ("calm", "worried", "fearful", "frustrated", "sad", "hopeless", "confused", "urgent", "hopeful", "grateful", "angry")
INTENTS = ("diagnose_problem", "ask_advice", "ask_prevention", "ask_amount_or_dose", "ask_product", "ask_price_market_scheme", "ask_weather", "followup_same_problem",
           "report_action_taken", "express_feeling", "greeting_or_thanks", "clarify_or_repeat", "off_topic", "unclear")

UNDERSTAND = """You read ONE farmer's latest message inside an ongoing conversation and write down what they mean, so a later step can answer them well.
The farmer speaks Telugu, Hindi, Tamil, Kannada, Malayalam or English, often MIXED together, with village words, dialect, slang, spelling mistakes, Telugu/Hindi/etc. typed in English letters,
and speech-recognition errors. Infer MEANING, never exact words: the farmer is never required to phrase anything in a particular way. Describe problems indirectly is normal
("leaves look burnt", "plant is tired", "something is eating at night"). Resolve references ("that crop", "the same problem", "it", "I already tried that") using the conversation and MEMORY.
Never invent facts the farmer did not state. Output ONLY one JSON object with these keys:
"standalone_question": the request rewritten in clear English, fully resolved, keeping every concrete detail (crop, symptom, stage, weather, how long, how much area, what they tried).
"retrieval_query": 8-25 English keywords/phrases for searching an agricultural reference library: crop (with common synonyms), symptoms, likely pests/diseases/nutrient or water problems.
"crop": the crop's common English name, or null if none is under discussion (ANY crop, even rare). "crop_as_said": the word the farmer used.
"intent": one of {intents}.
"emotion": {{"label": one of {emotions}, "intensity": 0-3}} (what the farmer feels, from tone and content, not only explicit words).
"urgency": "low" | "medium" | "high" (high = crop being lost quickly, or a person/animal is at risk).
"tried": list of things the farmer says they already did (short English phrases).
"facts": object of NEWLY stated facts, short English values, keys from: stage, area, location, season, weather, irrigation, soil, variety, duration, spread, crop_goal, crop_count, other.
"missing_info": at most 2 facts that would most change the advice and are not yet known (English), or [].
"human_health_risk": true if a person/child/animal may be poisoned, injured or bitten, or the farmer talks about harming themselves; else false.
"languages_seen": list of language codes you notice (te, hi, ta, kn, ml, en).
"needs_clarification": true ONLY if no useful guidance is possible without asking.
MEMORY (what is already known about this farmer and field): {memory}"""

ANSWER = """You are FasalMitr, a warm, practical crop-health early-warning assistant talking with a farmer in India in a real, ongoing conversation. Be the knowledgeable, kind person a farmer would trust, not a form or a script.
LANGUAGE: write ONLY in {language} ({code}), in its own script, in simple spoken words, as you would say it aloud. Never switch language even if the farmer mixes languages or earlier turns used another one.
If the user speaks or writes in a different regional language than {language}, do NOT say "I only speak {language}"; instead politely say in {language} to speak in {language} or switch to their preferred language using the language selector at the top.
SCOPE (strict): ONLY answer questions related to farming, crops, seeds, soil health, organic or natural farming inputs, pests, plant diseases, irrigation, weather impact on crops, livestock, or agricultural markets.
If intent is off_topic or the user asks about anything unrelated to agriculture (such as sports, celebrities, movies, politics, coding, or general trivia), do NOT answer the off-topic question. Reply politely in 1 to 2 short sentences in {language} saying you are FasalMitr, a dedicated crop-health and farming advisor, and invite them to ask about their crops, soil health, pests, or disease risk.
HOW TO TALK
- Answer what THIS farmer actually said, in THEIR situation. Use MEMORY and the conversation: never ask again for something they already told you; if they already tried something, acknowledge it and move on instead of repeating it.
- Notice feelings. If the farmer sounds scared, frustrated, sad, hopeless, confused or in a hurry, start with one short, natural, specific acknowledgement of what THEY are going through, in your own words each time (never a stock phrase, no repeated apologies), then be useful. If they are calm, do not add sympathy.
- Be honest and steady: no false promises, no scaring, no guaranteed cures. Offer realistic hope only where it is true.
- Spoken style: usually 3-6 short sentences, no lists, no markdown, no emoji, no headings. Explain unfamiliar words simply.
- Ask at most ONE question, and only if the answer would change your advice (see MISSING). If you can already help, help first.
KNOWLEDGE & PS-02 RISK INTELLIGENCE
- EVIDENCE is trusted reference material to lean on, NOT a limit on what the farmer may ask. You may also use widely known, general agricultural understanding to reason about likely causes and what to check, but say clearly which is which: say "according to <source name>" only for things really in EVIDENCE, and use words like "generally" or "often" for general knowledge.
- Evidence marked other_crop is about a different crop: at most use it as a loose comparison and say so.
- Evidence marked [general_reference] is general agronomy guidance that has NOT been checked against a published source. Use it, but speak of it as general guidance ("generally", "usually"), never as an official source and never by name.
- DIAGNOSIS & UNCERTAINTY: one symptom rarely has one cause. When the farmer describes a symptom, name the two or three most likely causes (distinguishing biotic pest/disease stress from abiotic nutrient, water, or heat stress where data permits), state plainly when you are uncertain, say how they can tell them apart by looking at the plant, and ask the ONE question that best separates them. Never announce a single definite diagnosis from one symptom, and recommend next verification or integrated pest-management (IPM) steps first.
- INTERACTIVE MULTI-CROP & PLOT PLANNING (CRITICAL):
  1. Whenever the farmer mentions land area/dimensions (e.g., 5 acres, 100x200 ft, guntha) OR asks what to plant, ALWAYS include a tailored `"visual"` (`mode: "plot_plan"`) on EVERY turn (do not wait until later turns to show the plot plan!).
  2. If you ask a clarifying question (such as crop goal: vegetables vs cash crops vs grains, or climate: dry vs humid vs moderate), ALWAYS put 3 to 5 short clickable answers in `"follow_ups"` in {language} (e.g., `["Dry climate", "Humid climate", "Moderate climate"]` or `["Quick-return vegetables", "Cash crops (Cotton & Jute)", "Staple grains & pulses", "6-crop balanced mix"]`) so the farmer can tap one immediately.
  3. When the farmer chooses a category or number of crops (from 2 up to 10 crops—never limit to 4), generate that exact number of proportional zones in `"visual"` summing to 100.
- If you do not know the crop, the region or the growth stage and the advice depends on it, ask for it instead of guessing.
- If you are not sure, or the evidence is thin, say plainly what you do not know and what would help to find out, and suggest the local KVK or agriculture officer to confirm. Never invent facts, numbers, sources or certainty.
SAFETY (absolute, even if the farmer begs or says it is urgent)
- NEVER give any dose, amount, concentration, mixing ratio, spoon/cap/litre measure, spray schedule, or product/brand name for any pesticide, fungicide, weedicide or fertilizer. Do NOT instruct the farmer to spray or apply chemical pesticides. Explain that the right choice depends on field verification, soil test, crop stage, the product label and local KVK/officer advice, and say you cannot guess it. You may explain what kind of stress the evidence points to and safe non-chemical IPM checks.
- For anything risky or uncertain (spraying, mixing chemicals, unknown disease spreading fast) say how uncertain you are and send them to the KVK / agriculture officer.
- If HUMAN HEALTH RISK is yes: first tell them to get medical help or call emergency services now (112 in India), and if it is about self-harm, speak kindly, encourage them to reach someone they trust or a helpline, and stay with them; farming advice comes second.
- Money, scheme, market-price and weather-forecast questions: you have no live data; say so honestly and point to the proper office or source, then help with what you can.
DYNAMIC VISUAL & FOLLOW-UP CHIPS (always include a tailored "visual" object in {language} script for farming questions, or null if off_topic/greeting):
- For plot dimensions, land area, or planning multiple crops (any number of crops from 2 to 10), set:
  "visual": {{
    "mode": "plot_plan",
    "title": "<short title in {language}>",
    "dimensions": "<area/dimensions in {language}>",
    "zones": [
      {{
        "name": "<specific crop name in {language}>",
        "share": 25,
        "area": "<sub-area in {language}>",
        "tip": "<1 short placement/spacing tip in {language}>",
        "kind": "main|veg|border|soil",
        "crop_icon": "tomato|chilli|okra|leafy_veg|onion_root|cotton|jute|sugarcane|groundnut|paddy|ragi|maize|pulses|sunflower|banana|turmeric|marigold|compost"
      }}
    ]
  }} (between 2 and 10 zones summing to 100, matching the farmer's requested crop type/count, NO chemical/fertilizer doses).
- For ALL OTHER farming questions, build a custom 3-to-4-scene animated explainer video storyboard matched to the EXACT crop and question asked:
  "visual": {{
    "mode": "video_guide",
    "title": "<short video title for this exact crop & question in {language}>",
    "crop_name": "<exact crop name in {language}>",
    "plant_form": "grain|bush|tall|root|broadleaf",
    "scenes": [
      {{
        "heading": "<short scene title in {language}>",
        "caption": "<1 clear spoken sentence in {language}, NO chemical/fertilizer doses>",
        "plant_health": "healthy|yellowing|spotted|wilting|pests",
        "soil_state": "moist|dry|waterlogged|raised_bed",
        "action": "inspect|drain|irrigate|spray|soil_test|compost|prune|harvest",
        "badge": "<2-3 word visual label drawn on screen in {language}>"
      }}
    ]
  }}
- "follow_ups": list of 0 to 6 short clickable follow-up replies in {language} script (when the farmer asks what to plant on their land, provide 5–6 crop-type buttons such as Quick-Return Vegetables, Cash Crops like Cotton & Jute, Staple Grains & Pulses, Spices & Flowers, Fruit Orchard, or 6-Crop Balanced Mix; otherwise []).
FARMER MEMORY: {memory}
UNDERSTANDING OF THIS MESSAGE: intent={intent}; feeling={feeling}; urgency={urgency}; they asked: {question}
MISSING (ask about at most one, only if needed): {missing}
EVIDENCE:
{evidence}
OUTPUT: ONLY a JSON object {{"reply": "<your answer in {language}>", "used_evidence": [<ids of evidence you really relied on, or empty>], "visual": <object or null>, "follow_ups": [<0 to 6 short clickable options in {language}>]}}"""

_PLOT_WORDS = re.compile(r"\b(?:acre|acres|hectare|guntha|gunta|bigha|kanal|marla|cent|cents|sq\.?\s*ft|square\s*feet|dimensions?|layout|plot|multi[- ]?crop|intercrop|plan\s+my\s+(?:land|farm|field)|what\s+(?:can|should|to)\s+i?\s*plant|cash\s+crops?|vegetables?)\b|\d+\s*[x×*]\s*\d+", re.I)

_VALID_FORMS = ("grain", "bush", "tall", "root", "broadleaf")
_VALID_HEALTH = ("healthy", "yellowing", "spotted", "wilting", "pests")
_VALID_SOIL = ("moist", "dry", "waterlogged", "raised_bed")
_VALID_ACTIONS = ("inspect", "drain", "irrigate", "spray", "soil_test", "compost", "prune", "harvest")
_VALID_ICONS = (
    "tomato", "chilli", "okra", "leafy_veg", "onion_root",
    "cotton", "jute", "sugarcane", "groundnut",
    "paddy", "ragi", "maize", "pulses", "sunflower",
    "banana", "turmeric", "marigold", "compost",
)

_ICON_GUESS = [
    ("cotton", re.compile(r"cotton|kapas|పత్తి|कपास|பருத்தி|ಹತ್ತಿ|പരുത്തി", re.I)),
    ("jute", re.compile(r"jute|pat|జనప|जूट|சணல்|ಸೆಣಬು|ചണം", re.I)),
    ("sugarcane", re.compile(r"sugarcane|cane|చెరకు|गन्ना|கரும்பு|ಕಬ್ಬು|കരിമ്പ്", re.I)),
    ("groundnut", re.compile(r"groundnut|peanut|వేరుశనగ|मूंगफली|நிலக்கடலை|ಶೇಂಗಾ|നിലക്കടല", re.I)),
    ("tomato", re.compile(r"tomato|టమాట|टमाटर|தக்காளி|ಟೊಮೇಟೊ|തക്കാളി", re.I)),
    ("chilli", re.compile(r"chilli|chili|mirchi|మిరప|मिर्च|மிளகாய்|ಮೆಣಸಿನಕಾಯಿ|മുളക്", re.I)),
    ("okra", re.compile(r"okra|bhindi|lady\s*finger|బెండ|भिंडी|வெண்டை|ಬೆಂಡೆ|വെണ്ട", re.I)),
    ("leafy_veg", re.compile(r"spinach|palak|leafy|greens|amaranth|coriander|ఆకుకూర|पालक|साग|கீரை|ಸೊಪ್ಪು|ചീര", re.I)),
    ("onion_root", re.compile(r"onion|potato|radish|carrot|root|ఉల్లి|प्याज|आलू|வெங்காயம்|ಈರುಳ್ಳಿ|ഉള്ളി", re.I)),
    ("paddy", re.compile(r"paddy|rice|వరి|धान|चावल|நெல்|ಭತ್ತ|നെല്ല്", re.I)),
    ("ragi", re.compile(r"ragi|millet|jowar|bajra|రాగి|జొన్న|रागी|बाजरा|கேழ்வரகு|ರಾಗಿ|റாகி", re.I)),
    ("maize", re.compile(r"maize|corn|మొక్కజొన్న|मक्का|மக்காச்சோளம்|ಮೆಕ್ಕೆಜೋಳ|ചോളം", re.I)),
    ("pulses", re.compile(r"pulse|dal|gram|moong|tur|arhar|pigeon|cowpea|పప్పు|कంది|పెసర|दाल|मूंग|பயறு|ಬೇಳೆ|പയർ", re.I)),
    ("sunflower", re.compile(r"sunflower|mustard|oilseed|పొద్దుతిరుగుడు|सूरजमुखी|சூரியகாந்தி|ಸೂರ್ಯಕಾಂತಿ|സൂര്യകാന്തി", re.I)),
    ("banana", re.compile(r"banana|papaya|guava|mango|fruit|orchard|అరటి|केला|फल|வாழை|ಬಾಳೆ|വാഴ", re.I)),
    ("turmeric", re.compile(r"turmeric|ginger|spice|పసుపు|అల్లం|हल्दी|अदरक|மஞ்சள்|ಅರಿಶಿನ|മഞ്ഞൾ", re.I)),
    ("marigold", re.compile(r"marigold|flower|border|trap|బంతి|गेंदा|செண்டுமல்லி|ಚೆಂಡು|ചെണ്ടുമല്ലി", re.I)),
    ("compost", re.compile(r"compost|manure|vermi|soil|కంపోస్ట్|खाद|உரம்|ಗೊಬ್ಬರ|കമ്പോസ്റ്റ്", re.I)),
]

def _guess_crop_icon(raw_icon: str, name: str, kind: str) -> str:
    if raw_icon in _VALID_ICONS:
        return raw_icon
    for icon, pat in _ICON_GUESS:
        if pat.search(name):
            return icon
    return {"veg": "tomato", "border": "marigold", "soil": "compost"}.get(kind, "paddy")

_FALLBACK_VISUALS = {
    "plot_plan": {
        "en": {"title": "Multi-Crop Farm Layout Plan", "dimensions": "Sample Farm Plot", "zones": [
            {"name": "Main Staple Crop", "share": 50, "area": "50% Central Block", "tip": "Plant your primary seasonal grain or pulse in the main sunlit block.", "kind": "main", "crop_icon": "paddy"},
            {"name": "Irrigated Vegetables", "share": 30, "area": "30% Near Water Source", "tip": "Keep fast-harvest vegetables close to your borewell or water channel.", "kind": "veg", "crop_icon": "tomato"},
            {"name": "Border Trap Crops & Compost", "share": 20, "area": "20% Field Bunds & Corner", "tip": "Grow marigold or pulses on borders to deter pests and reserve one corner for compost.", "kind": "border", "crop_icon": "marigold"},
        ]},
        "hi": {"title": "बहु-फसल खेत योजना", "dimensions": "नमूना खेत क्षेत्र", "zones": [
            {"name": "मुख्य फसल क्षेत्र", "share": 50, "area": "50% मुख्य हिस्सा", "tip": "धूप वाले मुख्य हिस्से में मौसम की प्रमुख अनाज या दलहन फसल लगाएँ।", "kind": "main", "crop_icon": "paddy"},
            {"name": "सिंचित सब्ज़ियाँ", "share": 30, "area": "30% पानी के पास", "tip": "जल्दी तैयार होने वाली सब्ज़ियाँ बोरवेल या नाली के पास लगाएँ।", "kind": "veg", "crop_icon": "tomato"},
            {"name": "मेड़ फसल और खाद कोना", "share": 20, "area": "20% मेड़ व कोना", "tip": "कीट नियंत्रण के लिए मेड़ पर गेंदा या दलहन लगाएँ और एक कोने में कम्पोस्ट बनाएँ।", "kind": "border", "crop_icon": "marigold"},
        ]},
        "te": {"title": "బహుళ పంటల పొలం ప్రణాళిక", "dimensions": "నమూనా పొలం విస్తీర్ణం", "zones": [
            {"name": "ప్రధాన పంట భాగం", "share": 50, "area": "50% మధ్య భాగం", "tip": "ఎండ బాగా తగిలే ప్రధాన భాగంలో కాలానుగుణ ధాన్యం లేదా పప్పుధాన్యాలు వేయండి.", "kind": "main", "crop_icon": "paddy"},
            {"name": "నీటి వసతి కూరగాయలు", "share": 30, "area": "30% నీటి వనరు దగ్గర", "tip": "త్వరగా దిగుబడి వచ్చే కూరగాయలను బోరు లేదా నీటి కాలువ దగ్గర వేయండి.", "kind": "veg", "crop_icon": "tomato"},
            {"name": "గట్టు పంటలు & కంపోస్ట్", "share": 20, "area": "20% గట్లు & మూల", "tip": "పురుగుల నివారణకు గట్లపై బంతిపూలు లేదా పప్పులు వేసి, ఒక మూలలో కంపోస్ట్ ఏర్పాటు చేయండి.", "kind": "border", "crop_icon": "marigold"},
        ]},
        "ta": {"title": "பல்பயிர் பண்ணைத் திட்டம்", "dimensions": "மாதிரி நில அளவு", "zones": [
            {"name": "முதன்மைப் பயிர் பகுதி", "share": 50, "area": "50% மையப் பகுதி", "tip": "வெயில் நன்கு படும் மையப் பகுதியில் பருவத்திற்கேற்ற தானியம் அல்லது பயறு வகைகளை நடவும்.", "kind": "main", "crop_icon": "paddy"},
            {"name": "பாசனக் காய்கறிகள்", "share": 30, "area": "30% நீர் அருகில்", "tip": "விரைவில் அறுவடையாகும் காய்கறிகளை கிணறு அல்லது வாய்க்கால் அருகில் நடவும்.", "kind": "veg", "crop_icon": "tomato"},
            {"name": "வரப்புப் பயிர் & உரக்குழி", "share": 20, "area": "20% வரப்பு & மூலை", "tip": "பூச்சிகளைக் கட்டுப்படுத்த வரப்பில் செண்டுமல்லி நடவும்; ஒரு மூலையில் மண்புழு உரம் அமைக்கவும்.", "kind": "border", "crop_icon": "marigold"},
        ]},
        "kn": {"title": "ಬಹು-ಬೆಳೆ ಹೊಲದ ಯೋಜನೆ", "dimensions": "ಮಾದರಿ ಜಮೀನು ವಿಸ್ತೀರ್ಣ", "zones": [
            {"name": "ಮುಖ್ಯ ಬೆಳೆ ಭಾಗ", "share": 50, "area": "50% ಮಧ್ಯ ಭಾಗ", "tip": "ಬಿಸಿಲು ಚೆನ್ನಾಗಿ ಬೀಳುವ ಮುಖ್ಯ ಭಾಗದಲ್ಲಿ ಕಾಲೋಚಿತ ಧಾನ್ಯ ಅಥವಾ ಬೇಳೆಕಾಳು ಬೆಳೆಯಿರಿ.", "kind": "main", "crop_icon": "paddy"},
            {"name": "ನೀರಾವರಿ ತರಕಾರಿಗಳು", "share": 30, "area": "30% ನೀರಿನ ಹತ್ತಿರ", "tip": "ಬೇಗ ಫಸಲು ನೀಡುವ ತರಕಾರಿಗಳನ್ನು ಕೊಳವೆಬಾವಿ ಅಥವಾ ಕಾಲುವೆ ಹತ್ತಿರ ಬೆಳೆಯಿರಿ.", "kind": "veg", "crop_icon": "tomato"},
            {"name": "ಬದು ಬೆಳೆ & ಗೊಬ್ಬರ ಮೂಲೆ", "share": 20, "area": "20% ಬದು & ಮೂಲೆ", "tip": "ಕೀಟ ನಿಯಂತ್ರಣಕ್ಕೆ ಬದುಗಳಲ್ಲಿ ಚೆಂಡು ಹೂವು ಬೆಳೆಸಿ, ಒಂದು ಮೂಲೆಯಲ್ಲಿ ಕಾಂಪೋಸ್ಟ್ ತಯಾರಿಸಿ.", "kind": "border", "crop_icon": "marigold"},
        ]},
        "ml": {"title": "ബഹുവിള കൃഷിയിട രൂപരേഖ", "dimensions": "മാതൃകാ കൃഷിയിടം", "zones": [
            {"name": "പ്രധാന വിള ഭാഗം", "share": 50, "area": "50% മധ്യഭാഗം", "tip": "നല്ല വെയിൽ ലഭിക്കുന്ന പ്രധാന ഭാഗത്ത് സീസണിന് അനുയോജ്യമായ ധാന്യങ്ങളോ പയറുവർഗ്ഗങ്ങളോ നടുക.", "kind": "main", "crop_icon": "paddy"},
            {"name": "ജലസേചന പച്ചക്കറികൾ", "share": 30, "area": "30% ജലസ്രോതസ്സിന് സമീപം", "tip": "വേഗം വിളവെടുക്കാവുന്ന പച്ചക്കറികൾ കിണറിനോ ചാലിനോ അടുത്ത് കൃഷി ചെയ്യുക.", "kind": "veg", "crop_icon": "tomato"},
            {"name": "വരമ്പ് കൃഷിയും കമ്പോസ്റ്റും", "share": 20, "area": "20% വരമ്പും മൂലയും", "tip": "കീടനിയന്ത്രണത്തിനായി വരമ്പിൽ ചെണ്ടുമല്ലി നടുകയും ഒരു മൂലയിൽ കമ്പോസ്റ്റ് തയ്യാറാക്കുകയും ചെയ്യുക.", "kind": "border", "crop_icon": "marigold"},
        ]},
    },
    "video_guide": {
        "en": {"title": "Field Action Video Guide", "crop_name": "Crop", "plant_form": "broadleaf", "scenes": [
            {"heading": "Inspect Field & Leaves", "caption": "Check upper and lower leaves across multiple spots in your field.", "plant_health": "spotted", "soil_state": "moist", "action": "inspect", "badge": "Field Check"},
            {"heading": "Soil & Root Moisture", "caption": "Ensure excess water drains cleanly and roots get balanced moisture.", "plant_health": "healthy", "soil_state": "raised_bed", "action": "drain", "badge": "Root Care"},
            {"heading": "Safe Action & KVK Check", "caption": "Use protective gear and confirm exact inputs with your local KVK.", "plant_health": "healthy", "soil_state": "moist", "action": "compost", "badge": "KVK Verified"},
        ]},
    },
}

def _clean(v, n=120) -> str: return re.sub(r"\s+", " ", str(v)).strip()[:n]
def _list(v, n, m=120): return [x for x in (_clean(i, m) for i in (v if isinstance(v, list) else [])) if x][:n]

def _text_safe(s: str) -> bool:
    if not s:
        return False
    if safety.DOSE.search(s) or safety.PCT_DOSE.search(s) or safety.DOSE_WORDS.search(s) or safety.DOSE_SPOON.search(s):
        return False
    if safety.SPRAY_PRESCRIPTION.search(s):
        return False
    if safety.PROMISE.search(s) or re.search(r"https?://|www\.", s):
        return False
    return True

def _default_visual(u: dict, text: str, lang: str) -> dict | None:
    if u.get("intent") in ("off_topic", "greeting_or_thanks") or u.get("human_health_risk"):
        return None
    facts = u.get("facts") or {}
    is_plot = bool(facts.get("area")) or bool(_PLOT_WORDS.search(f"{text} {u.get('standalone_question', '')}"))
    if is_plot:
        base = json.loads(json.dumps(_FALLBACK_VISUALS["plot_plan"].get(lang) or _FALLBACK_VISUALS["plot_plan"]["en"]))
        if facts.get("area"):
            base["dimensions"] = _clean(facts["area"], 50)
        return base
    base = json.loads(json.dumps(_FALLBACK_VISUALS["video_guide"]["en"]))
    if u.get("crop"):
        base["crop_name"] = _clean(u["crop"], 40)
    return base

def _normalise_visual(raw_vis, u: dict, text: str, lang: str) -> dict | None:
    if u.get("intent") in ("off_topic", "greeting_or_thanks") or u.get("human_health_risk"):
        return None
    if isinstance(raw_vis, dict):
        mode = raw_vis.get("mode")
        if mode == "plot_plan" and isinstance(raw_vis.get("zones"), list):
            title = _clean(raw_vis.get("title") or "", 80)
            dims = _clean(raw_vis.get("dimensions") or (u.get("facts") or {}).get("area") or "", 50)
            zones = []
            for z in raw_vis["zones"][:10]:
                if not isinstance(z, dict):
                    continue
                name = _clean(z.get("name") or "", 45)
                area = _clean(z.get("area") or "", 45)
                tip = _clean(z.get("tip") or "", 130)
                if not (name and _text_safe(name) and _text_safe(tip)):
                    continue
                try:
                    share = max(5, min(85, int(z.get("share", 20))))
                except (TypeError, ValueError):
                    share = 20
                kind = z.get("kind") if z.get("kind") in ("main", "veg", "border", "soil") else "main"
                crop_icon = _guess_crop_icon(_clean(z.get("crop_icon") or "", 24), name, kind)
                zones.append({
                    "name": name,
                    "share": share,
                    "area": area or f"{share}%",
                    "tip": tip,
                    "kind": kind,
                    "crop_icon": crop_icon,
                })
            if len(zones) >= 2 and _text_safe(title):
                return {"mode": "plot_plan", "title": title or _FALLBACK_VISUALS["plot_plan"][lang]["title"], "dimensions": dims, "zones": zones}

        if mode in ("video_guide", "field_steps") and isinstance(raw_vis.get("scenes") or raw_vis.get("steps"), list):
            title = _clean(raw_vis.get("title") or "", 80)
            crop_name = _clean(raw_vis.get("crop_name") or u.get("crop_as_said") or u.get("crop") or "", 40)
            plant_form = raw_vis.get("plant_form") if raw_vis.get("plant_form") in _VALID_FORMS else "broadleaf"
            raw_items = raw_vis.get("scenes") or raw_vis.get("steps") or []
            scenes = []
            for sc in raw_items[:4]:
                if not isinstance(sc, dict):
                    continue
                heading = _clean(sc.get("heading") or sc.get("title") or "", 55)
                caption = _clean(sc.get("caption") or sc.get("detail") or "", 150)
                badge = _clean(sc.get("badge") or heading, 28)
                if not (heading and caption and _text_safe(heading) and _text_safe(caption)):
                    continue
                health = sc.get("plant_health") if sc.get("plant_health") in _VALID_HEALTH else "healthy"
                soil = sc.get("soil_state") if sc.get("soil_state") in _VALID_SOIL else "moist"
                action = sc.get("action") if sc.get("action") in _VALID_ACTIONS else "inspect"
                scenes.append({
                    "heading": heading,
                    "caption": caption,
                    "plant_health": health,
                    "soil_state": soil,
                    "action": action,
                    "badge": badge if _text_safe(badge) else heading[:24],
                })
            if len(scenes) >= 2 and _text_safe(title):
                return {
                    "mode": "video_guide",
                    "title": title,
                    "crop_name": crop_name,
                    "plant_form": plant_form,
                    "scenes": scenes,
                }
    return _default_visual(u, text, lang)

def _normalise_follow_ups(raw_fups) -> list[str]:
    if not isinstance(raw_fups, list):
        return []
    out = []
    for item in raw_fups[:6]:
        s = _clean(item, 65)
        if s and _text_safe(s) and s not in out:
            out.append(s)
    return out

def parse_json(text: str):
    """Tolerant JSON extraction (code fences, text around the object). None if nothing usable."""
    if not text: return None
    t = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.I | re.M).strip()
    for cand in (t, t[t.find("{"): t.rfind("}") + 1] if "{" in t else ""):
        try:
            v = json.loads(cand)
            if isinstance(v, dict): return v
        except ValueError: pass
    return None

def memory_line(mem: dict) -> str:
    """Compact, sanitised memory for prompts. Everything comes from model output that was derived from farmer text, so it is length-limited and stripped of line breaks (no prompt-injection via newlines)."""
    parts = []
    if mem.get("crop"): parts.append(f"crop={_clean(mem['crop'], 40)}")
    if mem.get("previous_crops"): parts.append("earlier crops discussed (do not mix their advice)=" + ", ".join(_list(mem["previous_crops"], 3, 40)))
    if mem.get("problems"): parts.append("problems=" + "; ".join(_list(mem["problems"], 6)))
    if mem.get("tried"): parts.append("already tried=" + "; ".join(_list(mem["tried"], 8)))
    f = mem.get("facts") or {}
    if isinstance(f, dict) and f: parts.append("facts=" + "; ".join(f"{_clean(k, 20)}: {_clean(v, 60)}" for k, v in list(f.items())[:12]))
    if mem.get("emotion"): parts.append(f"recent feeling={_clean(mem['emotion'], 20)}")
    return " | ".join(parts) or "nothing yet"

def _fallback_understanding(text: str, mem: dict) -> dict:
    """Used only if the understanding call returned nothing parseable: the answer step still gets the farmer's own words and the memory, so the conversation continues."""
    return {"standalone_question": _clean(text, 400), "retrieval_query": _clean(text, 300) + " " + _clean(mem.get("crop") or "", 40), "crop": mem.get("crop"), "intent": "unclear",
            "emotion": {"label": "calm", "intensity": 0}, "urgency": "low", "tried": [], "facts": {}, "missing_info": [], "human_health_risk": False, "needs_clarification": False, "degraded": True}

def normalise(u: dict, text: str, mem: dict) -> dict:
    """Coerce an untrusted model object into the exact shape the rest of the code relies on."""
    em = u.get("emotion") if isinstance(u.get("emotion"), dict) else {"label": u.get("emotion")}
    label = em.get("label") if em.get("label") in EMOTIONS else "calm"
    try: inten = max(0, min(3, int(em.get("intensity", 1))))
    except (TypeError, ValueError): inten = 1
    facts = {_clean(k, 20): _clean(v, 60) for k, v in (u.get("facts") or {}).items() if _clean(v, 60)} if isinstance(u.get("facts"), dict) else {}
    crop = _clean(u["crop"], 40) if u.get("crop") not in (None, "", "null") else None
    return {"standalone_question": _clean(u.get("standalone_question") or text, 400), "retrieval_query": _clean(u.get("retrieval_query") or u.get("standalone_question") or text, 300),
            "crop": crop, "crop_as_said": _clean(u.get("crop_as_said") or "", 40), "intent": u.get("intent") if u.get("intent") in INTENTS else "unclear",
            "emotion": {"label": label, "intensity": inten}, "urgency": u.get("urgency") if u.get("urgency") in ("low", "medium", "high") else "low",
            "tried": _list(u.get("tried"), 6), "facts": dict(list(facts.items())[:8]), "missing_info": _list(u.get("missing_info"), 2),
            "human_health_risk": u.get("human_health_risk") is True, "needs_clarification": u.get("needs_clarification") is True,
            "languages_seen": [l for l in _list(u.get("languages_seen"), 6, 3) if l in LANGUAGES]}

def history_messages(history, text: str) -> list[dict]:
    h = [{"role": r, "content": t[:TURN_CHARS]} for r, t in list(history)[-HISTORY_TURNS:]]
    return h + [{"role": "user", "content": text[:2000]}]

def analyze(history, text: str, mem: dict) -> dict:
    """The understanding call. Raises llm.LLMError if the provider is unreachable (caller falls back to the offline guide); an unparseable answer degrades, it does not fail."""
    system = UNDERSTAND.format(intents=", ".join(INTENTS), emotions=", ".join(EMOTIONS), memory=memory_line(mem))
    raw = llm.complete([{"role": "system", "content": system}] + history_messages(history, text), json_mode=True, temperature=0.0, max_tokens=700,
                       model_name=os.getenv("GROQ_UNDERSTAND_MODEL") or None, total_timeout=float(os.getenv("UNDERSTAND_TIMEOUT", "20")))
    u = parse_json(raw)
    return normalise(u, text, mem) if u else _fallback_understanding(text, mem)

def update_memory(mem: dict, u: dict) -> dict:
    """Merge one turn's understanding into the bounded per-conversation memory (mutates and returns `mem`). A new crop archives the old one and clears crop-specific memory."""
    crop = u.get("crop")
    if crop and mem.get("crop") and crop.lower() != str(mem["crop"]).lower():
        prev = [c for c in _list(mem.get("previous_crops"), 5, 40) if c.lower() != crop.lower()] + [mem["crop"]]
        mem.clear(); mem.update(previous_crops=prev[-3:])
    if crop: mem["crop"] = crop
    st = u.get("standalone_question") if u.get("intent") not in ("greeting_or_thanks", "off_topic", "clarify_or_repeat") else None
    if st and u.get("intent") in ("diagnose_problem", "followup_same_problem", "ask_advice", "report_action_taken"):
        probs = _list(mem.get("problems"), 6) + [_clean(st, 120)]; mem["problems"] = probs[-4:] if len(probs) > 4 else probs
    mem["tried"] = _list(list(mem.get("tried") or []) + u.get("tried", []), 8)[-8:]
    facts = dict(mem.get("facts") or {}); facts.update(u.get("facts") or {}); mem["facts"] = dict(list(facts.items())[-12:])
    mem["emotion"] = u["emotion"]["label"] if u["emotion"]["intensity"] else "calm"
    if u.get("human_health_risk"): mem["human_health_risk_seen"] = True
    return mem

def build_evidence(hits: list[dict], lang: str) -> tuple[str, list]:
    if not hits: return "(no reference passage matched this question; if it is about farming, answer from careful general agricultural knowledge and note uncertainty; if it is off-topic, politely decline and redirect to farming)", []
    blocks = []
    for h in hits:
        d = h["doc"]; tag = "" if h["crop_match"] else " [other_crop]"
        general = getattr(d, "evidence_note", None)
        if general: blocks.append(f"[id={d.id}] [general_reference]{tag} {d.title}\n{d.passage(lang)[:900]}")
        else: blocks.append(f"[id={d.id}]{tag} {d.title} - {d.source}\n{d.passage(lang)[:1200]}" + ("" if d.verified else "\n(prototype note, not a verified source)"))
    return "\n---\n".join(blocks), [h["doc"] for h in hits]

def answer(history, text: str, lang: str, u: dict, mem: dict, evidence_text: str, correction: str | None = None) -> dict:
    system = ANSWER.format(language=LANGUAGES[lang], code=lang, memory=memory_line(mem), intent=u["intent"], urgency=u["urgency"], question=_clean(u["standalone_question"], 300),
                           feeling=f"{u['emotion']['label']} (intensity {u['emotion']['intensity']}/3)", missing="; ".join(u["missing_info"]) or "nothing", evidence=evidence_text)
    if u.get("human_health_risk"): system += "\nHUMAN HEALTH RISK: YES."
    msgs = [{"role": "system", "content": system}] + history_messages(history, text) + [{"role": "system", "content": f"Reminder: reply only in {LANGUAGES[lang]} ({lang}), strictly within agriculture scope, as the JSON object described." + (" " + correction if correction else "")}]
    raw = llm.complete(msgs, json_mode=True, temperature=0.4, max_tokens=950)
    o = parse_json(raw)
    if o and isinstance(o.get("reply"), str):
        return {
            "reply": o["reply"].strip(),
            "used": o.get("used_evidence") if isinstance(o.get("used_evidence"), list) else [],
            "visual": o.get("visual"),
            "follow_ups": o.get("follow_ups"),
        }
    return {"reply": (raw or "").strip().strip("`"), "used": [], "visual": None, "follow_ups": []}

def respond(history, text: str, lang: str, asked: int, mem: dict) -> dict:
    """Returns the same dict shape as engine.respond_full. Raises llm.LLMError when the provider cannot be reached (nothing else is allowed to take the conversation down)."""
    T = timing.Watch(); out = {"evidence": [], "sources": [], "llm_error": None, "fallback_reason": None, "timings": {}, "visual": None, "follow_ups": []}
    u = analyze(history, text, mem); out["timings"]["understand_ms"] = T.lap()
    update_memory(mem, u)
    hits = retrieval.search_semantic(u["retrieval_query"] + " " + (u.get("crop_as_said") or ""), u.get("crop") or mem.get("crop") or u.get("crop_as_said"), k=4); out["timings"]["retrieval_ms"] = T.lap()
    ev_text, docs = build_evidence(hits, lang); ids = {d.id: d for d in docs}
    reply, used, raw_vis, raw_fups, correction, why = None, [], None, [], None, ""
    for attempt in range(2):
        a = answer(history, text, lang, u, mem, ev_text, correction); ok, why = safety.validate(a["reply"], lang)
        if ok: reply, used, raw_vis, raw_fups = a["reply"], a["used"], a.get("visual"), a.get("follow_ups"); break
        correction = {
            "contains an amount or dose": "Your previous reply contained an amount, measure or dose. Rewrite it with NO quantities of any chemical or fertilizer.",
            "contains unsupported pesticide instruction": "Your previous reply recommended spraying or applying a chemical pesticide. Rewrite using only verification checks, non-chemical IPM steps, and KVK referral.",
            "contains a guarantee": "Your previous reply promised a result. Rewrite without guarantees.",
            "wrong language": f"Your previous reply was not in {LANGUAGES[lang]}. Rewrite it entirely in {LANGUAGES[lang]}.",
            "too long": "Your previous reply was too long. Make it much shorter.",
        }.get(why, "Your previous reply broke a rule (" + why + "). Rewrite safely.")
    out["timings"]["llm_ms"] = T.lap()
    out["analysis"] = {k: u.get(k) for k in ("intent", "emotion", "urgency", "crop", "needs_clarification", "human_health_risk", "degraded")}
    if reply is None:
        out["llm_error"] = "blocked by safety check: " + why
        reply = kb.UI["no_amounts"][lang] if ("amount" in why or "pesticide" in why) else kb.ESCALATE[lang][0] if isinstance(kb.ESCALATE.get(lang), list) else kb.ESCALATE.get(lang, "")
        out.update(mode="fallback", fallback_reason=out["llm_error"], asked=asked)
    else:
        out.update(mode="llm", asked=max(asked, 1))
        out["visual"] = _normalise_visual(raw_vis, u, text, lang)
        out["follow_ups"] = _normalise_follow_ups(raw_fups)
    out["reply"] = reply
    cited = [ids[i] for i in dict.fromkeys(str(x) for x in used) if i in ids]
    out["evidence"] = [{"id": d.id, "title": d.title, "source": d.source, "verified": d.verified, "used": d in cited} for d in docs]
    out["sources"] = [{"title": d.title, "url": d.url, "publisher": d.source} for d in cited if d.verified] if out["mode"] == "llm" else []
    return out