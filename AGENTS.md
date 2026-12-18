# PhotoStudio V9 — Engineering Rules

- Keep all AI inference local (YuNet + SFace ONNX); never auto-merge People profiles.
- Never block the PySide6 main thread with file I/O, network calls, or `_DB_WRITE_LOCK`.
- Use `get_db(readonly=True)` for reads and `get_db()` for writes; use `PHOTOSTUDIO_TEST_DB` in tests.
- Keep Online Task Manager bound to `127.0.0.1` behind private Tailscale Serve.
