"""Release 1.2.7 must preserve every existing asset and identifier."""

import ast
import json
import unittest
from pathlib import Path

from pack_preservation import archived_pack

ROOT = Path(__file__).resolve().parents[1]


class GroupReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous = archived_pack(ROOT, "1.2.6")
        cls.current = archived_pack(ROOT, "1.2.7")

    def test_only_two_scripts_and_manifests_change_from_1_2_6(self):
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

    def test_manifests_change_only_version_preserving_uuids_and_baseline(self):
        for key, files in self.previous.items():
            expected = json.loads(files["manifest.json"])
            for entry in [expected["header"]] + expected["modules"] + expected.get("dependencies", []):
                self.assertEqual(entry["version"], [1, 2, 6])
                entry["version"] = [1, 2, 7]
            self.assertEqual(json.loads(self.current[key]["manifest.json"]), expected)

    def test_sound_handlers_are_unchanged(self):
        for path, method in (("client.py", "on_sound"), ("server.py", "sound")):
            def find(source):
                return next(node for node in ast.walk(ast.parse(source))
                            if isinstance(node, ast.FunctionDef) and node.name == method)
            previous = self.previous["behavior_pack"]["glassDoorsScripts/" + path].decode("utf8")
            current = self.current["behavior_pack"]["glassDoorsScripts/" + path].decode("utf8")
            self.assertEqual(ast.dump(find(current)), ast.dump(find(previous)))


if __name__ == "__main__":
    unittest.main()
