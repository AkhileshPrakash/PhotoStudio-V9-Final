# PhotoStudio-Contracts Changelog

## v1.2.0 (PhotoStudio 9.0 — Backward-Compatible Video-to-Picture Mobile Extension)
- Additive-only extension on top of frozen `1.1.1-ps7.0.0` (all 56 base paths / 62 operations preserved unchanged):
  - Added `/api/mobile/v1/v2p/inspect` (`POST`), `/api/mobile/v1/v2p/frame_preview` (`POST`), `/api/mobile/v1/v2p/extract` (`POST`), `/api/mobile/v1/v2p/tasks` (`GET`), `/api/mobile/v1/v2p/tasks/{task_id}/cancel` (`POST`), `/api/mobile/v1/v2p/download` (`GET`, Range-capable).
  - `/api/mobile/v1/capabilities` advertises `contract_version: "1.2.0-ps7.0.0"`, `base_contract_version: "1.1.1-ps7.0.0"`, and `features.video_to_picture: true`.
  - `/api/mobile/v1/search` supports additive `album` filter matching logical albums; `/api/mobile/v1/people` and `/api/mobile/v1/people/groups` return `PersonGroupDto`-compatible numeric `id` and `person_ids`; `/api/mobile/v1/reviews/decide` accepts `"undo"` action.

## v1.1.1 (PhotoStudio 7.0.0 — Complete Mobile API, SSE & APK Distribution)
- Backward-compatible additions (all 44 existing routes preserved):
  - Added `/albums/items`, `/media/move`, `/people/groups`, `/people/references`, `/people/profile/verify`, `/people/subscriptions`, `/reviews/bulk`.
  - Added `/apk/download/{channel}` (Range-capable) and `/apk/upload` (`com.photostudio.gallery`, `minSdk >= 28`).
  - Added `/events/stream` (authenticated SSE with `Last-Event-ID`) and `/events/poll` (bounded buffer fallback).
  - Hardened `/private/library` with mandatory short-lived `/private/unlock` session token (`X-PhotoStudio-Private-Session`) alongside PC `private_authorized=1` and `X-PhotoStudio-Private-Auth: 1`.
  - Added per-device rate limiting (`429`) and negative upload offset validation (`400`).

## v1.1.0 (PhotoStudio 7.0.0)
- Added Normal vs. Secure Folder installation separation (`installation_id`, `installation_type`).
- Added explicit mobile installation approval (`approval_status`).
- Added `sync_tombstones`, `/api/mobile/v1/albums` POST, `/api/mobile/v1/private/library`, `/api/mobile/v1/diagnostics`, and `/api/mobile/v1/apk/*`.
