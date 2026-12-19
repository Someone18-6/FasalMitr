"""Structured timing logs: one JSON line per stage, e.g. {"evt":"timing","stage":"transcribe","whisper_ms":812,...}.
Collect them with `docker compose logs backend` and summarise with scripts/latency_report.py."""
import json, logging, time
log = logging.getLogger("annadata.timing")

def emit(stage: str, **kw) -> None:
    log.info(json.dumps({"evt": "timing", "stage": stage, **kw}, ensure_ascii=False))

class Watch:
    def __init__(self): self.t = time.perf_counter()
    def ms(self) -> int: return round((time.perf_counter() - self.t) * 1000)
    def lap(self) -> int:
        n = time.perf_counter(); d = round((n - self.t) * 1000); self.t = n; return d
