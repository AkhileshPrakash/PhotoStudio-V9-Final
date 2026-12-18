# PhotoStudio — Backup, Git & Signing Procedures

## 1. Locations (Kept Outside Git)
- **Source Repository (Local Private Git):** `C:\Users\akhil\AndroidStudioProjects\PhotoStudio` (branch `main`)
- **Timestamped Backups:** `C:\Users\akhil\PhotoStudioBackups\`
- **Permanent Signing Keystore & Credentials:** `C:\Users\akhil\.android\photostudio-keys\`
  - Keystore: `photostudio-release.p12` (PKCS12, RSA 4096-bit, SHA256withRSA, valid until `2054-04-18`)
  - Alias: `photostudio`
  - Certificate SHA-256 Fingerprint: `F1:F9:5A:60:6E:71:67:20:44:D6:54:00:B6:CE:B5:46:73:38:EA:23:F1:29:4D:78:25:18:75:84:2B:1B:5D:91`
  - Local Gradle pointer: `photostudio.signing.file` in gitignored `local.properties` (or `PHOTOSTUDIO_SIGNING_FILE` env var).

## 2. Security Rules
- Never commit `*.p12`, `*.jks`, `*.keystore`, `signing.properties`, or `local.properties` to Git.
- Never push to a public GitHub/GitLab repository; when ready, add a **private** remote (`git remote add origin <private-url>`).
- Keep an offline encrypted copy of `C:\Users\akhil\.android\photostudio-keys\` so future signed APK updates maintain the exact same signing identity.

## 3. Rollback Instructions
- **Git rollback to initial baseline:** `git reset --hard <baseline-commit>` or `git checkout -b rollback-check <commit>`
- **Archive restore:** Extract the desired timestamped archive from `C:\Users\akhil\PhotoStudioBackups\` into a clean workspace folder and re-apply `local.properties` with `sdk.dir` and `photostudio.signing.file`.
