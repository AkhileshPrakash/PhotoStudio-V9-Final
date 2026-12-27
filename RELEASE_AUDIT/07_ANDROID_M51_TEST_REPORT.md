# PhotoStudio V9 — Samsung Galaxy M51 & Android Testing Report

## Environment Check (EXECUTED)

| Requirement | Status in Container | Details |
| --- | --- | --- |
| `adb` / `fastboot` | MISSING | Cannot detect USB-connected Samsung Galaxy M51 from cloud container |
| `java` / `javac` / `gradle` | MISSING | Cannot compile Android Gradle project here |
| `ANDROID_HOME` / `ANDROID_SDK_ROOT` | Absent | Android SDK not installed |
| Existing `.apk` artifacts | NONE FOUND | `find . -name '*.apk'` returned zero files in workspace |

## Verified Android Source Present (`android-reference/`)

- **Application ID**: `com.photostudio.gallery`
- **Version Name**: `0.2.0-rc3` (`versionCode = 4`, internal suffix `-internal`)
- **SDK Levels**: `minSdk = 28`, `targetSdk = 37`
- **Gradle project structure**: `gradlew`, `gradlew.bat`, `settings.gradle.kts`, `build.gradle.kts`, `app/build.gradle.kts`, and core modules (`model`, `media`, `security`, `network`).
- **API compatibility**: Controller speaks `1.2.0-ps7.0.0` (62 paths), backward-compatible with Android RC2 (`0.2.0-rc2`, contract `1.1.1-ps7.0.0`).

## Tests Executed vs Blocked

- **Executed**: Backend contract unit tests covering Android sync directions (`download_only`, `upload_only`, `two_way`), deduplication, fail-closed disabled/empty rule handling, and path traversal rejection passed in `photostudio/tests/test_completion_suite.py` (7/7).
- **Blocked (needs `pytest` + `cryptography`)**: `photostudio/tests/test_android_migration_utility.py` and `photostudio/tests/test_android_sync_contract.py` could not run in this container.
- **Blocked (needs USB M51 + Ubuntu host + Android SDK)**: ADB detection, USB debugging authorization, APK build, APK install, app launch, login, device registration, live sync, and worker control were **not executed**.

## Host Checklist (Run on Ubuntu Desktop with Galaxy M51 Connected)

```bash
# 1. Verify USB connection and debugging authorization
adb devices -l

# 2. Check existing installed PhotoStudio package & version on phone
adb shell dumpsys package com.photostudio.gallery | grep -E 'versionName|versionCode' || true

# 3. Build APK only if JDK 17+ and Android SDK are installed
cd android-reference
./gradlew testDebugUnitTest assembleRelease   # or assembleDebug for local test install

# 4. Install and launch (never uninstall first — preserves phone Room DB & settings)
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb shell monkey -p com.photostudio.gallery -c android.intent.category.LAUNCHER 1
```

Then verify on the phone against your running Ubuntu Controller (`https://<ubuntu-lan-or-tailscale-ip>:8765`):
1. QR or manual pairing with TLS certificate pinning enabled.
2. Login / device registration appears under Connected Mobile Devices.
3. Sync diff obeys enabled rule direction (no hidden/private/trash leakage).
4. Remote task queue status matches `127.0.0.1:8770` Online Task Manager.
