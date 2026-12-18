"""AI-assisted editing features: smart cropping, enhancement, and quality assessment."""
from pathlib import Path
from typing import Optional, Tuple, List, Dict
import numpy as np
from PIL import Image, ImageOps, ImageEnhance, ImageFilter

from ..core.config import SOURCE_DIR
from .face_detection import get_detector


def smart_crop_suggestion(
    image_path: Path,
    aspect_ratio: float,
    prefer_faces: bool = True
) -> Tuple[int, int, int, int]:
    """Calculate an optimal crop box (left, top, right, bottom) for a target aspect ratio.
    
    If faces are detected, centers the crop frame around face clusters with headroom.
    Otherwise uses saliency/energy map (rule-of-thirds / high-contrast focus).
    """
    with Image.open(image_path) as pil_im:
        pil_im = ImageOps.exif_transpose(pil_im)
        orig_w, orig_h = pil_im.size
        gray_small = pil_im.convert("L")
        gray_small.thumbnail((256, 256), Image.Resampling.BILINEAR)
        small_arr = np.asarray(gray_small, dtype=np.float32)

    # Desired aspect ratio: w / h
    if aspect_ratio <= 0:
        aspect_ratio = orig_w / orig_h

    # Target crop dimensions
    if orig_w / orig_h > aspect_ratio:
        crop_h = orig_h
        crop_w = int(orig_h * aspect_ratio)
    else:
        crop_w = orig_w
        crop_h = int(orig_w / aspect_ratio)

    center_x = orig_w / 2.0
    center_y = orig_h / 2.0
    used_faces = False

    if prefer_faces:
        try:
            detector = get_detector()
            faces = detector.detect_faces(image_path) if detector is not None else []
        except Exception:
            faces = []
        if faces:
            # Weighted average center of detected faces
            total_weight = 0.0
            sum_x = 0.0
            sum_y = 0.0
            for f in faces:
                area = f['w'] * f['h']
                weight = max(1.0, float(area) * float(f.get('confidence', 0.5)))
                face_center_x = f['x'] + f['w'] / 2.0
                # Biased slightly above center for natural portrait composition (headroom)
                face_center_y = f['y'] + f['h'] * 0.4
                sum_x += face_center_x * weight
                sum_y += face_center_y * weight
                total_weight += weight

            if total_weight > 0:
                center_x = sum_x / total_weight
                center_y = sum_y / total_weight
                used_faces = True

    if not used_faces and small_arr.size > 0 and small_arr.shape[0] > 2 and small_arr.shape[1] > 2:
        # Saliency / gradient-energy center of mass on downscaled grayscale image
        gy, gx = np.gradient(small_arr)
        energy = np.hypot(gx, gy)
        total_energy = float(energy.sum())
        if total_energy > 1e-6:
            sh, sw = energy.shape
            ys, xs = np.mgrid[0:sh, 0:sw]
            cx_norm = float((xs * energy).sum() / total_energy) / max(1, sw - 1)
            cy_norm = float((ys * energy).sum() / total_energy) / max(1, sh - 1)
            center_x = cx_norm * orig_w
            center_y = cy_norm * orig_h

    left = int(round(center_x - crop_w / 2.0))
    top = int(round(center_y - crop_h / 2.0))

    # Bound within original image
    left = max(0, min(orig_w - crop_w, left))
    top = max(0, min(orig_h - crop_h, top))

    return (left, top, left + crop_w, top + crop_h)


def assess_image_quality(image_path: Path) -> Dict[str, float]:
    """Evaluate blur, brightness level, and contrast for photo review."""
    import cv2
    im = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if im is None:
        return {'blur_score': 0.0, 'brightness': 0.0, 'is_blurry': True}

    # Downscale for fast CPU computation
    h, w = im.shape[:2]
    max_dim = 800
    if max(h, w) > max_dim:
        scale = max_dim / max(h, w)
        im = cv2.resize(im, (int(w * scale), int(h * scale)))

    # Variance of Laplacian for blur detection
    laplacian_var = float(cv2.Laplacian(im, cv2.CV_64F).var())
    mean_brightness = float(np.mean(im))
    contrast_std = float(np.std(im))

    return {
        'blur_score': laplacian_var,
        'brightness': mean_brightness,
        'contrast': contrast_std,
        'is_blurry': laplacian_var < 100.0,
    }


def auto_enhance(pil_im: Image.Image) -> Image.Image:
    """CPU-friendly automatic enhancement: auto-contrast, mild saturation & sharpness."""
    enhanced = ImageOps.autocontrast(pil_im, cutoff=0.5)
    enhanced = ImageEnhance.Color(enhanced).enhance(1.08)
    enhanced = ImageEnhance.Sharpness(enhanced).enhance(1.12)
    return enhanced
