"""Health summary must cover the active library, not the rendered page."""
from photostudio.core.database import get_db, init_db
from photostudio.services.media_health_service import get_media_health_scan_state


def test_large_library_summary_and_issue_page(tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(tmp_path / "health.db"))
    init_db()
    with get_db() as conn:
        conn.executemany("INSERT INTO media(path, kind) VALUES (?, 'photo')",
                         [(f"image-{i:04}.jpg",) for i in range(1204)])
        conn.executemany("INSERT INTO media_health(path,status,checked_at) VALUES (?,?,?)", [
            (f"image-{i:04}.jpg", "Missing file" if i in (1, 600, 1100) else
             "Temporary processing failure" if i == 1199 else "Healthy", f"2026-01-01T00:{i % 60:02}:00")
            for i in range(1200)
        ])
        conn.execute("INSERT INTO media(path,kind,hidden) VALUES ('hidden.jpg','photo',1)")
        conn.execute("INSERT INTO media_health(path,status,checked_at) VALUES ('hidden.jpg','Missing file','2026')")
        conn.execute("INSERT INTO media_health(path,status,checked_at) VALUES ('orphan.jpg','Healthy','2026')")
    state = get_media_health_scan_state()
    assert state['summary']['active_total'] == 1204
    assert state['summary']['total_checked'] == 1200
    assert state['summary']['unchecked'] == 4
    assert state['summary']['healthy'] == 1196
    assert state['summary']['issues'] == 4
    assert {r['path'] for r in state['rows']} == {'image-0001.jpg', 'image-0600.jpg', 'image-1100.jpg', 'image-1199.jpg'}


def test_unlimited_scan_covers_more_than_5000_items(tmp_path, monkeypatch):
    import photostudio.services.media_health_service as health
    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(tmp_path / "scan.db"))
    init_db()
    with get_db() as conn:
        conn.executemany("INSERT INTO media(path, kind) VALUES (?, 'photo')",
                         [(f"image-{i:04}.jpg",) for i in range(5101)])
    def diagnose(path, kind):
        return dict(path=path, media_kind=kind, status="Missing file" if path.endswith("5100.jpg") else "Healthy",
                    codec="", container="", duration=0, width=0, height=0, rotation=0,
                    opencv_ok=0, ffmpeg_ok=0, error_detail="", recovered_path="", checked_at="2026")
    monkeypatch.setattr(health, "diagnose_media_file", diagnose)
    health._SCAN_CANCEL.clear()
    health._run_media_health_scan_worker("all", 0)
    summary = health.get_media_health_scan_state()['summary']
    assert (summary['total_checked'], summary['unchecked'], summary['missing']) == (5101, 0, 1)


def test_issue_pagination(tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(tmp_path / "pages.db"))
    init_db()
    with get_db() as conn:
        conn.executemany("INSERT INTO media(path,kind) VALUES (?, 'photo')", [(f"p{i:04}.jpg",) for i in range(603)])
        conn.executemany("INSERT INTO media_health(path,status,checked_at) VALUES (?, 'Missing file', '2026')",
                         [(f"p{i:04}.jpg",) for i in range(603)])
    first, second = get_media_health_scan_state(), get_media_health_scan_state(issue_offset=500)
    assert first['summary']['issues'] == second['summary']['issues'] == 603
    assert len(first['rows']) == 500 and len(second['rows']) == 103
    assert not ({r['path'] for r in first['rows']} & {r['path'] for r in second['rows']})
