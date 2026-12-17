# Compatibility & Deprecation Policy

- **Android**: Minimum SDK 28 (Android 9), Target SDK 35.
- **API**: `/api/mobile/v1/` additive-only within major version `1`. `1.2.0-ps7.0.0` (62 paths / 68 ops) is strictly backward-compatible with `1.1.1-ps7.0.0` (`0.2.0-rc2` clients continue working without modification). Breaking changes require `/api/mobile/v2/` with 90-day overlap.
- **Capability Negotiation**: Clients call `GET /api/mobile/v1/capabilities` on connect (`features.video_to_picture`).
