# Industrial Synchronization Protocol

## Syncthing vs. PhotoStudio Integrated Sync Evaluation
- **Evaluated**: Syncthing (BEP protocol) vs. Integrated TLS Chunked Sync over `/api/mobile/v1/`.
- **Decision**: Integrated TLS Chunked Sync selected because PhotoStudio requires per-installation (`normal` vs `secure_folder`) backup routing, SQLite `media` + `albums` + `people` metadata binding, private-library exclusion, and Android Scoped Storage compatibility without a second background daemon or separate device-ID trust store.
- **Guarantees**: SHA-256 verification, `.part` atomic completion, duplicate & rename detection, tombstones, non-destructive default (no automatic deletion propagation).
