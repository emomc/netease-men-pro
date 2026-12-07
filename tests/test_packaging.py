"""Archive integrity and standard review directory contracts."""

import io
import sys
import unittest
import warnings
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from package_addon import BP, RP, add_pack, verify_pack


class PackagingTests(unittest.TestCase):
    def archive(self, pack, prefix="", extra=None):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
            add_pack(archive, pack, prefix)
            if extra:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    archive.writestr(*extra)
        data.seek(0)
        return zipfile.ZipFile(data)

    def test_each_pack_is_byte_identical_and_contains_both_licenses(self):
        for pack in (BP, RP):
            with self.subTest(pack=pack.name), self.archive(pack) as archive:
                verify_pack(archive, pack)
                self.assertIn("manifest.json", archive.namelist())

    def test_review_prefix_retains_empty_entities_and_resource_textures(self):
        for pack, required in ((BP, "entities/"), (RP, "textures/")):
            prefix = pack.name + "/"
            with self.subTest(pack=pack.name), self.archive(pack, prefix) as archive:
                verify_pack(archive, pack, prefix)
                self.assertIn(prefix + required, archive.namelist())

    def test_duplicate_or_unexpected_archive_entries_are_rejected(self):
        for extra in (("manifest.json", b"{}"), ("../unexpected.txt", b"unexpected")):
            with self.subTest(extra=extra[0]), self.archive(BP, extra=extra) as archive:
                with self.assertRaises(ValueError):
                    verify_pack(archive, BP)


if __name__ == "__main__":
    unittest.main()
