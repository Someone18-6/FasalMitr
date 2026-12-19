"""One command to validate the updated application ON THE DEPLOYMENT MACHINE and write VALIDATION_RESULTS.md with real results.

    python scripts/validate_deployment.py --api http://localhost:8080 --indicf5 http://localhost:8765            # everything
    python scripts/validate_deployment.py --only tests,frontend                                                    # chosen steps
    python scripts/validate_deployment.py --only fallback        # run AFTER you stop the IndicF5 service, to prove the fallback

Steps: tests (full backend pytest incl. FastAPI HTTP tests) | frontend (npm ci, vitest, TypeScript build) | compose (docker compose up, wait for health) |
indicf5 (model loaded, warm-up done, one clip per language saved) | stt (baseline vs tuned on audio_samples, WER/CER, latency, CPU/RAM) | tts (per-language first-audio and
total latency, clips saved) | greeting (generate the 12 static clips, check they are served) | e2e (question -> thanks -> NO -> continue -> thanks -> YES -> signature, six languages, over HTTP) |
chat (stage latencies) | fallback (IndicF5 stopped: a clip must still come back).
A step that cannot run is reported as SKIPPED or FAILED with the reason; nothing is assumed to pass. Audio QUALITY is not judged by this script: the report ends with a
listening sheet that a person must fill in for every language. INDICF5_API_TOKEN is read from the environment and never written to the report."""
import argparse, json, os, subprocess, sys, time, urllib.request
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); PY = sys.executable
ALL = ["tests", "frontend", "compose", "indicf5", "voice", "stt", "tts", "greeting", "e2e", "chat"]
ap = argparse.ArgumentParser(); ap.add_argument("--api", default="http://localhost:8080"); ap.add_argument("--indicf5", default=os.getenv("INDICF5_URL", "http://localhost:8765"))
ap.add_argument("--only", default=",".join(ALL)); ap.add_argument("--repeat", type=int, default=3); A = ap.parse_args(); API = A.api.rstrip("/"); RES = []
LANGS = ["en", "hi", "te", "ta", "kn", "ml"]

def record(step, status, detail): RES.append((step, status, detail)); print(f"[{status}] {step}: {detail[:300]}", flush=True)
def run(step, cmd, cwd=ROOT, timeout=3600):
    t = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
        tail = "\n".join((p.stdout + "\n" + p.stderr).strip().splitlines()[-12:])
        record(step, "PASS" if p.returncode == 0 else "FAILED", f"exit {p.returncode}, {round(time.time() - t)} s\n{tail}"); return p.returncode == 0
    except FileNotFoundError as e: record(step, "SKIPPED", f"command not found: {e}"); return False
    except subprocess.TimeoutExpired: record(step, "FAILED", f"timed out after {timeout} s"); return False
def http(url, body=None, headers=None, timeout=600):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r: return r.read(), dict(r.headers)
def j(url, body=None, headers=None): return json.loads(http(url, body, headers)[0])
steps = [s.strip() for s in A.only.split(",") if s.strip()]

if "tests" in steps: run("backend tests (pytest, incl. HTTP layer)", [PY, "-m", "pytest", "-q", "backend"])
if "frontend" in steps:
    if run("frontend: npm ci", "npm ci", cwd=os.path.join(ROOT, "frontend")):
        run("frontend: vitest", "npm test", cwd=os.path.join(ROOT, "frontend")); run("frontend: TypeScript check + production build", "npm run build", cwd=os.path.join(ROOT, "frontend"))
if "compose" in steps:
    if run("docker compose up --build", "docker compose up -d --build", timeout=5400):
        ok = None
        for _ in range(90):
            try: ok = j(API + "/api/health"); break
            except Exception: time.sleep(4)
        if ok: record("backend health after compose", "PASS" if ok.get("status") == "ok" and ok["knowledge"].get("rejected") == [] else "FAILED",
                      json.dumps({"speech": ok.get("speech", {}).get("loaded"), "llm_configured": ok.get("llm"), "knowledge": {k: ok["knowledge"].get(k) for k in ("verified_sources", "rejected")}, "crops": (ok["knowledge"].get("crop_reference") or {}).get("crops"), "tts": ok.get("tts")}))
        else: record("backend health after compose", "FAILED", f"{API}/api/health did not answer within 6 minutes")
