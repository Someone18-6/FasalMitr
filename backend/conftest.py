import pytest

@pytest.fixture(autouse=True)
def _no_disk_tts_cache(monkeypatch):
    """The on-disk TTS cache is a production feature; tests must not share clips through it (they count real syntheses). Tests that exercise it switch it on themselves."""
    try:
        from app import tts
        monkeypatch.setattr(tts, "DISK_ON", False)
    except Exception:
        pass


@pytest.fixture(autouse=True)
def _pipeline_mode(request, monkeypatch):
    """Older test files exercise the keyword/legacy LLM path with fake `llm.complete(msgs)` stubs; the conversation-intelligence tests (test_convo*.py) use the LLM-first pipeline."""
    if not request.node.fspath.basename.startswith("test_convo"): monkeypatch.setenv("CONVO_PIPELINE", "legacy")
