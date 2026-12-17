# 01 — PhotoStudio V9 Project Overview

## Mission & Product Identity
PhotoStudio V9 is a local-first, privacy-preserving cross-device photo & video management, AI face recognition, media health, synchronization, and editing ecosystem.

- **Primary Controller & Desktop App:** Ubuntu Linux (Target hardware: Intel Core i3-10100 4C/8T, 8 GB RAM, Intel UHD 630 iGPU).
- **Mobile Client:** Native Android Kotlin / Jetpack Compose (`android-reference/`, RC3 development branch, side-by-side test package suffix `.v9test`).
- **Distributed Compute Node:** Windows AI Worker (`photostudio_worker/worker.py`) for offloaded local YuNet + SFace face detection/embedding tasks.
- **Source Baseline:** Exported cleanly from `v9/remediation-20261213` at commit `dde633cb1fafe7eb6a39cc40734d8f1b98356a9c`.

## Core Principles
1. **Protect Original Media:** Never delete, overwrite, move, or re-encode original photographs or videos during analysis, indexing, thumbnailing, or testing. Safe Preview (`PHOTOSTUDIO_SAFE_PREVIEW_MODE=1`) and filesystem read-only guards protect external libraries.
2. **Local-First Privacy:** All AI inference (YuNet + SFace 128-D ONNX) runs locally on Ubuntu or paired LAN/Tailscale workers. No cloud vision APIs are used.
3. **Manual-Only People Merging:** People profiles are never auto-merged; pending AI matches require explicit user confirmation or rejection.
4. **Loopback-Only Online Task Manager:** The Online Task Manager (`127.0.0.1:8770` standard / `127.0.0.1:8772` isolated) stays bound to loopback behind private Tailscale Serve, never exposed publicly.
5. **Preserved Design System:** Midnight Glassmorphism (`#101923` canvas, `#1C2B38` surface, `#C5F568` accent) with lightweight/opaque rendering modes for low-resource hardware.
