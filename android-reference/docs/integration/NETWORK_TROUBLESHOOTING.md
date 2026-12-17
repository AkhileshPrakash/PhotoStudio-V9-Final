# PhotoStudio Network & Connection Troubleshooting

## 1. Ubuntu Desktop Controller Checks
```bash
# 1. Verify TCP 8765 (Mobile HTTPS), UDP 8766 (Discovery), and optional TCP 8770 (Tailscale OTM)
ss -tulnp | grep -E '8765|8766|8770'

# 2. Check UFW firewall rules
sudo ufw status verbose

# 3. Verify local HTTPS health and path count
curl -k https://127.0.0.1:8765/api/mobile/v1/health
curl -k -s https://127.0.0.1:8765/api/mobile/v1/openapi.json | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('info',{}), len(d.get('paths',{})))"

# 4. Print full 64-character leaf certificate SHA-256 fingerprint
openssl s_client -connect 127.0.0.1:8765 </dev/null 2>/dev/null \
  | openssl x509 -outform DER | sha256sum | awk '{print $1}'

# 5. Test UDP 8766 discovery locally
python3 - <<'PY'
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
s.settimeout(2.5)
s.sendto(b"PHOTOSTUDIO_DISCOVER_V1", ("255.255.255.255", 8766))
print(s.recvfrom(4096))
PY
```

## 2. Windows Worker / Host Diagnostic Commands (PowerShell)
```powershell
# Check reachability to Ubuntu controller HTTPS port
Test-NetConnection -ComputerName 192.168.1.5 -Port 8765

# Verify TLS certificate thumbprint (matches SHA-256 lowercase)
$req = [System.Net.HttpWebRequest]::Create("https://192.168.1.5:8765/api/mobile/v1/health")
[System.Net.ServicePointManager]::ServerCertificateValidationCallback = {$true}
$resp = $req.GetResponse()
$cert = $req.ServicePoint.Certificate
[BitConverter]::ToString($cert.GetCertHash([System.Security.Cryptography.HashAlgorithmName]::SHA256)).Replace("-","").ToLower()
```

## 3. Android ADB Diagnostic Commands (Connected Device Only)
```bash
# Check PhotoStudio installation(s) including Secure Folder user profile
adb shell pm list packages --user all com.photostudio.gallery

# Filter PhotoStudio logcat entries
adb logcat -d -s OkHttp PhotoStudio SyncEngine BackupSyncWorker

# Verify active Wi-Fi interface and LAN subnet on device
adb shell ip addr show wlan0
```

## 4. Common Errors & Solutions
| Symptom | Root Cause | Resolution |
| :--- | :--- | :--- |
| `Wi-Fi / LAN Required` banner | Phone on cellular / metered network | Connect to home Wi-Fi or approved LAN hotspot (`LanNetworkMonitor` blocks bulk cellular sync). |
| `CertificateException: Server certificate SHA-256 mismatch` | Pin mismatch, wrong host, or rotated PC cert | Compare Android pin against `openssl x509 ... sha256sum`; use **Upgrade Pin / Re-pair** if PC cert rotated. |
| `cert_sha256 must be a valid 64-character hex fingerprint` | Only prefix entered manually | Enter all 64 hex characters or scan the desktop QR code. |
| `HTTP 401: Unauthorized or revoked mobile device` | Device not yet approved or token revoked | Approve device in Ubuntu desktop UI, or tap **Unpair** and re-pair with a fresh `MOB-XXXXXX` code. |
| `HTTP 403` on PC Private Library | Missing PC authorization or expired short-TTL session | Unlock PC private scope on desktop (`private_authorized = 1`) and re-unlock Private Vault in app. |
| `HTTP 429` during sync/polling | Per-device rate limit exceeded | Wait for backoff; ensure multiple background tasks are not hammering `/events/poll`. |
| UDP `8766` finds nothing | AP client isolation or firewall blocking UDP `8766` | Allow UDP `8766` in `ufw` or enter the controller LAN IP + port + 64-char pin manually. |
