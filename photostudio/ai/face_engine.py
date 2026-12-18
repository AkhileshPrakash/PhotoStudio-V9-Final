"""Offline Face Detection & Recognition Engine (YuNet + SFace).

Architecture:
- Pretrained Detection: YuNet (cv2.FaceDetectorYN) ONLY.
- Pretrained Alignment & Embedding: SFace (cv2.FaceRecognizerSF) ONLY via 5-point landmarks.
- Embeddings: 128-D float32 L2-normalized vectors.
- Orientation Estimation: Geometric yaw/pitch/roll from 5-point facial landmarks.
- Similarity: Vectorized NumPy cosine similarity.
- Calibration (not a scientific probability):
  - 90-100%: Automatic assignment (requires cosine >= 0.50, multi-ref consensus, no competing match)
  - 70-89%:  Manual review (cosine 0.363..0.499, or >= 0.50 without consensus/ambiguous)
  - < 70%:   No match for current person (cosine < 0.363)
- Strict failure: Raises RuntimeError if YuNet or SFace ONNX model is missing.
"""
from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps

from ..core.config import YUNET_MODEL_PATH, SFACE_MODEL_PATH


try:
    cv2.setNumThreads(2)
except Exception:
    pass


# Calibration constants for SFace (face_recognition_sface_2021dec.onnx)
# Official OpenCV SFace cosine threshold is 0.363.
SFACE_NO_MATCH_THRESHOLD = 0.363  # Below 0.363 -> < 70% (no match)
SFACE_AUTO_THRESHOLD = 0.52       # >= 0.52 with multi-ref consensus -> 90%..99% (auto-assign)
SFACE_COMPETING_MARGIN = 0.08     # Competing person within 0.08 -> force review (cap 88%)
MIN_FACE_SIZE_PX = 36
MIN_DET_CONFIDENCE = 0.70
MIN_SHARPNESS_VAR = 32.0


@dataclass
class DetectedFace:
    """A single detected and aligned face with normalized 128-D SFace embedding."""
    face_idx: int
    x: int
    y: int
    w: int
    h: int
    det_score: float
    landmarks: List[Tuple[int, int]]
    quality_ok: bool
    quality_reason: str
    quality_score: float
    orientation: str
    embedding: Optional[np.ndarray]
    aligned_bgr: Optional[np.ndarray] = None


def estimate_face_orientation(landmarks: List[Tuple[int, int]]) -> str:
    """Estimate coarse face orientation from YuNet 5-point landmarks.

    Landmarks order: [right_eye, left_eye, nose, right_mouth, left_mouth].
    Returns one of: 'front', 'left', 'right', 'side', 'up', 'down', 'tilted'.
    """
    if len(landmarks) < 5:
        return "front"
    re_x, re_y = landmarks[0]
    le_x, le_y = landmarks[1]
    n_x, n_y = landmarks[2]
    rm_x, rm_y = landmarks[3]
    lm_x, lm_y = landmarks[4]

    dx = le_x - re_x
    dy = le_y - re_y
    roll_deg = abs(math.degrees(math.atan2(dy, max(1.0, abs(dx)))))
    if roll_deg > 18.0:
        return "tilted"

    eye_dist = max(1.0, math.hypot(dx, dy))
    eye_mid_x = (re_x + le_x) * 0.5
    eye_mid_y = (re_y + le_y) * 0.5
    mouth_mid_y = (rm_y + lm_y) * 0.5

    nose_dx = (n_x - eye_mid_x) / eye_dist
    if abs(nose_dx) > 0.55:
        return "side"
    if nose_dx < -0.22:
        return "right"
    if nose_dx > 0.22:
        return "left"

    face_v = max(1.0, mouth_mid_y - eye_mid_y)
    nose_v = (n_y - eye_mid_y) / face_v
    if nose_v < 0.34:
        return "up"
    if nose_v > 0.72:
        return "down"
    return "front"


