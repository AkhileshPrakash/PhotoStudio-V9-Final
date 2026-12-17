# PhotoStudio Ubuntu Desktop Controller — Integration Guide

## 1. Architecture Overview
The PhotoStudio Ubuntu desktop application is the authoritative controller, permanent media archive, SQLite database owner (`photostudio.db`), AI face-processing coordinator (OpenCV + YuNet + SFace), distributed worker scheduler, and signed APK update host.

The Android client (`com.photostudio.gallery`) connects directly over LAN HTTPS (`TLSv1.2` / `TLSv1.3`) to `/api/mobile/v1/` without requiring cloud storage or external internet access.

## 2. Desktop Environment & Prerequisites
- **OS:** Ubuntu Linux (reference hardware: Intel Core i3-10100, 8 GB RAM, external media volume)
- **Runtime:** Python 3.11+, PySide6 / Qt desktop UI, SQLite (`photostudio.db`), OpenCV (YuNet / SFace), HTTPS/TLS server (`uvicorn` / `aiohttp` / FastAPI-compatible ASGI or controller HTTP service)
- **Reference Paths (verify against local host):**
  - Desktop source: `/mnt/data/Projects/galary/photostudio/`
  - Installed bundle: `/run/media/akhilesh/AKHILESH/m51/PhotoStudioComplete/`
  - SQLite database: `/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db`

## 3. Network, Ports & Firewall Configuration
| Service | Protocol / Port | Binding | Purpose |
| :--- | :--- | :--- | :--- |
| Mobile REST & SSE Controller | TCP `8765` (HTTPS) | `0.0.0.0:8765` | `/api/mobile/v1/*` API, TLS 1.3 pinned |
| LAN Discovery Responder | UDP `8766` | `0.0.0.0:8766` | Replies to `PHOTOSTUDIO_DISCOVER_V1` |
| Online Task Manager (Optional) | TCP `8770` (HTTPS) | Tailscale interface only | Remote task & worker monitoring over Tailnet |

### Ubuntu `ufw` Firewall Rules (LAN Only)
Allow LAN subnets (`192.168.0.0/16`, `10.0.0.0/8`, `172.16.0.0/12`) and optionally Tailscale (`100.64.0.0/10`) without exposing ports to public WAN:
```bash
sudo ufw allow from 192.168.0.0/16 to any port 8765 proto tcp comment "PhotoStudio Mobile HTTPS"
sudo ufw allow from 192.168.0.0/16 to any port 8766 proto udp comment "PhotoStudio LAN Discovery"
sudo ufw allow in on tailscale0 to any port 8770 proto tcp comment "PhotoStudio Online Task Manager"
sudo ufw reload
```

## 4. TLS Certificates & Fingerprint Pinning
1. Generate or load the controller's self-signed or local CA X.509 certificate and private key on startup.
2. Compute the **full 64-character lowercase hexadecimal SHA-256 fingerprint** of the DER-encoded leaf certificate:
   ```bash
   openssl x509 -in server.crt -outform DER | sha256sum | awk '{print $1}'
   ```
3. Display the full 64-char SHA-256 fingerprint and QR pairing payload in the desktop pairing UI.
4. **Security Rule:** UDP port `8766` broadcasts are unauthenticated. Even if `cert_sha256` is included in UDP discovery JSON, Android intentionally ignores it during discovery and requires the user to scan the QR code or paste/verify the 64-character fingerprint manually.

## 5. Pairing Flow & Device Approval
1. User generates a single-use, short-lived pairing code (`MOB-XXXXXX`, 5-minute TTL) in the Ubuntu UI.
2. Desktop renders a QR code containing:
   ```json
   {
     "service": "photostudio",
     "api_version": "v1",
     "host": "192.168.1.5",
     "port": 8765,
     "code": "MOB-123456",
     "cert_sha256_prefix": "<16-64 hex chars>",
     "cert_sha256": "<full 64-char hex sha256>"
   }
   ```
3. Android calls `POST /api/mobile/v1/pair` with `device_name`, `device_model`, `os_version`, `installation_id`, `installation_type` (`normal` or `secure_folder`), and `apk_version`.
4. Desktop records the installation separately (`Mobile_Backups/<device_slug>/...`) and returns `device_id`, `auth_token`, `backup_dest_dir`, `approval_status`, and `permissions`.
5. Protected routes enforce `X-PhotoStudio-Mobile-Device` and `X-PhotoStudio-Mobile-Token` and reject unapproved/revoked devices with HTTP `401`.

## 6. Multiple Phone Installations & Samsung Secure Folder
- Normal Android installations (`installation_type = "normal"`) and Samsung Secure Folder installations (`installation_type = "secure_folder"`) generate independent `installation_id` UUIDs.
- The desktop treats each `(installation_id, installation_type)` as a separate mobile device record with its own `device_id`, token, approval gate, and backup directory.

## 7. Controller Version Compatibility & Capability Negotiation
- Current reference controller: **`7.0.0`** • Contract: **`1.1.1-ps7.0.0`** • OpenAPI paths: **`56`**.
- After pairing or reconnecting, Android calls `GET /api/mobile/v1/capabilities` to negotiate feature flags (`features` and `planned_features`) so older or newer controllers degrade gracefully without breaking core sync or browsing.

## 8. Desktop Service Startup & Verification
```bash
# Verify listening sockets
ss -tulnp | grep -E '8765|8766|8770'

# Verify local HTTPS health endpoint
curl -k https://127.0.0.1:8765/api/mobile/v1/health

# Verify OpenAPI spec path count
curl -k -s https://127.0.0.1:8765/api/mobile/v1/openapi.json | python3 -c "import sys,json; print(len(json.load(sys.stdin).get('paths',{})))"
```
