"""Release 1.2.8 changes only the failed import, integer check and versions."""

import json
import unittest
from pathlib import Path

from pack_preservation import archived_pack

ROOT = Path(__file__).resolve().parents[1]


class StartupReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous = archived_pack(ROOT, "1.2.7")
        cls.current = archived_pack(ROOT, "1.2.8")

    def test_all_pack_assets_remain_byte_identical_except_scripts_and_manifests(self):
        allowed = {
            "behavior_pack": {"manifest.json", "glassDoorsScripts/server.py", "glassDoorsScripts/client.py"},
            "resource_pack": {"manifest.json"},
        }
        for key, files in self.previous.items():
            pack = self.current[key]
            paths = set(pack)
            self.assertEqual(paths, set(files), key)
            changed = {path for path, old in files.items() if pack[path] != old}
            self.assertEqual(changed, allowed[key], key)

    def test_manifests_change_only_release_version(self):
        for key, files in self.previous.items():
            expected = json.loads(files["manifest.json"])
            for entry in [expected["header"]] + expected["modules"] + expected.get("dependencies", []):
                self.assertEqual(entry["version"], [1, 2, 7])
                entry["version"] = [1, 2, 8]
            self.assertEqual(json.loads(self.current[key]["manifest.json"]), expected)

    def test_scripts_change_only_numbers_dependency_integer_validation_and_startup_markers(self):
        for name in ("server", "client"):
            path = "glassDoorsScripts/" + name + ".py"
            expected = self.previous["behavior_pack"][path].decode("utf8")
            if name == "server":
                expected = expected.replace("from numbers import Integral\n", "")
                expected = expected.replace("sequence, Integral)", "sequence, INTEGER_TYPES)")
                expected = expected.replace("\n\nclass GlassDoorsServer", (
                    "\ntry:\n    INTEGER_TYPES = (int, long)\nexcept NameError:\n"
                    "    INTEGER_TYPES = (int,)\n\n\nclass GlassDoorsServer"))
                expected = expected.replace("loaded 1.2.7: gesture-authoritative use", (
                    "loaded 1.2.8: builtin integer validation"))
            else:
                expected = expected.replace("client loaded 1.2.7:", "client loaded 1.2.8:")
            self.assertEqual(self.current["behavior_pack"][path].decode("utf8"), expected, path)


if __name__ == "__main__":
    unittest.main()
