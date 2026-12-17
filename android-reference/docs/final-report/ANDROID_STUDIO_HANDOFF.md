# PhotoStudio Android — Android Studio Handoff Guide

## 1. Local Debug Keystore Setup (Required for Clean Source Export)
`exports/PhotoStudio-Android-source.zip` intentionally excludes cloud `debug.keystore` files and secrets. Before running `:app:assembleDebug` on the extracted archive, generate a standard local `debug.keystore` once in the extracted project root:

```bash
keytool -genkeypair -v -keystore debug.keystore \
  -storepass android -alias androiddebugkey -keypass android \
  -keyalg RSA -keysize 2048 -validity 10000 \
  -dname "CN=Android Debug,O=Android,C=US"
```

## 2. Opening & Syncing in Android Studio
1. Open the extracted repository root folder (containing `settings.gradle.kts`, `build.gradle.kts`, `gradle/`, `app/`, and `core/`).
2. Ensure **JDK 21** is selected under **Settings -> Build, Execution, Deployment -> Build Tools -> Gradle -> Gradle JVM** (`gradle/gradle-daemon-jvm.properties`: `toolchainVersion=21`).
3. Allow Gradle `9.3.1` + AGP `9.1.1` to sync all 5 modules (`:app`, `:core:model`, `:core:security`, `:core:media`, `:core:network`).

## 3. Build & Verification Commands
```bash
# 1. Build Debug APK (signed with local debug.keystore)
gradle :app:assembleDebug --console=plain

# 2. Run all JVM unit tests (49 tests across 5 modules)
gradle :core:model:test :core:security:testDebugUnitTest :core:media:testDebugUnitTest :core:network:testDebugUnitTest :app:testDebugUnitTest --console=plain

# 3. Run Android Lint (0 errors, 0 actionable warnings)
gradle :app:lintDebug --console=plain

# 4. Run Room migration & UI instrumented tests on a connected ADB device
gradle :core:media:connectedDebugAndroidTest :app:connectedDebugAndroidTest --console=plain
```

## 4. Release Signing (External Only — Never Commit Keys)
`app/build.gradle.kts` keeps debug signing (`debugConfig` -> `debug.keystore`) completely separate from release signing (`photostudioRelease`).
To build a release-signed APK/AAB locally without `local.properties`:
```bash
export PHOTOSTUDIO_SIGNING_FILE=/path/to/photostudio-signing.properties
gradle :app:assembleRelease --console=plain
```
(Or pass `-Pphotostudio.signing.file=/path/to/photostudio-signing.properties`).

## 5. Build Artifacts Verified in Container (`0.2.0-rc2`, `versionCode = 3`)
- **Debug APK Output Path:** `app/build/outputs/apk/debug/app-debug.apk`
- **Verified Size:** `144 MB`
- **Verified APK SHA-256:** `164365ebdd9d6a2216f3105483f52458fd5cbc87f92bf4250c5159c8ccf330f7`
- **Debug Signer Cert SHA-256 (`CN=Android Debug, O=Android, C=US`):** `964af410b01b015525e8e801975b130b690c133633dcebf0659b319714514655`

## 6. Database Migrations (`PhotoStudioDatabase`, Version 4)
- Exported schemas live in `core/media/schemas/com.photostudio.core.media.db.PhotoStudioDatabase/` (`1.json` through `4.json`).
- Migrations `MIGRATION_1_2`, `MIGRATION_2_3`, and `MIGRATION_3_4` are preserved non-destructively.
