"""Compatibility wrapper delegating face detection to the YuNet + SFace FaceEngine."""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Callable

from .face_engine import get_face_engine, release_face_engine


class FaceDetector:
    """YuNet-only face detector wrapper."""

    def detect_faces(self, image_path: Path, max_dim: int = 1200) -> List[dict]:
        engine = get_face_engine()
        faces = engine.detect_and_embed(image_path, max_dim=max_dim)
        return [
            {
                'x': f.x,
                'y': f.y,
                'w': f.w,
                'h': f.h,
                'confidence': f.det_score,
                'landmarks': f.landmarks,
                'quality_ok': f.quality_ok,
                'quality_reason': f.quality_reason,
                'embedding': f.embedding,
            }
            for f in faces
        ]


def get_detector() -> FaceDetector:
    return FaceDetector()


def release_detector():
    release_face_engine()
