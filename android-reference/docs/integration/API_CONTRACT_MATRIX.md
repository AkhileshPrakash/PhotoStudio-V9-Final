# PhotoStudio Mobile API Contract Matrix (`1.1.1-ps7.0.0`)

**Base Path:** `/api/mobile/v1`  
**Default Transport:** HTTPS (`TLSv1.3` / `TLSv1.2+`), pinned 64-character SHA-256 leaf fingerprint (`OkHttpClientFactory` / `PinnedOkHttpRegistry`).  
**Standard Auth Headers:** `X-PhotoStudio-Mobile-Device`, `X-PhotoStudio-Mobile-Token` (bound strictly to matching `https://host:port` origin).  
**Standard Error Codes:** `400` (validation, e.g., negative chunk offset), `401` (unauthorized/revoked device), `403` (missing double-gate private auth/session), `404` (missing item/route), `429` (rate limited — `Retry-After` respected), `5xx` (server error).

| # | Feature | Method | Endpoint | Auth | Request / Query | Response Schema | Pagination | Timeout | Retry | Android File | Desktop Status | Test Status | Notes |
| :---: | :--- | :---: | :--- | :---: | :--- | :--- | :---: | :---: | :---: | :--- | :---: | :---: | :--- |
| 1 | Health Check | `GET` | `/health` | None | — | `HealthResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Verified live (`200`) | Unit + MockWebServer | Also used by QR TLS bootstrap |
| 2 | OpenAPI Spec | `GET` | `/openapi.json` | None | — | Raw OpenAPI JSON | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Verified live (56 paths) | Unit (`ContractMockDesktopApiClientTest`) | `info.version` desktop tag `1.0.0-ps7.0.0` |
| 3 | Pair Device | `POST` | `/pair` | Code | `PairRequest` | `PairResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented (user gate) | Unit + MockWebServer | Requires `MOB-XXXXXX` + approval |
| 4 | Capabilities | `GET` | `/capabilities` | Device+Token | — | `CapabilitiesResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit + MockWebServer | Feature flag negotiation |
| 5 | Renew Token | `POST` | `/auth/renew` | Device+Token | `{}` | `TokenRenewResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit + MockWebServer | Keystore token rotation |
| 6 | Revoke Session | `POST` | `/auth/revoke` | Device+Token | `{}` | `AuthRevokeResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit + MockWebServer | Clears local session |
| 7 | Controller Info | `GET` | `/info` | Device+Token | — | `ControllerInfoResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit + MockWebServer | Hostname, version, totals |
| 8 | Library List | `GET` | `/library` | Device+Token | `limit`, `offset` | `RemoteLibraryPage` | `limit`/`offset` | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit + MockWebServer | Paged remote gallery |
| 9 | Favourites | `GET` | `/favourites` | Device+Token | `limit`, `offset` | `RemoteLibraryPage` | `limit`/`offset` | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Filtered PC favourites |
| 10 | Search Media | `GET` | `/search` | Device+Token | `q`, `limit`, `offset` | `RemoteLibraryPage` | `limit`/`offset` | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Query search |
| 11 | Media Detail | `GET` | `/media/{id}` | Device+Token | Path `id` | `RemoteMediaDetailResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Full EXIF/metadata |
| 12 | Thumbnail | `GET` | `/thumbnails/{id}` | Device+Token | Path `id` | Image bytes | No | 10s/30s | Coil + OkHttp | `DesktopApiClient.kt` | Implemented | Unit | Pinned Coil `Call.Factory` |
| 13 | Media Stream | `GET` | `/media/stream/{id}` | Device+Token | `Range` header | Video/media stream (`206`) | Byte Range | 10s/30s | ExoPlayer | `ContractUrls` | Implemented | Code + ExoPlayer wiring | `OkHttpDataSource.Factory` |
| 14 | Media Download | `GET` | `/media/download` | Device+Token | `?id=`, optional `Range` | Binary stream | Byte Range | 10s/30s | Resumable offset | `DesktopApiClient.kt` | Implemented | Unit | Preserves original bytes |
| 15 | Edited Upload | `POST` | `/media/edited` | Device+Token | Multipart `file`, `filename`, `original_media_id` | `EditedMediaUploadResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Non-destructive copy upload |
| 16 | Folders List | `GET` | `/folders` | Device+Token | — | `RemoteFoldersResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Remote folder tree |
| 17 | Albums List | `GET` | `/albums` | Device+Token | — | `RemoteAlbumsResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Remote album list |
| 18 | Create/Rename Album | `POST` | `/albums` | Device+Token | `CreateOrRenameAlbumRequest` | `RemoteAlbumDto` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Create or rename |
| 19 | Mutate Album Items | `POST` | `/albums/items` | Device+Token | `AlbumItemsMutationRequest` | `AlbumItemsMutationResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Add/remove items |
| 20 | Move Media | `POST` | `/media/move` | Device+Token | `MediaMoveRequest` | `MediaMoveResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Move to target folder |
| 21 | People List | `GET` | `/people` | Device+Token | — | `PeopleListResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit + MockWebServer | Person profiles |
| 22 | Person Groups List | `GET` | `/people/groups` | Device+Token | — | `PersonGroupsResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Logical people groups |
| 23 | Mutate Person Group | `POST` | `/people/groups` | Device+Token | `PersonGroupMutationRequest` | `PersonGroupDto` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Create/rename/merge |
| 24 | Face References | `GET` | `/people/references` | Device+Token | `?person_id=` | `PersonReferencesResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Exact `face_idx` refs |
| 25 | Mutate Face Ref | `POST` | `/people/references` | Device+Token | `PersonReferenceMutationRequest` | `PersonReferenceDto` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Add/promote/remove ref |
| 26 | Verify Profile | `POST` | `/people/profile/verify` | Device+Token | `PersonProfileVerifyRequest` | `PersonProfileVerifyResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Rebuild/verify person profile |
| 27 | Subscriptions List | `GET` | `/people/subscriptions` | Device+Token | — | `PersonSubscriptionsResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Offline auto-download prefs |
| 28 | Update Subscription | `POST` | `/people/subscriptions` | Device+Token | `UpdatePersonSubscriptionRequest` | `PersonSubscriptionDto` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Toggle auto-download |
| 29 | Pending Reviews | `GET` | `/reviews/pending` | Device+Token | Optional `?person_id=` | `PendingReviewsResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Pending face match cards |
| 30 | Decide Review | `POST` | `/reviews/decide` | Device+Token | `ReviewDecisionRequest` | `ReviewDecisionResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Confirm/reject/quarantine |
| 31 | Bulk Reviews | `POST` | `/reviews/bulk` | Device+Token | `BulkReviewRequest` | `BulkReviewResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Bulk confirm/reject |
| 32 | Tasks List | `GET` | `/tasks` | Device+Token | — | `TasksListResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | AI task queue & progress |
| 33 | Create Task | `POST` | `/tasks` | Device+Token | `CreateTaskRequest` | `RemoteTaskDto` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Supports `scan_scope` |
| 34 | Task Action | `POST` | `/tasks/{task_id}/action` | Device+Token | `TaskActionRequest` | `RemoteTaskDto` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | pause/resume/cancel/retry |
| 35 | Workers List | `GET` | `/workers` | Device+Token | — | `WorkersListResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | CPU/RAM/temp/heartbeat |
| 36 | Worker Wake-on-LAN | `POST` | `/workers/wol` | Device+Token | `WolRequest` | `WolResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Magic packet WoL |
| 37 | Upload Init | `POST` | `/uploads/init` | Device+Token | `UploadInitRequest` | `UploadInitResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit + MockWebServer | SHA-256 dedup check |
| 38 | Upload Chunk | `POST` | `/uploads/chunk` | Device+Token | `?upload_id=&offset=`, octet-stream | `UploadChunkResponse` | Chunked | 10s/30s | Resumable | `DesktopApiClient.kt` | Implemented | Unit (`offset < 0` -> 400) | Client validates `offset >= 0` |
| 39 | Upload Finalize | `POST` | `/uploads/finalize` | Device+Token | `UploadFinalizeRequest` | `UploadFinalizeResponse` | No | 10s/30s | Retryable | `DesktopApiClient.kt` | Implemented | Unit | Server verifies SHA-256 |
| 40 | Transfer Preview | `POST` | `/transfers/preview` | Device+Token | `TransferPreviewRequest` | `TransferPreviewResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Dry-run transfer plan |
| 41 | Transfer History | `GET` | `/transfers/history` | Device+Token | — | `TransferHistoryResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Historical sync log |
| 42 | Cancel Transfer | `POST` | `/transfers/{transfer_id}/cancel` | Device+Token | `{}` | `TransferCancelResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Cancels active transfer |
| 43 | Sync Diff | `POST` | `/sync/diff` | Device+Token | `SyncDiffRequest` | `SyncDiffResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Differential inventory |
| 44 | Sync Changes | `GET` | `/sync/changes` | Device+Token | `?cursor=<seq>` | `SyncChangesResponse` | Cursor | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Incremental PC delta |
| 45 | Sync Rules List | `GET` | `/sync/rules` | Device+Token | — | `SyncRulesResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Server folder sync rules |
| 46 | Create Sync Rule | `POST` | `/sync/rules` | Device+Token | `CreateSyncRuleRequest` | `SyncRuleDto` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Folder direction & Wi-Fi |
| 47 | Relay Pending | `GET` | `/relay/pending` | Device+Token | — | `RelayPendingResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Phone-to-phone staging |
| 48 | Relay Stage | `POST` | `/relay/stage` | Device+Token | `RelayStageRequest` | `RelayStageResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Includes `target_device_id` |
| 49 | SSE Events Stream | `GET` | `/events/stream` | Device+Token | `Last-Event-ID` header | `text/event-stream` | Cursor | Long-lived | Backoff | `LiveEventsClient.kt` | Implemented | Unit | Falls back to `/events/poll` |
| 50 | Events Poll Fallback | `GET` | `/events/poll` | Device+Token | `?cursor=&limit=` | `EventsPollResponse` | Cursor | 10s/30s | Backoff (`429`) | `DesktopApiClient.kt` | Implemented | Unit | Bounded polling fallback |
| 51 | Private Unlock | `POST` | `/private/unlock` | Device+Token+`X-PhotoStudio-Private-Auth: 1` | `PrivateUnlockRequest` | `PrivateUnlockResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Issues short-TTL token |
| 52 | Private Library | `GET` | `/private/library` | Device+Token+PrivateAuth+PrivateSession | `?limit=&offset=` | `RemoteLibraryPage` | `limit`/`offset` | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit (`403` guard) | Double-gated isolation |
| 53 | Storage Summary | `GET` | `/storage` | Device+Token | — | `StorageSummaryResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Disk usage & free space |
| 54 | Media Health | `GET` | `/media_health` | Device+Token | — | `MediaHealthResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Corrupt/missing report |
| 55 | Remote Trash List | `GET` | `/trash` | Device+Token | — | `TrashListResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | View PC trash items |
| 56 | Remote Trash Move | `POST` | `/trash/move` | Device+Token | `TrashMutationRequest` | `TrashMutationResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Soft-delete on PC |
| 57 | Remote Trash Restore | `POST` | `/trash/restore` | Device+Token | `TrashMutationRequest` | `TrashMutationResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Restore from PC trash |
| 58 | Diagnostics | `GET` | `/diagnostics` | Device+Token | — | `DiagnosticsResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Controller & DB health |
| 59 | Reports Summary | `GET` | `/reports/summary` | Device+Token | — | `ReportSummaryResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Backup & AI summary |
| 60 | APK Manifest | `GET` | `/apk/manifest` | Device+Token | — | `ApkManifestResponse` | No | 10s/30s | OkHttp conn | `DesktopApiClient.kt` | Implemented | Unit | Channels: internal/beta/stable |
| 61 | APK Download | `GET` | `/apk/download/{channel}` | Device+Token | Path `channel`, optional `Range` | Binary `.apk` stream | Byte Range | 10s/30s | Resumable | `DesktopApiClient.kt` | Implemented | Unit (`ApkUpdateManager`) | SHA-256 + cert verified |
| 62 | APK Register | `POST` | `/apk/upload` | Device+Token | `ApkUploadRequest` | `ApkManifestResponse` | No | 10s/30s | Manual | `DesktopApiClient.kt` | Implemented | Unit | Admin/build release register |

*Note: `/albums` (`GET`/`POST`), `/people/groups` (`GET`/`POST`), `/people/references` (`GET`/`POST`), `/people/subscriptions` (`GET`/`POST`), `/tasks` (`GET`/`POST`), and `/sync/rules` (`GET`/`POST`) share path entries in OpenAPI 3.0 (`56` unique URL paths across `62` HTTP operations).*
