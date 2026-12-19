"""Knowledge retrieval with provenance. Built-in documents are the prototype notes from kb.py (verified=False).
Real sources are added as JSON files in KNOWLEDGE_DIR and are rejected unless they carry full provenance."""
import glob, json, math, os, re
from collections import Counter
from dataclasses import dataclass, field
from . import cropkb, kb

VIRAMAS = "\u094d\u0bcd\u0c4d\u0ccd\u0d4d"
REQUIRED = ("id", "title", "publisher", "url", "date", "crop", "text")
KNOWLEDGE_DIR = os.getenv("KNOWLEDGE_DIR", "/srv/knowledge")
GENERAL_K = int(os.getenv("CROPKB_K", "4"))      # how many general crop-reference records may accompany the source-backed documents (0 switches the crop reference off)

def crop_of(text: str | None):
    """The crop a text talks about: the structured registry first (53 crops, longest alias wins), then the old keyword table."""
    if not text: return None
    try: ks = cropkb.identify(text)
    except Exception: ks = []
    return ks[0] if ks else find_key(text, kb.CROPS)

def match(text: str, aliases):
    """Return the first alias found in text, else None. English aliases match at word starts ('rice' no longer matches 'price');
    an alias ending in a virama also matches its inflected stem."""
    t = text.lower()
    for a in aliases:
        a = a.lower()
        if a.isascii():
            if a.endswith("$"):      # exact-word marker for short Romanised aliases ('dhan$' must not match 'dhanyavad')
                if re.search(r"\b" + re.escape(a[:-1]) + r"\b", t): return a[:-1]
            elif re.search(r"\b" + re.escape(a), t): return a
        elif a in t or (a[-1] in VIRAMAS and a[:-1] in t): return a
    return None

def has(text: str, aliases) -> bool: return match(text, aliases) is not None

def find_key(text: str, table: dict):
    return next((k for k, al in table.items() if has(text, al)), None)

@dataclass
class Doc:
    id: str; title: str; source: str; verified: bool; crop: str; symptoms: list | None
    texts: dict; aliases: list = field(default_factory=list); key: tuple | None = None; url: str = ""
    def passage(self, lang: str) -> str: return self.texts.get(lang) or self.texts["en"]

def _builtin() -> list[Doc]:
    docs = []
    for (crop, sym), case in kb.CASES.items():
        texts = {l: "\n".join(case[s][l] for s in kb.SECTIONS) + "\nFollow-up questions: " + " ".join(case["questions"][l])
                 for l in ("en", "hi", "te", "ta", "kn", "ml") if l in case["questions"] and all(l in case[s] for s in kb.SECTIONS)}
        docs.append(Doc(f"proto-{crop}-{sym}", f"Prototype notes: {crop} {sym}", "Annadaatha prototype notes (NOT verified against ICAR/KVK sources)",
                        False, crop, [sym], texts, key=(crop, sym)))
    return docs

def load_ingested(directory: str):
    docs, rejected = [], []
    for f in sorted(glob.glob(os.path.join(directory, "*.json"))):
        try:
            d = json.load(open(f, encoding="utf-8"))
            missing = [k for k in REQUIRED if not d.get(k)]
            if missing or not isinstance(d["text"], dict) or "en" not in d["text"]: raise ValueError(f"missing {missing or 'text.en'}")
            sy = d.get("symptom"); sy = [sy] if isinstance(sy, str) else sy
            docs.append(Doc(d["id"], d["title"], f'{d["publisher"]}, {d["date"]}, {d["url"]}', True, d["crop"], sy, d["text"], d.get("aliases", []), url=d["url"]))
        except Exception as e:
            rejected.append(f"{os.path.basename(f)}: {e}")
    return docs, rejected

_state: dict = {}
def reload(directory: str | None = None):
    ing, rej = load_ingested(directory or KNOWLEDGE_DIR)
    docs = _builtin() + ing
    grams = {d.id: Counter(_g(" ".join(d.texts.values()))) for d in docs}
    df = Counter(g for c in grams.values() for g in c)
    _state.update(docs=docs, grams=grams, df=df, rejected=rej)

def _g(t: str): t = re.sub(r"\s+", " ", t.lower()); return [t[i:i + 3] for i in range(len(t) - 2)]

def search(query: str, lang: str = "en", k: int = 3) -> list:
    """Gate by crop (and symptom for built-in docs), then rank by character-trigram TF-IDF cosine."""
    if not _state: reload()
    q = query.lower(); n = len(_state["docs"])
    crops = {c for c, al in kb.CROPS.items() if has(q, al)} | set(cropkb.identify(q)); syms = {s for s, al in kb.SYMPTOMS.items() if has(q, al)}
    qv = Counter(_g(q)); idf = lambda g: math.log((n + 1) / (_state["df"].get(g, 0) + 1)) + 1
    out = []
    for d in _state["docs"]:
        if not (d.crop in crops or has(q, d.aliases)): continue
        if d.symptoms and not (set(d.symptoms) & syms): continue
        dv = _state["grams"][d.id]
        num = sum(qv[g] * idf(g) * dv[g] * idf(g) for g in qv if g in dv)
        den = math.sqrt(sum((c * idf(g)) ** 2 for g, c in qv.items())) * math.sqrt(sum((c * idf(g)) ** 2 for g, c in dv.items())) or 1
        out.append((num / den, d))
    return sorted(out, key=lambda x: (not x[1].verified, -x[0]))[:k]   # verified sources first

