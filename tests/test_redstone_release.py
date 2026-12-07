"""Release 1.2.12 changes redstone handling only, plus the version markers."""

import json
import unittest
from pathlib import Path

from pack_preservation import archived_pack

ROOT = Path(__file__).resolve().parents[1]

ADDED = {"input_power", "live_read", "quiet_writes", "stale_drop"}
CHANGED = {"Destroy", "__init__", "apply_power", "mark_placed", "on_strength", "on_tick", "remove_pair", "write"}


def methods(source):
    sections = source.split("\n    def ")
    return sections[0], {section.split("(", 1)[0]: section for section in sections[1:]}


class RedstoneReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous = archived_pack(ROOT, "1.2.11")
        cls.current = {}
        for key in cls.previous:
            pack = ROOT / key
            cls.current[key] = {path.relative_to(pack).as_posix(): path.read_bytes() for path in pack.rglob("*")
                                if path.is_file() and "__pycache__" not in path.parts
                                and path.suffix not in (".pyc", ".pyo")}

    def test_only_scripts_and_manifests_change_no_assets(self):
        allowed = {"behavior_pack": {"manifest.json", "glassDoorsScripts/server.py", "glassDoorsScripts/client.py"},
                   "resource_pack": {"manifest.json"}}
        for key, files in self.previous.items():
            current = self.current[key]
            self.assertEqual(set(current), set(files))
            self.assertEqual({path for path in files if current[path] != files[path]}, allowed[key])

    def test_manifests_only_bump_the_release_version(self):
        for key, files in self.previous.items():
            expected = json.loads(files["manifest.json"])
            for entry in [expected["header"]] + expected["modules"] + expected.get("dependencies", []):
                self.assertEqual(entry["version"], [1, 2, 11])
                entry["version"] = [1, 2, 12]
            self.assertEqual(json.loads(self.current[key]["manifest.json"]), expected)

    def test_client_changes_only_its_startup_marker(self):
        path = "glassDoorsScripts/client.py"
        expected = self.previous["behavior_pack"][path].decode("utf8").replace("loaded 1.2.11:", "loaded 1.2.12:")
        self.assertEqual(self.current["behavior_pack"][path].decode("utf8"), expected)

    def test_server_changes_only_the_enumerated_redstone_methods(self):
        path = "glassDoorsScripts/server.py"
        old_header, old = methods(self.previous["behavior_pack"][path].decode("utf8"))
        new_header, new = methods(self.current["behavior_pack"][path].decode("utf8"))
        self.assertEqual(new_header, old_header)
        self.assertEqual(set(new), set(old) | ADDED)
        self.assertEqual({name for name in old if old[name] != new[name]}, CHANGED)
        for name in set(old) - CHANGED:
            self.assertEqual(new[name], old[name], name)

    def test_no_removal_of_the_individual_leaf_rule(self):
        path = "glassDoorsScripts/server.py"
        current = self.current["behavior_pack"][path].decode("utf8")
        self.assertIn("loaded 1.2.12:", current)
        self.assertIn("redstone %s -> %s at %s dim=%s", current)


if __name__ == "__main__":
    unittest.main()
