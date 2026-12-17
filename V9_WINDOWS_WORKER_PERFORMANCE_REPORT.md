# PhotoStudio V9 — Windows Worker Performance & Acceleration Report

**Date:** 2026-12-09 (IST)  
**Benchmark Scope:** Synthetic `320x320` JPEG batch benchmark (`2.18 KB` avg payload, performance profile) executed locally on Ubuntu Intel Core i3-10100 (4C/8T) using `WorkerClient._process_job()` with YuNet+SFace initialized cleanly. Combined physical Windows + Ubuntu network speedup cannot be fabricated until the physical Windows laptop runs live batches.

---

## Measured Local Worker Throughput (YuNet Decode + Inference Loop)

| Batch Size | Elapsed Time | Throughput |
| :---: | :---: | :---: |
| `100` synthetic JPEGs | `0.442 s` | `226.40 images/sec` |
| `500` synthetic JPEGs | `2.243 s` | `222.93 images/sec` |
| `1,000` synthetic JPEGs | `4.658 s` | `214.67 images/sec` |

*Scope note:* Blank synthetic `320x320` images exercise JPEG decoding + YuNet detection pass without multi-face SFace crops or Wi-Fi TLS payload transport. Over LAN, each leased batch carries resized JPEG payloads (`max_dim=1200`), so actual speedup depends on Wi-Fi bandwidth and face density.

## Hardware Acceleration & Resource Profiles

- **`collect_hardware()`** detects ISA flags (`sse2`, `sse4_2`, `avx`, `avx2`, `fma`) and `onnxruntime` execution providers (`OpenVINOExecutionProvider`, `DmlExecutionProvider`, `CPUExecutionProvider`), with OpenCV CPU fallback active by default (`accel_backends_detected_host: ["cpu"]` on current Ubuntu host).
- **Supported Profiles (`get_effective_limits()`):**
  - `eco`: `<= 40%` CPU, `1024 MB` RAM, `1` thread, `0.08s` pacing
  - `balanced`: `<= 65%` CPU, `1536 MB` RAM, `2` threads, `0.02s` pacing
  - `performance`: `<= 90%` CPU, `3072 MB` RAM, up to `4` threads, `0.0s` pacing
  - `custom`: User-configured CPU% (`15..100`), RAM MB (`512..8192`), threads (`1..8`), `idle_only` (`CPU <= 35%`), and `pause_on_battery`
