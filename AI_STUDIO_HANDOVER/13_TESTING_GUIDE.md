# 13 — Testing Guide (Automated & Isolated)

## Mandatory Test Safety Rules
- **NEVER** run tests against production V7 databases or real personal media.
- Always set `PHOTOSTUDIO_TEST_DB` (for Python tests) or use an isolated temporary directory with synthetic images/videos.
- Keep `PHOTOSTUDIO_SAFE_PREVIEW_MODE=1` when inspecting any real/copied library.

## 1. Python Backend & Integration Tests (`pytest`)
```bash
pytest photostudio/tests/ -q
```
Targeted suites added in recent remediation:
- `photostudio/tests/test_media_health_active_summary.py`
- `photostudio/tests/test_reference_prepare.py`
- `photostudio/tests/test_android_sync_contract.py`
- `photostudio/tests/test_phase1_remediation.py`, `test_phase2_remediation.py`, `test_phase3_desktop_remediation.py`
- `photostudio/tests/test_priority2_verification.py`, `test_audit_fixes.py`

## 2. Frontend Typecheck & Unit Tests
```bash
npm run lint     # tsc --noEmit
npm test         # vitest run
```

## 3. Desktop Shell Smoke Test
```bash
python3 desktop-shell/ubuntu/photostudio_webkit_shell.py --smoke-test
```

## 4. Android Unit Tests
```bash
cd android-reference && ./gradlew testDebugUnitTest
```
