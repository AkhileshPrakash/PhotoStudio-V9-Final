from photostudio.services.controller_server import _adapt_android_sync_diff, _android_scoped_sync_downloads


def test_android_sync_diff_uploads_and_conflicts_are_dto_compatible():
    original = {'to_upload': [{'rel_path': 'Pictures/test.png', 'sha256': 'abc'}],
                'to_download': [], 'conflicts': [{'rel_path': 'Pictures/other.png'}]}
    result = _adapt_android_sync_diff(original)
    assert result['to_upload'] == ['Pictures/test.png']
    assert result['conflicts'] == [{'path': 'Pictures/other.png'}]
    assert original['to_upload'][0]['sha256'] == 'abc'
    rules = [{'enabled': True, 'sync_mode': 'download_only', 'phone_folder': 'Pictures'}]
    assert _adapt_android_sync_diff(original, rules)['to_upload'] == []
    rules.append({'enabled': True, 'sync_mode': 'upload_only', 'phone_folder': 'Other'})
    assert _adapt_android_sync_diff(original, rules)['to_upload'] == []
    rules.append({'enabled': True, 'sync_mode': 'two_way', 'phone_folder': 'Pictures'})
    assert _adapt_android_sync_diff(original, rules)['to_upload'] == ['Pictures/test.png']


def test_android_downloads_respect_rule_and_private_trash_boundaries(tmp_path, monkeypatch):
    from photostudio.core.database import get_db, init_db
    import photostudio.services.controller_server as controller
    import photostudio.services.mobile_sync_service as mobile
    monkeypatch.setenv('PHOTOSTUDIO_TEST_DB', str(tmp_path / 'sync.db'))
    init_db()
    paths = ['base/allowed/a.jpg', 'base/allowed/private.jpg', 'base/allowed/trash.jpg', 'base/other/b.jpg']
    monkeypatch.setattr(controller, 'SOURCE_DIR', tmp_path)
    for path in paths:
        file = tmp_path / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b'synthetic content')
    with get_db() as conn:
        conn.executemany("INSERT INTO media(path,kind) VALUES (?, 'photo')", [(p,) for p in paths])
        conn.execute("INSERT INTO private_media(path) VALUES (?)", (paths[1],))
        conn.execute("UPDATE media SET trash_date='2026' WHERE path=?", (paths[2],))
    monkeypatch.setattr(mobile, 'list_mobile_sync_rules', lambda _: [
        {'enabled': True, 'sync_mode': 'two_way', 'phone_folder': 'allowed', 'pc_dest_folder': 'base/allowed'},
    ])
    monkeypatch.setattr(mobile, 'compute_sync_diff', lambda *args: {
        'to_download': [{'path': p, 'rel_path': p.removeprefix('base/allowed/'), 'kind': 'photo'} for p in paths],
    })
    result = _android_scoped_sync_downloads('synthetic', [])
    assert len(result) == 1 and result[0]['path'] == paths[0] and result[0]['id'] > 0
    import hashlib
    assert result[0]['sha256'] == hashlib.sha256(b'synthetic content').hexdigest()

    # Empty rules -> fail closed
    monkeypatch.setattr(mobile, 'list_mobile_sync_rules', lambda _: [])
    assert _android_scoped_sync_downloads('synthetic', []) == []

    # Disabled rule -> fail closed
    monkeypatch.setattr(mobile, 'list_mobile_sync_rules', lambda _: [
        {'enabled': False, 'sync_mode': 'two_way', 'phone_folder': 'allowed', 'pc_dest_folder': 'base/allowed'},
    ])
    assert _android_scoped_sync_downloads('synthetic', []) == []

    # upload_only rule -> blocks downloads
    monkeypatch.setattr(mobile, 'list_mobile_sync_rules', lambda _: [
        {'enabled': True, 'sync_mode': 'upload_only', 'phone_folder': 'allowed', 'pc_dest_folder': 'base/allowed'},
    ])
    assert _android_scoped_sync_downloads('synthetic', []) == []

    # Path traversal in rel_path -> rejected
    monkeypatch.setattr(mobile, 'list_mobile_sync_rules', lambda _: [
        {'enabled': True, 'sync_mode': 'two_way', 'phone_folder': 'allowed', 'pc_dest_folder': 'base/allowed'},
    ])
    monkeypatch.setattr(mobile, 'compute_sync_diff', lambda *args: {
        'to_download': [{'path': paths[0], 'rel_path': 'allowed/../other/b.jpg', 'kind': 'photo'}],
    })
    assert _android_scoped_sync_downloads('synthetic', []) == []