if "indicf5" in steps or "fallback" in steps:
    tok = os.getenv("INDICF5_API_TOKEN", ""); hdr = {"Authorization": "Bearer " + tok} if tok else {}
    try: h = j(A.indicf5.rstrip("/") + "/health", headers=hdr)
    except Exception as e: h = None; record("IndicF5 service reachable", "FAILED" if "indicf5" in steps else "PASS", f"{type(e).__name__}: {e}" + ("" if "indicf5" in steps else " (expected: the service is stopped for the fallback check)"))
    if h and "indicf5" in steps:
        langs = h.get("languages", {}); record("IndicF5 model loaded", "PASS" if h.get("model_loaded") else "FAILED", json.dumps({"device": h.get("device"), "settings": h.get("settings")}))
        want = [l for l in LANGS[1:] if langs.get(l, {}).get("available")]; record("IndicF5 reference clips configured", "PASS" if len(want) == 5 else "FAILED", ("server is the OLD single-reference version (no 'languages' in /health): start indicf5_service/start_indicf5.ps1 | " if "languages" not in h else "") + json.dumps({l: {k: v for k, v in (langs.get(l) or {}).items() if k in ("available", "reason")} for l in LANGS[1:]}, ensure_ascii=False))
        for _ in range(60):
            if set(want) <= set(h.get("warm", [])): break
            time.sleep(5); h = j(A.indicf5.rstrip("/") + "/health", headers=hdr)
        record("IndicF5 warm-up", "PASS" if want and set(want) <= set(h.get("warm", [])) else "FAILED", f"warm languages: {h.get('warm')}; expected {want}; stats {h.get('stats')}")
