# PhotoStudio V9 — Automatic Power Failure Recovery Report

**Milestone:** `PHOTOSTUDIO_V9_AUTOMATIC_RECOVERY_CONFIGURED`
**Configured At:** `2026-12-09T16:51:44+05:30`
**24-Hour Recovery Deadline:** `2026-12-10T16:51:44+05:30`
**Saved Conversation ID:** `d0f8424c-a152-458b-abe5-1ac8c59985a1` (`PhotoStudio V9 Autonomous Recovery And Development`)

## 1. Created Scripts & Persistent State

- **Resume Launcher:** `/home/akhilesh/.local/bin/photostudio-v9-resume`
- **Enable Recovery:** `/home/akhilesh/.local/bin/photostudio-v9-recovery-enable`
- **Disable Recovery:** `/home/akhilesh/.local/bin/photostudio-v9-recovery-disable`
- **Status Inspector:** `/home/akhilesh/.local/bin/photostudio-v9-recovery-status` (supports `--json`)
- **Persistent State Directory:** `/home/akhilesh/.local/share/photostudio-v9-recovery/`
  - `state.json` (atomic writes via `mktemp` + `fsync` + `os.replace`, mode `0600`)
  - `enabled` (`1` / `0`)
  - `recovery-prompt.txt`
  - `master-instructions.md`
  - `locks/recovery.lock` (`flock` exclusive lock)
  - `logs/recovery.log` (auto-rotated at 512 KiB, retaining up to 10 archives)

No credentials, personal media, or biometric data are stored in recovery files.

## 2. Desktop Autostart Configuration

- **Autostart File:** `/home/akhilesh/.config/autostart/photostudio-v9-recovery.desktop`
- **Detected Terminal Emulator:** `/usr/bin/ptyxis` (also target of `/usr/bin/x-terminal-emulator`)
- **Exec Command:**
  ```
  /usr/bin/ptyxis -d /mnt/data/Projects/PhotoStudio-V9-Native -T "PhotoStudio V9 Recovery" -- /home/akhilesh/.local/bin/photostudio-v9-resume --autostart
  ```
- **Desktop Validation:** Passed `desktop-file-validate` with exit code `0`.

## 3. Antigravity Recovery Launch Command

Launched inside `/mnt/data/Projects/PhotoStudio-V9-Native` under `systemd-inhibit --what=sleep:idle --mode=block`:

```bash
/home/akhilesh/.gemini/bin/agy \
  --conversation d0f8424c-a152-458b-abe5-1ac8c59985a1 \
  --add-dir /home/akhilesh/PhotoStudio-References \
  --mode auto \
  --effort high \
  --dangerously-skip-permissions \
  --prompt-interactive "<recovery instructions>"
```

- Uses explicit `--conversation` (never `--continue`) and refuses to resume if the conversation title matches an unrelated project (e.g., FaceFusion).
- Falls back to a new scoped session in `/mnt/data/Projects/PhotoStudio-V9-Native` reading `V9_AUTONOMOUS_MASTER_PLAN.md` and `V9_DEVELOPMENT_PROGRESS.md` only if the saved conversation ID is missing from `agy conversations list`.

## 4. Startup Prerequisites, Retry Limits & Deadline Behavior

- **Bounded Prerequisite Waits:**
  - Secondary SSD (`/mnt/data`, UUID `aa40c60e-aae5-404e-a364-984363fda311`), workspace path, and Git remote (`PhotoStudio-V9-Integrated`): up to 6 attempts (`2, 4, 6, 8, 10, 10` seconds). Never creates replacement directories on `/` if `/mnt/data` is missing.
  - Network availability (`ip route get 1.1.1.1` & `getent hosts github.com`): up to 6 attempts (`2, 4, 8, 12, 16, 20` seconds).
  - Isolated DB read-only `PRAGMA quick_check` (`~/.local/share/photostudio-v9-isolated/database/photostudio.db`) and original V7 data protection check.
- **Launch Retry Limits:**
  - Up to 3 bounded launch retries (`15, 30, 60` seconds) for transient startup failures (<120s).
  - Immediately stops and records a blocker on authentication/quota errors (`401`, `403`, `quota`, `rate limit`, `expired token`).
  - Does not restart after clean exit (`rc=0`) or manual disable (`photostudio-v9-recovery-disable`).
- **Duplicate Session Prevention:**
  - Exclusive non-blocking `flock` on `~/.local/share/photostudio-v9-recovery/locks/recovery.lock`.
  - Process table check for existing PhotoStudio `agy` sessions (`d0f8424c-a152-458b-abe5-1ac8c59985a1` or `/home/akhilesh/PhotoStudio-References` or `/mnt/data/Projects/PhotoStudio-V9-Native`). Never terminates unrelated `agy` sessions.
- **24-Hour Deadline Enforcement:**
  - Enforces a 24-hour TTL (`deadline_epoch`) from configuration/enablement (`2026-12-10T16:51:44+05:30`).
  - Refuses new launches after expiry and automatically disables recovery.

## 5. Verification Results (Non-Destructive)

| Check | Command / Mode | Result |
| :--- | :--- | :--- |
| Bash syntax checks | `bash -n` on all 4 scripts | Passed (`0`) |
| Desktop entry validation | `desktop-file-validate` | Passed (`0`) |
| Status inspection | `photostudio-v9-recovery-status --json` | Passed (`enabled: true`, `conversation_verified: true`) |
| Live duplicate session guard | `photostudio-v9-resume --dry-run` | Detected active PhotoStudio `agy` PIDs and exited `0` |
| Full launch command check | `photostudio-v9-resume --dry-run --ignore-running-check` | All checks + DB `quick_check: ok` passed; printed exact `systemd-inhibit ... agy --conversation ... --dangerously-skip-permissions` |
| Missing SSD handling | `--simulate-missing-ssd` | Retried boundedly without creating directories; exited `1` |
| Missing network handling | `--simulate-no-network` | Retried boundedly; exited `1` |
| Expired 24h deadline | `--simulate-expired-deadline` | Logged expiry and exited `0` cleanly |
| `flock` contention | Concurrent `flock -x` hold + `photostudio-v9-resume` | Detected lock contention and exited `0` |
| Disable / Re-enable | `disable` -> `--dry-run` -> `enable` | Disabled cleanly, refused launch, then re-enabled |
| Terminal launch syntax | `ptyxis -d ... -T ... -- photostudio-v9-resume --dry-run` | Exited `0` |

## 6. Operator Commands

- **Enable:** `~/.local/bin/photostudio-v9-recovery-enable` (pass `--reset-ttl` to reset 24h window)
- **Disable:** `~/.local/bin/photostudio-v9-recovery-disable`
- **Status:** `~/.local/bin/photostudio-v9-recovery-status`
- **Manual Resume:** `~/.local/bin/photostudio-v9-resume`

## 7. Remaining BIOS & Login Requirements

- **BIOS:** User must manually confirm Gigabyte BIOS `AC BACK` is set to `Always On` (not modified programmatically).
- **Ubuntu Desktop Login:** User-level `~/.config/autostart/photostudio-v9-recovery.desktop` starts automatically **after** Ubuntu desktop session login. Automatic Ubuntu login was intentionally **not** enabled programmatically per safety rules; if unattended pre-login desktop startup after power loss is desired, the user must enable automatic login manually in Ubuntu Settings -> Users.
