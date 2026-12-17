# PhotoStudio V9 — User Manual Retest Guide

Launch the updated isolated desktop application:

```bash
~/.local/bin/photostudio-v9
```

## Step-by-Step Verification Checklist

1. **Theme & Dropdown Readability (`Graphite Studio` & Light Themes)**
   - Navigate to **AI Face Review**: open the **All People**, **Confidence**, **Media**, **Status**, and **Sort** dropdowns. Verify dark popup background and readable text on `Graphite Studio`.
   - Navigate to **People**: open **Sort: Most Media** dropdown and verify the **Filter people…** search icon does not overlap input text.
   - Open **Themes** (top bar) -> select **Frost Light** or **Daylight Slate**, reopen dropdowns, and verify light popup styling and crisp accent text (`--accent-ink`).

2. **Safe Startup (`Mode A`) & Enabling Functional Testing (`Mode B`)**
   - On launch, the top banner displays **Mode A · Safe Personal Library Preview (Read-Only)**. Confirm/Reject/Skip/Scan mutation buttons remain safely disabled.
   - To test writes on your isolated V9 DB copy, click **Enable Functional Test Mode…** in the top banner (or in **Settings -> Diagnostics -> Library Safety Mode**), review the isolation summary, and click **Verify & Enable Mode B**.
   - V9 runs preflight checks and creates `pre_functional_test_baseline.db` via SQLite `Connection.backup()` before unlocking Mode B.

3. **Testing AI Face Review, Undo & Person Scans**
   - In **AI Face Review**, test **Confirm**, **Reject**, **Skip**, checkbox selection, bulk actions, and **Undo Last Decision**.
   - Open a profile in **People** -> click **Scoped Scan…** to preview media count for an Album/Folder/Unprocessed scope and queue a scan, then monitor live progress/ETA or cancel cleanly in **Task Manager**.
   - Verify **People** photo pagination clearly displays `X in viewport · 80 loaded of N total` until additional pages are loaded.

4. **Restoring Your Pre-Test Database State**
   - Click **Restore Pre-Test Backup…** in the top banner (or in Settings) to cleanly revert any test confirmations, rejections, edits, or queued tasks back to `pre_functional_test_baseline.db`.
   - Click **Return to Read-Only Mode A** when finished testing.
