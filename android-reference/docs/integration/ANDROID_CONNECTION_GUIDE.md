# PhotoStudio Android — Phone-to-PC Connection Guide

## 1. Installing the APK & Initial Permissions
1. Install the signed APK (`app-debug.apk` for development, or signed `app-release.apk` / `app-internal.apk` for production/beta).
2. On first launch, grant scoped media access (`READ_MEDIA_IMAGES` / `READ_MEDIA_VIDEO` on Android 13+, `READ_EXTERNAL_STORAGE` on Android 9–12) to browse your local phone timeline offline.
3. Optional permissions requested only when used:
   - **Camera (`CAMERA`):** Only when opening the QR code scanner for PC pairing.
   - **Notifications (`POST_NOTIFICATIONS`):** Only when enabling automatic background sync or checking for APK updates.
   - **Install Unknown Apps (`REQUEST_INSTALL_PACKAGES`):** Only when installing a verified desktop-hosted APK update.

## 2. Discovering & Pairing with the Ubuntu Desktop
1. Connect your phone to the same local Wi-Fi network as your Ubuntu desktop (cellular data is blocked for bulk LAN transfers).
2. Open the **PC Controller** tab in PhotoStudio.
3. Choose one of two pairing paths:
   - **QR Code Pairing (Recommended):** Tap **Scan QR Code**, point the camera at the pairing QR shown in the Ubuntu PhotoStudio app (or paste the QR JSON payload). Android verifies the certificate fingerprint against `/health` and completes `POST /api/mobile/v1/pair`.
   - **UDP Discovery + Manual Verification:** Tap **Scan LAN (UDP 8766)**. Tapping a discovered server fills **only** Host and Port. You must manually enter the **full 64-character SHA-256 certificate fingerprint** from the Ubuntu UI and the 5-minute `MOB-XXXXXX` pairing code, then tap **Pair Controller**.
4. Approve the device on the Ubuntu desktop if pending approval, then tap **Reconnect** if needed.

## 3. Automatic Reconnection & Multiple Controllers
- Toggle **Auto-reconnect on Wi-Fi launch** in **PC Controller** to automatically probe your last active trusted controller on unmetered Wi-Fi.
- If the PC's LAN IP changes, `DesktopConnectionViewModel` runs a bounded single-shot UDP `8766` probe only for an already-paired controller and still requires matching the stored 64-character SHA-256 certificate fingerprint.
- Multiple trusted controllers are stored in Keystore-encrypted preferences (`PairedSessionStore`) and can be switched or forgotten individually.

## 4. Switching Between Phone Library and PC Library
- Use the **Phone / PC** segmented control in the top app bar to switch library scope cleanly.
- Phone media and PC media are never mixed in the same grid; remote PC items display a PC badge and stream thumbnails/videos over pinned HTTPS.

## 5. Configuring Backup & Two-Way Synchronization
1. Open the **Sync** tab.
2. Configure **Wi-Fi Only**, **Auto Backup**, **Charging Only**, and **Conflict Resolution** (`KEEP_BOTH_AND_NOTIFY`, `PREFER_LOCAL`, `PREFER_REMOTE`, or `ASK_USER`).
3. Create folder **Sync Rules** (`upload_only`, `download_only`, or `two_way`).
4. Phone-to-PC uploads use SHA-256 deduplication and resumable chunked uploads (`/uploads/init`, `/uploads/chunk`, `/uploads/finalize`), preserving originals by default.
5. Interrupted uploads and downloads can be resumed or cancelled directly from the Transfer Queue.

## 6. Browsing PC Albums, Managing People & AI Tasks
- **PC Scope (`Gallery` / `Albums` / `Folders`):** Browse remote folders, albums, search results, stream video (HTTP `Range` 206), download originals, and create/rename/mutate albums.
- **People Tab:** Review pending face matches (Confirm/Reject/Bulk), inspect exact `face_idx` references, verify profiles, manage groups, and toggle offline People subscriptions.
- **PC Controller -> Operations:** Launch AI scan tasks (`unscanned`, `pending_only`, `all_library`, `failed_only`), pause/resume/cancel tasks, monitor worker CPU/RAM/storage/temperature telemetry, and trigger Wake-on-LAN.

## 7. Connecting from Samsung Secure Folder
1. Add PhotoStudio inside **Samsung Secure Folder** via the device Secure Folder UI.
2. The Secure Folder instance automatically detects its isolated user profile (`installation_type = "secure_folder"`) and generates a separate `installation_id`, separate Keystore keys, separate Room database, and separate `.nomedia` vault storage.
3. Pair the Secure Folder instance independently so its backups and private sessions remain isolated from your Personal profile.

## 8. Diagnosing Connection Failures
Open **More -> Run Connection Diagnostics** or **PC Controller** to check:
- Unmetered Wi-Fi / LAN status (`LanNetworkMonitor`)
- Active TLS 1.2/1.3 pinned session status and certificate pin length (must be 64 hex chars)
- `/api/mobile/v1/health`, `/capabilities`, and `/diagnostics` probe results
- Optional Online Task Manager reachability (Tailscale port `8770`)
