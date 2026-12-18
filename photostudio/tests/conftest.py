"""Shared pytest fixtures for PhotoStudio V9 headless and PySide6 tests."""
from __future__ import annotations

import os
from pathlib import Path
import pytest


@pytest.fixture(scope="session")
def app():
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    inst = QApplication.instance() or QApplication([])
    return inst


@pytest.fixture
def tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    import photostudio.tests.test_ai_review_stress as _stress
    monkeypatch.setattr(_stress, "ARTIFACT_SCRATCH", tmp_path / "scratch")
    return tmp_path
