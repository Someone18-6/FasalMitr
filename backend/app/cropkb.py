"""Structured crop knowledge base: one small, typed RECORD per (crop, topic) and per pest / disease / deficiency / disorder.

Why this exists: the old knowledge base was 22 documents on 4 crops, searched by scoring every document. This module adds
  * a crop REGISTRY (key, category, scientific name, names in six languages + Romanised spellings, the research institute to confirm with),
  * typed records organised by crop -> topic -> (name, symptoms, stage), loaded from plain-text `*.crops.txt` files (see knowledge/crops/FORMAT.md),
  * crop identification in any of the six languages (longest alias wins, so 'மக்காச்சோளம்' is maize and not sorghum, 'green gram' is moong and not chickpea),
  * an inverted-index BM25 search that is filtered by crop and boosted by the TOPIC the farmer is asking about (a multilingual concept lexicon maps
    'పసుపు', 'पीला', 'yellowing' ... to the same concept), so retrieval cost does not grow with the number of crops.

HONESTY: these records are GENERAL agronomy guidance written for this prototype. They are NOT copied from, or checked line by line against, a cited publication,
so every record is `verified = False` and is labelled "general reference" wherever it is shown to the model or the farmer. Source-backed documents (knowledge/*.json,
with URL + publisher + date) stay separate and are always ranked first. No record contains a dose, a product name or a spray schedule (enforced by tests)."""
import glob, math, os, re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

_HERE = os.path.dirname(os.path.abspath(__file__))

def _default_dir() -> str:
    for d in (os.getenv("CROP_KB_DIR"), os.path.join(os.getenv("KNOWLEDGE_DIR", "/srv/knowledge"), "crops"), os.path.join(_HERE, "..", "knowledge", "crops")):
        if d and os.path.isdir(d): return d
    return os.path.join(_HERE, "..", "knowledge", "crops")

CATEGORIES = {"cereals": "Cereals and millets", "pulses": "Pulses", "oilseeds": "Oilseeds", "cash": "Cash and fibre crops",
              "plantation": "Plantation and spice crops", "fruits": "Fruits", "vegetables": "Vegetables"}
# topic -> label shown to the model. `kind` topics carry a NAME (the pest, the disease ...) and symptoms.
TOPICS = {"regions": "Where it is grown", "climate": "Climate and temperature", "soil": "Soil", "season": "Sowing / planting season", "seed": "Seed and seed treatment",
          "planting": "Land preparation and planting", "stages": "Growth stages and duration", "water": "Irrigation and water management",
          "nutrient": "Nutrients and soil health", "deficiency": "Nutrient deficiency", "weeds": "Weeds", "pest": "Insect pest", "disease": "Disease",
          "ipm": "Integrated pest and disease management", "disorder": "Disorder / problem", "weather": "Weather risks", "harvest": "Harvest and maturity",
          "postharvest": "Post-harvest and storage", "lowyield": "Common causes of low yield", "sustainable": "Sustainable and climate-resilient practices", "special": "Crop-specific practice"}
NAMED = ("pest", "disease", "deficiency", "disorder", "special")
LANGS = ("en", "hi", "te", "ta", "kn", "ml")
VIRAMAS = "्்్್്"
NOTE = "general reference, NOT source-verified"

@dataclass
class Crop:
    key: str; category: str = ""; scientific: str = ""; names: dict = field(default_factory=dict); roman: list = field(default_factory=list); authority: str = ""
    @property
    def display(self) -> str: return (self.names.get("en") or [self.key])[0]
    def name_in(self, lang: str) -> str: return ((self.names.get(lang) or self.names.get("en") or [self.key])[0]).rstrip("$")

@dataclass
class Rec:
    """One retrievable unit. Shaped like retrieval.Doc (id/title/source/verified/crop/url/passage) so the answer pipeline can treat both alike."""
    id: str; crop: str; category: str; topic: str; name: str; text: str; stage: str = ""; display: str = ""; authority: str = ""
    verified: bool = False; url: str = ""; symptoms: list | None = None; aliases: list = field(default_factory=list); key: tuple | None = None
    evidence_note: str = NOTE
    @property
    def title(self) -> str: return f"{self.display}: {TOPICS[self.topic]}" + (f" - {self.name}" if self.name else "")
    @property
    def source(self) -> str: return "Annadaatha crop reference (general guidance, not source-verified" + (f"; confirm with {self.authority}" if self.authority else "") + ")"
    @property
    def texts(self) -> dict: return {"en": self.text}
    def passage(self, lang: str = "en") -> str: return self.text

