# PhotoStudio Android — Signed APK & Certificate Verification Report

All three final Step 4 release-candidate APK variants built cleanly (`EXIT 0`), share the exact same `applicationId` (`com.photostudio.gallery`) and V1/V2/V3 PKCS12 release signing identity stored externally in `C:\Users\akhil\.android\photostudio-keys\`, and were independently verified with `aapt2` and `apksigner` (`build-tools 36.0.0`).

| Build Variant | Output Path | Exact Size | File SHA-256 | Version | SDK (`min` / `target`) | Signature (`apksigner v3`) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: |
| **Debug** | `app\build\outputs\apk\debug\app-debug.apk` | `150,069,900` bytes (~143.1 MB) | `d49dbf9406f9a865fd45ef16e1b23dfaac97c9cad7bdcecd4705645deed8e0ef` | `0.2.0-rc1` (`2`) | `28` / `37` | **VERIFIED** |
| **Internal** | `app\build\outputs\apk\internal\app-internal.apk` | `149,790,580` bytes (~142.8 MB) | `4cd667ebbf5e2bc0f280060a8368dbba0800ed56c2e905d8560c32e3c1aac0dd` | `0.2.0-rc1-internal` (`2`) | `28` / `37` | **VERIFIED** |
| **Release (R8)** | `app\build\outputs\apk\release\app-release.apk` | `60,466,373` bytes (~57.7 MB) | `352ec60c27083c826fc2d2d5f13c93a570041ddddba2836a87f1e0faba506dfd` | `0.2.0-rc1` (`2`) | `28` / `37` | **VERIFIED** |

---

## Signing Certificate Fingerprint (Public Identity Only)

- **Signer DN:** `CN=PhotoStudio Internal, OU=Mobile, O=PhotoStudio, L=Local, C=IN`
- **Certificate SHA-256:** `f1f95a606e71672044d65400b6ceb5467338ea23f1294d78251875842b1b5d91`
- **Security Note:** Keystore passwords and `.p12` / `signing.properties` files remain strictly outside Git and outside `PROJECT_STATUS_REPORT`.
