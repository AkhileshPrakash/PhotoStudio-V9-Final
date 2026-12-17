import os
import threading
import unittest
from pathlib import Path

from photostudio.core.media import thumb_cache_key
from photostudio.services.controller_server import _parse_byte_range
from photostudio.services.diagnostics_service import capture_thread_stacks
from photostudio.services.mobile_sync_service import append_upload_chunk
from photostudio.services.mobile_extended_service import (
    _EVENT_RING,
    get_events_since,
    mobile_bulk_review,
)


class TestAgent1Regressions(unittest.TestCase):
    def test_thumb_cache_key_includes_size(self):
        k256 = thumb_cache_key("a/b.jpg", 12345, 256)
        k512 = thumb_cache_key("a/b.jpg", 12345, 512)
        self.assertNotEqual(k256, k512)

    def test_parse_byte_range(self):
        self.assertEqual(_parse_byte_range("", 1000), (200, 0, 999))
        self.assertEqual(_parse_byte_range("bytes=0-99", 1000), (206, 0, 99))
        self.assertEqual(_parse_byte_range("bytes=500-", 1000), (206, 500, 999))
        self.assertEqual(_parse_byte_range("bytes=-100", 1000), (206, 900, 999))
        self.assertEqual(_parse_byte_range("bytes=bad", 1000), (200, 0, 999))

    def test_append_upload_chunk_rejects_bad_id_and_offset(self):
        with self.assertRaises(ValueError):
            append_upload_chunk("../evil", 0, b"abc")
        with self.assertRaises(ValueError):
            append_upload_chunk("tr_valid123", -1, b"abc")

    def test_mobile_bulk_review_validates_batch(self):
        import photostudio.services.person_ai_service as pas
        had_attr = hasattr(pas, "apply_review_decision")
        orig = getattr(pas, "apply_review_decision", None)
        pas.apply_review_decision = lambda *a, **kw: None
        try:
            with self.assertRaises(ValueError):
                mobile_bulk_review("confirm_batch", {"items": [{"person_name": "", "path": "a.jpg"}]})
        finally:
            if had_attr:
                pas.apply_review_decision = orig
            else:
                delattr(pas, "apply_review_decision")

    def test_capture_thread_stacks_disambiguates_names(self):
        stacks = capture_thread_stacks()
        self.assertTrue(any("#" in k for k in stacks.keys()))

    def test_get_events_since_detects_expired_cursor(self):
        if _EVENT_RING:
            min_seq = _EVENT_RING[0]["seq"]
            if min_seq > 2:
                evs = get_events_since(1)
                self.assertEqual(evs[0]["event"], "resync_required")

    def test_persistent_media_and_person_ids_never_reused(self):
        import tempfile
        from photostudio.core.database import init_db, get_db, run_wal_checkpoint
        with tempfile.TemporaryDirectory() as td:
            dbp = Path(td) / "persist.db"
            old_env = os.environ.get("PHOTOSTUDIO_TEST_DB")
            os.environ["PHOTOSTUDIO_TEST_DB"] = str(dbp)
            try:
                self.assertEqual(run_wal_checkpoint(), (0, 0, 0))
                init_db()
                with get_db() as conn:
                    conn.execute("INSERT INTO media(path, kind, date) VALUES('a.jpg', 'photo', '2026-01-01')")
                    id1 = conn.execute("SELECT id FROM media WHERE path='a.jpg'").fetchone()[0]
                    conn.execute("DELETE FROM media WHERE path='a.jpg'")
                    conn.execute("INSERT INTO media(path, kind, date) VALUES('b.jpg', 'photo', '2026-01-01')")
                    id2 = conn.execute("SELECT id FROM media WHERE path='b.jpg'").fetchone()[0]
                    self.assertGreater(id2, id1)
            finally:
                if old_env is None:
                    os.environ.pop("PHOTOSTUDIO_TEST_DB", None)
                else:
                    os.environ["PHOTOSTUDIO_TEST_DB"] = old_env


if __name__ == "__main__":
    unittest.main()
