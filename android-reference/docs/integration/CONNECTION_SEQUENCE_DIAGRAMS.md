# PhotoStudio Connection & Ecosystem Sequence Diagrams

## 1. LAN Discovery (Untrusted Suggestion Only)
```mermaid
sequenceDiagram
    participant Phone as Android (UdpDiscoveryManager)
    participant LAN as UDP Broadcast 255.255.255.255:8766
    participant PC as Ubuntu Desktop (:8766)

    Phone->>LAN: "PHOTOSTUDIO_DISCOVER_V1"
    PC-->>Phone: {"ip":"192.168.1.5","port":8765,"name":"akhilesh","version":"7.0.0","cert_sha256":"..."}
    Note over Phone: Security Rule: Fills ONLY Host & Port in UI.<br/>TLS fingerprint is NEVER auto-trusted from UDP.
```

## 2. First-Time QR Pairing & TLS Verification
```mermaid
sequenceDiagram
    participant Phone as Android (HttpDesktopApiClient)
    participant TLS as OkHttpClientFactory (Bootstrap + Pinned)
    participant PC as Ubuntu Desktop (:8765)
    participant KS as Android Keystore (PairedSessionStore)

    Phone->>Phone: Scan QR -> {host, port, code, cert_sha256 / prefix}
    Phone->>TLS: createQrBootstrapTlsClient(host, pinOrPrefix)
    TLS->>PC: TLS Handshake + GET /api/mobile/v1/health
    PC-->>TLS: Leaf X.509 Cert + 200 OK
    TLS->>TLS: Verify SHA-256 matches QR pin/prefix & capture full 64-char SHA-256
    Phone->>PC: POST /api/mobile/v1/pair (PairRequest + MOB-XXXXXX)
    PC-->>Phone: 200 OK {device_id, auth_token, backup_dest_dir, approval_status}
    Phone->>KS: Encrypt & persist device_id, auth_token, full 64-char cert_sha256
```

## 3. Authenticated Request & Origin-Bound Reconnection
```mermaid
sequenceDiagram
    participant Phone as Android (PinnedOkHttpRegistry)
    participant PC as Ubuntu Desktop (:8765)

    Note over Phone: Verify unmetered Wi-Fi / Ethernet via LanNetworkMonitor
    Phone->>PC: TLS Handshake (strict full 64-char SHA-256 pin check)
    Phone->>PC: GET /api/mobile/v1/capabilities<br/>Headers: X-PhotoStudio-Mobile-Device, X-PhotoStudio-Mobile-Token
    alt Approved & Valid Pin
        PC-->>Phone: 200 OK CapabilitiesResponse
    else Revoked / Unapproved
        PC-->>Phone: 401 Unauthorized -> UI prompts Re-pair / Approval
    else Wrong Certificate Pin
        Phone--xPC: CertificateException (connection aborted)
    end
```

## 4. Phone-to-PC Chunked Upload & SHA-256 Verification
```mermaid
sequenceDiagram
    participant Worker as SyncEngine / BackupSyncWorker
    participant DB as Room (TransferRecordEntity)
    participant PC as Ubuntu Desktop (:8765)

    Worker->>Worker: Compute local file SHA-256
    Worker->>PC: POST /api/mobile/v1/uploads/init (filename, size, sha256, relative_path)
    alt Already on PC (deduplicated = true)
        PC-->>Worker: 200 OK {deduplicated: true}
    else Needs Upload
        PC-->>Worker: 200 OK {upload_id}
        loop Each Chunk (offset >= 0)
            Worker->>PC: POST /api/mobile/v1/uploads/chunk?upload_id=...&offset=...
            PC-->>Worker: 200 OK {received_offset}
            Worker->>DB: Persist lastAckedOffset
        end
        Worker->>PC: POST /api/mobile/v1/uploads/finalize {upload_id, sha256}
        PC-->>Worker: 200 OK {media_id, verified: true}
        Note over Worker: Local phone original is NEVER deleted automatically.
    end
```

## 5. PC-to-Phone Resumable Download & Two-Way Sync
```mermaid
sequenceDiagram
    participant Sync as SyncEngine
    participant DB as Room (SyncCursorEntity / TransferRecordEntity)
    participant PC as Ubuntu Desktop (:8765)

    Sync->>PC: POST /api/mobile/v1/sync/diff (local inventory hashes)
    PC-->>Sync: Missing/changed remote items
    Sync->>PC: GET /api/mobile/v1/media/download?id=123<br/>Header: Range: bytes=<resumeOffset>-
    PC-->>Sync: 206 Partial Content / 200 OK stream
    Sync->>Sync: Write stream + verify size/SHA-256 -> MediaStore insert
    Sync->>PC: GET /api/mobile/v1/sync/changes?cursor=<seq>
    PC-->>Sync: Incremental delta + next_cursor
    Sync->>DB: Update SyncCursorEntity
```

## 6. AI Task Creation & Distributed Worker Monitoring
```mermaid
sequenceDiagram
    participant UI as PcTaskWorkerScreen
    participant PC as Ubuntu Desktop (:8765)
    participant Worker as LAN AI Worker (Windows/Linux)

    UI->>PC: POST /api/mobile/v1/tasks {stage, scan_scope, worker_id}
    PC->>Worker: Dispatch temporary face/AI job
    PC-->>UI: 200 OK RemoteTaskDto (queued/running)
    UI->>PC: GET /api/mobile/v1/events/stream (SSE, Last-Event-ID)
    PC-->>UI: task.progress / worker.heartbeat events
    UI->>PC: GET /api/mobile/v1/workers
    PC-->>UI: CPU, RAM, storage, temp, heartbeat
```

## 7. Double-Gated Private Vault Authorization
```mermaid
sequenceDiagram
    participant User as User (PIN / Biometric)
    participant App as PrivateVaultViewModel
    participant PC as Ubuntu Desktop (:8765)

    User->>App: Unlock local vault via PBKDF2 PIN or BiometricPrompt
    App->>PC: POST /api/mobile/v1/private/unlock<br/>Header: X-PhotoStudio-Private-Auth: 1
    PC-->>App: 200 OK {private_session, ttl_seconds}
    App->>PC: GET /api/mobile/v1/private/library<br/>Headers: X-PhotoStudio-Private-Auth: 1, X-PhotoStudio-Private-Session: <token>
    PC-->>App: 200 OK RemoteLibraryPage (private scope)
    Note over App: MainActivity onStop() auto-locks vault & clears preview keys.
```

## 8. Desktop-Hosted Signed APK Self-Update
```mermaid
sequenceDiagram
    participant App as ApkUpdateManager
    participant PC as Ubuntu Desktop (:8765)
    participant OS as Android PackageInstaller

    App->>PC: GET /api/mobile/v1/apk/manifest
    PC-->>App: Channel manifests (internal/beta/stable, versionCode, sha256)
    App->>App: Reject if versionCode <= current (downgrade protection)
    App->>PC: GET /api/mobile/v1/apk/download/{channel} (with Range resume)
    PC-->>App: APK stream
    App->>App: Verify file SHA-256 + PackageInfo signing cert digest
    App->>OS: Launch ACTION_VIEW via FileProvider (user-approved install)
```
