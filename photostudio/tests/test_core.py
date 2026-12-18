"""Comprehensive unit and integration tests for PhotoStudio modules."""
import unittest
import tempfile
import sqlite3
import shutil
from pathlib import Path
from PIL import Image

from photostudio.core.media import file_digest, generate_photo_thumbnail
from photostudio.ai.smart_features import smart_crop_suggestion, auto_enhance, assess_image_quality
from photostudio.services.vault import PrivateVault


class TestPhotoStudioCore(unittest.TestCase):

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_file_digest_and_thumbnail(self):
        # Create test image
        img_path = self.test_dir / "test.jpg"
        img = Image.new("RGB", (600, 400), color=(180, 50, 50))
        img.save(img_path)

        # Test hash
        h = file_digest(img_path)
        self.assertTrue(len(h) == 64)

        # Test thumbnail generation
        thumb_path = self.test_dir / "thumb.jpg"
        success = generate_photo_thumbnail(img_path, thumb_path, size=200)
        self.assertTrue(success)
        self.assertTrue(thumb_path.is_file())
        with Image.open(thumb_path) as t:
            self.assertLessEqual(max(t.size), 200)

    def test_smart_crop_and_quality(self):
        img_path = self.test_dir / "sample.jpg"
        img = Image.new("RGB", (1000, 800), color=(100, 150, 200))
        img.save(img_path)

        crop_box = smart_crop_suggestion(img_path, aspect_ratio=1.0)
        self.assertEqual(len(crop_box), 4)
        w = crop_box[2] - crop_box[0]
        h = crop_box[3] - crop_box[1]
        self.assertEqual(w, h)

        q = assess_image_quality(img_path)
        self.assertIn("blur_score", q)
        self.assertIn("brightness", q)

    def test_encrypted_vault(self):
        # Temporarily redirect vault paths
        import photostudio.services.vault as v
        old_meta = v.VAULT_META_FILE
        old_data = v.VAULT_DATA_DIR
        old_mounted = v.is_drive_mounted
        v.VAULT_META_FILE = self.test_dir / "vault.meta"
        v.VAULT_DATA_DIR = self.test_dir / "data"
        v.is_drive_mounted = lambda: True

        try:
            vault = PrivateVault()
            self.assertFalse(vault.is_initialized())
            vault.initialize_vault("SecretPass123!")
            self.assertTrue(vault.is_initialized())
            self.assertTrue(vault.is_unlocked())

            # Test import
            doc_path = self.test_dir / "secret.jpg"
            img = Image.new("RGB", (100, 100), color="blue")
            img.save(doc_path)

            item_id = vault.import_file(doc_path)
            self.assertTrue(len(item_id) > 0)

            # Test lock & unlock
            vault.lock()
            self.assertFalse(vault.is_unlocked())
            self.assertFalse(vault.unlock("WrongPassword"))
            self.assertTrue(vault.unlock("SecretPass123!"))

            # Test decrypt
            data = vault.decrypt_item_bytes(item_id)
            self.assertEqual(data, doc_path.read_bytes())
        finally:
            v.VAULT_META_FILE = old_meta
            v.VAULT_DATA_DIR = old_data
            v.is_drive_mounted = old_mounted


if __name__ == "__main__":
    unittest.main()