if "voice" in steps:
    # The real chain, language by language: backend /api/tts -> IndicF5 service -> model -> WAV -> backend. A language PASSES only if the clip is a valid WAV AND the
    # backend says IndicF5 made it (X-TTS-Engine). A fallback voice is reported as FALLBACK, never as a pass. Clips are saved for listening.
    import io, wave
    TXT = {"en": "Good morning. How is your crop today?", "hi": "नमस्ते किसान भाई, आज आपकी फसल कैसी है?", "te": "నమస్కారం రైతు సోదరా, ఈ రోజు మీ పంట ఎలా ఉంది?", "ta": "வணக்கம் விவசாயி, இன்று உங்கள் பயிர் எப்படி இருக்கிறது?",
           "kn": "ನಮಸ್ಕಾರ ರೈತ ಬಂಧು, ಇಂದು ನಿಮ್ಮ ಬೆಳೆ ಹೇಗಿದೆ?", "ml": "നമസ്കാരം കർഷക സുഹൃത്തേ, ഇന്ന് നിങ്ങളുടെ വിള എങ്ങനെയുണ്ട്?"}
    os.makedirs(os.path.join(ROOT, "validation_audio"), exist_ok=True)
    try: st = j(API + "/api/tts/status")
    except Exception as e: st = {}; record("backend TTS status", "FAILED", f"{type(e).__name__}: {e}")
    for l in LANGS:
        why = ((st.get("languages") or {}).get(l) or {}).get("reason") or ""
        try:
            t = time.perf_counter(); b, hd = http(API + "/api/tts", {"text": f"{TXT[l]} {int(time.time()) % 10000}", "language": l}); ms = round((time.perf_counter() - t) * 1000)
            eng = hd.get("X-TTS-Engine") or hd.get("x-tts-engine") or "?"
            with wave.open(io.BytesIO(b)) as w: secs = round(w.getnframes() / w.getframerate(), 2); rate = w.getframerate()
            open(os.path.join(ROOT, "validation_audio", f"voice_{l}_{eng}.wav"), "wb").write(b)
            want = l != "en"; ok = secs > 0.5 and (eng == "indicf5_local" if want else True)
            record(f"speech generation [{l}]", "PASS" if ok and want else ("FALLBACK" if secs > 0.5 else "FAILED"),
                   f"engine={eng}, {secs} s of audio at {rate} Hz in {ms} ms, saved validation_audio/voice_{l}_{eng}.wav" + (f" | fallback because: {hd.get('X-TTS-Fallback') or why}" if eng != "indicf5_local" else "") + (" | English is not an IndicF5 language" if l == "en" else ""))
        except Exception as e: record(f"speech generation [{l}]", "FAILED", f"no audio: {type(e).__name__}: {e} | status says: {why}")
    tok = os.getenv("INDICF5_API_TOKEN", "")
    if not tok: record("IndicF5 error handling", "SKIPPED", "set INDICF5_API_TOKEN in this shell (same value as .env) to test the service's error answers directly")
    else:
        def svc_call(body, token=tok):
            req = urllib.request.Request(A.indicf5.rstrip("/") + "/synthesize", data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Authorization": "Bearer " + token})
            try:
                with urllib.request.urlopen(req, timeout=600) as r: return r.status, ""
            except urllib.error.HTTPError as e:
                try: return e.code, json.loads(e.read()).get("code")
                except Exception: return e.code, ""
            except Exception as e: return 0, type(e).__name__
        import urllib.error
        cases = {"empty text": ({"text": " ", "language": "te"}, tok, (422, "text_empty")), "invalid language": ({"text": "x", "language": "xx"}, tok, (422, "unsupported_language")),
                 "language missing": ({"text": "నమస్తే"}, tok, (422, "language_required")), "invalid speed": ({"text": "నమస్తే", "language": "te", "speed": 9}, tok, (422, "invalid_speed")),
                 "too long": ({"text": "అ" * 1501, "language": "te"}, tok, (422, "text_too_long")), "incorrect token": ({"text": "నమస్తే", "language": "te"}, "wrong-token-wrong-token-wrong", (401, "unauthorized"))}
        got = {k: svc_call(b, t) for k, (b, t, _) in cases.items()}
        record("IndicF5 error handling", "PASS" if all(got[k] == cases[k][2] for k in cases) else "FAILED", json.dumps({k: list(v) for k, v in got.items()}))
if "stt" in steps: run("STT benchmark baseline vs tuned (see STT_BENCHMARK.md)", [PY, "scripts/bench_stt.py", "--profiles", "baseline,tuned", "--repeat", str(A.repeat)], timeout=7200)
if "tts" in steps: run("TTS benchmark per language (see TTS_BENCHMARK.md, clips in validation_audio/)", [PY, "scripts/bench_tts.py", "--api", API, "--repeat", str(max(A.repeat, 5)), "--save", "validation_audio"], timeout=7200)
if "greeting" in steps:
    if run("generate 12 static clips (6 greetings + 6 closings)", [PY, "scripts/pregen_static_audio.py", "--api", API], timeout=7200):
        d = os.path.join(ROOT, "frontend", "public", "audio"); have = [f for f in os.listdir(d) if f.endswith(".wav")]
        record("static clips on disk", "PASS" if len(have) == 12 else "FAILED", ", ".join(sorted(have)))
        served = []
        for l in LANGS:
            try: b, hd = http(f"{API}/audio/welcome-{l}.wav"); served.append(f"{l}:{'ok' if b[:4] == b'RIFF' else 'NOT A WAV (rebuild the frontend image)'}")
            except Exception as e: served.append(f"{l}:{type(e).__name__}")
        record("greeting clips served by the frontend", "PASS" if all(x.endswith(":ok") for x in served) else "FAILED", " ".join(served) + " | if not ok: docker compose build frontend && docker compose up -d")
if "e2e" in steps:
    Q = {"en": ("Why are my cotton flowers falling?", "thank you", "Yes", "No"), "hi": ("मेरे टमाटर में कीड़े लग गए हैं", "धन्यवाद", "हाँ", "नहीं"), "te": ("నా వరి ఆకులు పసుపు రంగులోకి మారుతున్నాయి", "ధన్యవాదాలు", "అవును", "కాదు"),
         "ta": ("மாமரம் பூக்கிறது ஆனால் காய் உதிர்கிறது", "நன்றி", "ஆம்", "இல்லை"), "kn": ("ಕಡಲೆಕಾಯಿ ಬೆಳೆಯಲ್ಲಿ ಕಾಯಿ ಆಗುತ್ತಿಲ್ಲ", "ಧನ್ಯವಾದಗಳು", "ಹೌದು", "ಇಲ್ಲ"), "ml": ("മുളക് ഇല ചുരുളുന്നു", "നന്ദി", "അതെ", "ഇല്ല")}
    SIG = {"en": "Annadaatha Sukhi Bhava", "hi": "अन्नदाता सुखी भव", "te": "అన్నదాతా సుఖీ భవ", "ta": "அன்னதாதா சுகீ பவ", "kn": "ಅನ್ನದಾತಾ ಸುಖೀ ಭವ", "ml": "അന്നദാതാ സുഖീ ഭവ"}
    for l, (q, thanks, yes, no) in Q.items():
        try:
            say = lambda t, cid=None: j(API + "/api/chat", {"text": t, "language": l, "conversation_id": cid}); a = say(q); cid = a["conversation_id"]; b = say(thanks, cid); n = say(no, cid); say(thanks, cid); y = say(yes, cid); z = say(q, cid)
            checks = {"answer in language": a.get("response_language") == l and len(a["reply"]) > 60, "answer mode": a.get("mode"), "asks if answered": b.get("closing") == "ask", "NO continues": n.get("closing") == "continue" and SIG[l] not in n["reply"],
                      "YES gives signature": y.get("closing") == "closed" and y["reply"].endswith(SIG[l]), "can continue after closing": z.get("closing") is None, "answer ms": (a.get("timings") or {}).get("total_ms")}
            record(f"end-to-end text flow [{l}]", "PASS" if all(v for k, v in checks.items() if k not in ("answer mode", "answer ms")) else "FAILED", json.dumps(checks, ensure_ascii=False))
        except Exception as e: record(f"end-to-end text flow [{l}]", "FAILED", f"{type(e).__name__}: {e}")
if "chat" in steps: run("chat stage latency (see CHAT_BENCHMARK.md)", [PY, "scripts/bench_chat.py", "--api", API, "--repeat", "2"], timeout=3600)
if "fallback" in steps:
    try:
        st = j(API + "/api/tts/status"); b, hd = http(API + "/api/tts", {"text": f"పరీక్ష {int(time.time())}", "language": "te"})
        record("fallback with IndicF5 stopped", "PASS" if b[:4] == b"RIFF" and not (st.get("indicf5_service") or {}).get("ok") else "FAILED", f"indicf5 ok={(st.get('indicf5_service') or {}).get('ok')}, te engine={st['languages']['te'].get('engine')}, got {len(b)} bytes of audio")
    except Exception as e: record("fallback with IndicF5 stopped", "FAILED", f"no audio came back: {type(e).__name__}: {e}. The browser will then use the device voice or show text; check that in the UI.")

L = ["# Validation results (deployment machine)", "", f"Run: {time.strftime('%Y-%m-%d %H:%M')}, API {API}, steps: {', '.join(steps)}", "",
     f"**{sum(s == 'PASS' for _, s, _ in RES)} passed, {sum(s == 'FAILED' for _, s, _ in RES)} failed, {sum(s == 'FALLBACK' for _, s, _ in RES)} used a fallback voice, {sum(s == 'SKIPPED' for _, s, _ in RES)} skipped.**", "", "| Step | Result |", "|---|---|"] + [f"| {a} | {b} |" for a, b, _ in RES] + ["", "## Details", ""]
for a, b, c in RES: L += [f"### {a}: {b}", "```", c, "```", ""]
L += ["## Listening sheet (a person must fill this in; a language has NOT passed until its row is filled)", "",
      "Play the files in `validation_audio/` and `frontend/public/audio/`, and the greeting and an answer in the browser.", "",
      "| Language | Listener | Words understandable? | Pronunciation natural? | Clipped start/end or noise? | Greeting plays in browser at once? | Spoken YES closes, spoken NO continues? | Pass |", "|---|---|---|---|---|---|---|---|"] + [f"| {l} |  |  |  |  |  |  |  |" for l in LANGS]
L += ["", "Browser checks (tick each): greeting text visible before any audio [ ]  ·  no request to /api/tts/status before the greeting plays (Network tab) [ ]  ·  switching language plays only the new greeting [ ]  ·  "
      "with autoplay blocked (fresh profile, no click) the 'tap Listen' notice appears and the button plays it [ ]", ""]
open(os.path.join(ROOT, "VALIDATION_RESULTS.md"), "w", encoding="utf-8").write("\n".join(L)); print("wrote VALIDATION_RESULTS.md"); sys.exit(1 if any(s == "FAILED" for _, s, _ in RES) else 0)
