# PhotoStudio V9 — Local Build Guide

- Python 3.14 + PySide6 + Pillow + OpenCV + psutil + cryptography
- Run tests with isolated DB:
  `PHOTOSTUDIO_TEST_DB=/tmp/photostudio_v9_test.db pytest -q photostudio/tests/test_core.py photostudio/tests/test_agent1_regressions.py photostudio/tests/test_r2_worker_security.py`
- Download YuNet (`face_detection_yunet_2023mar.onnx`) and SFace (`face_recognition_sface_2021dec.onnx`) from OpenCV Zoo into `MODEL_DIR`.
