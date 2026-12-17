"""Reference detection must not cross the isolated library boundary."""
import pytest
from photostudio.core.database import get_db, init_db
import photostudio.services.person_ai_service as service


def test_reference_prepare_requires_active_nonprivate_photo_and_isolated_mode(tmp_path, monkeypatch):
    monkeypatch.setenv('PHOTOSTUDIO_TEST_DB', str(tmp_path / 'faces.db'))
    init_db()
    library = tmp_path / 'library'
    library.mkdir()
    (library / 'ok.jpg').write_bytes(b'test')
    outside = tmp_path / 'outside.jpg'
    outside.write_bytes(b'test')
    (library / 'link.jpg').symlink_to(outside)
    monkeypatch.setattr(service, 'SOURCE_DIR', library)
    monkeypatch.setattr(service._cfg, 'is_safe_preview_mode', lambda: False)
    monkeypatch.setattr(service._cfg, 'is_isolated_data_dir', lambda: True)
    monkeypatch.setattr(service, 'ensure_ai_face_dirs', lambda: None)
    seen = []
    monkeypatch.setattr(service, '_get_or_compute_media_faces_unlocked', lambda *args: seen.append(args))
    monkeypatch.setattr(service, 'get_media_detected_faces', lambda path: [{'path': path}])
    with get_db() as conn:
        conn.executemany("INSERT INTO media(path,kind) VALUES (?, 'photo')", [('ok.jpg',), ('link.jpg',), ('private.jpg',)])
        conn.execute("INSERT INTO private_media(path) VALUES ('private.jpg')")
    assert service.prepare_media_reference_faces('ok.jpg') == [{'path': 'ok.jpg'}]
    assert len(seen) == 1
    for path in ('link.jpg', 'private.jpg', '../outside.jpg'):
        with pytest.raises(ValueError):
            service.prepare_media_reference_faces(path)
    monkeypatch.setattr(service._cfg, 'is_safe_preview_mode', lambda: True)
    with pytest.raises(PermissionError):
        service.prepare_media_reference_faces('ok.jpg')
    monkeypatch.setattr(service._cfg, 'is_safe_preview_mode', lambda: False)
    monkeypatch.setattr(service._cfg, 'is_isolated_data_dir', lambda: False)
    with pytest.raises(PermissionError):
        service.prepare_media_reference_faces('ok.jpg')