# ------------------------------------------------------------------------------------------------------------------- text normalisation + crop identification
_STRIP = dict.fromkeys(map(ord, "‌‍़"), None)          # ZWNJ, ZWJ, Devanagari nukta: spelling variants that must not block a match
def norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower().translate(_STRIP).replace("ँ", "ं")).strip()      # chandrabindu -> anusvara (मूँग == मूंग)

IGNORE = ["आम तौर", "आमतौर", "आम आदमी", "आम बात"]                      # 'आम' is also the ordinary Hindi word for 'common'

def _alias_regex(alias: str) -> re.Pattern | None:
    """ASCII English names: whole word (+ plural). Romanised spellings: word START ('bhatta' also matches 'bhattada'); a trailing '$' = whole word only.
    Native-script names: substring (suffixes are glued on: వరిలో, धान में); a name ending in a virama also matches its inflected stem; '$' = standalone word."""
    exact = alias.endswith("$"); a = norm(alias.rstrip("$"))
    if not a: return None
    if a.isascii():
        return re.compile(r"(?<![a-z])" + re.escape(a) + (r"(?:e?s)?(?![a-z])" if exact else ""))
    deva = "\u0900" <= a[-1] <= "\u097f"
    if deva and a.endswith("\u093e") and len(a) > 2: body = re.escape(a[:-1]) + "(?:\u093e|\u0947|\u094b\u0902)"      # Hindi -ा nouns: गन्ना / गन्ने / गन्नों, केला / केले
    elif deva: body = re.escape(a) + "(?:\u094b\u0902)?"                                                           # plural oblique: आम -> आमों
    else: body = None
    if exact: return re.compile("(?<![\u0900-\u0d7f])" + (body or re.escape(a)) + "(?![\u0900-\u0d7f])")
    if body and a.endswith("\u093e"): return re.compile(body)
    stem = a
    if len(a) > 4 and (a.endswith("\u0bae\u0bcd") or a[-1] in "\u0c02\u0c82\u0d02"): stem = a[:-2] if a.endswith("\u0bae\u0bcd") else a[:-1]   # Tamil -ம் / anusvara endings change when a case suffix is added (சோளம் -> சோளத்தில்)
    elif a[-1] in VIRAMAS and len(a) > 3: stem = a[:-1]
    return re.compile(re.escape(stem))

_S: dict = {}

def _parse(path: str, crops: dict, recs: list, problems: list) -> None:
    cur: Crop | None = None; n = Counter()
    for ln, raw in enumerate(open(path, encoding="utf-8"), 1):
        line = raw.strip()
        if not line or line.startswith("#"): continue
        if line.startswith("@crop"):
            cur = Crop(line.split(None, 1)[1].strip()); crops[cur.key] = cur; continue
        m = re.match(r"^([a-z]+)(?:\s*\(([^)]*)\))?\s*:\s*(.+)$", line)
        if not m or cur is None: problems.append(f"{os.path.basename(path)}:{ln}: not understood"); continue
        key, stage, val = m.group(1), (m.group(2) or "").strip(), m.group(3).strip()
        if key == "category":
            if val not in CATEGORIES: problems.append(f"{os.path.basename(path)}:{ln}: unknown category {val}")
            cur.category = val
        elif key == "scientific": cur.scientific = val
        elif key == "authority": cur.authority = val
        elif key == "roman": cur.roman = [x.strip() for x in val.split(",") if x.strip()]
        elif key == "names":
            for part in val.split(";"):
                if "=" in part:
                    l, v = part.split("=", 1); l = l.strip()
                    if l in LANGS: cur.names[l] = [x.strip() for x in v.split(",") if x.strip()]
        elif key in TOPICS:
            name, text = "", val
            if key in NAMED:
                bits = [b.strip() for b in val.split("|")]
                name = bits[0]
                if key == "special": text = " ".join(bits[1:]) or bits[0]
                elif key == "deficiency": text = f"{name} deficiency. Signs: {bits[1] if len(bits) > 1 else ''}" + (f" What helps: {bits[2]}" if len(bits) > 2 else "")
                else:
                    lab = {"pest": "Insect pest", "disease": "Disease", "disorder": "Problem"}[key]
                    text = f"{lab}: {name}. Signs: {bits[1] if len(bits) > 1 else ''}" + (f" Management: {bits[2]}" if len(bits) > 2 else "")
            n[key] += 1
            recs.append(Rec(f"kb-{cur.key}-{key}-{n[key]}", cur.key, cur.category, key, name, text, stage, cur.display, cur.authority))
        else: problems.append(f"{os.path.basename(path)}:{ln}: unknown field '{key}'")

