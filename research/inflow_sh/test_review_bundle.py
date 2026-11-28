import tempfile
import unittest
from pathlib import Path
from research.inflow_sh.review_bundle import review


class ReviewBundleTests(unittest.TestCase):
    def test_rejects_manifest_escape(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "SHA256SUMS.txt").write_text("abc  ../outside.json\n")
            with self.assertRaisesRegex(ValueError, "outside bundle"):
                review(path)

    def test_rejects_tampered_data(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "source.json").write_text("{}")
            (path / "SHA256SUMS.txt").write_text("abc  source.json\n")
            with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
                review(path)
