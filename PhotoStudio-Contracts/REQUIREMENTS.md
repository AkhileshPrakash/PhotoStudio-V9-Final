# PhotoStudio Shared Requirements Baseline

- **Application Name**: PhotoStudio
- **Android Target**: Android 9 (API 28) and newer
- **Controller**: Authoritative Linux Ubuntu Desktop + systemd controller (`https://<lan-ip>:8765`)
- **Network Policy**: Local LAN/Wi-Fi only by default for mobile gallery & sync; Tailscale reserved for optional remote Online Task Manager.
- **Installations**: Normal and Samsung Secure Folder installations are treated as separate client identities (`installation_id`, `installation_type`).
