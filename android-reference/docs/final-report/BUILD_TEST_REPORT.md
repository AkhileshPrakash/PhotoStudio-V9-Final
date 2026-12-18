# PhotoStudio Android — Build & Test Verification Report

## 1. Environment & Build Configuration
- **Workspace Root:** `/app/applet`
- **App Version:** `0.2.0-rc2` (`versionCode = 3`, `applicationId = com.photostudio.gallery`)
- **JDK:** Eclipse Adoptium OpenJDK `21.0.13.1+2-LTS`
- **Gradle:** `9.3.1` (`gradle/wrapper/gradle-wrapper.properties` and `gradle/gradle-daemon-jvm.properties` aligned to `toolchainVersion=21`)
- **AGP / Kotlin / KSP:** AGP `9.1.1` / Kotlin `2.4.21` / KSP `2.3.14`

## 2. Debug APK Build Result
- **Command:** `gradle :app:assembleDebug --console=plain`
- **Result:** **BUILD SUCCEEDED**
- **Output Path:** `app/build/outputs/apk/debug/app-debug.apk`
- **File Size:** `144 MB`
- **APK SHA-256 Checksum:** `164365ebdd9d6a2216f3105483f52458fd5cbc87f92bf4250c5159c8ccf330f7`
- **Debug Signer Certificate (`CN=Android Debug, O=Android, C=US`):**
  - SHA-256: `964af410b01b015525e8e801975b130b690c133633dcebf0659b319714514655`
- **Signing Config:** `debugConfig` (`${rootDir}/debug.keystore`, alias `androiddebugkey`). Release signing (`photostudioRelease`) remains isolated for external `PHOTOSTUDIO_SIGNING_FILE` / `-Pphotostudio.signing.file` provisioning and was not executed because release signing keys are not present in this container.
- **Standalone Export Verification:** Verified extracting `exports/PhotoStudio-Android-source.zip` into a clean temporary directory, generating a local `debug.keystore` via `keytool`, and running `gradle :app:assembleDebug --console=plain` cleanly (`BUILD SUCCESSFUL`).

## 3. JVM Unit Test Results (Executed After Contrast Fixes & Settings Reorganization)
**Command:**
```bash
gradle :core:model:test :core:security:testDebugUnitTest :core:media:testDebugUnitTest :core:network:testDebugUnitTest :app:testDebugUnitTest --console=plain
```

| Module | Test Suite | Tests | Failed | Skipped | Status |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `:core:model` | `com.photostudio.core.model.ModelContractTest` | 4 | 0 | 0 | **PASS** |
| `:core:security` | `com.photostudio.core.security.AppPreferencesDefaultsTest` | 2 | 0 | 0 | **PASS** |
| `:core:media` | `com.photostudio.core.media.GalleryUnitTest` | 7 | 0 | 0 | **PASS** |
| `:core:media` | `com.photostudio.core.media.MediaCapabilityLogicTest` | 3 | 0 | 0 | **PASS** |
| `:core:network` | `com.photostudio.core.network.ContractMockDesktopApiClientTest` | 7 | 0 | 0 | **PASS** |
| `:core:network` | `com.photostudio.core.network.OnlineTaskManagerPolicyTest` | 2 | 0 | 0 | **PASS** |
| `:app` | `com.photostudio.gallery.ExampleUnitTest` | 1 | 0 | 0 | **PASS** |
| `:app` | `com.photostudio.gallery.Phase1To13FeatureUnitTest` | 4 | 0 | 0 | **PASS** |
| `:app` | `com.photostudio.gallery.SettingsReorganizationAndContrastTest` | 5 | 0 | 0 | **PASS** |
| `:app` | `com.photostudio.gallery.Step4FeatureSecurityUnitTest` | 4 | 0 | 0 | **PASS** |
| `:app` | `com.photostudio.gallery.SyncAndSecurityUnitTest` | 5 | 0 | 0 | **PASS** |
| `:app` | `com.photostudio.gallery.ThemeAndNavDesignSystemTest` | 5 | 0 | 0 | **PASS** |
| **Total** | **12 Suites** | **49** | **0** | **0** | **49 / 49 PASSED** |

## 4. Android Lint Result (`:app:lintDebug`)
- **Command:** `gradle :app:lintDebug --console=plain`
- **Result:** **PASSED** (`BUILD SUCCESSFUL`)
- **Report Summary:** `0` Errors, `0` actionable code/resource warnings (`11` informational AGP/dependency version notices remain untouched per locked dependency matrix).
- **Report Path:** `app/build/reports/lint-results-debug.html`

## 5. Desktop Design Token & Reference Script Validation
- **`docs/design/design-tokens.json`:** Valid JSON schema `2.0.0`.
- **`docs/design/desktop_ui/photostudio_theme.py` & `glass_widgets.py`:** Syntax verified (`python3 -m py_compile`). Runtime PySide6 execution requires integration into the Ubuntu desktop repository (not present in this workspace).

## 6. Tests Not Executed in This Environment
- **Android Instrumented Tests (`androidTest/`) & Physical Device QA (Samsung Galaxy M51 / S23 FE):** Not executed (no ADB device or emulator accessible in container; see `PHYSICAL_DEVICE_TEST_REPORT.md`).
- **Release APK Build (`:app:assembleRelease`):** Not executed (production signing keystore intentionally excluded).
- **Live Desktop Integration E2E (`https://192.168.1.5:8765`):** Not reachable from cloud container.
