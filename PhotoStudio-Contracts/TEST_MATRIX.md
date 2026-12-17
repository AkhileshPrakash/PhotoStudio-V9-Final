# Contract Test Matrix

1. Pairing & Normal vs. Secure Folder client separation.
2. Private library `403` enforcement without `private_authorized` + `X-PhotoStudio-Private-Auth`.
3. Path traversal rejection (`400`).
4. Resumable chunked upload + SHA-256 verification + deduplication.
5. HTTP Range (`206`) media streaming.
6. Sync cursor & tombstone persistence.
