# PhotoStudio-Contracts Feature & Implementation Status Matrix

| # | Contract Area | Operations / Endpoints | Status | Notes |
|---|---|---|---|---|
| 1 | LAN Discovery & Connection | UDP `8766` (`PHOTOSTUDIO_DISCOVER_V1`), `GET /api/mobile/v1/health` | **IMPLEMENTED** | Manual `IP:Port` fallback supported |
| 2 | QR & Pairing-Code Registration | `POST /api/mobile/v1/pair`, Desktop QR JSON | **IMPLEMENTED** | 5-min single-use `MOB-XXXXXX` code |
| 3 | Auth, TLS & Permissions | `X-PhotoStudio-Mobile-*`, `POST /auth/renew`, `POST /auth/revoke`, 9 scopes | **IMPLEMENTED** | TLS + SHA-256 cert pinning |
| 4 | Phone & Secure Folder IDs | `installation_id`, `installation_type` (`normal` \| `secure_folder`), `approval_status` | **IMPLEMENTED** | Separate backup dirs & tokens |
| 5 | Gallery Browsing, Pagination & Search | `GET /library`, `GET /favourites`, `GET /search`, `GET /media/{id}` | **IMPLEMENTED** | Excludes `private_media` & `hidden=1` |
| 6 | Thumbnails & Streaming | `GET /thumbnails/{id}`, `GET /media/stream/{id}`, `GET /media/download` | **IMPLEMENTED** | HTTP `Range` (`206`) streaming |
| 7 | Resumable Uploads & Downloads | `POST /uploads/{init,chunk,finalize}`, `POST /transfers/preview`, `GET /transfers/history`, `POST /transfers/{id}/cancel` | **IMPLEMENTED** | SHA-256 dedup & `.part` atomic commit |
| 8 | Bidirectional Synchronization | `POST /sync/diff`, `GET /sync/changes`, `GET/POST /sync/rules`, `sync_tombstones` | **IMPLEMENTED** | Non-destructive default |
| 9 | Albums, Folders & People Groups | `GET /folders`, `GET/POST /albums`, `POST /albums/items`, `POST /media/move`, `GET/POST /people/groups` | **IMPLEMENTED** | Add/remove album items, move, create/manage groups |
| 10 | AI Face Refs & Pending Review | `GET/POST /people/references`, `POST /people/profile/verify`, `GET/POST /people/subscriptions`, `GET /reviews/pending`, `POST /reviews/decide`, `POST /reviews/bulk` | **IMPLEMENTED** | Exact `face_idx` selection, bulk reject/recheck/undo |
| 11 | Task Manager & Worker Controls | `GET/POST /tasks`, `POST /tasks/{id}/action`, `GET /workers`, `POST /workers/wol` | **IMPLEMENTED** | Shared authoritative scheduler |
| 12 | Private Library Isolation | `POST /private/unlock`, `GET /private/library` | **IMPLEMENTED** | Requires PC `private_authorized=1` + `X-PhotoStudio-Private-Auth: 1` + `X-PhotoStudio-Private-Session` |
| 13 | Storage & Backup Management | `GET /storage`, `GET /media_health`, `GET /reports/summary` | **IMPLEMENTED** | Per-installation `backup_dest_dir` |
| 14 | Signed Android APK Updates | `GET /apk/manifest`, `GET /apk/download/{channel}`, `POST /apk/upload` | **IMPLEMENTED** | Validated with test artifact (`com.photostudio.gallery`); physical Android install pending APK build |
| 15 | Live Status Events & Notifications | `GET /events/stream` (SSE), `GET /events/poll`, `GET /sync/changes?cursor=` | **IMPLEMENTED** | Bounded 500-event ring buffer + `Last-Event-ID` |
| 16 | Errors, Conflicts & Version Negotiation | `GET /capabilities`, `400/401/403/404`, `conflicts` in `/sync/diff` | **IMPLEMENTED** | Frozen V7.0 contract |
