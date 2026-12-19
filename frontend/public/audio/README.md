Pre-generated clips for instant playback (no LLM, no TTS wait): `welcome-<lang>.wav` and `closing-<lang>.wav` for en, hi, te, ta, kn, ml.

They are NOT shipped in the repository: generate them with your own running backend and voice, listen to each one, then rebuild the frontend.

    python scripts/pregen_static_audio.py --api http://localhost:8080

If a clip is missing the app still works: the player falls back to live synthesis (slower first time, cached afterwards).
