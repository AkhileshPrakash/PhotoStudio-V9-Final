# PhotoStudio V9 — User Acceptance Testing Guide

1. **Launch Isolated V9 App**:
   ```bash
   ~/.local/bin/photostudio-v9
   ```
   Starts in **Mode A (Read-Only Safe Preview)** by default so personal data cannot be accidentally altered.
2. **Verify Fixed UI & Contrast**:
   - Switch themes (`Graphite Studio`, `Frost Light`, etc.) and check dropdowns (`<ThemedSelect>`) on `AI Face`, `People`, `Editor`, `Video to Picture`, and `Settings`.
3. **Test Functional Mutations Safely (Mode B)**:
   - Open **Settings -> Diagnostics -> Enable Isolated Functional Test Mode (Mode B)** (automatically creates a SQLite backup first).
   - Test `AI Face` Confirm / Reject / Skip / Bulk Selection / Undo Last Decision.
   - Test `People` -> `Queue Person Scan` and `Scoped Scan…` (single or multiple people).
   - Test `Editor` -> Photo Resize (`100%/75%/50%/25%`) + `Save Copy` and Video Trim + Mute + Resolution (`720p/1080p`).
   - Test `Sorting` -> stage drafts and click `Apply Drafts`.
   - Click **Restore Pre-Test Backup** when done to revert any test mutations.
4. **Connect Physical Hardware (When Available)**:
   - Mount `/run/media/akhilesh/AKHILESH` read-only if browsing full-resolution external media.
   - Pair Android RC2 (`Mobile Devices -> Rotate Code`) and test Windows laptop worker (`Operations Center`).
