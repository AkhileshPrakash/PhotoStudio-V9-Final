#!/usr/bin/env python3
"""
PhotoStudio V9 — Real FFmpeg / FFprobe Video-to-Picture Extraction Benchmark
Generates synthetic 720p, 1080p, 4K (3840x2160), 60fps, and variable-frame-rate (VFR)
videos in an isolated temporary directory, executes real VideoToPictureService
inspections and extractions, verifies SHA-256 preservation of all input videos,
and writes measured timings and memory usage to benchmark-v2p-results.json.
"""

from __future__ import annotations

import json
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from photostudio.services.video_to_picture_service import (
    ExtractionJobConfig,
    VideoToPictureService,
)


def _generate_video(
    output_path: Path,
    width: int,
    height: int,
    duration_sec: float,
    fps: int,
    vfr: bool = False,
) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={width}x{height}:rate={fps}:duration={duration_sec}",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
    ]
    if vfr:
        cmd.extend(["-vsync", "vfr"])
    cmd.append(str(output_path))
    subprocess.run(cmd, check=True)


def run_benchmarks() -> dict:
    service = VideoToPictureService()
    results: list[dict] = []

    with tempfile.TemporaryDirectory(prefix="ps_v2p_bench_") as tmp_dir:
        tmp = Path(tmp_dir)
        out_dir = tmp / "extracted"
        out_dir.mkdir(parents=True, exist_ok=True)

        workloads = [
            {
                "id": "720p_30fps_manual_single",
                "label": "720p (1280x720 @ 30fps) Manual Frame Capture",
                "width": 1280,
                "height": 720,
                "duration": 4.0,
                "fps": 30,
                "vfr": False,
                "cfg": ExtractionJobConfig(
                    mode="manual",
                    range_start_sec=1.25,
                    output_format="jpg",
                ),
            },
            {
                "id": "1080p_30fps_time_interval_1s",
                "label": "1080p (1920x1080 @ 30fps) Time Interval (every 1.0s)",
                "width": 1920,
                "height": 1080,
                "duration": 5.0,
                "fps": 30,
                "vfr": False,
                "cfg": ExtractionJobConfig(
                    mode="time_interval",
                    interval_sec=1.0,
                    output_format="jpg",
                ),
            },
            {
                "id": "1080p_60fps_frame_interval_15f",
                "label": "1080p High-FPS (1920x1080 @ 60fps) Frame Interval (every 15th frame)",
                "width": 1920,
                "height": 1080,
                "duration": 3.0,
                "fps": 60,
                "vfr": False,
                "cfg": ExtractionJobConfig(
                    mode="frame_interval",
                    frame_step=15,
                    output_format="webp",
                ),
            },
            {
                "id": "4k_2160p_best_picture",
                "label": "4K UHD (3840x2160 @ 24fps) Best Picture Quality Scoring (Top 3)",
                "width": 3840,
                "height": 2160,
                "duration": 2.5,
                "fps": 24,
                "vfr": False,
                "cfg": ExtractionJobConfig(
                    mode="best_picture",
                    best_count=3,
                    output_format="png",
                ),
            },
            {
                "id": "720p_vfr_scene_change",
                "label": "720p Variable Frame Rate (VFR) Scene Change + Smart Filters",
                "width": 1280,
                "height": 720,
                "duration": 4.0,
                "fps": 24,
                "vfr": True,
                "cfg": ExtractionJobConfig(
                    mode="scene_change",
                    scene_sensitivity=0.25,
                    output_format="jpg",
                ),
            },
        ]

        batch_paths: list[str] = []

        for w in workloads:
            video_path = tmp / f"{w['id']}.mp4"
            _generate_video(
                video_path,
                width=w["width"],
                height=w["height"],
                duration_sec=w["duration"],
                fps=w["fps"],
                vfr=w["vfr"],
            )
            batch_paths.append(str(video_path))

            t_inspect_start = time.perf_counter()
            meta = service.inspect_video(video_path)
            inspect_ms = round((time.perf_counter() - t_inspect_start) * 1000.0, 2)

            job_out = out_dir / w["id"]
            cfg: ExtractionJobConfig = w["cfg"]

            job_res = service.run_extraction_job(
                video_path=video_path,
                output_dir=job_out,
                cfg=cfg,
            )
            rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            rss_mb = round(rss_kb / 1024.0, 2)

            results.append(
                {
                    "id": w["id"],
                    "label": w["label"],
                    "resolution": f"{meta.width}x{meta.height}",
                    "fps": meta.fps,
                    "is_vfr": meta.is_vfr,
                    "mode": cfg.mode,
                    "output_format": cfg.output_format,
                    "inspect_ms": inspect_ms,
                    "time_to_first_frame_ms": job_res["firstFrameMs"],
                    "total_extraction_ms": job_res["totalElapsedMs"],
                    "pictures_extracted": job_res["extractedCount"],
                    "pictures_per_sec": job_res["picturesPerSec"],
                    "source_sha256_preserved": job_res["originalHashVerified"],
                    "peak_process_rss_mb": rss_mb,
                }
            )

        # Multi-video batch extraction benchmark (all 5 videos in one batch)
        t_batch_start = time.perf_counter()
        batch_extracted = 0
        batch_all_hashes_preserved = True
        for idx, bpath in enumerate(batch_paths):
            b_cfg = ExtractionJobConfig(
                mode="fixed_count",
                fixed_count=2,
                output_format="jpg",
            )
            b_res = service.run_extraction_job(
                video_path=bpath,
                output_dir=out_dir / f"batch_{idx}",
                cfg=b_cfg,
            )
            batch_extracted += b_res["extractedCount"]
            if not b_res["originalHashVerified"]:
                batch_all_hashes_preserved = False
        batch_elapsed_ms = round((time.perf_counter() - t_batch_start) * 1000.0, 2)

        summary = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "ffmpeg_binary": service.ffmpeg_bin,
            "ffprobe_binary": service.ffprobe_bin,
            "hardware_accelerators_detected": service.detect_hardware_acceleration(),
            "workloads": results,
            "multi_video_batch": {
                "videos_processed": len(batch_paths),
                "total_pictures_extracted": batch_extracted,
                "total_elapsed_ms": batch_elapsed_ms,
                "pictures_per_sec": round(
                    batch_extracted / max(0.001, batch_elapsed_ms / 1000.0), 2
                ),
                "all_source_sha256_preserved": batch_all_hashes_preserved,
            },
        }
        return summary


if __name__ == "__main__":
    data = run_benchmarks()
    out_file = ROOT_DIR / "benchmark-v2p-results.json"
    out_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(json.dumps(data, indent=2))
