# PhotoStudio Android — API & LAN Integration Status

## 1. Contract Checksum & OpenAPI Alignment (`1.1.1-ps7.0.0`)

| Source | Contract Version | OpenAPI Paths | Verification Status |
| :--- | :---: | :---: | :--- |
| **Authoritative Archive (`PhotoStudio-Contracts.zip`)** | `1.1.1-ps7.0.0` | **56 Paths** | Verified `10,211` bytes, SHA-256 `570891776DD924538C505F9B1302233411EC84F076DF65A1EF41D72A241FA82F` |
| **Android Client (`DesktopContractModels.kt` / `HttpDesktopApiClient`)** | `1.1.1-ps7.0.0` | **56 Paths** | Enforces full 64-char SHA-256 TLS pin, `offset >= 0` `400` validation, `429`/`401`/`403` helpers, Relay & Two-Way download |
| **Live Ubuntu Controller (`https://192.168.1.5:8765/api/mobile/v1/openapi.json`)** | `1.0.0-ps7.0.0` *(desktop tag)* | **56 Paths** | **0 path diffs** vs extracted `openapi.yaml` *(desktop `openapi.yaml` has `info.version: 1.0.0-ps7.0.0` & empty `components.schemas` — documented without editing Ubuntu)* |

---

## 2. Live Ubuntu Desktop Controller Verification (`192.168.1.5:8765`, UDP `8766`)

| Check | Source | Result | Details |
| :--- | :--- | :---: | :--- |
| **UDP Discovery (from Physical `SM-S711B`)** | `PcControllerScreen` -> `255.255.255.255:8766` | **PASSED** | Discovered `akhilesh • 192.168.1.5:8765 (v7.0.0)`. Selecting chip populated `Host` & `Port` only — **never auto-trusted TLS pin (`0 / 64 hex characters required`)**. |
| **UDP Discovery (from Windows Host)** | `192.168.1.8` -> `192.168.1.5:8766` | **PASSED** | Returned `cert_sha256`: `337c6018dd95155b973b25880b5f52f59f00026e047b8963eb6168376fdad9bd` |
| **TLS 1.3 + Valid Pin & Bad Pin Reject** | `192.168.1.5:8765` | **PASSED** | Valid pin accepted (`TLSv1.3`); invalid pin `0000...` rejected cleanly |
| **Controller Health** | `GET /api/mobile/v1/health` | **HTTP 200** | `{"status": "ok", "api_version": "v1", "controller_version": "7.0.0"}` (re-verified 2026-12-01 22:18) |
| **Unauthenticated Auth Gate** | Protected routes | **HTTP 401** | All 8 protected endpoints returned `{"error": "Unauthorized or revoked mobile device"}` |
| **Interactive Pairing & Auth E2E** | `POST /api/mobile/v1/pair` (`MOB-XXXXXX`) | **PENDING USER** | Requires single-use 5-minute `MOB-XXXXXX` code generated interactively on Ubuntu UI + manual approval (`approval_status='approved'`) |

---

## 3. Transport & Security Hardening (Step 4)

- **Zero UDP Auto-Trust:** Discovery broadcasts over unauthenticated UDP `8766` are displayed as unverified suggestions only; users must enter the full 64-character SHA-256 fingerprint or scan the controller QR code.
- **Full 64-Character TLS Pinning (`PinnedOkHttpRegistry.kt`, `OkHttpClientFactory.kt`):** Enforces 64 hex chars (`normalizedCertPin`), blocks cleartext HTTP outside loopback, binds auth headers strictly to matching `https://host:port` origin, and prevents `newCall()` downgrade or header leaks.
- **Double-Gated Private Vault:** Requires both `X-PhotoStudio-Private-Auth: 1` and short-TTL `X-PhotoStudio-Private-Session` from `/private/unlock` (enforced with HTTP `403` guard).
