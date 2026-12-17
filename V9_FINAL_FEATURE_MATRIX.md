# PhotoStudio V9 — Final Feature Matrix

| Feature Area | Desktop V9 | Android RC3 (`0.2.0-rc3`) | Windows Worker | Verification Status |
| :--- | :---: | :---: | :---: | :--- |
| Home Bento Dashboard & 12 Themes | Verified | Verified | N/A | `PASS` |
| Gallery, Photos, Videos, Search, Sort | Verified | Verified | N/A | `PASS` |
| Albums & Folders (`album_id` / `folder`) | Verified | Implemented & Compiled | N/A | `PASS` (API + Unit) |
| Non-Destructive Trash & Restore | Verified | Implemented & Wired | N/A | `PASS` (API + Unit) |
| People, Face Recognition (YuNet+SFace) | Verified | Verified | Verified (Windows CPU) | `PASS` |
| Person Groups & Pending Review Undo | Verified | Verified | N/A | `PASS` |
| Video-to-Picture (Inspect/Preview/Extract/Download) | Verified | Implemented & Compiled | N/A | `PASS` (API + Unit) |
| Task Manager & Online TM (`8772`/`8770`) | Verified | Verified | N/A | `PASS` |
| Distributed AI Job Lease & Submit | Verified | N/A | Verified Live (`575.1 ms`) | `PASS` |
| Worker Profiles (Eco/Balanced/Perf/Custom) | Verified | N/A | Verified on `i3-1115G4` | `PASS` |
| Ed25519 Worker Packaging & Verification | Verified | N/A | Verified (`SHA-256` match) | `PASS` |
| Private Vault (AES-256-GCM Double-Gate) | Verified | Verified | N/A | `PASS` |
| LAN (`192.168.1.9`) & Tailscale (`100.94.204.96`) | Verified | Verified (API + `.v9test` launch) | LAN Verified (Tailscale N/A on Win) | `PASS` (LAN) / `PARTIAL` (Win TS) |
