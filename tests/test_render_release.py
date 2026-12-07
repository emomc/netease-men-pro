"""Freeze resources and behavior except the Glass Doors world-space correction."""

import json
import unittest
from pathlib import Path

from pack_preservation import archived_pack

ROOT = Path(__file__).resolve().parents[1]


class RenderReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous = archived_pack(ROOT, "1.2.8")
        cls.current = archived_pack(ROOT, "1.2.9")

    def test_only_world_glass_geometry_scripts_markers_and_manifests_change(self):
        allowed = {"behavior_pack": {"manifest.json", "glassDoorsScripts/server.py", "glassDoorsScripts/client.py"},
                   "resource_pack": {"manifest.json", "models/blocks/glass_doors.geo.json"}}
        for key, files in self.previous.items():
            current = self.current[key]
            self.assertEqual(set(current), set(files))
            changed = {path for path in files if current[path] != files[path]}
            self.assertEqual(changed, allowed[key])

    def test_manifests_only_bump_versions_scripts_only_change_startup_marker(self):
        for key, files in self.previous.items():
            expected = json.loads(files["manifest.json"])
            for entry in [expected["header"]] + expected["modules"] + expected.get("dependencies", []):
                self.assertEqual(entry["version"], [1, 2, 8])
                entry["version"] = [1, 2, 9]
            self.assertEqual(json.loads(self.current[key]["manifest.json"]), expected)
        for name in ("server", "client"):
            path = "glassDoorsScripts/" + name + ".py"
            old = self.previous["behavior_pack"][path].decode("utf8")
            expected = old.replace("loaded 1.2.8:", "loaded 1.2.9:")
            self.assertEqual(self.current["behavior_pack"][path].decode("utf8"), expected)

    def test_geometry_exact_changes_preserve_item_traps_caps_dimensions_and_identifiers(self):
        path = "models/blocks/glass_doors.geo.json"
        expected = json.loads(self.previous["resource_pack"][path])
        changed = 0
        for model in expected["minecraft:geometry"]:
            identifier = model["description"]["identifier"]
            if not identifier.startswith("geometry.glassdoors.door_") or identifier.endswith("door_item"):
                continue
            facing, opened, hinge, upper = map(int, identifier.split(".door_")[1].split("_"))
            bone = model["bones"][0]
            bone["rotation"][1] = 90 * facing
            cube = bone["cubes"][0]
            if opened:
                cube["origin"][0] = 5 if hinge else -8
            else:
                for direction in ("north", "south"):
                    face = cube["uv"][direction]
                    face["uv"][0] = 16 - face["uv"][0]
                    face["uv_size"][0] *= -1
            changed += 1
        self.assertEqual(changed, 32)
        self.assertEqual(json.loads(self.current["resource_pack"][path]), expected)


class OutwardRenderReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous = archived_pack(ROOT, "1.2.9")
        cls.current = archived_pack(ROOT, "1.2.10")

    def test_only_glass_world_geometry_and_release_markers_change(self):
        allowed = {"behavior_pack": {"manifest.json", "glassDoorsScripts/server.py", "glassDoorsScripts/client.py"},
                   "resource_pack": {"manifest.json", "models/blocks/glass_doors.geo.json"}}
        for key, files in self.previous.items():
            current = self.current[key]
            self.assertEqual(set(current), set(files))
            self.assertEqual({path for path in files if current[path] != files[path]}, allowed[key])

    def test_manifests_only_bump_versions_and_scripts_only_change_startup_marker(self):
        for key, files in self.previous.items():
            expected = json.loads(files["manifest.json"])
            for entry in [expected["header"]] + expected["modules"] + expected.get("dependencies", []):
                self.assertEqual(entry["version"], [1, 2, 9])
                entry["version"] = [1, 2, 10]
            self.assertEqual(json.loads(self.current[key]["manifest.json"]), expected)
        for name in ("server", "client"):
            path = "glassDoorsScripts/" + name + ".py"
            old = self.previous["behavior_pack"][path].decode("utf8")
            self.assertEqual(self.current["behavior_pack"][path].decode("utf8"),
                             old.replace("loaded 1.2.9:", "loaded 1.2.10:"))

    def test_exact_model_changes_preserve_all_uvs_items_traps_and_dimensions(self):
        path = "models/blocks/glass_doors.geo.json"
        expected = json.loads(self.previous["resource_pack"][path])
        for model in expected["minecraft:geometry"]:
            identifier = model["description"]["identifier"]
            if not identifier.startswith("geometry.glassdoors.door_") or identifier.endswith("door_item"):
                continue
            facing, opened, hinge, upper = map(int, identifier.split(".door_")[1].split("_"))
            bone = model["bones"][0]
            bone["rotation"][1] = -90 * facing
            if opened:
                bone["cubes"][0]["origin"][0] = -8 if hinge else 5
        self.assertEqual(json.loads(self.current["resource_pack"][path]), expected)


if __name__ == "__main__":
    unittest.main()
