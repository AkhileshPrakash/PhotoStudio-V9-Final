# PhotoStudio V9 — Android RC2 & Desktop Feature Parity Report

## 1. Executive Parity Summary

| Parity Dimension | Android RC2 Baseline (`0.2.0-rc2`, vc `3`) | PhotoStudio V9 Desktop Implementation | Verification Status |
| :--- | :--- | :--- | :--- |
| **Themes** | 12 themes (`midnight_glass` default; `golden_taupe_legacy` non-default option) | All 12 themes with 18 tokens each in `/shared-design-tokens.json` & `/src/design/tokens.ts` | **12 / 12 Verified** (`parity.test.ts`) |
| **Accent Colors** | 7 accent colors (`lime_pulse` `#C5F568` default) | All 7 accent colors implemented with dynamic CSS variables | **7 / 7 Verified** (`parity.test.ts`) |
| **Visual Effects Modes** | 4 modes (`glass_full`, `glass_balanced`, `glass_lightweight`, `opaque_performance`) | All 4 modes (`18px`, `12px`, `6px`, `0px` blur) + 6 Hardware Performance Profiles | **4 / 4 Verified** (`parity.test.ts`) |
| **Customizable Modules** | 23 modules | All 23 Android RC2 modules + dedicated **`Video to Picture`** module (**24 total**) | **24 / 24 Verified** (`parity.test.ts`) |
| **Settings Categories** | 17 categories | All 17 categories with working, bounds-checked, persistent controls | **17 / 17 Verified** (`parity.test.ts`) |
| **Frozen Mobile OpenAPI** | 56 paths / 62 operations (`1.1.1-ps7.0.0`) | All 56 paths verified against `/PhotoStudio-Contracts/openapi.yaml` + additive `/api/desktop/v1/v2p/*` routes | **56 / 56 Verified** (`parity.test.ts`) |
| **Video to Picture Extraction** | Requested full ecosystem module | Dedicated 4-panel desktop workspace + native Python FFmpeg/FFprobe service + 9 entry points | **Complete** (`7/7` Python FFmpeg tests + `20/20` Vitest tests) |

---

## 2. Core Feature Matrix Across Ubuntu, Windows & Android

1. **Home Bento Dashboard**: 11 customizable Bento cards including Quick Actions (`Video to Picture`, `Scan Faces`, `Sync Android`, `Review Duplicates`).
2. **Virtualized Photo-First Gallery**: True viewport-windowed virtualization (`computeVirtualWindowRange`, `<= 72` rendered DOM nodes even at 100,000 items), right-click context menu (`Video to Picture` on videos, `Open Video @ timestamp` on extracted pictures), floating multi-selection bar.
3. **Albums, Folders & Favorites**: Full album creation, cover assignment, folder tree inspection, and batch `Video to Picture` actions on any album or folder.
4. **Media Viewer & Photo/Video Editors**: Fullscreen modal viewer with EXIF panel, slideshow, non-destructive Photo & Video editor, and one-click `Video to Picture` handoff.
5. **Video to Picture Extractor**: Manual frame capture (`Space`, `[`, `]`, `C`), 9 extraction modes (Time Interval, Frame Interval, Fixed Count, Range, Scene Change, Best Picture, Smart Filter, AI People), batch queue, virtualized review workspace (`<= 48` cards/page), side-by-side comparison, and 8 output destinations.
6. **People, Reference Faces & Pending Face Reviews**: Local YuNet + SFace confidence thresholds (`>= 0.90` auto-assign, `0.70–0.89` pending manual review), strict non-merge invariant (`manualOnlyPeopleLock = true`).
7. **Duplicates, Media Health, Trash & Storage**: Exact SHA-256 + perceptual dHash duplicate review (never auto-deletes), external drive disconnection Read-Only Degraded Mode protection.
8. **AES-256-GCM Private Vault**: Real WebCrypto PBKDF2-SHA256 (120,000 iterations) + AES-256-GCM encryption/decryption and dual-gate mobile header enforcement.
9. **Task Manager, Operations Center, Online Task Manager, Android & Windows Devices**: Pause/resume/cancel task queue, Windows worker lease management, QR/manual Android RC2 pairing, and loopback-only Online Task Manager (`127.0.0.1:8770`).
