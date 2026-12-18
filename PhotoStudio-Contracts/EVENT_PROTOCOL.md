# Event Protocol & Sequencing

- **Incremental Cursor Polling**: `GET /api/mobile/v1/sync/changes?cursor=<seq>` returns monotonically increasing `seq` numbers from `mobile_change_log`.
- **Idempotency**: Upload sessions (`sha256`), task actions, and review decisions include version/status checks.
- **Tombstones**: Deleted/removed sync entries emit `action='tombstone'` so clients do not re-upload or re-download excluded files.
