# PhotoStudio V9 — Android Integration Performance Report

**Date:** 2026-12-09 (IST)  
**Host Hardware:** Intel Core i3-10100 (4C/8T), 6.8 GiB usable RAM, Ubuntu Linux  
**Conditions:** Localhost HTTPS TLS benchmarks against isolated synthetic database & JPEG fixture (`1280x720`, `15,030` bytes). Real Wi-Fi / Tailscale RTT on Galaxy M51 & S23 FE remains to be measured during physical device acceptance.

---

## Measured Controller Latencies

| Operation | Measured Latency | Payload / Notes |
| :--- | :---: | :--- |
| QR Code + Cert Fingerprint Generation (`create_mobile_pairing_code`) | `114.36 ms` | Includes pure-Python ISO-18004 QR matrix & SVG generation |
| Device Pairing (`POST /api/mobile/v1/pair`) | `11.46 ms` | Single-use code validation + SHA-256 token issuance |
| Remote Gallery Page (`GET /library?limit=50&offset=0`) | `5.16 ms` | Indexed paginated SQLite read |
| Thumbnail Cold / Warm (`GET /thumbnails/{id}?size=360`) | `12.34 ms` / `2.71 ms` | `2,933`-byte JPEG thumbnail cached after first decode |
| Full Media Download (`GET /media/download?id=...`) | `2.64 ms` | Range-capable byte stream (`15,030` bytes) |
| Concurrent 2-Phone Burst (`2` threads × `10` thumbnails) | `28.74 ms` total | Zero HTTP errors under parallel requests |
