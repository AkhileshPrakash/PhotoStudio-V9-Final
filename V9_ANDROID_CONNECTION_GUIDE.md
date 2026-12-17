# PhotoStudio V9 — Android Physical Connection Guide

**Target App:** `com.photostudio.gallery` (`0.2.0-rc2`, versionCode `3`)  
**V9 Controller LAN Address:** `https://192.168.1.9:8767`  
**Online Task Manager Port:** `8772` (Isolated V9; `PHOTOSTUDIO_ONLINE_TM_PORT=8772`, bound `127.0.0.1` + private Tailscale Serve)  
**UDP Discovery:** `8766` (`PHOTOSTUDIO_DISCOVER_V1`)  
**Private Tailscale:** `https://100.94.204.96:8767` (over private tailnet; no Funnel)

---

## Mode Selection (Always Protect Your Real Library)

- **Synthetic Functional Test Mode (Recommended while testing uploads, album edits, reviews & V2P):**  
  `~/.local/bin/photostudio-v9-synthetic`  
  Runs against disposable `/home/akhilesh/.local/share/photostudio-v9-synthetic` media & DB with V7 and your real isolated library completely disconnected. Uses the same server certificate (`d1b89887...`), so already-paired M51 reconnects seamlessly!
- **Real Isolated V9 Library (Read-Only Safe Preview, Least Privilege):**  
  `~/.local/bin/photostudio-v9`  
  Runs against `~/.local/share/photostudio-v9-isolated` with `PHOTOSTUDIO_SAFE_PREVIEW_MODE=1` and `DEFAULT_MOBILE_PERMISSIONS` (`browse_library` read-only browsing).

---

## Step-by-Step Pairing Instructions (M51 & S23 FE)

1. **Ensure Same Wi-Fi / Tailnet:** Connect phone to Wi-Fi LAN (`192.168.1.x`) alongside Ubuntu (`192.168.1.9`), or enable Tailscale (`100.94.204.96` when away from LAN).
2. **Open Android Sync on Desktop V9:** Click **Generate QR & Code** in **Android Sync** to mint a 5-minute single-use `MOB-XXXXXX` code, scannable QR SVG, and 64-char TLS SHA-256 pin.
3. **Pair From Android (`0.2.0-rc2`):**
   - *Option A (QR Scan — Recommended):* Open **PC Controller -> Scan QR Code**, scan the QR displayed in Ubuntu **Android Sync**, verify `https://192.168.1.9:8767` and fingerprint, and tap **Pair**.
   - *Option B (Discovery / Manual):* Tap **Discover LAN Controllers** (UDP `8766`) or enter host `192.168.1.9`, port `8767`, `MOB-XXXXXX`, and 64-char SHA-256 pin.
4. **Online Task Manager Note:** For Online Task Manager probe on `0.2.0-rc2`, enter `https://<host-or-tailscale>:8772` (isolated V9 uses `8772` to avoid conflicting with V7).
5. **Confirm Dual-Device / Secure Folder Isolation:** Galaxy M51 (`SM-M515F`) and Galaxy S23 FE (`SM-S711B`) receive independent `device_id`s and permission toggles under **Android Sync** and **Operations Center**.
