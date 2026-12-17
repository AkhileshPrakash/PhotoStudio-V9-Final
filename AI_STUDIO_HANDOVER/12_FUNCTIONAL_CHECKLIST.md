# 12 — Master Functional Checklist (All 42 Checkpoints)

Disposition counts: **7 Scoped PASS**, **20 PARTIAL**, **14 BLOCKED**, **1 N/A** (34 outstanding).

## Checkpoint 1: QA-014 physical multi-selection smoothness (`BLOCKED`)
- **Area:** Ubuntu Desktop
- **Feature Name:** QA-014 physical multi-selection smoothness
- **Current Implementation:** Virtualized GalleryGrid supports Ctrl/Shift multi-select and Clear.
- **Relevant Source Files:** `src/components/GalleryGrid.tsx, src/components/LibraryViews.tsx`
- **Existing Test Evidence:** Scripted 15-item selection and 200-item synthetic grid selection passed; physical Wayland pointer/frame timing not independently verified.
- **Remaining Development:** Profile and optimize Shift-drag / range selection frame pacing under Wayland if physical stutter reproduces.
- **Remaining Verification:** Measure live Wayland pointer multi-select and scroll FPS on Intel i3-10100 + UHD 630.
- **Expected Behavior:** Smooth multi-selection and scrolling without visible frame drops or input lag.
- **Acceptance Criteria:** Zero UI freezes, consistent 60 FPS target or <=16-33ms frame budget during multi-select.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 2: Large gallery scrolling while selected (`PARTIAL`)
- **Area:** Ubuntu Desktop
- **Feature Name:** Large gallery scrolling while selected
- **Current Implementation:** GalleryGrid virtualizes items with lazy thumbnail loading.
- **Relevant Source Files:** `src/components/GalleryGrid.tsx, photostudio/core/thumbnail_service.py`
- **Existing Test Evidence:** 3,007-item Broadway test recorded selection/clear frame callbacks, but attempted scroll remained 0->0 (codex_gui_large_selection_frames2.json).
- **Remaining Development:** Ensure scroll container receives wheel/scrollbar events cleanly when selection overlay is active.
- **Remaining Verification:** Verify smooth scrolling across 3,000+ items while items remain selected in WebKitGTK on Wayland.
- **Expected Behavior:** Gallery scrolls smoothly from top to bottom with active selection rings preserved.
- **Acceptance Criteria:** Scroll offset advances smoothly, selection persists, no thumbnail stall or memory spike.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** Yes