def reload(directory: str | None = None) -> dict:
    d = directory or _default_dir(); crops: dict = {}; recs: list = []; problems: list = []
    for f in sorted(glob.glob(os.path.join(d, "*.crops.txt"))): _parse(f, crops, recs, problems)
    for r in recs: r.display = crops[r.crop].display; r.authority = crops[r.crop].authority; r.category = crops[r.crop].category
    aliases = []                                                        # (length, regex, crop key, surface form): longest first
    for c in crops.values():
        for lang, names in c.names.items():
            for a in names:
                rx = _alias_regex(a if (lang != "en" or a.endswith("$")) else a + "$")
                if rx: aliases.append((len(norm(a.rstrip("$"))), rx, c.key, a.rstrip("$")))
        for a in c.roman:
            rx = _alias_regex(a)
            if rx: aliases.append((len(norm(a.rstrip("$"))), rx, c.key, a.rstrip("$")))
    aliases.sort(key=lambda x: -x[0])
    toks = [Counter(_tokens(f"{r.text} {r.name} {r.name} {TOPICS[r.topic]} {r.stage}")) for r in recs]
    inv = defaultdict(list)
    for i, t in enumerate(toks):
        for w in t: inv[w].append(i)
    by_crop = defaultdict(list)
    for i, r in enumerate(recs): by_crop[r.crop].append(i)
    _S.clear(); _S.update(dir=d, crops=crops, recs=recs, aliases=aliases, toks=toks, inv=inv, by_crop=by_crop, problems=problems,
                          lens=[sum(t.values()) for t in toks], avg=(sum(sum(t.values()) for t in toks) / len(toks)) if toks else 1.0)
    return _S

def _state() -> dict: return _S if _S else reload()
def crops() -> dict: return _state()["crops"]
def records(crop: str | None = None) -> list: s = _state(); return [s["recs"][i] for i in s["by_crop"].get(crop, [])] if crop else list(s["recs"])

def identify(text: str | None) -> list[str]:
    """Crop keys mentioned in `text`, in order of appearance. Longest alias wins and its span is masked, so a short name inside a longer one never fires."""
    if not text: return []
    t = norm(text)
    for p in IGNORE: t = t.replace(p, " " * len(p))
    s = _state(); found = []
    for _, rx, key, _a in s["aliases"]:
        for m in list(rx.finditer(t)):
            if "\x00" in t[m.start():m.end()]: continue
            found.append((m.start(), key)); t = t[:m.start()] + "\x00" * (m.end() - m.start()) + t[m.end():]
    out = []
    for _, k in sorted(found):
        if k not in out: out.append(k)
    return out

def matched_word(text: str, crop: str) -> str | None:
    """The farmer's own word for `crop` in `text` (used to speak back their word, not ours)."""
    t = norm(text)
    for _, rx, key, a in _state()["aliases"]:
        if key == crop and rx.search(t): return a
    return None

