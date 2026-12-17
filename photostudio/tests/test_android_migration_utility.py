"""Tests for the encrypted Android RC2-to-RC3 migration utility."""
import sqlite3
import sys
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import android_rc2_to_rc3_migration as mig


def _make_synthetic_rc2_dir(base: Path) -> None:
    (base / "databases").mkdir(parents=True)
    (base / "files" / "datastore").mkdir(parents=True)
    (base / "files" / "security").mkdir(parents=True)

    dbp = base / "databases" / "photostudio_catalog.db"
    conn = sqlite3.connect(str(dbp))
    conn.execute("PRAGMA user_version = 4")
    conn.execute("CREATE TABLE room_master_table (id INTEGER PRIMARY KEY, identity_hash TEXT)")
    conn.execute("INSERT INTO room_master_table VALUES (42, '2078dfdbf1182fd38e81e10df42d2f7b')")
    conn.execute("CREATE TABLE local_media (id INTEGER PRIMARY KEY, uri TEXT, name TEXT)")
    conn.execute("INSERT INTO local_media VALUES (1, 'file:///data/user/0/com.photostudio.gallery/files/a.jpg', 'a.jpg')")
    conn.execute("CREATE TABLE logical_albums (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("INSERT INTO logical_albums VALUES (1, 'Trips')")
    conn.execute("CREATE TABLE people_cache (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("INSERT INTO people_cache VALUES (1, 'Alice')")
    conn.commit()
    conn.close()

    (base / "files" / "datastore" / "photostudio_settings.preferences_pb").write_bytes(b"PREF_BYTES_V1")
    (base / "files" / "security" / "paired_session.enc.json").write_text('{"secret":"keystore_only"}')


def test_encrypted_migration_roundtrip_and_vault_auth(tmp_path):
    src = tmp_path / "rc2_src"
    _make_synthetic_rc2_dir(src)
    vault_dir = tmp_path / "vault_unlocked"
    vault_dir.mkdir()
    (vault_dir / "priv_01.jpg").write_bytes(b"PRIVATE_VAULT_BYTES")

    bundle = tmp_path / "rc2_migration.psmig.enc"

    # Vault export requires genuine verifier + vault passphrase
    with pytest.raises(PermissionError):
        mig.create_encrypted_backup(
            src, bundle, "StrongPass!99",
            vault_export_dir=vault_dir,
            vault_auth_verifier=lambda pw: pw == "RealVaultPin",
            vault_passphrase="WrongPin",
        )

    man = mig.create_encrypted_backup(
        src, bundle, "StrongPass!99",
        source_pkg="com.photostudio.gallery",
        target_pkg="com.photostudio.gallery.v9test",
        vault_export_dir=vault_dir,
        vault_auth_verifier=lambda pw: pw == "RealVaultPin",
        vault_passphrase="RealVaultPin",
    )
    assert man["re_pair_required"] is True
    assert "files/security/paired_session.enc.json" not in man["files"]
    assert "files/vault_export/priv_01.jpg.psvault" in man["files"]
    assert (bundle.stat().st_mode & 0o777) == 0o600

    raw = bundle.read_bytes()
    assert b"PRIVATE_VAULT_BYTES" not in raw
    assert b"PREF_BYTES_V1" not in raw

    # Wrong passphrase & corrupted bundle fail safely
    with pytest.raises(InvalidTag):
        mig.verify_and_restore_bundle(bundle, "WrongPass!00")

    corrupt = tmp_path / "corrupt.psmig.enc"
    corrupt.write_bytes(raw[:-8] + b"\x00" * 8)
    with pytest.raises(InvalidTag):
        mig.verify_and_restore_bundle(corrupt, "StrongPass!99")

    # Verify and restore to isolated RC3 destination
    dest = tmp_path / "rc3_restored"
    res = mig.verify_and_restore_bundle(bundle, "StrongPass!99", restore_dir=dest, vault_passphrase="RealVaultPin")
    assert res["verified"] is True
    assert res["db_summary"]["integrity_check"] == "ok"
    assert res["db_summary"]["table_counts"]["logical_albums"] == 1
    assert res["db_summary"]["table_counts"]["people_cache"] == 1

    rconn = sqlite3.connect(str(dest / "databases" / "photostudio_catalog.db"))
    uri = rconn.execute("SELECT uri FROM local_media WHERE id=1").fetchone()[0]
    rconn.close()
    assert "/com.photostudio.gallery.v9test/" in uri
    assert (dest / "files" / "datastore" / "photostudio_settings.preferences_pb").read_bytes() == b"PREF_BYTES_V1"
    assert (dest / "files" / "vault_export" / "priv_01.jpg").read_bytes() == b"PRIVATE_VAULT_BYTES"

    # RC2 package overwrite is strictly forbidden
    with pytest.raises(PermissionError):
        mig.push_to_adb_isolated("RZ8NB1A1FHE", "com.photostudio.gallery", dest)
