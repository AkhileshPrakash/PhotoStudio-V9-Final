# 18 — Google AI Studio Master Continuation Prompt

You are continuing development and final verification of **PhotoStudio V9** from the sanitized GitHub export of branch `v9/remediation-20261213` (original source commit `dde633cb1fafe7eb6a39cc40734d8f1b98356a9c`).

## Mandatory Rules
1. **Do NOT redesign** the Midnight Glassmorphism UI (`SHARED_DESIGN_SYSTEM.md`, `shared-design-tokens.json`) or rewrite accepted modules.
2. **Preserve Privacy & Safety:** Keep all AI inference local (YuNet + SFace ONNX), never auto-merge People profiles, keep `PHOTOSTUDIO_SAFE_PREVIEW_MODE=1` and read-only media guards intact, and keep Online Task Manager bound to `127.0.0.1`.
3. **Follow the Open Scope:** Focus exclusively on the **34 outstanding checkpoints** (20 Partial, 14 Blocked) documented in `AI_STUDIO_HANDOVER/10_REMAINING_DEVELOPMENT.md` and `AI_STUDIO_HANDOVER/12_FUNCTIONAL_CHECKLIST.md`, plus verifying commit `dde633c` (Android sync rule direction).
4. **Do NOT repeat** already-verified tests from `AI_STUDIO_HANDOVER/09_COMPLETED_FEATURES.md` unless you modify code in those modules.

## Recommended Immediate Order of Work in AI Studio
1. Audit and add a root `requirements.txt` / `pyproject.toml` if needed for reproducible Python environments, then run `pytest photostudio/tests/ -q`, `npm run lint`, and `npm test` to establish your baseline.
2. Implement/fix the software-completable Ubuntu desktop items:
   - People Group CRUD UI wiring (`#5` -> `person_group_service.py`).
   - GUI Face Recognition scan initiation (`#4`).
   - Genuine corrupt-video Media Health recovery hardening (`#7`).
   - Large-gallery scroll-while-selected fix (`#2`).
   - System & Parity (`#9`), Operations Center active-rule Sync (`#8`), Android Sync management controls (`#11`), and Safe Preview endpoint sweep (`#31`).
3. Prepare any code fixes needed for Windows Worker interactive GUI pairing/custom limit persistence (`#20`–`#25`) and Android automatic sync/conflict/interrupt-resume (`#12`–`#19`) so physical device verification can run immediately when hardware is attached.
4. Keep `AI_STUDIO_HANDOVER/11_BUG_TRACKER.md` and `12_FUNCTIONAL_CHECKLIST.md` updated with test evidence.