## Checkpoint 3: People reference photo enrollment (`PASS`)
- **Area:** Ubuntu Desktop
- **Feature Name:** People reference photo enrollment
- **Current Implementation:** Selects quality-approved faces (including on-demand YuNet/SFace detection in isolated mode) and enrolls reference.
- **Relevant Source Files:** `src/components/LibraryViews.tsx, src/components/ToolsAndManagementViews.tsx, photostudio/services/person_ai_service.py`
- **Existing Test Evidence:** PASS (scoped, isolated WebKitGTK): QA-037 & QA-038 fixed; uncached reference enrolled and persisted (codex_gui_people_quality_fixed.json, codex_gui_people_uncached_fixed.json).
- **Remaining Development:** None required for core flow.
- **Remaining Verification:** Optional physical desktop smoke check.
- **Expected Behavior:** Selected gallery photo face is detected/filtered for quality and enrolled onto chosen People profile.
- **Acceptance Criteria:** Reference persists in SQLite and appears under profile Face References.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 4: Face recognition with enrolled references (`PARTIAL`)
- **Area:** Ubuntu Desktop
- **Feature Name:** Face recognition with enrolled references
- **Current Implementation:** Backend YuNet/SFace matches enrolled references to pending review; GUI review confirms matches.
- **Relevant Source Files:** `photostudio/services/person_ai_service.py, src/components/AIAndTasksViews.tsx`
- **Existing Test Evidence:** Backend scan matched enrolled reference and classified blank images as nonmatches; isolated GUI Confirm persisted status (codex_people_quality_recognition.json, codex_people_pending_review_gui.json). GUI task initiation unverified.
- **Remaining Development:** Verify or fix GUI button/modal wiring that initiates face recognition scan from People/AI view.
- **Remaining Verification:** Trigger face recognition scan directly from desktop GUI and confirm pending review results end-to-end.
- **Expected Behavior:** Clicking Scan in GUI queues and completes local recognition using enrolled references.
- **Acceptance Criteria:** Scan task completes in GUI, matched faces appear in Pending Review, Confirm persists in DB.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 5: People group creation/management (`BLOCKED`)
- **Area:** Ubuntu Desktop
- **Feature Name:** People group creation/management
- **Current Implementation:** Backend person_group_service.py exists; People/Sorting views did not expose group action in inspected screens.
- **Relevant Source Files:** `photostudio/services/person_group_service.py, src/components/LibraryViews.tsx`
- **Existing Test Evidence:** Discovery check found no exposed group action in inspected screens (codex_gui_group_discovery.json).
- **Remaining Development:** Wire or expose People group creation, rename, add/remove member, and delete UI controls to person_group_service.
- **Remaining Verification:** Complete synthetic GUI test creating, editing, and deleting a People group.
- **Expected Behavior:** Users can group People profiles manually without auto-merging identities.
- **Acceptance Criteria:** Group CRUD works in GUI and persists in SQLite with DB integrity ok.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 6: Media Health scan cancellation (`PASS`)
- **Area:** Ubuntu Desktop
- **Feature Name:** Media Health scan cancellation
- **Current Implementation:** Async batched integrity scanner with Cancel Scan, Scan Unchecked, and Rescan All.
- **Relevant Source Files:** `photostudio/services/media_health_service.py, src/components/ToolsAndManagementViews.tsx`
- **Existing Test Evidence:** PASS (isolated WebKitGTK): cancelled 3,007-item scan at 731 and resumed 2,276 remaining across two runs (codex_gui_health_cancel_recovery.json).
- **Remaining Development:** None.
- **Remaining Verification:** Physical Wayland visual check only.
- **Expected Behavior:** Cancelling a scan halts cleanly and Scan Unchecked resumes only remaining items.
- **Acceptance Criteria:** Progress updates live, cancelled count stops cleanly, remaining items complete on resume.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 7: Media Health recovery (`PARTIAL`)
- **Area:** Ubuntu Desktop
- **Feature Name:** Media Health recovery
- **Current Implementation:** Remux recovery endpoint and UI button exist; QA-036 pagination fixed.
- **Relevant Source Files:** `photostudio/services/media_health_service.py, src/components/ToolsAndManagementViews.tsx`
- **Existing Test Evidence:** Isolated WebKitGTK remuxed a valid synthetic video with seeded issue status; source hash unchanged (codex_gui_health_recovery.json). Genuine corrupt-video recovery unproven.
- **Remaining Development:** Test and harden FFmpeg remux/recovery behavior on genuinely damaged/truncated synthetic video headers.
- **Remaining Verification:** Verify recovery outcome and error reporting on both recoverable and unrecoverable corrupt synthetic videos.
- **Expected Behavior:** Recoverable videos produce valid playable copies without touching originals; unrecoverable files report clear failure.
- **Acceptance Criteria:** Original SHA-256 unchanged, recovered output decodes cleanly, DB status updates accurately.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 8: Operations Center Sync/Revoke outcomes (`PARTIAL`)
- **Area:** Ubuntu Desktop
- **Feature Name:** Operations Center Sync/Revoke outcomes
- **Current Implementation:** OperationsCenterView renders Sync and Revoke actions.
- **Relevant Source Files:** `src/components/OperationsCenterView.tsx, photostudio/services/device_manager_service.py`
- **Existing Test Evidence:** Isolated GUI Revoke rejected synthetic phone token; Sync clicked with zero configured rules so no transfers occurred (codex_gui_operations_sync_revoke.json).
- **Remaining Development:** Ensure Operations Center Sync triggers configured rule transfers cleanly.
- **Remaining Verification:** Configure an active synthetic sync rule and verify Operations Center Sync transfers and updates status.
- **Expected Behavior:** Revoke immediately invalidates device token; Sync executes active rule transfers.
- **Acceptance Criteria:** Revoked token returns 401/403; active Sync transfers synthetic item with matching SHA-256.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 9: System & Parity control outcomes (`BLOCKED`)
- **Area:** Ubuntu Desktop
- **Feature Name:** System & Parity control outcomes
- **Current Implementation:** System & Parity controls exist in ToolsAndManagementViews.
- **Relevant Source Files:** `src/components/ToolsAndManagementViews.tsx, photostudio/services/diagnostics_service.py`
- **Existing Test Evidence:** Navigation/screen rendering only; meaningful control execution outcomes not verified.
- **Remaining Development:** Inspect and fix any non-functional System & Parity buttons/actions.
- **Remaining Verification:** Click every System & Parity control in isolated WebKitGTK and verify backend/UI state changes.
- **Expected Behavior:** All System & Parity diagnostics and controls produce real backend responses.
- **Acceptance Criteria:** Each control executes cleanly with verified DB/API response and no console errors.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 10: Windows Worker Management controls (`PASS`)
- **Area:** Ubuntu Desktop
- **Feature Name:** Windows Worker Management controls
- **Current Implementation:** Revoke Access and worker management UI in AIAndTasksViews.
- **Relevant Source Files:** `src/components/AIAndTasksViews.tsx, photostudio/services/device_manager_service.py`
- **Existing Test Evidence:** PASS (scoped): Isolated WebKitGTK Revoke Access invalidated synthetic worker token; DB integrity ok (codex_gui_devices_revoke.json). Other controls unverified.
- **Remaining Development:** Verify remaining worker management controls (rename/limits/remove) in GUI.
- **Remaining Verification:** Test remaining Worker Management buttons against synthetic worker.
- **Expected Behavior:** All worker management controls update controller state and persist.
- **Acceptance Criteria:** Revoked worker cannot authenticate; remaining controls reflect live worker state.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 11: Android Sync management controls (`PARTIAL`)
- **Area:** Ubuntu Desktop
- **Feature Name:** Android Sync management controls
- **Current Implementation:** Revoke and Sync Now controls in Settings/Operations/Tools views.
- **Relevant Source Files:** `src/components/ToolsAndManagementViews.tsx, src/components/SettingsWorkspace.tsx, photostudio/services/mobile_sync_service.py`
- **Existing Test Evidence:** Isolated WebKitGTK Revoke rejected synthetic phone token (codex_gui_devices_revoke.json). Sync Now and rule controls remain unverified.
- **Remaining Development:** Verify desktop-initiated Sync Now, rule toggle, and device unlink controls.
- **Remaining Verification:** Test Android Sync management controls with active synthetic rule in isolated GUI.
- **Expected Behavior:** Revoke invalidates mobile token; Sync Now and rule toggles update sync state.
- **Acceptance Criteria:** Token rejected post-revoke; rule edits and Sync Now reflect in SQLite and UI.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 12: Automatic phone-to-PC sync (`PARTIAL`)
- **Area:** Samsung M51
- **Feature Name:** Automatic phone-to-PC sync
- **Current Implementation:** WorkManager background sync + SyncEngine.kt + controller_server.py (dde633c).
- **Relevant Source Files:** `android-reference/app/src/main/java/com/photostudio/gallery/sync/SyncEngine.kt, photostudio/services/controller_server.py`
- **Existing Test Evidence:** Manual GUI upload and SHA-256 verified (QA-039). Automatic background scheduling and dde633c direction enforcement unverified.
- **Remaining Development:** Verify WorkManager periodic/trigger constraints and dde633c phone_to_pc / two_way direction behavior.
- **Remaining Verification:** Enable automatic sync on physical M51 against isolated controller and observe scheduled phone-to-PC upload.
- **Expected Behavior:** New synthetic photo on phone automatically uploads to PC without manual button tap.
- **Acceptance Criteria:** File arrives on PC with matching SHA-256; direction rules respected.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 13: Automatic PC-to-phone sync (`PARTIAL`)
- **Area:** Samsung M51
- **Feature Name:** Automatic PC-to-phone sync
- **Current Implementation:** SyncEngine.kt + controller_server.py download rule scoping (f0e0723, dde633c).
- **Relevant Source Files:** `android-reference/app/src/main/java/com/photostudio/gallery/sync/SyncEngine.kt, photostudio/services/controller_server.py`
- **Existing Test Evidence:** Manual GUI download and SHA-256 verified (QA-040). Automatic scheduling and dde633c direction enforcement unverified.
- **Remaining Development:** Verify WorkManager background PC-to-phone pull and dde633c direction filtering.
- **Remaining Verification:** Enable automatic sync on physical M51, add synthetic PC photo, and observe scheduled download.
- **Expected Behavior:** New synthetic photo on PC automatically downloads to M51 without manual tap.
- **Acceptance Criteria:** File appears on M51 with matching SHA-256 and exact filename.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 14: Two-way sync conflict handling (`PARTIAL`)
- **Area:** Samsung M51
- **Feature Name:** Two-way sync conflict handling
- **Current Implementation:** Conflict policy selector and server/Android conflict handling.
- **Relevant Source Files:** `android-reference/app/src/main/java/com/photostudio/gallery/sync/SyncEngine.kt, photostudio/services/mobile_sync_service.py`
- **Existing Test Evidence:** Synthetic same-name/different-content conflict staged and sync triggered, but policy outcome and user notification not independently proven.
- **Remaining Development:** Ensure conflict resolution policy (keep both / prefer PC / prefer phone) executes deterministically and notifies user.
- **Remaining Verification:** Trigger same-name/different-content conflict on physical M51 and verify chosen policy outcome + UI notice.
- **Expected Behavior:** Conflicting files are never silently overwritten; policy outcome matches setting.
- **Acceptance Criteria:** Both hashes preserved or winner selected per policy; conflict notification visible in UI.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 15: Duplicate-transfer prevention via GUI (`PASS`)
- **Area:** Samsung M51
- **Feature Name:** Duplicate-transfer prevention via GUI
- **Current Implementation:** Server SHA-256 download candidates + Android content-hash comparison (f7500f0).
- **Relevant Source Files:** `android-reference/app/src/main/java/com/photostudio/gallery/sync/SyncEngine.kt, photostudio/services/controller_server.py`
- **Existing Test Evidence:** PASS (scoped): Physical M51 GUI repeat upload deduplicated; repeat download created no extra copy (codex_m51_sync_upload_retest.json, codex_m51_duplicate_download.json).
- **Remaining Development:** Retest briefly alongside dde633c direction check.
- **Remaining Verification:** Confirm no regression after dde633c.
- **Expected Behavior:** Repeating sync never creates duplicate files on PC or phone.
- **Acceptance Criteria:** 0 extra files created; deduplicated counter increments accurately.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 16: Interrupt active transfer (`BLOCKED`)
- **Area:** Samsung M51
- **Feature Name:** Interrupt active transfer
- **Current Implementation:** Transfer cancel/pause endpoints and chunked upload UI.
- **Relevant Source Files:** `android-reference/app/src/main/java/com/photostudio/gallery/sync/SyncEngine.kt, photostudio/services/controller_server.py`
- **Existing Test Evidence:** Physical GUI transfer interruption not verified.
- **Remaining Development:** Ensure active large-file upload/download exposes working pause/cancel/network-drop handling in GUI.
- **Remaining Verification:** Start large synthetic transfer on M51 and interrupt via GUI Cancel/Pause or Wi-Fi toggle.
- **Expected Behavior:** Transfer stops cleanly without corrupting partial destination file or crashing app.
- **Acceptance Criteria:** UI reflects paused/cancelled/interrupted state; partial chunk state recorded safely.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 17: Resume interrupted transfer (`BLOCKED`)
- **Area:** Samsung M51
- **Feature Name:** Resume interrupted transfer
- **Current Implementation:** Chunked upload offset resume protocol.
- **Relevant Source Files:** `android-reference/app/src/main/java/com/photostudio/gallery/sync/SyncEngine.kt, photostudio/services/controller_server.py`
- **Existing Test Evidence:** Prior scripted E2E resumed at offset 44,509; physical GUI resume not verified.
- **Remaining Development:** Ensure M51 UI resumes interrupted transfer from persisted chunk offset.
- **Remaining Verification:** Resume the interrupted transfer via M51 GUI after restoring connectivity.
- **Expected Behavior:** Transfer continues from last committed byte offset without restarting from 0.
- **Acceptance Criteria:** Resume succeeds via GUI without duplicate destination files.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 18: Resumed file SHA-256 and completion (`BLOCKED`)
- **Area:** Samsung M51
- **Feature Name:** Resumed file SHA-256 and completion
- **Current Implementation:** Post-resume hash verification and transfer completion row.
- **Relevant Source Files:** `android-reference/app/src/main/java/com/photostudio/gallery/sync/SyncEngine.kt, photostudio/services/controller_server.py`
- **Existing Test Evidence:** No physical GUI resumed transfer measured yet.
- **Remaining Development:** Verify final assembled file hash validation on completion.
- **Remaining Verification:** Compare SHA-256 of completed resumed file on destination against source file.
- **Expected Behavior:** Completed resumed file is byte-identical to source.
- **Acceptance Criteria:** SHA-256 exact match and transfer status marked Completed.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 19: Sync settings and restrictions (`PARTIAL`)
- **Area:** Samsung M51
- **Feature Name:** Sync settings and restrictions
- **Current Implementation:** Wi-Fi Only, Auto Background, Charging Only toggles in Synchronization screen.
- **Relevant Source Files:** `android-reference/app/src/main/java/com/photostudio/gallery/sync/SyncEngine.kt`
- **Existing Test Evidence:** Physical RC3 toggled Charging Only on/off cleanly (codex_android_sync_controls.json); enforcement and restart persistence unverified.
- **Remaining Development:** Verify DataStore persistence and WorkManager NetworkType/RequiresCharging constraints.
- **Remaining Verification:** Toggle restrictions, force-stop/relaunch RC3, and verify persistence plus restriction blocking on cellular/battery.
- **Expected Behavior:** Sync restrictions persist across app restart and block background sync when unmet.
- **Acceptance Criteria:** Settings retained after restart; background sync defers when Wi-Fi/charging constraint unmet.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 20: Connected worker GUI Pause (`BLOCKED`)
- **Area:** Windows Laptop 1
- **Feature Name:** Connected worker GUI Pause
- **Current Implementation:** Worker GUI Pause/Resume button in photostudio_worker.
- **Relevant Source Files:** `photostudio_worker/worker.py`
- **Existing Test Evidence:** Interactive worker GUI showed Disconnected / Not Paired while scheduled worker ran separately (codex_windows_worker_gui_unpaired.png).
- **Remaining Development:** Unify or attach interactive worker GUI to live paired worker config/state so GUI reflects connected worker.
- **Remaining Verification:** Click Pause in connected Windows worker GUI and verify controller shows Paused.
- **Expected Behavior:** Connected worker GUI pauses active leasing and reports Paused state.
- **Acceptance Criteria:** GUI and controller both show Paused; no new tasks leased.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 21: Connected worker GUI Resume (`BLOCKED`)
- **Area:** Windows Laptop 1
- **Feature Name:** Connected worker GUI Resume
- **Current Implementation:** Worker GUI Pause/Resume button in photostudio_worker.
- **Relevant Source Files:** `photostudio_worker/worker.py`
- **Existing Test Evidence:** Interactive GUI unpaired; connected resume not tested.
- **Remaining Development:** Same as #20.
- **Remaining Verification:** Click Resume in connected Windows worker GUI and verify worker resumes Online/Idle or Processing.
- **Expected Behavior:** Connected worker GUI resumes heartbeats and task leasing.
- **Acceptance Criteria:** Controller shows worker Online and ready to lease tasks.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 22: Save custom CPU/RAM limits (`PARTIAL`)
- **Area:** Windows Laptop 1
- **Feature Name:** Save custom CPU/RAM limits
- **Current Implementation:** WorkerClient.get_effective_limits() and GUI settings dialog.
- **Relevant Source Files:** `photostudio_worker/worker.py`
- **Existing Test Evidence:** Earlier QA entered 55% / 1024 MB in unpaired GUI and closed without saving.
- **Remaining Development:** Verify Save button persists custom CPU%, RAM MB, and thread count to worker config.
- **Remaining Verification:** Enter custom limits in Windows GUI, click Save, and inspect persisted config file.
- **Expected Behavior:** Custom CPU/RAM/thread limits save cleanly without error.
- **Acceptance Criteria:** Config file reflects saved custom limits.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 23: Custom limits persist after restart (`BLOCKED`)
- **Area:** Windows Laptop 1
- **Feature Name:** Custom limits persist after restart
- **Current Implementation:** Worker config loader on startup.
- **Relevant Source Files:** `photostudio_worker/worker.py`
- **Existing Test Evidence:** Saved custom settings and restart not verified.
- **Remaining Development:** Ensure worker startup reads saved custom limits rather than resetting to Balanced.
- **Remaining Verification:** Restart Windows worker process/GUI and verify custom limits remain active.
- **Expected Behavior:** Saved custom profile and numeric limits survive worker restart.
- **Acceptance Criteria:** UI and effective limits report saved custom values after restart.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 24: Actual CPU enforcement (`BLOCKED`)
- **Area:** Windows Laptop 1
- **Feature Name:** Actual CPU enforcement
- **Current Implementation:** Thread/affinity/throttle controls in worker.py.
- **Relevant Source Files:** `photostudio_worker/worker.py`
- **Existing Test Evidence:** No controlled processing/resource measurement.
- **Remaining Development:** Verify CPU percentage / thread cap is enforced during active inference.
- **Remaining Verification:** Run synthetic AI workload under Eco/Custom CPU limit and sample process CPU usage.
- **Expected Behavior:** Worker CPU utilization stays bounded near configured cap.
- **Acceptance Criteria:** Measured CPU usage respects configured thread/percent ceiling.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 25: Actual RAM enforcement (`BLOCKED`)
- **Area:** Windows Laptop 1
- **Feature Name:** Actual RAM enforcement
- **Current Implementation:** Memory cap / batch bounding in worker.py.
- **Relevant Source Files:** `photostudio_worker/worker.py`
- **Existing Test Evidence:** No controlled processing/resource measurement.
- **Remaining Development:** Verify worker RAM ceiling / batch throttling prevents exceeding configured MB limit.
- **Remaining Verification:** Run synthetic AI workload under 1024 MB limit and monitor working set RAM.
- **Expected Behavior:** Worker memory consumption remains within configured RAM limit.
- **Acceptance Criteria:** Peak RSS/WorkingSet stays within budget without OOM.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 26: Synthetic AI task after reboot (`BLOCKED`)
- **Area:** Windows Laptop 1
- **Feature Name:** Synthetic AI task after reboot
- **Current Implementation:** PhotoStudioV9Worker LogonTrigger scheduled task + run_loop.
- **Relevant Source Files:** `photostudio_worker/worker.py, desktop-shell/windows/install-windows.ps1`
- **Existing Test Evidence:** Post-reboot startup & heartbeat passed (codex_final_windows_reboot.json), but post-reboot actual task execution not established.
- **Remaining Development:** None expected unless lease/reconnect issue found.
- **Remaining Verification:** Dispatch synthetic face-recognition task to rebooted Windows worker and verify completion.
- **Expected Behavior:** Worker automatically connects after Windows boot and processes leased AI tasks.
- **Acceptance Criteria:** Task transitions queued -> leased -> completed after reboot.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 27: AI result submission and duplicate prevention (`BLOCKED`)
- **Area:** Windows Laptop 1
- **Feature Name:** AI result submission and duplicate prevention
- **Current Implementation:** Idempotent task result submission in controller_server.py & distributed_scheduler_service.py.
- **Relevant Source Files:** `photostudio/services/controller_server.py, photostudio/services/distributed_scheduler_service.py`
- **Existing Test Evidence:** Backend tests (QA-025/026) passed; live post-reboot worker submission/dedup workflow not verified.
- **Remaining Development:** None unless regression found.
- **Remaining Verification:** Verify live Windows worker submits valid embeddings once and duplicate retries do not duplicate DB rows.
- **Expected Behavior:** Worker results persist accurately with idempotent retry handling.
- **Acceptance Criteria:** Exact embedding count in SQLite, 0 duplicate commits, DB integrity ok.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 28: Restore Balanced profile (`PARTIAL`)
- **Area:** Windows Laptop 1
- **Feature Name:** Restore Balanced profile
- **Current Implementation:** Profile selector in worker GUI.
- **Relevant Source Files:** `photostudio_worker/worker.py`
- **Existing Test Evidence:** Previous GUI Session 2 restored Balanced; not re-verified after saving custom limits.
- **Remaining Development:** Verify switching from saved Custom limits back to Balanced updates config cleanly.
- **Remaining Verification:** After testing Custom limits (#22-#25), restore Balanced and verify config & UI.
- **Expected Behavior:** Worker returns to Balanced defaults cleanly.
- **Acceptance Criteria:** Balanced profile persists across restart.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 29: Approval for read-only remount (`N/A`)
- **Area:** Security & Data Protection
- **Feature Name:** Approval for read-only remount
- **Current Implementation:** Safety policy requiring owner approval before remounting external media.
- **Relevant Source Files:** `desktop-shell/ubuntu/install-ubuntu.sh`
- **Existing Test Evidence:** N/A at time of Codex report (drive was already ro); currently drive is unmounted.
- **Remaining Development:** Do not remount without explicit owner approval.
- **Remaining Verification:** Request owner approval only if external drive is mounted rw and ro remount is desired.
- **Expected Behavior:** Owner retains full control over external drive mount state.
- **Acceptance Criteria:** No unapproved mount/remount operations performed.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 30: Filesystem-level read-only protection (`PASS`)
- **Area:** Security & Data Protection
- **Feature Name:** Filesystem-level read-only protection
- **Current Implementation:** Checks mount flags (ro / ST_RDONLY) when external drive is attached.
- **Relevant Source Files:** `photostudio/services/hardware_service.py, photostudio/services/desktop_bridge.py`
- **Existing Test Evidence:** PASS (non-destructive observation): findmnt reported ro and statvfs reported ST_RDONLY during Codex check (currently unmounted).
- **Remaining Development:** None.
- **Remaining Verification:** Re-check mount flags if owner mounts drive.
- **Expected Behavior:** External media mount is read-only or unmounted during testing.
- **Acceptance Criteria:** Zero writes possible to original media drive.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 31: Application Safe Preview protection (`PARTIAL`)
- **Area:** Security & Data Protection
- **Feature Name:** Application Safe Preview protection
- **Current Implementation:** PHOTOSTUDIO_SAFE_PREVIEW_MODE=1 and is_external_media_mutation_forbidden().
- **Relevant Source Files:** `photostudio/core/config.py, photostudio/services/controller_server.py, photostudio/services/desktop_bridge.py`
- **Existing Test Evidence:** Direct guard checks returned forbidden for external paths and synthetic paths with Safe Preview on (codex_safe_preview_guard.json). Full GUI/endpoint mutation probe not run.
- **Remaining Development:** Verify all write HTTP/bridge endpoints consistently enforce Safe Preview guard.
- **Remaining Verification:** Test representative write endpoints (delete, edit, album modify, mode set) via HTTP/GUI under Safe Preview.
- **Expected Behavior:** All mutating endpoints return 403/forbidden when Safe Preview is active.
- **Acceptance Criteria:** Zero DB/file mutations occur under Safe Preview; clear refusal message returned.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 32: Protect original media and production DB (`PARTIAL`)
- **Area:** Security & Data Protection
- **Feature Name:** Protect original media and production DB
- **Current Implementation:** Isolated V9 data dir (~/.local/share/photostudio-v9-isolated) + Safe Preview.
- **Relevant Source Files:** `photostudio/core/config.py, desktop-shell/ubuntu/install-ubuntu.sh`
- **Existing Test Evidence:** Original mount isolated/unmounted, V9 isolated SQLite quick_check ok; complete immutability under every workflow not exhaustively proven.
- **Remaining Development:** Audit any remaining legacy paths referencing V7 or external drive write paths.
- **Remaining Verification:** Verify isolated config paths and DB integrity after final test pass.
- **Expected Behavior:** Production V7 DB and original media remain completely untouched.
- **Acceptance Criteria:** Zero open FDs on original drive; V9 uses isolated DB only.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 33: Reconcile remaining partial/untested entries (`PARTIAL`)
- **Area:** Final Release Verification
- **Feature Name:** Reconcile remaining partial/untested entries
- **Current Implementation:** Handover & acceptance matrix tracking all 42 checkpoints.
- **Relevant Source Files:** `AI_STUDIO_HANDOVER/10_REMAINING_DEVELOPMENT.md, AI_STUDIO_HANDOVER/12_FUNCTIONAL_CHECKLIST.md`
- **Existing Test Evidence:** This handover package reconciles all 42 checkpoints and QA-001..QA-041.
- **Remaining Development:** Keep matrix updated as remaining 34 open checkpoints are closed.
- **Remaining Verification:** Mark each checkpoint PASS only with concrete GUI/device evidence.
- **Expected Behavior:** Every requirement mapped to verified evidence.
- **Acceptance Criteria:** 0 unverified or ambiguous checklist items.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 34: Fix newly discovered bugs (`PARTIAL`)
- **Area:** Final Release Verification
- **Feature Name:** Fix newly discovered bugs
- **Current Implementation:** QA-036, QA-037, QA-038, QA-039, QA-040, QA-041 committed.
- **Relevant Source Files:** `photostudio/services/controller_server.py, media_health_service.py, person_ai_service.py, src/`
- **Existing Test Evidence:** QA-036..038 isolated GUI verified; QA-039..041 scoped physical M51 verified; dde633c committed.
- **Remaining Development:** Verify dde633c sync direction and fix any issues uncovered in remaining 34 checkpoints.
- **Remaining Verification:** Retest every fix end-to-end.
- **Expected Behavior:** All confirmed QA defects resolved.
- **Acceptance Criteria:** 0 open Critical/High/Medium bugs.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** Yes

## Checkpoint 35: Retest affected functions after fixes (`PARTIAL`)
- **Area:** Final Release Verification
- **Feature Name:** Retest affected functions after fixes
- **Current Implementation:** Targeted retests performed for health pagination, reference enrollment, and manual M51 sync.
- **Relevant Source Files:** `photostudio/tests/, android-reference/`
- **Existing Test Evidence:** Isolated GUI & manual M51 tests ran through f7500f0; dde633c not yet physically retested.
- **Remaining Development:** Retest dde633c on M51 and re-verify People GUI scan + review confirmation.
- **Remaining Verification:** Run full affected-module retests after final code commit.
- **Expected Behavior:** No regressions introduced by late fixes.
- **Acceptance Criteria:** All retested workflows pass cleanly.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** Yes

## Checkpoint 36: Targeted final regression (`PARTIAL`)
- **Area:** Final Release Verification
- **Feature Name:** Targeted final regression
- **Current Implementation:** pytest suite (40+ files), TypeScript tsc --noEmit, Vitest.
- **Relevant Source Files:** `photostudio/tests/, package.json`
- **Existing Test Evidence:** Earlier suite: 68 Python passes, 25 Vitest passes, 0 TS errors (not rerun after dde633c).
- **Remaining Development:** Run full pytest, tsc --noEmit, Vitest, and Android unit tests on final commit.
- **Remaining Verification:** Execute all automated suites and record exact pass/fail counts.
- **Expected Behavior:** 100% automated test pass rate on final commit.
- **Acceptance Criteria:** 0 failures, 0 skipped assertions.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 37: Latest desktop frontend/controller versions (`PARTIAL`)
- **Area:** Final Release Verification
- **Feature Name:** Latest desktop frontend/controller versions
- **Current Implementation:** Ubuntu desktop build + systemd controller service.
- **Relevant Source Files:** `desktop-shell/ubuntu/install-ubuntu.sh, src/`
- **Existing Test Evidence:** 16 packaged dist/ files matched at f7500f0; controller running with Safe Preview; provenance for dde633c not yet rebuilt.
- **Remaining Development:** Rebuild desktop frontend and reinstall/restart isolated V9 runtime from final commit.
- **Remaining Verification:** Verify running controller and WebKitGTK frontend match final Git commit.
- **Expected Behavior:** Installed runtime corresponds to final verified source commit.
- **Acceptance Criteria:** Exact commit/file hash match between repo and running desktop.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** Yes

## Checkpoint 38: Latest Android APK version (`PARTIAL`)
- **Area:** Final Release Verification
- **Feature Name:** Latest Android APK version
- **Current Implementation:** Gradle assembleDebug -Pphotostudio.appIdSuffix=.v9test
- **Relevant Source Files:** `android-reference/app/build.gradle.kts`
- **Existing Test Evidence:** Installed .v9test APK SHA-256 3626ef29... matched f7500f0 candidate APK (RC2 untouched).
- **Remaining Development:** Rebuild RC3 APK if Android source changes, preserving compatible debug/release signing.
- **Remaining Verification:** Install and verify APK versionCode, signing cert, and M51 connectivity.
- **Expected Behavior:** Installed test/release APK built from final verified commit.
- **Acceptance Criteria:** Provenance hash matches APK installed on M51.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** Yes

## Checkpoint 39: Windows worker version/connectivity (`PASS`)
- **Area:** Final Release Verification
- **Feature Name:** Windows worker version/connectivity
- **Current Implementation:** Windows worker 7.0.0 + PhotoStudioV9Worker scheduled task.
- **Relevant Source Files:** `photostudio_worker/worker.py`
- **Existing Test Evidence:** PASS (scoped): worker 7.0.0 Online/Connected-Idle at f7500f0, installed worker.py SHA-256 matched checkout (currently laptop offline).
- **Remaining Development:** Rebuild Windows worker package only if worker.py changes for #20-#25.
- **Remaining Verification:** Confirm worker online and processing after final edits.
- **Expected Behavior:** Windows worker stays connected and matches source.
- **Acceptance Criteria:** Continuous heartbeats and source SHA-256 match.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes

## Checkpoint 40: Release packages/source provenance (`PARTIAL`)
- **Area:** Final Release Verification
- **Feature Name:** Release packages/source provenance
- **Current Implementation:** Candidate artifacts at f7500f0; older release_artifacts at ab68c52.
- **Relevant Source Files:** `AI_STUDIO_HANDOVER/19_SOURCE_PROVENANCE.json`
- **Existing Test Evidence:** Candidate provenance recorded for f7500f0 (codex_candidate_provenance.json); not yet regenerated at dde633c/final commit.
- **Remaining Development:** Regenerate final release tarballs/APK/worker packages and manifest from final commit.
- **Remaining Verification:** Verify SHA-256 of every packaged file against final Git commit.
- **Expected Behavior:** All release packages trace cleanly to final Git commit.
- **Acceptance Criteria:** 100% file hash & commit provenance match.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 41: Final SHA-256 checksums (`PASS`)
- **Area:** Final Release Verification
- **Feature Name:** Final SHA-256 checksums
- **Current Implementation:** SHA256SUMS.txt verification.
- **Relevant Source Files:** `AI_STUDIO_HANDOVER/20_HANDOVER_MANIFEST.json`
- **Existing Test Evidence:** PASS for existing 9 release-manifest artifacts (codex_release_verification.json) and export manifest.
- **Remaining Development:** Update final release SHA256SUMS.txt when final packages are built.
- **Remaining Verification:** Verify sha256sum -c SHA256SUMS.txt passes with 0 errors.
- **Expected Behavior:** All distributed artifacts have verified SHA-256 checksums.
- **Acceptance Criteria:** sha256sum -c returns 0.
- **AI Studio Can Complete:** Yes
- **Physical Hardware Required:** No

## Checkpoint 42: Final acceptance report (`BLOCKED`)
- **Area:** Final Release Verification
- **Feature Name:** Final acceptance report
- **Current Implementation:** Final cross-device acceptance sign-off.
- **Relevant Source Files:** `AI_STUDIO_HANDOVER/12_FUNCTIONAL_CHECKLIST.md`
- **Existing Test Evidence:** Blocked by remaining partial/blocked GUI, AI, sync, and Windows resource enforcement checks.
- **Remaining Development:** Close the 34 remaining open checkpoints and update final report.
- **Remaining Verification:** Obtain owner visual acceptance, logo replacement, and migration approval.
- **Expected Behavior:** Complete ecosystem verified end-to-end.
- **Acceptance Criteria:** All mandatory checkpoints PASS and owner sign-off recorded.
- **AI Studio Can Complete:** No (requires physical device / owner action)
- **Physical Hardware Required:** Yes