# ---------------------------------------------------------------------------------------------------------------------------------------- concept lexicon
# concept -> (English search words added to the query, topics to boost, trigger fragments in six languages + common Romanised spellings).
# AI-written word lists, NOT reviewed by native speakers: extend from real farmer queries.
CONCEPTS = {
 "yellow": ("yellow yellowing pale chlorosis", ("deficiency", "disease", "water"), ["yellow", "pale", "chlorosis", "पीला", "पीली", "पीले", "पीलापन", "పసుపు", "மஞ்சள", "ಹಳದಿ", "മഞ്ഞ", "peela", "peeli", "peele", "pasupu", "manjal", "haladi"]),
 "curl": ("curl curling crinkle curled", ("pest", "disease"), ["curl", "crinkl", "मुड़", "सिकुड़", "कुकड़", "ముడత", "ముడుచు", "சுருள", "சுருண்ட", "ಮುದುಡ", "ಮುಟುರು", "ಸುರುಳಿ", "ചുരുള", "കുരുടി", "ചുരുണ്ട"]),
 "spots": ("spot spots lesion", ("disease",), ["spot", "lesion", "धब्ब", "మచ్చ", "புள்ளி", "ಚುಕ್ಕೆ", "ಕಲೆ", "പുള്ളി", "dhabb", "machcha", "pulli", "chukke"]),
 "drop": ("drop dropping shedding falling fall", ("disorder", "pest", "water"), ["drop", "shed", "falling", "fall off", "झड़", "गिर", "రాలి", "రాలు", "రాల", "உதிர", "ಉದುರ", "കൊഴി", "jhad", "gir rahe", "raali", "raalu", "udir", "udur", "kozhi"]),
 "flower": ("flower flowering bud", ("disorder", "stages"), ["flower", "bloom", "square", "फूल", "పూత", "పువ్వ", "పూల", "பூக்", "பூவ", "ಹೂ", "പൂ", "phool", "poota", "puvvu", "hoovu"]),
 "fruit": ("fruit fruits boll pod", ("disorder", "pest"), ["fruit", "boll", "फल", "टिंड", "కాయ", "పండ్ల", "పిందె", "காய", "பழ", "பிஞ்சு", "ಕಾಯಿ", "ಹಣ್ಣ", "കായ", "പഴ", "phal", "kaaya", "pinde", "kaayi", "hannu"]),
 "pest": ("pest insect caterpillar borer larva", ("pest", "ipm"), ["pest", "insect", "worm", "caterpillar", "bug", "borer", "कीड़", "कीट", "इल्ली", "सुंडी", "పురుగు", "பூச்சி", "புழு", "ಕೀಟ", "ಹುಳ", "കീട", "പുഴു", "माहू", "चेपा", "तेला", "मक्खी", "దోమ", "పేనుబంక", "அசுவினி", "ಹೇನು", "മുഞ്ഞ", "aphid", "thrips", "whitefly", "mite", "hopper", "keeda", "keede", "purugu", "poochi", "puzhu", "keeta", "hula"]),
 "disease": ("disease fungus infection", ("disease", "ipm"), ["disease", "fung", "infect", "रोग", "बीमारी", "తెగులు", "తెగుళ్ల", "రోగ", "நோய", "ರೋಗ", "രോഗ", "rog", "bimari", "tegulu", "noi", "roga"]),
 "wilt": ("wilt wilting drooping", ("disease", "water"), ["wilt", "droop", "मुरझा", "उकठा", "వాడి", "వాడు", "வாட", "ಬಾಡ", "ಸೊರಗ", "വാട", "murjha", "vaadi", "vaadu"]),
 "dry": ("drying dry dried scorch", ("disease", "water", "weather"), ["dry", "dried", "scorch", "burn", "सूख", "झुलस", "ఎండి", "ఎండు", "காய்ந்த", "கருக", "ಒಣಗ", "ഉണങ്ങ", "sookh", "endi", "onagi", "unang"]),
 "rot": ("rot rotting decay", ("disease",), ["rot ", "rots", "rotting", "rotten", "rotted", "decay", "सड़", "गल ", "కుళ్ళ", "కుళ్ల", "அழுக", "ಕೊಳೆ", "ചീയ", "അഴുക", "sad raha", "kullu", "azhug", "kole"]),
 "stunt": ("stunted growth poor", ("deficiency", "lowyield", "disease"), ["stunt", "not growing", "poor growth", "बढ़वार", "बौना", "बढ़ नहीं", "ఎదుగుదల", "గిడస", "வளர்ச்சி", "ಬೆಳವಣಿಗೆ", "ಕುಂಠಿತ", "വളർച്ച", "മുരടി"]),
 "holes": ("hole holes eaten bore feeding", ("pest",), ["hole", "eaten", "eating", "chew", "bore", "छेद", "రంధ్ర", "తొలుచ", "తింటు", "துளை", "ರಂಧ್ರ", "ಕೊರೆ", "ദ്വാര", "തുരക്ക", "തുള"]),
 "pods": ("pod pods pegging filling empty", ("disorder", "special", "nutrient", "lowyield"), ["pod", "peg", "grain fill", "ಕಾಯಿ ಆಗ", "ಕಾಯಿ ಕಟ್ಟ", "కాయలు రావ", "కాయలు కాయ", "காய் பிடி", "കായ പിടി", "फली", "दाना", "గింజ", "కాయలు", "மணி", "காய்கள", "ಕಾಳು", "മണി", "phali", "daana", "ginja"]),
 "water": ("irrigation water watering moisture", ("water",), ["irrigat", "water", "moisture", "सिंचाई", "पानी", "నీరు", "నీటి", "తడి", "நீர", "தண்ணீர", "பாசன", "ನೀರು", "ನೀರಾವರಿ", "വെള്ളം", "ജലസേചന", "നനയ", "നനക്ക", "sinchai", "paani", "neeru", "thanneer", "vellam"]),
 "fertilizer": ("fertilizer nutrient manure nutrition", ("nutrient", "deficiency"), ["fertili", "nutrient", "manure", "compost", "खाद", "उर्वरक", "ఎరువు", "உரம", "ಗೊಬ್ಬರ", "വളം", "വളപ്രയോഗ", "khaad", "khad", "eruvu", "uram", "gobbara", "valam"]),
 "sowing": ("sowing planting season sow", ("season", "planting", "seed"), ["sow", "planting", "when to plant", "when to grow", "season", "transplant", "बुवाई", "बुआई", "रोपाई", "बोना", "విత్త", "నాటు", "నాట్లు", "நடவு", "விதைப்பு", "ಬಿತ್ತನೆ", "ನಾಟಿ", "വിത", "നടീൽ", "നടുക", "buwai", "buvai", "ropai", "vittanam", "naatlu", "nadavu", "bittane"]),
 "harvest": ("harvest harvesting maturity mature ripe", ("harvest",), ["harvest", "matur", "ripe", "pick", "कटाई", "तुड़ाई", "पकने", "కోత", "அறுவடை", "ಕೊಯ್ಲು", "ಕಟಾವು", "വിളവെടുപ്പ", "കൊയ്ത്ത", "katai", "kota", "aruvadai", "koylu"]),
 "storage": ("storage store storing post-harvest", ("postharvest",), ["storage", "store", "storing", "post-harvest", "post harvest", "भंडारण", "నిల్వ", "சேமி", "ಸಂಗ್ರಹ", "ಶೇಖರ", "സംഭരണ", "സൂക്ഷി", "bhandaran", "nilva"]),
 "weeds": ("weed weeds weeding", ("weeds",), ["weed", "खरपतवार", "निराई", "కలుపు", "களைகள", "களை எடு", "களைக்", "களை கட்டு", "ಕಳೆ ", "ಕಳೆಗಳ", "ಕಳೆನಾಶ", "കളകൾ", "കളശല്യ", "കള നിയന്ത്ര", "കള പറി", "kharpatwar", "kalupu", "kalai"]),
 "yield": ("yield low poor production", ("lowyield",), ["yield", "production is low", "low production", "पैदावार", "उपज", "దిగుబడి", "மகசூல", "ಇಳುವರಿ", "വിളവ്", "paidavar", "upaj", "digubadi", "magasool", "iluvari"]),
 "soil": ("soil", ("soil", "nutrient"), ["soil", "मिट्टी", "నేల", "మట్టి", "மண்", "ಮಣ್ಣ", "മണ്ണ", "mitti", "nela", "mannu"]),
 "weather": ("rain drought heat frost flood wind cold weather", ("weather", "climate"), ["rain", "drought", "heat", "frost", "flood", "cyclone", "wind", "weather", "climate", "temperature", "cold", "बारिश", "सूखा", "पाला", "गर्मी", "ओला", "వర్ష", "వాన", "కరువు", "వేడి", "மழை", "வறட்சி", "வெப்ப", "ಮಳೆ", "ಬರ ", "ಬಿಸಿ", "മഴ", "വരൾച്ച", "ചൂട", "baarish", "barish", "varsham", "mazhai"]),
 "seed": ("seed variety treatment nursery seedling", ("seed", "planting", "special"), ["seed", "variet", "nursery", "seedling", "बीज", "नर्सरी", "पौध", "విత్తన", "నారు", "விதை", "நாற்று", "ಬೀಜ", "ಸಸಿ", "വിത്ത", "തൈ", "ഞാറ", "beej", "vittanalu", "naaru", "vithai"]),
 "ratoon": ("ratoon", ("special",), ["ratoon", "पेड़ी", "मोढ़ी", "కార్శి", "மறுதாம்பு", "ಕೂಳೆ"]),
 "manage": ("management control integrated prevent", ("ipm",), ["manage", "control", "prevent", "नियंत्रण", "रोकथाम", "నివారణ", "నియంత్రణ", "கட்டுப்ப", "ನಿಯಂತ್ರಣ", "ನಿರ್ವಹಣೆ", "നിയന്ത്രണ"]),
 "organic": ("organic sustainable natural intercrop", ("sustainable", "ipm"), ["organic", "sustainab", "natural farming", "intercrop", "जैविक", "సేంద్రియ", "இயற்கை", "அங்கக", "ಸಾವಯವ", "ജൈവ", "jaivik", "sendriya", "savayava"]),
}

