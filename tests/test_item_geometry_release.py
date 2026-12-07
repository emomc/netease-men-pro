"""Keep the 1.2.5 engine fix limited to two item cubes and release markers."""

import io
import json
import unittest
import zipfile
from pathlib import Path

from pack_preservation import assert_glass_item_geometry_change, archived_1_2_5

ROOT = Path(__file__).resolve().parents[1]


class ItemGeometryReleaseTests(unittest.TestCase):
    def test_1_2_4_pack_changes_only_item_dimensions_and_versions(self):
        counts = {"geometry": 0, "versions": 0}
        frozen = archived_1_2_5(ROOT)
        with zipfile.ZipFile(ROOT / "dist/MenPro_NetEase_1.2.4_LocalTest.mcaddon") as addon:
            for name in addon.namelist():
                pack_dir = ROOT / ("behavior_pack" if "Behavior" in name else "resource_pack")
                with zipfile.ZipFile(io.BytesIO(addon.read(name))) as pack:
                    previous_paths = {path for path in pack.namelist() if not path.endswith("/")}
                    current_paths = set(frozen[pack_dir.name])
                    self.assertEqual(current_paths, previous_paths)
                    for path in sorted(previous_paths):
                        current, previous = frozen[pack_dir.name][path], pack.read(path)
                        if current == previous:
                            continue
                        if path == "manifest.json":
                            expected = json.loads(previous)
                            self.assertEqual(expected["header"]["version"], [1, 2, 4])
                            expected["header"]["version"] = [1, 2, 5]
                            for entry in expected["modules"] + expected.get("dependencies", []):
                                self.assertEqual(entry["version"], [1, 2, 4])
                                entry["version"] = [1, 2, 5]
                            self.assertEqual(json.loads(current), expected, path)
                            counts["versions"] += 1
                        elif path == "glassDoorsScripts/server.py":
                            self.assertEqual(current.decode("utf8"), previous.decode("utf8").replace(
                                "[GlassDoors] loaded 1.2.4:", "[GlassDoors] loaded 1.2.5:"))
                            counts["versions"] += 1
                        elif assert_glass_item_geometry_change(self, path, current, previous):
                            counts["geometry"] += 1
                        else:
                            self.fail("Unrelated pack change: " + str(pack_dir / path))
        self.assertEqual(counts, {"geometry": 1, "versions": 3})


if __name__ == "__main__":
    unittest.main()
