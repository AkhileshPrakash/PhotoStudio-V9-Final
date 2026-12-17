# PhotoStudio V9 — Android Master Implementation & Handover Prompt

- **Handover Directory:** `V9_ANDROID_INTEGRATION_HANDOVER/`
- **Sanitized Archive:** `V9_ANDROID_INTEGRATION_HANDOVER.zip` (`27` files, `42,817` bytes, verified zero `.db`/`.apk`/`.pem`/`.key`/media files)
- **Contract:** `1.1.1-ps7.0.0` (`56` paths, `62` operations)
- **Default Discovery & Ports:** UDP `8766` (`PHOTOSTUDIO_DISCOVER_V1`), HTTPS `:8767` (Isolated V9) or `:8765`, Online TM loopback `:8772` / `:8770` behind private Tailscale Serve.
- **Pinning & Auth:** Require 64-char leaf SHA-256 pinning (`X-PhotoStudio-Mobile-Device` + `X-PhotoStudio-Mobile-Token`), separate `normal` vs `secure_folder` `installation_id`, keep Private Vault double-gated, and treat deletes strictly via additive tombstones/trash without propagating permanent deletions automatically.
