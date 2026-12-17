# PhotoStudio V9 — Final Android Report

- **Package Identity:** `com.photostudio.gallery` (`versionCode=4`, `versionName=0.2.0-rc3`)
- **Contract:** `1.2.0-ps7.0.0` (`62` OpenAPI paths, backward-compatible with `1.1.1-ps7.0.0`)
- **Automated Verification:**
  - `./gradlew testDebugUnitTest assembleDebug` — `BUILD SUCCESSFUL` (`:core:model`, `:core:media`, `:core:network`, `:core:security`, `:app` 24/24 tests)
  - `./gradlew :app:lintDebug` — `BUILD SUCCESSFUL`
  - Windows `assembleRelease` with `photostudio-release.p12` (`minifyReleaseWithR8`, `lintVitalRelease`) — `BUILD SUCCESSFUL`
- **Physical M51 (`RZ8NB1A1FHE` / Wireless ADB `192.168.1.8:5555`) Verification (`com.photostudio.gallery.v9test`, `0.2.0-rc3`):**
  - **Connection Root Cause Resolved:** Earlier test pairing used `127.0.0.1:8769` via `adb reverse`, so when USB forwarding was removed, `v9test` attempted to reconnect to `127.0.0.1:8769`. Unpairing the stale loopback session and pairing directly over Wi-Fi (`192.168.1.8` -> `192.168.1.9:8767`, zero `adb reverse`/`forward`) resolved the issue completely.
  - **Wi-Fi Discovery & Pairing:** `Scan LAN (UDP 8766)` discovered `akhilesh • 192.168.1.9:8767 (v7.0.0)`; paired `mob_78755cb2249c` over Wi-Fi with 64-char TLS SHA-256 pinning (`d1b89887...`) -> `PC Controller: Connected`, `6894 Library items`, `AI Workers: 2/6 Online nodes`.
  - **Wi-Fi Gallery, Albums, Restart & Disconnect Recovery:** Verified remote PC Gallery, PC Albums (`DCIM` 5172, `Pictures` 831, `Movies` 724, `Download` 137), automatic reconnection after `am force-stop`, and automatic recovery after `svc wifi disable`/`enable` (`200` on `/albums`, `/library`, `/tasks`, `/workers`, `/trash`).
  - **Direct `album_id` & V2P (Synthetic E2E):** Verified `album_id` filtering (`Goa Trip`) and `PcVideoToPictureSheet` (`640x360 • 10.0 fps • 3.0s`, `MPEG4`, `Frame preview`).
  - Memory & Stability: `TOTAL PSS ~184.5 MiB`, zero `AndroidRuntime` crashes or ANRs in `logcat`.
- **Signing Compatibility Blocker (`V9-SIGN-001`):**
  - Installed `com.photostudio.gallery` (`0.2.0-rc2`, `versionCode=3`) is signed with `CN=Android Debug` SHA-256 `964af410b01b015525e8e801975b130b690c133633dcebf0659b319714514655`.
  - Local Ubuntu debug (`26766291...`), Windows debug (`0883ed0b...`), and `photostudio-release.p12` (`f1f95a60...`) do not match `964af410...`.
  - Per safety policy, existing `0.2.0-rc2` app & data were preserved untouched (`TOTAL PSS ~164.6 MiB`).