_STOPW = set("a an the of to in on at is are was were be been it its this that these those and or but for with from by as my our your i we you they he she not no do does did have has had can could should would will what why how when which who there their them then than so if into about over under very more most some any me crop plant plants field farm tell give please problem doing get got".split())
def _stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3: return w[: -len(suf)]
    return w
def _tokens(text: str) -> list[str]: return [_stem(w) for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in _STOPW]

def _trigger_rx(trig) -> re.Pattern:
    """English / Romanised triggers match at a word START ('heat' must not fire inside 'wheat'); native-script fragments match anywhere (suffixes are glued on)."""
    parts = []
    for x in sorted(trig, key=len, reverse=True):
        n = norm(x) + (" " if x.endswith(" ") else "")
        parts.append((r"(?<![a-z])" if n.strip().isascii() else "") + re.escape(n))
    return re.compile("|".join(parts))
_CONCEPT_RX = {c: _trigger_rx(v[2]) for c, v in CONCEPTS.items()}

def concepts(text: str) -> list[str]:
    t = " " + norm(text) + " "
    return [c for c, rx in _CONCEPT_RX.items() if rx.search(t)]

def search(query: str, crop=None, k: int = 5, min_score: float = 0.0) -> list[dict]:
    """Best records for `query` (any of the six languages, or the English query the LLM wrote). `crop`: a registry key, a list of keys, or a crop NAME in any language;
    when omitted, crops are identified from the query itself. Returns [{doc, score, crop_match, concepts}], best first. With a known crop only that crop's records
    are scored; with none, the inverted index scores every crop and results are flagged crop_match=False (the caller should ask which crop)."""
    s = _state(); recs = s["recs"]
    if isinstance(crop, str): keys = [crop] if crop in s["crops"] else identify(crop)
    else: keys = [c for c in (crop or []) if c in s["crops"]]
    if not keys: keys = identify(query)
    cons = concepts(query); boost = Counter()
    for c in cons:
        for i, tp in enumerate(CONCEPTS[c][1]): boost[tp] += 1.0 if i == 0 else 0.6
    q = Counter(_tokens(query + " " + " ".join(CONCEPTS[c][0] for c in cons)))
    for kx in keys:                                                      # the crop's own name is not a search word once the crop is known ('ragi' must not pull in every record that says ragi)
        for w in _tokens(" ".join(s["crops"][kx].names.get("en", []) + [a.rstrip("$") for a in s["crops"][kx].roman])): q.pop(w, None)
    cand = [i for kx in keys for i in s["by_crop"].get(kx, [])] if keys else sorted({i for w in q for i in s["inv"].get(w, [])})
    N = len(recs) or 1; avg = s["avg"]; out = []
    for i in cand:
        t = s["toks"][i]; sc = 0.0
        for w, qf in q.items():
            f = t.get(w)
            if not f: continue
            idf = math.log(1 + (N - len(s["inv"][w]) + 0.5) / (len(s["inv"][w]) + 0.5))
            sc += idf * f * 2.4 / (f + 1.4 * (0.4 + 0.6 * s["lens"][i] / avg))
        r = recs[i]
        if sc > 0 or boost.get(r.topic): sc += 1.5 * boost.get(r.topic, 0.0)
        if sc > min_score: out.append({"doc": r, "score": round(sc, 3), "crop_match": bool(keys), "concepts": cons})
    out.sort(key=lambda x: -x["score"])
    if keys and not out:                                                 # crop known but nothing specific asked: a short orientation (never an empty answer)
        want = ("season", "climate", "soil", "ipm")
        out = [{"doc": recs[i], "score": 0.0, "crop_match": True, "concepts": cons} for i in s["by_crop"].get(keys[0], []) if recs[i].topic in want]
    return out[:k]

def stats() -> dict:
    s = _state(); cat = Counter(c.category for c in s["crops"].values())
    return {"crops": len(s["crops"]), "records": len(s["recs"]), "by_category": dict(cat), "problems": s["problems"][:20], "verification": NOTE}
