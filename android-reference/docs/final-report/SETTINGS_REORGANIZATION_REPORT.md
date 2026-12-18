# PhotoStudio Android — Settings Reorganization Report

## 1. Architecture Overview (Two-Level System Settings Style)
Refactored Settings from a long inline-control scroll list into a structured two-level hierarchy inspired by Samsung / Android System Settings:
- **Level 1 (`SettingsScreen.kt` Overview):**
  - Displays **only** the 17 cleanly separated categories with icon, title, concise subtitle, and right chevron (`Icons.AutoMirrored.Outlined.KeyboardArrowRight`).
  - Contains zero inline switches, chips, sliders, or duplicated controls.
  - Preserves Overview scroll position via `rememberLazyListState()` when drilling into a subpage and navigating back.
- **Level 2 (`SettingsSubpagesAppearanceAndMedia.kt`, `SettingsSubpagesConnectivityAndSystem.kt`):**
  - Dedicated subpage for each category with explicit high-contrast `TopAppBar`, `BackHandler` returning cleanly to Level 1, and back navigation icon.

## 2. Exact 17 Categories & Non-Duplicated Controls
| # | Category | Key Settings & Actions |
| :---: | :--- | :--- |
| 1 | **Theme** | Live Preview, Reset to Midnight Glass Default (confirmation dialog), 11 Theme Presets + Follow System, 7 Accents, Custom Palette Studio, Card Style, Corner Radius, Icon Style, Typography Scale |
| 2 | **Navigation** | Navigation Bar Style (Standard, Compact, Floating Pill), Startup Screen, Module & Tab Customizer shortcut |
| 3 | **Gallery** | Gallery Layout (Timeline, Compact, Masonry), Timeline Grouping (Day/Month/Year), Grid Columns (`2..6`), Grid Spacing, Default Sort Order, Show Media Badges switch, Show Hidden Albums switch, Trash Retention days, Folders & Trash shortcuts |
| 4 | **Media viewer** | Gesture mode summary, Media3 ExoPlayer + Cast/DLNA playback summary, active transition motion & active Cast target |
| 5 | **Editors** | Photo non-destructive JPEG copy policy, Media3 Transformer export policy, PC upload readiness status |
| 6 | **Connections** | Controller pairing status, Auto-Reconnect on Wi-Fi Launch switch, Online Task Manager (`8770`) switch, PC Controller shortcut |
| 7 | **Backup & sync** | Auto-Backup switch, Wi-Fi / Unmetered Only switch, Charging Only switch, Conflict Resolution Policy chips, Backup & Sync shortcut |
| 8 | **People & AI** | Synced profile counts, pending AI review queue count, active subscriptions count, People & AI shortcut |
| 9 | **Workers** | Registered worker nodes, online count, queued tasks count, Worker & Task Dashboard shortcut |
| 10 | **Privacy & security** | Private Vault Auto-Lock timer (`Immediate..5m`), OpenStreetMap online tiles privacy consent switch, Private Vault (password/PIN & biometrics) shortcut |
| 11 | **Storage** | Storage breakdown chart, Refresh, Clear Thumbnail Cache (**confirmation dialog**), Scan Local Duplicates |
| 12 | **Performance** | Visual Effects Mode (`Automatic`, `Premium Glass`, `Balanced Glass`, `Performance`), Performance Profile, Animation & Motion Intensity, Compact Layout Density switch, Tactile Haptics switch |
| 13 | **Notifications** | Notification permission status badge (`Enabled`/`Blocked`), Android Notification Channels deep-link |
| 14 | **Language** | Active locale, bundled languages (`English`, `Tamil / தமிழ்`), Android per-app language settings deep-link |
| 15 | **Updates** | Installed version (`0.2.0-rc2 (3)`), latest manifest version, Signed Self-Updater shortcut |
| 16 | **Help & diagnostics** | Device capabilities summary, redacted Installation Scope, Run Connection Diagnostics probes, Copy & Share Redacted Diagnostic Report |
| 17 | **About** | App name, version/versionCode, API & contract versions (`1.1.1-ps7.0.0`), installation scope, in-app Open-Source Licenses viewer dialog |

## 3. Deduplication & Search Enhancements
- Removed duplicate `VisualEffectsMode`, `NavigationStyleOption`, `AnimationIntensityOption`, and `GridSpacingOption` blocks from `ThemeStudioSection` so every control has one authoritative home.
- Added `SettingsCatalog` & `searchSettings(query)` (`SettingsRegistry.kt`), indexing category titles/subtitles and individual setting keywords (`"wi-fi"`, `"color"`, `"backup"`, `"password"`, `"storage"`, `"notifications"`, `"reset"`, `"licenses"`). Selecting a search result jumps directly to the matching Level 2 subpage.
- Added `AppPreferencesRepository.resetThemeDefaults()` restoring Midnight Glass + Lime Green visual defaults without clearing pairing credentials, sync rules, or Private Vault state.
- Added `buildRedactedDiagnosticReport(...)` redacting `installationId` to an 8-character prefix (`***`) and omitting auth tokens, TLS certificate pins, and Vault credentials.
