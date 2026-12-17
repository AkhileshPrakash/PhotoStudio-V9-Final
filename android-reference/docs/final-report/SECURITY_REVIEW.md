# PhotoStudio Android — Security & Privacy Review

## 1. Transport & Certificate Pinning
- **Strict Full 64-Char SHA-256 Pinning:** `OkHttpClientFactory.createPinnedTlsClient` enforces `TLSv1.3` / `TLSv1.2`, checks certificate validity (`leaf.checkValidity()`), verifies the full 64-character SHA-256 digest of the leaf X.509 certificate, and matches hostname.
- **No UDP Discovery Auto-Trust:** `PcControllerScreen.kt` fills only `hostInput` and `portInput` when tapping a UDP `8766` discovery chip; `certPinInput` stays blank (`64 hex chars required`) until entered manually or verified via QR bootstrap.
- **Origin-Bound Auth Headers:** `PinnedOkHttpRegistry` binds `X-PhotoStudio-Mobile-Device` and `X-PhotoStudio-Mobile-Token` strictly to the matching `https://host:port` origin and blocks cleartext HTTP everywhere except loopback (`127.0.0.1` / `localhost` / `::1`) for test/mock servers.

## 2. Credential, Vault & Profile Isolation
- **Android Keystore Encryption:** `KeystoreCryptoManager` uses AES-256-GCM hardware/OS Keystore keys (`API 28+`) to encrypt paired desktop tokens and vault files.
- **PBKDF2 PIN & Biometric Vault:** `PrivateVaultManager` hashes PINs with PBKDF2-HMAC-SHA256, encrypts private media inside `.nomedia` app storage, enforces `FLAG_SECURE` when the vault overlay is visible (`PhotoStudioRootScreen.kt`), and auto-locks in `MainActivity.onStop()`.
- **Double-Gated PC Private Library:** `POST /private/unlock` and `GET /private/library` require both `X-PhotoStudio-Private-Auth: 1` and short-TTL `X-PhotoStudio-Private-Session`.
- **Normal vs Samsung Secure Folder:** `ProfileEnvironmentDetector` isolates `installation_id`, Keystore keys, DataStore preferences, Room DB, and backup destinations between `normal` and `secure_folder` profiles.

## 3. Signing & Secret Hygiene
- **Separated Debug & Release Signing:** `app/build.gradle.kts` uses `debugConfig` (`${rootDir}/debug.keystore`) strictly for `debug` (and fallback `internal`), while `photostudioRelease` is conditionally configured only from external `PHOTOSTUDIO_SIGNING_FILE` / `-Pphotostudio.signing.file` outside the repository.
- **No Hardcoded Secrets or `local.properties`:** Source scan confirmed zero hardcoded API keys, private tokens, or `local.properties` dependencies.
- **Backup Integrity:** `SyncEngine` verifies SHA-256 hashes and never auto-deletes local phone originals after upload.
