"""Pre-generate the fixed spoken sentences so the browser can play them instantly, with no LLM call and no wait for the TTS engine.
    python scripts/pregen_static_audio.py --api http://localhost:8080 [--out frontend/public/audio]
Writes  welcome-<lang>.wav  (the six greetings shown on the start screen)  and  closing-<lang>.wav  (the signature closing) using the backend's own voice
(IndicF5 for hi/te/ta/kn/ml, the configured fallback for en), validates each file, and writes manifest.json. Rebuild the frontend afterwards (`docker compose build frontend`).
If a clip is missing the app still works: the player falls back to live synthesis. Listen to every clip before shipping it. Standard library only."""
import argparse, io, json, os, re, sys, time, urllib.request, wave
ap = argparse.ArgumentParser(); ap.add_argument("--api", default="http://localhost:8080"); ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "public", "audio")); A = ap.parse_args()
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
src = open(os.path.join(ROOT, "frontend", "src", "messages.ts"), encoding="utf-8").read()      # single source of truth: the texts the UI shows

def table(name: str) -> dict:
    body = src[src.index(f"export const {name}"):]; body = body[: body.index("\n}") + 2]
    return {m.group(1): m.group(2) for m in re.finditer(r"\b(en|hi|te|ta|kn|ml):\s*'((?:[^'\\]|\\.)*)'", body)}
def speakable(s: str) -> str:                                                                    # same rule as messages.ts: no emoji in text sent to a voice model
    return re.sub(r"\s+", " ", re.sub("[\U0001F000-\U0001FFFF☀-➿️]", "", s)).strip()

jobs = [("welcome", l, speakable(t)) for l, t in table("WELCOME").items()] + [("closing", l, t) for l, t in table("SIGNATURE").items()]
assert len(jobs) == 12, f"expected 6 greetings + 6 closings, found {len(jobs)}"
os.makedirs(A.out, exist_ok=True); manifest, failed = [], 0
for kind, lang, text in jobs:
    req = urllib.request.Request(A.api.rstrip("/") + "/api/tts", data=json.dumps({"text": text, "language": lang}).encode(), headers={"Content-Type": "application/json"}); t = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=900) as r: wav = r.read()
        with wave.open(io.BytesIO(wav)) as w: seconds = w.getnframes() / w.getframerate()
        if seconds < 0.4: raise ValueError(f"clip too short ({seconds:.2f}s)")
        open(os.path.join(A.out, f"{kind}-{lang}.wav"), "wb").write(wav)
        manifest.append({"file": f"{kind}-{lang}.wav", "language": lang, "text": text, "seconds": round(seconds, 2), "generated_ms": round((time.perf_counter() - t) * 1000)}); print(f"ok   {kind}-{lang}.wav  {seconds:.1f}s")
    except Exception as e:
        failed += 1; print(f"FAIL {kind}-{lang}: {e}", file=sys.stderr)
json.dump({"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "api": A.api, "clips": manifest}, open(os.path.join(A.out, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"{len(manifest)} clips written to {A.out}, {failed} failed"); sys.exit(1 if failed else 0)
