# PhotoStudio V9 — Android Physical Test Plan & Report (Galaxy M51 & S23 FE)

**Date:** 2026-12-09 (IST)  
**Status:** `PHOTOSTUDIO_V9_ANDROID_READY_FOR_PHYSICAL_TESTING`  
**Physical Verification Status:** **PENDING HARDWARE** (no physical Samsung Galaxy M51 or Galaxy S23 FE was attached via ADB or online over LAN/Tailscale during this session; `100.73.219.122 akhileshs-s23-fe` showed offline in `tailscale status`).

---

## Host Endpoints Verified for Pairing

- **Primary LAN HTTPS:** `https://192.168.1.9:8767` (Isolated V9 mode; or `:8765` standard controller)
- **UDP LAN Discovery:** `0.0.0.0:8766` (`PHOTOSTUDIO_DISCOVER_V1`)
- **Private Tailscale IP:** `100.94.204.96` (HTTPS over tailnet; no Funnel)

## Physical Acceptance Checklist (Run Separately on Galaxy M51 & Galaxy S23 FE)

1. Launch isolated V9 desktop app: `~/.local/bin/photostudio-v9`.
2. Open **Android Sync (`MobileDevicesView`)** to display the live QR code, LAN URL, and 64-char SHA-256 certificate pin.
3. On **Galaxy M51** and **Galaxy S23 FE** (`com.photostudio.gallery` `0.2.0-rc2`), test:
   - UDP `8766` LAN discovery & manual IP+pin connect
   - QR code scan pairing (Normal install + Samsung Secure Folder isolated install)
   - Remote Gallery browsing, thumbnails, full-res zoom, HTTP Range video seek
   - Two-way / phone-to-PC synthetic chunked backup & restore
   - People profiles, Pending Review confirm/reject, and remote AI task monitoring
   - Private Tailscale offline/reconnection over cellular/alternate Wi-Fi
