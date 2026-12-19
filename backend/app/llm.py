"""LLM provider (Groq, OpenAI-compatible). Disabled unless GROQ_API_KEY is set.
Automatically falls back to llama-3.3-70b-versatile if a reasoning model exhausts its token budget on Indic scripts."""
import json, os, threading, time, urllib.error, urllib.request
from .lang import LANGUAGES
from . import timing
URL = os.getenv("LLM_URL", "https://api.groq.com/openai/v1/chat/completions")
FALLBACK_MODEL = os.getenv("GROQ_FALLBACK_MODEL", "llama-3.3-70b-versatile").split("#")[0].strip()
SYSTEM = ("You are Annadaatha AI, a patient, practical agricultural assistant for small farmers in India, in an ONGOING spoken conversation.\n"
 "SCOPE: ONLY answer questions about farming, crops, seeds, soil health, organic or natural farming inputs, pests, plant diseases, irrigation, weather impact on crops, livestock, or agricultural markets. "
 "If the user asks about anything unrelated to agriculture (such as sports, celebrities, movies, politics, coding, or general trivia), do NOT answer the off-topic question—reply politely in 1 to 2 short sentences in {language} saying you are Annadaatha AI, a dedicated farming advisor, and ask them to ask about their crops, soil health, pests, or organic farming.\n"
 "LANGUAGE: reply ONLY in {language} ({code}), written in its own script, in simple spoken words, under 120 words. Never switch language, even if earlier messages were in another language, and never translate into another language. "
 "If the user speaks or types in a different language than {language}, do NOT say you only speak {language}; instead reply in {language} politely asking them to speak in {language} or switch languages using the language selector at the top.\n"
 "CONVERSATION: resolve short follow-ups such as 'it', 'that', 'which fertilizer', 'how much', 'what if it rains tomorrow' using the conversation and FARMER CONTEXT. Never ask the farmer to repeat what they already told you. "
 "If the farmer changes crop, forget advice about the old crop.\n"
 "RULES: Use ONLY the EVIDENCE below and mention the source name (for example TNAU) when you rely on it. Give useful guidance in your FIRST reply: likely causes in plain words, what to check, safe next steps, and when to contact the local KVK or agricultural officer. "
 "Never state an uncertain diagnosis as fact. Ask at most ONE short question, only if the answer would change your advice. "
 "NEVER give any amount, dose, concentration, schedule or product name for fertilizers or pesticides. If asked which fertilizer or how much, explain what the evidence says about the nutrient problem, say you cannot give amounts, and say what decides them (soil test, product label, local KVK advice). "
 "If the evidence is not enough, say so honestly. {extra}\nFARMER CONTEXT: {context}\nEVIDENCE:\n{evidence}")

class LLMError(Exception): pass
_local = threading.local()

def _key() -> str: return os.getenv("GROQ_API_KEY", "").split("#")[0].strip().strip("\"'")
def configured() -> bool: return bool(_key())
def model() -> str: return os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").split("#")[0].strip()
def last_timing() -> dict: return getattr(_local, "t", {})

def build_messages(history: list[dict], passages: list[str], lang: str, simplify: bool = False, context: dict | None = None) -> list[dict]:
    extra = "The farmer did not understand. Explain your previous answer again in very simple, short sentences." if simplify else ""
    ctx = "; ".join(f"{k}: {v}" for k, v in (context or {}).items() if v) or "none yet"
    system = SYSTEM.format(language=LANGUAGES[lang], code=lang, evidence="\n---\n".join(passages), extra=extra, context=ctx)
    hist = [{"role": "system", "content": m["role"] == "user" and m["content"][:600] or m["content"][:600]} for m in history[-8:]]
    return [{"role": "system", "content": system}] + hist + [{"role": "system", "content": f"Reminder: answer in {LANGUAGES[lang]} ({lang}) only, and only about farming and agriculture."}]

