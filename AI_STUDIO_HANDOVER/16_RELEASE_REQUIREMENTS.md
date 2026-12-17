# 16 — Release Requirements & Owner Gates

## Mandatory Technical Gates Before Production Release
1. Complete or formally waive the 34 remaining Partial/Blocked checkpoints in `12_FUNCTIONAL_CHECKLIST.md`.
2. Verify `dde633c` sync rule direction on physical Samsung M51.
3. Run full automated regression (`pytest`, `tsc --noEmit`, `Vitest`, Android unit tests) on the final commit.
4. Rebuild desktop bundle, Android APK, and Windows worker packages from the final commit and regenerate `SHA256SUMS.txt` + provenance manifest.

## Mandatory Owner-Only Decisions / Actions
1. **Final Visual Acceptance:** Wayland desktop smoothness (`QA-014`) and UI sign-off.
2. **Logo Replacement:** Replace temporary V9 icon/logo with final owner-approved branding.
3. **Android Signing & Migration Approval:** Keep RC2 untouched until owner approves RC2-to-RC3 migration (`scripts/android_rc2_to_rc3_migration.py`) and release keystore signing.
4. **Production Cutover Approval:** Explicit owner approval to migrate from V7 to V9.
5. **Optional Secondary Hardware:** Onboarding of S23 FE and Windows Laptop 2 when available.
