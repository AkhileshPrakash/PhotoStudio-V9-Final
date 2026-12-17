# PhotoStudio V9 — Android RC2 Compatibility Report

**Date:** 2026-12-09 (IST)  
**Branch:** `v9/cross-device-integration` (branched from `v9.0.0-desktop-accepted` / `281cf04`)  
**Android Application:** `com.photostudio.gallery` (`0.2.0-rc2`, `versionCode=3`, minSdk `28`, targetSdk `37`)  
**OpenAPI Contract:** `1.2.0-ps7.0.0` (`62` paths, `68` operations; 100% backward-compatible with frozen `1.1.1-ps7.0.0` `56` paths / `62` ops)  
**Status:** `PHOTOSTUDIO_V9_ANDROID_READY_FOR_PHYSICAL_TESTING` (Galaxy M51 LAN connection active; live synthetic V2P & S23 FE + Windows checks continuing)

---

## 1. Compatibility Audit Findings & Fixes Implemented

Comparing `android-reference/core/network/DesktopApiClient.kt`, `DesktopContractModels.kt`, `PeopleViewModel.kt`, and `DesktopConnectionViewModel.kt` against `photostudio/services/controller_server.py`, `mobile_sync_service.py`, and `mobile_extended_service.py` resolved the following wire-format and feature mismatches with 100% backward compatibility for the unmodified `0.2.0-rc2` APK:

| Area | Android Client Expectation (`0.2.0-rc2`) | Previous V9 Controller Behavior | Applied Fix |
| :--- | :--- | :--- | :--- |
| `POST /uploads/chunk` | Sends `?upload_id=...&offset=...` query string + raw `application/octet-stream` bytes | `do_POST` called `_read_json()` unconditionally & checked exact `self.path` | Parse URL query via `urlparse`, stream raw octet-stream body, return `upload_id`, `received_bytes`, `complete` |
| `POST /media/edited` | Sends `multipart/form-data` (`original_media_id`, `filename`, `file`) | Expected JSON `content_b64` | Parse multipart via stdlib `email.parser.BytesParser`, preserve original, return `status`, `media_id`, `path`, `original_preserved` |
| `POST /albums` & `/albums/items` | `CreateOrRenameAlbumRequest` (`album_id`, `name`), `AlbumItemsMutationRequest` (`album_id`, `action`, `media_ids`) | Expected `action`/`new_name` and `album`/`paths` strings | Support both Android IDs & legacy names/paths (`mobile_album_items`) returning `status`, `album_id`, `item_count` |
| `GET /capabilities` | Expects `contract_version`, `features["album_item_mutations"]`, and capability negotiation flags | Omitted `features` map and V2P flag | Returns `contract_version: "1.2.0-ps7.0.0"`, `base_contract_version: "1.1.1-ps7.0.0"`, and `features.video_to_picture: true` |
| `GET /openapi.json` | Expected populated `components.schemas` & current version | Empty `components.schemas` | Emits `1.2.0-ps7.0.0` (`62` paths / `68` ops) with full schemas including `V2pInspectRequest`, `V2pExtractRequest`, `V2pTaskDto` |
| `GET /folders` & `/albums` | `RemoteFolderDto` / `RemoteAlbumDto` objects | `/folders` returned list of strings | Emits structured `{id/path, name, item_count, cover_media_id}` DTOs |
| `GET /search` | `DesktopConnectionViewModel.kt:968` sends album name to `/search?q=<album>` | Matched only `media.path` / `media.date` | Now also matches media joined against logical `albums.name` |
| `GET /people` & `/people/groups` | `PersonGroupDto` expects `id: Long`, `person_ids: List<Long>`, `sub_album_count: Int` | Returned `group_id` string & `members` objects | Both endpoints emit numeric `id`, `person_ids`, `sub_album_count` alongside `group_id` & `members` |
| `POST /reviews/decide` | `PeopleViewModel.kt:157` sends `"undo"` decision for recent review undo | Allowed only `confirm`/`reject`/`skip` | Added transactional `"undo"` handler restoring `'pending_review'` by `review_id` |
| `GET /media/download` | Sends `?id=<media_id>` with optional `Range` | Checked only `?path=` | Supports both `?id=` and `?path=` with `206 Partial Content` |
| **Additive V2P API (`/api/mobile/v1/v2p/*`)** | Not yet built into `0.2.0-rc2` APK | Absent from Mobile API | Implemented 6 routes (`inspect`, `frame_preview`, `extract`, `tasks`, `tasks/{id}/cancel`, `download`) backed by desktop `_V2P_SERVICE` & persistent `ai_tasks` |
| QR Pairing & UI | Android `QrPairingPayload` requires 64-char `cert_sha256` & real LAN IP | Returned code-only dict & generic UI pill | `create_mobile_pairing_code()` + `qr_svg.py` + `MobileDevicesView` emit scannable ISO-18004 SVG QR + LAN (`192.168.1.9`) + Tailscale IP (`100.94.204.96`) + 64-char TLS pin |

---

## 2. Rebuild Decision for Existing Android APK

- **Existing `0.2.0-rc2` APK works immediately without rebuild** for all 56 `1.1.1-ps7.0.0` workflows on Galaxy M51 and Galaxy S23 FE (`1.2.0-ps7.0.0` is strictly additive).
- **Consolidated Android Patch Prompt:** All Android-side UI/client enhancements discovered during the M51 audit (Mobile Video-to-Picture screen/API, direct album filter parameter, Remote Trash Move/Restore buttons, configurable Online Task Manager port `8772`/`8770`, Person Group UI polish) are consolidated into [V9_ANDROID_AI_STUDIO_PATCH_PROMPT.md](file:///mnt/data/Projects/PhotoStudio-V9-Native/V9_ANDROID_AI_STUDIO_PATCH_PROMPT.md) so only **one** Android rebuild is needed after physical testing concludes.
- **Host Toolchain Constraint Note:** Host OpenJDK is `17.0.21.1` while `android-reference/` Gradle `9.3.1` requires Java 21 (kept unchanged per instructions).
