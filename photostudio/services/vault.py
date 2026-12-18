"""Private album vault implementation with authenticated encryption (AES-256-GCM / PBKDF2)."""
import os
import json
import hashlib
import base64
from pathlib import Path
from typing import Optional, List, Dict
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

from ..core.config import PRIVATE_DIR, is_drive_mounted

VAULT_META_FILE = PRIVATE_DIR / 'vault.meta'
VAULT_DATA_DIR = PRIVATE_DIR / 'data'
SALT_LEN = 16
NONCE_LEN = 12
PBKDF2_ITERATIONS = 100_000


class PrivateVault:
    """Manages secure password-protected media storage."""

    def __init__(self):
        self._key: Optional[bytes] = None
        self._is_unlocked = False

    def is_initialized(self) -> bool:
        return VAULT_META_FILE.is_file()

    def is_unlocked(self) -> bool:
        return self._is_unlocked and self._key is not None

    def initialize_vault(self, password: str):
        """Set up a new vault with password."""
        if not is_drive_mounted():
            raise RuntimeError('Drive disconnected')
        if self.is_initialized():
            raise RuntimeError('Vault already initialized')
        VAULT_META_FILE.parent.mkdir(parents=True, exist_ok=True)
        VAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)

        salt = os.urandom(SALT_LEN)
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=PBKDF2_ITERATIONS,
        )
        key = kdf.derive(password.encode('utf-8'))
        aesgcm = AESGCM(key)
        nonce = os.urandom(NONCE_LEN)

        # Verification tag
        verify_token = b"PHOTOSTUDIO_VAULT_OK"
        encrypted_token = aesgcm.encrypt(nonce, verify_token, None)

        meta = {
            'salt': base64.b64encode(salt).decode('utf-8'),
            'nonce': base64.b64encode(nonce).decode('utf-8'),
            'token': base64.b64encode(encrypted_token).decode('utf-8'),
            'items': []
        }
        import tempfile
        fd, tmp_meta = tempfile.mkstemp(prefix=".vault_meta_", suffix=".tmp", dir=str(VAULT_META_FILE.parent))
        try:
            with os.fdopen(fd, 'w') as f:
                json.dump(meta, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_meta, VAULT_META_FILE)
        except Exception:
            try:
                os.unlink(tmp_meta)
            except OSError:
                pass
            raise

        self._key = key
        self._is_unlocked = True

    def unlock(self, password: str) -> bool:
        """Unlock the vault with password."""
        if not self.is_initialized():
            return False

        with open(VAULT_META_FILE, 'r') as f:
            meta = json.load(f)

        salt = base64.b64decode(meta['salt'])
        nonce = base64.b64decode(meta['nonce'])
        encrypted_token = base64.b64decode(meta['token'])

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=PBKDF2_ITERATIONS,
        )
        key = kdf.derive(password.encode('utf-8'))
        aesgcm = AESGCM(key)

        try:
            decrypted = aesgcm.decrypt(nonce, encrypted_token, None)
            if decrypted == b"PHOTOSTUDIO_VAULT_OK":
                self._key = key
                self._is_unlocked = True
                return True
        except Exception:
            pass

        return False

    def lock(self):
        """Lock and scrub key from memory."""
        self._key = None
        self._is_unlocked = False

    def import_file(self, src_path: Path) -> str:
        """Encrypt and import file into vault. Returns item ID."""
        if not self.is_unlocked() or self._key is None:
            raise RuntimeError('Vault is locked')

        VAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
        raw_data = src_path.read_bytes()
        aesgcm = AESGCM(self._key)
        nonce = os.urandom(NONCE_LEN)
        encrypted_data = aesgcm.encrypt(nonce, raw_data, None)

        item_id = hashlib.sha256(encrypted_data[:64] + os.urandom(8)).hexdigest()[:16]
        vault_file = VAULT_DATA_DIR / f'{item_id}.enc'
        vault_file.write_bytes(encrypted_data)

        # Update metadata index
        with open(VAULT_META_FILE, 'r') as f:
            meta = json.load(f)

        meta['items'].append({
            'id': item_id,
            'name': src_path.name,
            'nonce': base64.b64encode(nonce).decode('utf-8'),
            'size': len(raw_data),
        })

        import tempfile
        fd, tmp_meta = tempfile.mkstemp(prefix=".vault_meta_", suffix=".tmp", dir=str(VAULT_META_FILE.parent))
        try:
            with os.fdopen(fd, 'w') as f:
                json.dump(meta, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_meta, VAULT_META_FILE)
        except Exception:
            try:
                os.unlink(tmp_meta)
            except OSError:
                pass
            raise

        return item_id

    def list_items(self) -> List[Dict]:
        """List encrypted items in vault."""
        if not self.is_unlocked():
            return []
        with open(VAULT_META_FILE, 'r') as f:
            meta = json.load(f)
        return meta.get('items', [])

    def decrypt_item_bytes(self, item_id: str) -> bytes:
        """Decrypt item directly in memory. Does not write unencrypted files to disk."""
        if not self.is_unlocked() or self._key is None:
            raise RuntimeError('Vault is locked')

        with open(VAULT_META_FILE, 'r') as f:
            meta = json.load(f)

        item_meta = next((item for item in meta.get('items', []) if item['id'] == item_id), None)
        if not item_meta:
            raise FileNotFoundError(f'Vault item {item_id} not found')

        nonce = base64.b64decode(item_meta['nonce'])
        vault_file = VAULT_DATA_DIR / f'{item_id}.enc'
        encrypted_data = vault_file.read_bytes()

        aesgcm = AESGCM(self._key)
        return aesgcm.decrypt(nonce, encrypted_data, None)

    def generate_recovery_key(self) -> str:
        """Generate a recovery key wrapping the vault's AES-256 master key."""
        if not self.is_unlocked() or self._key is None:
            raise RuntimeError('Vault is locked')
        import secrets
        raw_rk = secrets.token_bytes(32)
        rk_str = base64.b32encode(raw_rk).decode('ascii').rstrip('=')
        rk_aes = AESGCM(hashlib.sha256(rk_str.encode('utf-8')).digest())
        nonce = os.urandom(NONCE_LEN)
        wrapped = rk_aes.encrypt(nonce, self._key, None)
        with open(VAULT_META_FILE, 'r') as f:
            meta = json.load(f)
        meta['recovery_wrapped'] = {
            'nonce': base64.b64encode(nonce).decode('utf-8'),
            'wrapped_key': base64.b64encode(wrapped).decode('utf-8'),
        }
        import tempfile
        fd, tmp_meta = tempfile.mkstemp(prefix=".vault_meta_", suffix=".tmp", dir=str(VAULT_META_FILE.parent))
        try:
            with os.fdopen(fd, 'w') as f:
                json.dump(meta, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_meta, VAULT_META_FILE)
        except Exception:
            try:
                os.unlink(tmp_meta)
            except OSError:
                pass
            raise
        return rk_str

    def unlock_with_recovery_key(self, recovery_key: str) -> bool:
        """Unlock the vault using a previously generated recovery key."""
        if not self.is_initialized():
            return False
        with open(VAULT_META_FILE, 'r') as f:
            meta = json.load(f)
        rw = meta.get('recovery_wrapped')
        if not rw:
            return False
        try:
            rk_aes = AESGCM(hashlib.sha256(recovery_key.strip().encode('utf-8')).digest())
            key = rk_aes.decrypt(
                base64.b64decode(rw['nonce']),
                base64.b64decode(rw['wrapped_key']),
                None,
            )
            aesgcm = AESGCM(key)
            if aesgcm.decrypt(base64.b64decode(meta['nonce']), base64.b64decode(meta['token']), None) == b"PHOTOSTUDIO_VAULT_OK":
                self._key = key
                self._is_unlocked = True
                return True
        except Exception:
            pass
        return False

    def export_encrypted_backup(self, dest_path: Path) -> Path:
        """Export AES-256-GCM encrypted vault metadata and blobs to a backup archive."""
        import zipfile
        if not self.is_initialized():
            raise RuntimeError('Vault not initialized')
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dest_path, 'w', compression=zipfile.ZIP_STORED) as zf:
            zf.write(VAULT_META_FILE, arcname='vault.meta')
            if VAULT_DATA_DIR.is_dir():
                for p in VAULT_DATA_DIR.glob('*.enc'):
                    zf.write(p, arcname=f'data/{p.name}')
        return dest_path

    def restore_encrypted_backup(self, backup_path: Path, password: str) -> bool:
        """Stage and validate encrypted vault archive + password before replacing live vault."""
        import shutil
        import tempfile
        import zipfile

        stage_dir = Path(tempfile.mkdtemp(prefix="ps_vault_restore_"))
        try:
            with zipfile.ZipFile(backup_path, 'r') as zf:
                allowed = []
                for info in zf.infolist():
                    member = info.filename
                    parts = Path(member).parts
                    if '..' in parts or member.startswith('/') or member.startswith('\\'):
                        raise ValueError('Invalid vault archive entry')
                    if member == 'vault.meta' or (
                        len(parts) == 2 and parts[0] == 'data' and parts[1].endswith('.enc')
                    ):
                        allowed.append(info)
                    elif not info.is_dir():
                        raise ValueError(f'Unexpected vault archive entry: {member}')
                if not any(i.filename == 'vault.meta' for i in allowed):
                    raise ValueError('Vault backup missing vault.meta')
                for info in allowed:
                    zf.extract(info, stage_dir)

            # Validate password against staged vault.meta before touching live vault
            global VAULT_META_FILE
            orig_meta_file = VAULT_META_FILE
            try:
                VAULT_META_FILE = stage_dir / 'vault.meta'
                probe = PrivateVault()
                if not probe.unlock(password):
                    return False
            finally:
                VAULT_META_FILE = orig_meta_file

            PRIVATE_DIR.mkdir(parents=True, exist_ok=True)
            VAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
            rollback_dir = stage_dir / '_rollback'
            rollback_dir.mkdir(parents=True, exist_ok=True)
            if VAULT_META_FILE.is_file():
                shutil.copy2(VAULT_META_FILE, rollback_dir / 'vault.meta')
            if VAULT_DATA_DIR.is_dir():
                (rollback_dir / 'data').mkdir(exist_ok=True)
                for p in VAULT_DATA_DIR.glob('*.enc'):
                    shutil.copy2(p, rollback_dir / 'data' / p.name)
            try:
                shutil.copy2(stage_dir / 'vault.meta', VAULT_META_FILE)
                staged_data = stage_dir / 'data'
                if staged_data.is_dir():
                    for p in staged_data.glob('*.enc'):
                        shutil.copy2(p, VAULT_DATA_DIR / p.name)
            except Exception:
                if (rollback_dir / 'vault.meta').is_file():
                    shutil.copy2(rollback_dir / 'vault.meta', VAULT_META_FILE)
                if (rollback_dir / 'data').is_dir():
                    for p in (rollback_dir / 'data').glob('*.enc'):
                        shutil.copy2(p, VAULT_DATA_DIR / p.name)
                raise
            return self.unlock(password)
        finally:
            shutil.rmtree(stage_dir, ignore_errors=True)