def stats() -> dict:
    if not _state: reload()
    docs = _state["docs"]; v = sum(d.verified for d in docs)
    return {"documents": len(docs), "verified_sources": v, "prototype_notes": len(docs) - v, "rejected": _state["rejected"], "crop_reference": _safe_cropkb_stats()}

def _safe_cropkb_stats():
    try: return cropkb.stats()
    except Exception as e: return {"error": type(e).__name__}


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# Semantic-ish retrieval for the LLM-first pipeline. The LLM has already turned the farmer's (dialect / Romanised / code-mixed / misspelt) words into a clean ENGLISH query,
# so matching happens in one language. There is NO hard gate on crop/symptom keyword lists: every document is scored, the crop only adds a boost.
# This is lexical (word + trigram TF-IDF) over the English text, NOT a neural embedding model; see docs/CONVERSATION_INTELLIGENCE.md for the limits.
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
_STOP = set("a an the of to in on at is are was were be been it its this that these those and or but for with from by as my our your i we you they he she not no do does did have has had can could should would will what why how when which who whom there their them then than so if into about over under very more most some any".split())
def _w(t: str): return [w for w in re.findall(r"[a-z]{3,}", t.lower()) if w not in _STOP]
_w_state: dict = {}

def _word_index():
    if _w_state.get("n") == id(_state.get("docs")): return _w_state
    docs = _state["docs"]; toks = {d.id: Counter(_w(d.passage("en") + " " + d.title)) for d in docs}
    df = Counter(w for c in toks.values() for w in c); _w_state.update(n=id(docs), toks=toks, df=df); return _w_state

def crop_key(name: str | None):
    """Map a crop name the LLM gave (any language / spelling) to a knowledge-base crop key, if one exists. Used as a boost, never as a gate."""
    return crop_of(name)

def search_semantic(query: str, crop: str | None = None, k: int = 4, min_score: float = 0.12, general_k: int | None = None) -> list[dict]:
    """Source-backed documents first (ranked as before), then up to `general_k` records of the structured crop reference for the SAME crop.
    General records are only added when the crop is known: with no crop the right move is to ask which crop, not to mix advice from several."""
    out = _search_sourced(query, crop, k, min_score)
    gk = GENERAL_K if general_k is None else general_k
    if gk > 0:
        try:
            keys = (cropkb.identify(crop) if crop else []) or cropkb.identify(query)
            if keys:
                seen = {r["doc"].id for r in out}
                out = [r for r in out if not (r["crop_match"] is False and r["doc"].crop != keys[0] and r["score"] < 0.6)]     # a weak other-crop passage is no longer needed once the crop has its own records
                out += [{"doc": h["doc"], "score": h["score"], "crop_match": True, "general": True} for h in cropkb.search(query, keys[:1], k=gk) if h["doc"].id not in seen]
        except Exception:
            pass                                                         # the crop reference is a support: a problem there must never break an answer
    return out

def _search_sourced(query: str, crop: str | None = None, k: int = 4, min_score: float = 0.12) -> list[dict]:
    """Rank EVERY document against an English query. Returns [{doc, score, crop_match}] best first.
    crop_match=False documents are about a different crop than the farmer's: they are kept only if strongly similar, flagged, and capped at one."""
    if not _state: reload()
    ix = _word_index(); docs = _state["docs"]; n = len(docs); ck = crop_key(crop)
    qw = Counter(_w(query)); qg = Counter(_g(query.lower()))
    idfw = lambda w: math.log((n + 1) / (ix["df"].get(w, 0) + 1)) + 1; idfg = lambda g: math.log((n + 1) / (_state["df"].get(g, 0) + 1)) + 1
    def cos(a, b, idf):
        num = sum(a[t] * idf(t) * b[t] * idf(t) for t in a if t in b)
        den = (math.sqrt(sum((c * idf(t)) ** 2 for t, c in a.items())) * math.sqrt(sum((c * idf(t)) ** 2 for t, c in b.items()))) or 1
        return num / den
    scored = []
    for d in docs:
        lex = 0.6 * cos(qw, ix["toks"][d.id], idfw) + 0.4 * cos(qg, _state["grams"][d.id], idfg) if (qw or qg) else 0.0
        unknown = bool(crop) and not ck                                  # the farmer named a crop that no table knows (e.g. dragon fruit): nothing may be presented as "their crop"
        match_crop = bool(ck and d.crop == ck) or (not ck and not unknown and (has(query, [d.crop]) or has(query, d.aliases)))
        cross = (bool(ck) and d.crop != ck) or unknown
        if cross and lex < 0.25: continue
        if lex < min_score and not (match_crop and lex >= min_score / 2): continue
        scored.append({"doc": d, "score": round(lex + (0.25 if match_crop else 0.0) + (0.02 if d.verified else 0.0), 4), "crop_match": not cross})
    scored.sort(key=lambda x: (not x["crop_match"], -x["score"]))
    out, cross_seen = [], 0
    for r in scored:
        if not r["crop_match"]:
            if cross_seen: continue
            cross_seen += 1
        out.append(r)
        if len(out) >= k: break
    return out
