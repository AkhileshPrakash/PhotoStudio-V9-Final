#!/usr/bin/env python3
"""Encrypted, portable Android RC2-to-RC3 migration utility for PhotoStudio V9.

Preserves transferable Room DB records, albums, People cache, and DataStore settings
in an AES-256-GCM encrypted `.psmig.enc` bundle with SHA-256 manifest verification.
Never copies Android Keystore-bound files (`files/security/*.enc.json`) or exports
Private Vault media as unprotected plaintext.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import io
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

MAGIC = b"PSMIGV9\x01"
PBKDF2_ITERS = 200_000
RC2_PROTECTED_PKG = "com.photostudio.gallery"
EXCLUDED_KEYSTORE_FILES = {
    "files/security/paired_session.enc.json",
    "files/security/remembered_controllers.enc.json",
}


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    if not passphrase or len(passphrase) < 6:
        raise ValueError("Passphrase must be at least 6 characters")
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=PBKDF2_ITERS,
    )
    return kdf.derive(passphrase.encode("utf-8"))


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _secure_wipe_dir(path: Path) -> None:
    for p in path.rglob("*"):
        if p.is_file():
            try:
                sz = p.stat().st_size
                if sz > 0:
                    p.write_bytes(b"\x00" * min(sz, 1024 * 1024))
                p.unlink(missing_ok=True)
            except Exception:
                pass


def _adb_pull_run_as(serial: str, pkg: str, rel_path: str, dest: Path) -> bool:
    cmd = ["adb", "-s", serial, "exec-out", f"run-as {pkg} cat {rel_path}"]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode != 0 or not res.stdout:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(res.stdout)
    os.chmod(dest, 0o600)
    return True


def _adb_push_run_as(serial: str, pkg: str, src: Path, rel_path: str) -> None:
    if pkg == RC2_PROTECTED_PKG:
        raise PermissionError(f"Refusing destructive write to protected RC2 package {pkg}")
    raw = src.read_bytes()
    cmd = ["adb", "-s", serial, "shell", f"run-as {pkg} sh -c 'cat > {rel_path}'"]
    res = subprocess.run(cmd, input=raw, capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"ADB push failed for {rel_path}: {res.stderr.decode(errors='ignore')}")


def _collect_sqlite_summary(db_path: Path) -> Dict[str, Any]:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        ic = conn.execute("PRAGMA integrity_check").fetchone()[0]
        fk = conn.execute("PRAGMA foreign_key_check").fetchall()
        uv = conn.execute("PRAGMA user_version").fetchone()[0]
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()
            if r[0].startswith("sqlite_") is False
        ]
        counts = {
            t: int(conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0])
            for t in tables
        }
        identity = None
        if "room_master_table" in counts:
            row = conn.execute("SELECT identity_hash FROM room_master_table").fetchone()
            identity = row[0] if row else None
        return {
            "integrity_check": ic,
            "foreign_key_errors": len(fk),
            "user_version": uv,
            "identity_hash": identity,
            "table_counts": counts,
        }
    finally:
        conn.close()


def create_encrypted_backup(
    source_dir: Path,
    out_bundle: Path,
    passphrase: str,
    *,
    source_pkg: str = RC2_PROTECTED_PKG,
    target_pkg: str = "com.photostudio.gallery.v9test",
    vault_export_dir: Optional[Path] = None,
    vault_auth_verifier: Optional[Callable[[str], bool]] = None,
    vault_passphrase: Optional[str] = None,
) -> Dict[str, Any]:
    """Create an AES-256-GCM encrypted migration bundle from an extracted/local app data dir."""
    db_src = source_dir / "databases" / "photostudio_catalog.db"
    if not db_src.is_file():
        raise FileNotFoundError(f"Room DB not found: {db_src}")

    if vault_export_dir is not None:
        if not vault_passphrase or not vault_auth_verifier or not vault_auth_verifier(vault_passphrase):
            raise PermissionError("Genuine Private Vault authentication verification failed")

    with tempfile.TemporaryDirectory(prefix="ps_mig_bak_") as td:
        tmp = Path(td)
        os.chmod(tmp, 0o700)
        stage = tmp / "stage"
        (stage / "databases").mkdir(parents=True)
        (stage / "files" / "datastore").mkdir(parents=True)

        try:
            # Clean online SQLite backup (checkpoints WAL consistently)
            src_conn = sqlite3.connect(str(db_src))
            dst_db = stage / "databases" / "photostudio_catalog.db"
            dst_conn = sqlite3.connect(str(dst_db))
            src_conn.backup(dst_conn)
            dst_conn.close()
            src_conn.close()

            # Rewrite package-specific path references in portable tables if present
            rw_conn = sqlite3.connect(str(dst_db))
            try:
                for tbl, col in (("local_media", "uri"), ("saf_folders", "uri")):
                    exists = rw_conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tbl,)
                    ).fetchone()
                    if exists:
                        cols = [r[1] for r in rw_conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                        if col in cols:
                            rw_conn.execute(
                                f'UPDATE "{tbl}" SET "{col}" = REPLACE("{col}", ?, ?) WHERE "{col}" LIKE ?',
                                (f"/{source_pkg}/", f"/{target_pkg}/", f"%/{source_pkg}/%"),
                            )
                rw_conn.commit()
            finally:
                rw_conn.close()

            db_summary = _collect_sqlite_summary(dst_db)
            if db_summary["integrity_check"] != "ok" or db_summary["foreign_key_errors"] != 0:
                raise RuntimeError(f"Source DB failed integrity check: {db_summary}")

            prefs_src = source_dir / "files" / "datastore" / "photostudio_settings.preferences_pb"
            if prefs_src.is_file():
                shutil.copy2(prefs_src, stage / "files" / "datastore" / "photostudio_settings.preferences_pb")

            # Re-encrypt Private Vault items with an inner AES-256-GCM envelope keyed by vault_passphrase
            if vault_export_dir is not None and vault_export_dir.is_dir() and vault_passphrase:
                v_dest = stage / "files" / "vault_export"
                v_dest.mkdir(parents=True)
                v_salt = secrets.token_bytes(16)
                v_key = _derive_key(vault_passphrase, v_salt)
                for item in sorted(vault_export_dir.rglob("*")):
                    if item.is_file():
                        rel = item.relative_to(vault_export_dir)
                        v_nonce = secrets.token_bytes(12)
                        v_ct = AESGCM(v_key).encrypt(v_nonce, item.read_bytes(), rel.as_posix().encode("utf-8"))
                        out_v = v_dest / (rel.as_posix() + ".psvault")
                        out_v.parent.mkdir(parents=True, exist_ok=True)
                        out_v.write_bytes(v_salt + v_nonce + v_ct)

            files_manifest: Dict[str, str] = {}
            for p in sorted(stage.rglob("*")):
                if p.is_file():
                    rel = p.relative_to(stage).as_posix()
                    if rel in EXCLUDED_KEYSTORE_FILES:
                        continue
                    files_manifest[rel] = _sha256_bytes(p.read_bytes())

            manifest = {
                "format": "photostudio-android-migration-v1",
                "source_pkg": source_pkg,
                "target_pkg": target_pkg,
                "re_pair_required": True,
                "keystore_files_excluded": sorted(EXCLUDED_KEYSTORE_FILES),
                "db_summary": db_summary,
                "files": files_manifest,
            }
            (stage / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

            tar_buf = io.BytesIO()
            with tarfile.open(fileobj=tar_buf, mode="w:gz") as tf:
                for p in sorted(stage.rglob("*")):
                    if p.is_file():
                        tf.add(p, arcname=p.relative_to(stage).as_posix())
            plaintext = tar_buf.getvalue()

            salt = secrets.token_bytes(16)
            nonce = secrets.token_bytes(12)
            key = _derive_key(passphrase, salt)
            ct = AESGCM(key).encrypt(nonce, plaintext, MAGIC)

            out_bundle.parent.mkdir(parents=True, exist_ok=True)
            tmp_out = out_bundle.with_suffix(out_bundle.suffix + ".tmp")
            tmp_out.write_bytes(MAGIC + salt + nonce + ct)
            os.chmod(tmp_out, 0o600)
            os.replace(tmp_out, out_bundle)
            return manifest
        finally:
            _secure_wipe_dir(tmp)


def verify_and_restore_bundle(
    bundle_path: Path,
    passphrase: str,
    restore_dir: Optional[Path] = None,
    *,
    vault_passphrase: Optional[str] = None,
) -> Dict[str, Any]:
    """Decrypt `.psmig.enc`, verify SHA-256 hashes & SQLite integrity, and atomically restore."""
    raw = bundle_path.read_bytes()
    if len(raw) < len(MAGIC) + 28 or raw[: len(MAGIC)] != MAGIC:
        raise ValueError("Invalid migration bundle header")
    salt = raw[len(MAGIC) : len(MAGIC) + 16]
    nonce = raw[len(MAGIC) + 16 : len(MAGIC) + 28]
    ct = raw[len(MAGIC) + 28 :]

    key = _derive_key(passphrase, salt)
    plaintext = AESGCM(key).decrypt(nonce, ct, MAGIC)

    with tempfile.TemporaryDirectory(prefix="ps_mig_rst_") as td:
        extract_dir = Path(td)
        os.chmod(extract_dir, 0o700)
        try:
            with tarfile.open(fileobj=io.BytesIO(plaintext), mode="r:gz") as tf:
                for member in tf.getmembers():
                    if member.name.startswith("/") or ".." in Path(member.name).parts:
                        raise ValueError(f"Unsafe path in archive: {member.name}")
                    if member.issym() or member.islnk():
                        raise ValueError(f"Symlink/hardlink rejected in archive: {member.name}")
                tf.extractall(extract_dir, filter="data")

            manifest = json.loads((extract_dir / "manifest.json").read_text(encoding="utf-8"))
            for rel, expected_sha in manifest["files"].items():
                fp = extract_dir / rel
                if not fp.is_file():
                    raise FileNotFoundError(f"Missing file in bundle: {rel}")
                actual_sha = _sha256_bytes(fp.read_bytes())
                if actual_sha != expected_sha:
                    raise ValueError(f"SHA-256 mismatch for {rel}: {actual_sha} != {expected_sha}")

            restored_db = extract_dir / "databases" / "photostudio_catalog.db"
            db_check = _collect_sqlite_summary(restored_db)
            if db_check["integrity_check"] != "ok" or db_check["foreign_key_errors"] != 0:
                raise RuntimeError(f"Restored DB integrity check failed: {db_check}")
            if db_check["table_counts"] != manifest["db_summary"]["table_counts"]:
                raise RuntimeError("Restored DB table counts mismatch manifest")

            if restore_dir is not None:
                restore_dir.mkdir(parents=True, exist_ok=True)
                stage_dir = restore_dir / f".ps_mig_stage_{secrets.token_hex(4)}"
                stage_dir.mkdir(parents=True)
                try:
                    for rel in manifest["files"]:
                        src = extract_dir / rel
                        if rel.startswith("files/vault_export/") and rel.endswith(".psvault"):
                            if not vault_passphrase:
                                raise PermissionError("vault_passphrase required to restore Private Vault items")
                            raw_v = src.read_bytes()
                            v_salt, v_nonce, v_ct = raw_v[:16], raw_v[16:28], raw_v[28:]
                            orig_rel = rel[len("files/vault_export/") : -len(".psvault")]
                            v_plain = AESGCM(_derive_key(vault_passphrase, v_salt)).decrypt(
                                v_nonce, v_ct, orig_rel.encode("utf-8")
                            )
                            dst = stage_dir / "files" / "vault_export" / orig_rel
                            dst.parent.mkdir(parents=True, exist_ok=True)
                            dst.write_bytes(v_plain)
                        else:
                            dst = stage_dir / rel
                            dst.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(src, dst)
                    # Atomic promotion of staged files into restore_dir
                    for staged_file in sorted(stage_dir.rglob("*")):
                        if staged_file.is_file():
                            rel_p = staged_file.relative_to(stage_dir)
                            final_p = restore_dir / rel_p
                            final_p.parent.mkdir(parents=True, exist_ok=True)
                            os.replace(staged_file, final_p)
                finally:
                    shutil.rmtree(stage_dir, ignore_errors=True)

                post_check = _collect_sqlite_summary(restore_dir / "databases" / "photostudio_catalog.db")
                if post_check["integrity_check"] != "ok":
                    raise RuntimeError("Post-restore DB verification failed")

            return {
                "verified": True,
                "files_verified": len(manifest["files"]),
                "re_pair_required": manifest["re_pair_required"],
                "db_summary": db_check,
            }
        finally:
            _secure_wipe_dir(extract_dir)


def pull_from_adb(serial: str, pkg: str, staging_dir: Path) -> None:
    """Read-only pull of transferable RC2 files via `adb run-as` (leaves app untouched)."""
    if not _adb_pull_run_as(serial, pkg, "databases/photostudio_catalog.db", staging_dir / "databases" / "photostudio_catalog.db"):
        raise RuntimeError(f"Failed to pull photostudio_catalog.db from {pkg} on {serial}")
    _adb_pull_run_as(serial, pkg, "databases/photostudio_catalog.db-wal", staging_dir / "databases" / "photostudio_catalog.db-wal")
    _adb_pull_run_as(serial, pkg, "databases/photostudio_catalog.db-shm", staging_dir / "databases" / "photostudio_catalog.db-shm")
    _adb_pull_run_as(serial, pkg, "files/datastore/photostudio_settings.preferences_pb", staging_dir / "files" / "datastore" / "photostudio_settings.preferences_pb")


def push_to_adb_isolated(serial: str, target_pkg: str, restored_dir: Path) -> None:
    """Restore verified DB and DataStore preferences into an isolated RC3 test package."""
    if target_pkg == RC2_PROTECTED_PKG:
        raise PermissionError(f"Refusing to overwrite protected RC2 package {target_pkg}")
    subprocess.run(["adb", "-s", serial, "shell", "am", "force-stop", target_pkg], check=True)
    _adb_push_run_as(serial, target_pkg, restored_dir / "databases" / "photostudio_catalog.db", "databases/photostudio_catalog.db")
    # Clear stale WAL/SHM in target package so Room opens the clean restored DB
    subprocess.run(["adb", "-s", serial, "shell", f"run-as {target_pkg} rm -f databases/photostudio_catalog.db-wal databases/photostudio_catalog.db-shm"], check=True)
    prefs = restored_dir / "files" / "datastore" / "photostudio_settings.preferences_pb"
    if prefs.is_file():
        _adb_push_run_as(serial, target_pkg, prefs, "files/datastore/photostudio_settings.preferences_pb")


def main() -> int:
    parser = argparse.ArgumentParser(description="PhotoStudio Android RC2-to-RC3 Encrypted Migration Utility")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_bak = sub.add_parser("backup", help="Create encrypted .psmig.enc bundle from local dir or ADB")
    p_bak.add_argument("--source-dir", type=Path, help="Local extracted app data directory")
    p_bak.add_argument("--adb-serial", help="ADB device serial for read-only run-as pull")
    p_bak.add_argument("--source-pkg", default=RC2_PROTECTED_PKG)
    p_bak.add_argument("--target-pkg", default="com.photostudio.gallery.v9test")
    p_bak.add_argument("--out", type=Path, required=True)

    p_ver = sub.add_parser("verify", help="Verify encrypted .psmig.enc bundle")
    p_ver.add_argument("--bundle", type=Path, required=True)

    p_rst = sub.add_parser("restore", help="Verify and restore bundle to a test directory or isolated ADB package")
    p_rst.add_argument("--bundle", type=Path, required=True)
    p_rst.add_argument("--dest-dir", type=Path)
    p_rst.add_argument("--adb-serial", help="ADB serial for isolated target restore")
    p_rst.add_argument("--target-pkg", default="com.photostudio.gallery.v9test")

    args = parser.parse_args()
    pw = os.environ.get("PHOTOSTUDIO_MIGRATION_PASSPHRASE") or getpass.getpass("Migration passphrase: ")

    if args.cmd == "backup":
        with tempfile.TemporaryDirectory(prefix="ps_mig_pull_") as td:
            src = args.source_dir
            if args.adb_serial:
                src = Path(td)
                pull_from_adb(args.adb_serial, args.source_pkg, src)
            if not src:
                raise SystemExit("Either --source-dir or --adb-serial is required")
            man = create_encrypted_backup(src, args.out, pw, source_pkg=args.source_pkg, target_pkg=args.target_pkg)
            print(json.dumps({"ok": True, "bundle": str(args.out), "files": len(man["files"]), "db_summary": man["db_summary"]}, indent=2))
    elif args.cmd == "verify":
        res = verify_and_restore_bundle(args.bundle, pw, restore_dir=None)
        print(json.dumps(res, indent=2))
    elif args.cmd == "restore":
        with tempfile.TemporaryDirectory(prefix="ps_mig_target_") as td:
            dest = args.dest_dir or Path(td)
            res = verify_and_restore_bundle(args.bundle, pw, restore_dir=dest)
            if args.adb_serial:
                push_to_adb_isolated(args.adb_serial, args.target_pkg, dest)
                res["adb_pushed_to"] = args.target_pkg
            print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