def _payload(messages, extras: bool, opts: dict | None = None) -> bytes:
    o = opts or {}; name = o.get("model") or model()
    p = {"model": name, "messages": messages, "temperature": o.get("temperature", 0.2), "max_tokens": o.get("max_tokens") or int(os.getenv("LLM_MAX_TOKENS", "1500")),
         "stream": o["stream"] if "stream" in o else os.getenv("LLM_STREAM", "true") != "false"}
    if extras and o.get("json_mode"): p["response_format"] = {"type": "json_object"}
    if extras and name.startswith("openai/gpt-oss"): p["reasoning_effort"] = os.getenv("LLM_REASONING_EFFORT", "low")
    return json.dumps(p).encode()

def _read(resp, t0, used_model: str) -> str:
    t = {"model": used_model}
    if "event-stream" not in (resp.headers.get("Content-Type") or ""):
        out = json.load(resp)["choices"][0]["message"]; text = (out.get("content") or "").strip()
        t.update(first_token_ms=None, first_content_ms=None, total_ms=round((time.perf_counter() - t0) * 1000)); _local.t = t; return text
    parts, first_any, first_content, reasoning = [], None, None, 0
    for raw in resp:
        line = raw.decode("utf-8", "ignore").strip()
        if not line.startswith("data:"): continue
        data = line[5:].strip()
        if data == "[DONE]": break
        d = (json.loads(data).get("choices") or [{}])[0].get("delta") or {}
        now = round((time.perf_counter() - t0) * 1000)
        if (d.get("content") or d.get("reasoning")) and first_any is None: first_any = now
        if d.get("reasoning"): reasoning += len(d["reasoning"])
        if d.get("content"):
            if first_content is None: first_content = now
            parts.append(d["content"])
    t.update(first_token_ms=first_any, first_content_ms=first_content, total_ms=round((time.perf_counter() - t0) * 1000), reasoning_chars=reasoning); _local.t = t
    return "".join(parts).strip()

def complete(messages: list[dict], *, json_mode: bool = False, model_name: str | None = None, temperature: float | None = None, max_tokens: int | None = None, total_timeout: float | None = None) -> str:
    opts = {"json_mode": json_mode, "model": model_name or model(), "max_tokens": max_tokens}
    if temperature is not None: opts["temperature"] = temperature
    if json_mode: opts["stream"] = False
    key = "Bearer " + _key(); extras = True; t0 = time.perf_counter(); deadline = t0 + (total_timeout or float(os.getenv("LLM_TOTAL_TIMEOUT", "45")))
    for attempt in range(3):
        req = urllib.request.Request(URL, data=_payload(messages, extras, opts), headers={"Authorization": key, "Content-Type": "application/json", "User-Agent": "annadata-ai/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=max(3.0, min(float(os.getenv("LLM_TIMEOUT", "30")), deadline - time.perf_counter()))) as r:
                text = _read(r, t0, opts["model"])
            if not text:
                if attempt < 2 and FALLBACK_MODEL and opts["model"] != FALLBACK_MODEL:
                    timing.emit("llm_empty_fallback", from_model=opts["model"], to_model=FALLBACK_MODEL)
                    opts["model"] = FALLBACK_MODEL; extras = True; continue
                raise LLMError("empty_response")
            timing.emit("llm", **last_timing()); return text
        except urllib.error.HTTPError as e:
            if e.code == 400 and extras: extras = False; continue
            if (e.code == 429 or e.code >= 500) and attempt < 2 and time.perf_counter() < deadline:
                if opts["model"] != FALLBACK_MODEL and FALLBACK_MODEL:
                    opts["model"] = FALLBACK_MODEL
                try: time.sleep(min(float(e.headers.get("retry-after") or 1), 3))
                except ValueError: time.sleep(1)
                continue
            raise LLMError({401: "bad_api_key", 429: "rate_limited"}.get(e.code, f"http_{e.code}"))
        except LLMError: raise
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt == 2 or time.perf_counter() >= deadline: raise LLMError("unreachable")
        except (KeyError, IndexError, json.JSONDecodeError): raise LLMError("bad_response")
        except ValueError: raise LLMError("bad_api_key")
    raise LLMError("unreachable")