class FaceEngine:
    """Thread-safe YuNet + SFace detection and recognition engine."""

    def __init__(self):
        self._lock = threading.Lock()
        self._yunet: Optional[cv2.FaceDetectorYN] = None
        self._sface: Optional[cv2.FaceRecognizerSF] = None

    def _ensure_models(self) -> None:
        if self._yunet is None:
            if not YUNET_MODEL_PATH.is_file():
                raise RuntimeError(f"YuNet face detection model missing: {YUNET_MODEL_PATH}")
            self._yunet = cv2.FaceDetectorYN.create(
                str(YUNET_MODEL_PATH), "", (320, 320), MIN_DET_CONFIDENCE, 0.3, 5000
            )
        if self._sface is None:
            if not SFACE_MODEL_PATH.is_file():
                raise RuntimeError(f"SFace face recognition model missing: {SFACE_MODEL_PATH}")
            self._sface = cv2.FaceRecognizerSF.create(str(SFACE_MODEL_PATH), "")

    @staticmethod
    def load_bgr_with_exif(image_path: Path, max_dim: int = 1400) -> Tuple[Optional[np.ndarray], float]:
        try:
            with Image.open(image_path) as pil_im:
                raw_w, raw_h = pil_im.size
                try:
                    # Fast libjpeg DCT downscale when image is much larger than max_dim
                    pil_im.draft("RGB", (max_dim * 2, max_dim * 2))
                except Exception:
                    pass
                pil_im = ImageOps.exif_transpose(pil_im)
                orig_w, orig_h = pil_im.size
                if orig_w <= 0 or orig_h <= 0:
                    return None, 1.0
                # Map full pre-draft dimensions to EXIF-oriented dimensions
                if (orig_w > orig_h) != (raw_w > raw_h):
                    full_w, full_h = raw_h, raw_w
                else:
                    full_w, full_h = raw_w, raw_h
                scale = min(1.0, max_dim / max(orig_w, orig_h))
                if scale < 1.0:
                    pil_im = pil_im.resize(
                        (max(1, int(orig_w * scale)), max(1, int(orig_h * scale))),
                        Image.Resampling.BILINEAR,
                    )
                rgb = np.array(pil_im.convert("RGB"))
                final_w = rgb.shape[1]
                inv_scale = (full_w / final_w) if final_w > 0 else 1.0
                return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), inv_scale
        except Exception:
            try:
                bgr = cv2.imread(str(image_path))
                if bgr is None or bgr.size == 0:
                    return None, 1.0
                oh, ow = bgr.shape[:2]
                scale = min(1.0, max_dim / max(oh, ow))
                if scale < 1.0:
                    bgr = cv2.resize(bgr, (max(1, int(ow * scale)), max(1, int(oh * scale))), interpolation=cv2.INTER_AREA)
                return bgr, (1.0 / scale if scale > 0 else 1.0)
            except Exception:
                return None, 1.0

    def detect_and_embed_bgr(self, bgr: np.ndarray, inv_scale: float = 1.0) -> List[DetectedFace]:
        """Run YuNet + SFace directly on an in-memory BGR frame (used for photos & video frames)."""
        h, w = bgr.shape[:2]
        if h < 20 or w < 20:
            return []

        with self._lock:
            self._ensure_models()
            yunet = self._yunet
            sface = self._sface
            yunet.setInputSize((w, h))
            _, raw_faces = yunet.detect(bgr)

        if raw_faces is None or len(raw_faces) == 0:
            return []

        results: List[DetectedFace] = []
        for idx, face_row in enumerate(raw_faces):
            fx, fy, fw, fh = int(face_row[0]), int(face_row[1]), int(face_row[2]), int(face_row[3])
            det_score = float(face_row[14])

            landmarks = [
                (int(face_row[4] * inv_scale), int(face_row[5] * inv_scale)),
                (int(face_row[6] * inv_scale), int(face_row[7] * inv_scale)),
                (int(face_row[8] * inv_scale), int(face_row[9] * inv_scale)),
                (int(face_row[10] * inv_scale), int(face_row[11] * inv_scale)),
                (int(face_row[12] * inv_scale), int(face_row[13] * inv_scale)),
            ]
            orientation = estimate_face_orientation(landmarks)

            quality_ok = True
            quality_reason = "ok"
            if fw < MIN_FACE_SIZE_PX or fh < MIN_FACE_SIZE_PX:
                quality_ok = False
                quality_reason = "too_small"
            elif det_score < MIN_DET_CONFIDENCE:
                quality_ok = False
                quality_reason = "low_detection_score"
            elif fw <= 0 or fh <= 0 or (fw / max(1, fh)) > 2.2 or (fh / max(1, fw)) > 2.5:
                quality_ok = False
                quality_reason = "bad_aspect"

            emb: Optional[np.ndarray] = None
            aligned: Optional[np.ndarray] = None
            sharpness = 0.0
            try:
                with self._lock:
                    aligned = sface.alignCrop(bgr, face_row)
                    sharpness = float(cv2.Laplacian(cv2.cvtColor(aligned, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())
                    if quality_ok and sharpness < MIN_SHARPNESS_VAR:
                        quality_ok = False
                        quality_reason = "blurry"
                    feat = sface.feature(aligned)
                vec = feat.flatten().astype(np.float32)
                norm = float(np.linalg.norm(vec))
                if norm > 1e-6:
                    emb = vec / norm
                else:
                    quality_ok = False
                    quality_reason = "zero_embedding"
            except Exception:
                quality_ok = False
                quality_reason = "alignment_failed"

            sharp_norm = min(1.0, sharpness / 250.0)
            size_norm = min(1.0, min(fw, fh) / 160.0)
            q_score = round(0.45 * min(1.0, det_score) + 0.35 * sharp_norm + 0.20 * size_norm, 4)

            results.append(DetectedFace(
                face_idx=idx,
                x=max(0, int(fx * inv_scale)),
                y=max(0, int(fy * inv_scale)),
                w=max(1, int(fw * inv_scale)),
                h=max(1, int(fh * inv_scale)),
                det_score=det_score,
                landmarks=landmarks,
                quality_ok=quality_ok,
                quality_reason=quality_reason,
                quality_score=q_score,
                orientation=orientation,
                embedding=emb,
                aligned_bgr=aligned,
            ))

        return results

    def detect_and_embed(self, image_path: Path, max_dim: int = 1400, fallback_tiling: bool = True) -> List[DetectedFace]:
        self._ensure_models()
        bgr, inv_scale = self.load_bgr_with_exif(image_path, max_dim=max_dim)
        if bgr is None:
            raise IOError(f"Unreadable image: {image_path}")
        faces = self.detect_and_embed_bgr(bgr, inv_scale=inv_scale)
        if any(f.quality_ok for f in faces) or not fallback_tiling:
            return faces

        # Only re-read at high resolution when the initial pass actually downscaled the source photo
        if inv_scale > 1.08:
            hi_bgr, hi_inv = self.load_bgr_with_exif(image_path, max_dim=3200)
            if hi_bgr is None:
                return faces
            hi_faces = self.detect_and_embed_bgr(hi_bgr, inv_scale=hi_inv)
            if any(f.quality_ok for f in hi_faces):
                return hi_faces
        else:
            hi_bgr, hi_inv, hi_faces = bgr, inv_scale, faces

        hh, hw = hi_bgr.shape[:2]
        if max(hh, hw) >= 900:
            tiled: List[DetectedFace] = []
            tw = max(320, int(hw * 0.60))
            th = max(320, int(hh * 0.60))
            xs = [0, max(0, hw - tw)]
            ys = [0, max(0, hh - th)]
            for ty in ys:
                for tx in xs:
                    crop = hi_bgr[ty:ty + th, tx:tx + tw]
                    t_faces = self.detect_and_embed_bgr(crop, inv_scale=hi_inv)
                    for tf in t_faces:
                        tf.x += int(tx * hi_inv)
                        tf.y += int(ty * hi_inv)
                        tf.landmarks = [(lx + int(tx * hi_inv), ly + int(ty * hi_inv)) for lx, ly in tf.landmarks]
                        # Deduplicate overlapping tile detections, retaining the better detection
                        dup_idx = -1
                        for idx_p, prev in enumerate(tiled):
                            if abs(prev.x - tf.x) < max(24, prev.w * 0.45) and abs(prev.y - tf.y) < max(24, prev.h * 0.45):
                                dup_idx = idx_p
                                break
                        if dup_idx >= 0:
                            prev = tiled[dup_idx]
                            if (tf.quality_ok and not prev.quality_ok) or (tf.quality_ok == prev.quality_ok and tf.det_score > prev.det_score):
                                tf.face_idx = prev.face_idx
                                tiled[dup_idx] = tf
                        else:
                            tf.face_idx = len(tiled)
                            tiled.append(tf)
            if any(f.quality_ok for f in tiled):
                return tiled
            if tiled:
                return tiled

        return hi_faces if hi_faces else faces

    def release(self):
        with self._lock:
            self._yunet = None
            self._sface = None


RECOGNITION_PROFILES = {
    "strict": {
        "label": "Strict Accuracy (>=98% Precision)",
        "auto_sim": 0.50,
        "review_sim": SFACE_NO_MATCH_THRESHOLD,
        "min_margin": 0.12,
        "high_comp_margin": 0.15,
        "high_comp_floor": 0.46,
        "allow_auto": True,
    },
    "balanced": {
        "label": "Balanced (High Coverage + Precision)",
        "auto_sim": 0.46,
        "review_sim": SFACE_NO_MATCH_THRESHOLD,
        "min_margin": 0.08,
        "high_comp_margin": 0.12,
        "high_comp_floor": 0.46,
        "allow_auto": True,
    },
    "discovery": {
        "label": "Review Discovery (Manual Review Only)",
        "auto_sim": 0.50,
        "review_sim": 0.34,
        "min_margin": 0.12,
        "high_comp_margin": 0.15,
        "high_comp_floor": 0.46,
        "allow_auto": False,
    },
}


def cosine_to_confidence(
    sim: float,
    consensus_count: int,
    total_refs: int,
    competing_sim: float = 0.0,
    profile: str = "strict",
    person_auto_sim: Optional[float] = None,
) -> float:
    """Calibrate SFace cosine similarity into a 0.0..1.0 score using the selected profile.

    Thresholds:
    - 0.90..1.00: Automatic assignment (meets profile auto_sim, consensus, & margin over competing people)
    - 0.70..0.89: Manual review
    - < 0.70:     No match for current person
    """
    prof = RECOGNITION_PROFILES.get(profile, RECOGNITION_PROFILES["strict"])
    review_sim = float(prof["review_sim"])
    auto_sim = float(person_auto_sim if person_auto_sim is not None else prof["auto_sim"])

    if sim < review_sim:
        if sim <= 0.0:
            return 0.0
        return round(min(0.69, (sim / review_sim) * 0.69), 4)

    if not prof["allow_auto"]:
        ratio = min(1.0, (sim - review_sim) / max(0.05, 0.75 - review_sim))
        return round(0.70 + ratio * 0.19, 4)

    if sim < auto_sim:
        ratio = (sim - review_sim) / max(0.01, auto_sim - review_sim)
        return round(0.70 + ratio * 0.19, 4)

    has_consensus = (total_refs >= 2 and consensus_count >= 2)
    req_margin = prof["high_comp_margin"] if competing_sim >= prof["high_comp_floor"] else prof["min_margin"]
    is_ambiguous = (competing_sim > 0.0) and ((sim - competing_sim) < req_margin)

    if not has_consensus or is_ambiguous:
        return 0.88  # Route to manual review instead of auto-assigning

    ratio = min(1.0, (sim - auto_sim) / 0.35)
    return round(0.90 + ratio * 0.09, 4)


def select_active_references(
    embeddings: List[np.ndarray],
    qualities: List[float],
    orientations: List[str],
    max_active: int = 120,
    dedup_cosine: float = 0.94,
) -> np.ndarray:
    """Select a diverse, high-quality active reference matrix without near-duplicate bloat.

    Prioritizes 'front' quality anchors first, then underrepresented orientations.
    """
    if not embeddings:
        return np.empty((0, 128), dtype=np.float32)

    indices = list(range(len(embeddings)))
    indices.sort(
        key=lambda i: (1 if orientations[i] == "front" else 0, qualities[i]),
        reverse=True,
    )

    selected: List[np.ndarray] = []
    # First pass: ensure at least 1 high-quality sample per orientation if available
    seen_orient = set()
    for i in indices:
        ori = orientations[i]
        if ori not in seen_orient:
            vec = embeddings[i]
            if not selected or float(np.max(np.vstack(selected) @ vec)) < dedup_cosine:
                selected.append(vec)
                seen_orient.add(ori)
        if len(selected) >= max_active:
            break

    # Second pass: fill remaining slots with non-redundant high-quality refs
    for i in indices:
        if len(selected) >= max_active:
            break
        vec = embeddings[i]
        if not selected or float(np.max(np.vstack(selected) @ vec)) < dedup_cosine:
            selected.append(vec)

    return np.vstack(selected) if selected else np.empty((0, 128), dtype=np.float32)


def score_face_against_references(
    query_emb: np.ndarray,
    target_refs: np.ndarray,
    competing_refs_by_person: Optional[Dict[str, np.ndarray]] = None,
    profile: str = "strict",
    person_auto_sim: Optional[float] = None,
) -> Tuple[float, float, int, Optional[str], float]:
    """Vectorized comparison of a normalized embedding against target & competing refs."""
    if target_refs is None or len(target_refs) == 0:
        return 0.0, 0.0, 0, None, 0.0

    sims = target_refs @ query_emb
    k = min(3, len(sims))
    top_k_mean = float(np.mean(np.sort(sims)[-k:]))
    consensus_count = int(np.sum(sims >= 0.42))

    best_competing_name: Optional[str] = None
    best_competing_sim = 0.0
    if competing_refs_by_person:
        for other_name, other_mat in competing_refs_by_person.items():
            if other_mat is None or len(other_mat) == 0:
                continue
            o_sims = other_mat @ query_emb
            o_k = min(3, len(o_sims))
            o_mean = float(np.mean(np.sort(o_sims)[-o_k:]))
            if o_mean > best_competing_sim:
                best_competing_sim = o_mean
                best_competing_name = other_name

    conf = cosine_to_confidence(
        top_k_mean,
        consensus_count=consensus_count,
        total_refs=len(target_refs),
        competing_sim=best_competing_sim,
        profile=profile,
        person_auto_sim=person_auto_sim,
    )
    return conf, top_k_mean, consensus_count, best_competing_name, best_competing_sim


def batch_score_face_against_library(
    query_emb: np.ndarray,
    refs_by_person: Dict[str, np.ndarray],
    target_people: Optional[List[str]] = None,
    profile: str = "strict",
) -> List[Tuple[str, float, float, int]]:
    """Score one face embedding against all people in a single BLAS pass (sorted desc)."""
    if not refs_by_person:
        return []
    top_means: List[Tuple[str, float, int, int]] = []
    for pname, mat in refs_by_person.items():
        if mat is None or len(mat) == 0:
            continue
        sims = mat @ query_emb
        k = min(3, len(sims))
        t_mean = float(np.mean(np.sort(sims)[-k:]))
        cons = int(np.sum(sims >= 0.42))
        top_means.append((pname, t_mean, cons, len(mat)))
    if not top_means:
        return []

    target_set = set(target_people) if target_people else None
    results: List[Tuple[str, float, float, int]] = []
    # Precompute top-1 and top-2 overall means so best competing person is O(1) per person
    sorted_all = sorted(top_means, key=lambda x: x[1], reverse=True)
    top1_name, top1_sim = sorted_all[0][0], sorted_all[0][1]
    top2_sim = sorted_all[1][1] if len(sorted_all) > 1 else 0.0

    for pname, t_mean, cons, total_refs in top_means:
        if target_set is not None and pname not in target_set:
            continue
        comp_sim = top2_sim if pname == top1_name else top1_sim
        conf = cosine_to_confidence(
            t_mean,
            consensus_count=cons,
            total_refs=total_refs,
            competing_sim=comp_sim,
            profile=profile,
        )
        results.append((pname, conf, t_mean, cons))
    results.sort(key=lambda x: x[1], reverse=True)
    return results


def apply_cv_thread_budget(max_threads: int) -> int:
    """Bound OpenCV CPU threads so UI navigation stays smooth on 4C/8T hardware."""
    bounded = max(1, min(4, int(max_threads)))
    try:
        cv2.setNumThreads(bounded)
    except Exception:
        pass
    return bounded


_engine: Optional[FaceEngine] = None
_engine_lock = threading.Lock()
_thread_local = threading.local()


def get_face_engine() -> FaceEngine:
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = FaceEngine()
        return _engine


def get_thread_face_engine() -> FaceEngine:
    """Return a thread-local FaceEngine so bounded worker pools avoid lock contention."""
    eng = getattr(_thread_local, "engine", None)
    if eng is None:
        eng = FaceEngine()
        _thread_local.engine = eng
    return eng


def release_face_engine():
    global _engine
    with _engine_lock:
        if _engine is not None:
            _engine.release()
            _engine = None
