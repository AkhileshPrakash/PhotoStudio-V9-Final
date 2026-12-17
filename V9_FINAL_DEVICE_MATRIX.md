# PhotoStudio V9 — Final Device Matrix

| Device | Role | Connection | OS / Hardware | Observed State |
| :--- | :--- | :--- | :--- | :--- |
| **Ubuntu Main PC** (`akhilesh`) | Primary Controller & Desktop App | Local + LAN `192.168.1.9` + Tailscale `100.94.204.96` | Ubuntu Linux 7.0.0-48, i3-10100, 6.8 GiB RAM | Controller `1.2.0-ps7.0.0` (62 paths) verified; V7 DB untouched (`mtime: 1796826550.0`) |
| **Windows Laptop** (`Akhilesh`) | Distributed AI Worker & Android Release Builder | `ssh photostudio-windows` (LAN `192.168.1.9:8769` reachable) | Windows 11, Intel64 Family 6 Model 140 (`i3-1115G4`), `avx2` | Worker `wrk_25798da5efbb` paired, approved, executed `job_dist_6ce7590c` (`575.1 ms`); Tailscale not installed |
| **Samsung Galaxy M51** (`RZ8NB1A1FHE`) | Physical Android Test Device | USB ADB (`SM-M515F`) | Android 12 (API 31, arm64) | `com.photostudio.gallery` `0.2.0-rc2` (`versionCode=3`) preserved (`TOTAL PSS ~164.6 MiB`); `com.photostudio.gallery.v9test` `0.2.0-rc3` (`versionCode=4`) installed & launched cleanly (`TOTAL PSS ~184.5 MiB`) |
| **Samsung S23 FE** (`akhileshs-s23-fe`) | Owner Remote-Control Device | Tailscale `100.73.219.122` (offline) | Android | Not physically connected via ADB |
