"""Keep all obtainable content in one tab without exposing world-only door halves."""

import copy
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_glass_doors import VERSION as GLASS_VERSION
from build_macaw_doors import VERSION as MACAW_VERSION, make_item
from build_more_trapdoors import VERSION as MORE_VERSION
from pack_preservation import assert_creative_tab_change, assert_glass_item_geometry_change, archived_1_2_5
from validate_pack import check_creative_tab, load


class CreativeTabTests(unittest.TestCase):
    def setUp(self):
        self.config = load(ROOT / "behavior_pack/netease_tab/category_config.json")
        self.groups = [{"group_name": "test.group", "icon": "test:door", "list": ["test:door"]}]
        self.descriptions = [{"identifier": "test:door", "category": "glass_doors"},
                             {"identifier": "test:door_block", "category": "none"}]
        self.labels = {code: {"itemCategory.name.glass_doors": "\u95e8++", "test.group": "Doors"}
                       for code in ("en_US", "zh_CN")}

    def validate(self):
        return check_creative_tab(self.config, self.descriptions, self.groups,
                                  self.labels, ROOT / "resource_pack")

    def test_one_tab_accepts_visible_items_and_hidden_halves(self):
        self.assertEqual(self.validate(), 1)

    def test_separate_tabs_are_rejected(self):
        self.config["category"].append(copy.deepcopy(self.config["category"][0]))
        with self.assertRaisesRegex(ValueError, "one creative tab"):
            self.validate()

    def test_visible_content_cannot_use_old_or_missing_categories(self):
        for category in ("macaw_doors", "moretrapdoors", "none", None):
            self.descriptions[0]["category"] = category
            with self.subTest(category=category), self.assertRaisesRegex(ValueError, "Wrong creative category"):
                self.validate()

    def test_hidden_door_halves_cannot_be_exposed(self):
        self.descriptions[1]["category"] = "glass_doors"
        with self.assertRaisesRegex(ValueError, "Wrong creative category"):
            self.validate()

    def test_groups_cannot_omit_repeat_or_reference_unknown_items(self):
        for items in ([], ["test:door", "test:door"], ["test:unknown"]):
            self.groups[0]["list"] = items
            with self.subTest(items=items), self.assertRaisesRegex(ValueError, "creative group|Creative groups"):
                self.validate()
        self.groups[0]["list"] = ["test:door"]
        self.groups[0]["icon"] = "test:unknown"
        with self.assertRaisesRegex(ValueError, "group icon"):
            self.validate()

    def test_tab_name_and_group_names_must_be_localized(self):
        for code in self.labels:
            original = dict(self.labels[code])
            for bad in ({"itemCategory.name.glass_doors": "Glass Doors", "test.group": "Doors"},
                        {"test.group": "Doors"},
                        dict(original, **{"itemCategory.name.macaw_doors": "Old tab"})):
                self.labels[code] = bad
                with self.subTest(code=code, labels=bad), self.assertRaisesRegex(ValueError, "tab must be named"):
                    self.validate()
            self.labels[code] = {"itemCategory.name.glass_doors": "\u95e8++"}
            with self.assertRaisesRegex(ValueError, "group localization"):
                self.validate()
            self.labels[code] = original

    def test_tab_icon_must_exist_and_group_order_is_preserved(self):
        self.config["category"][0]["icon"] = "textures/ui/missing"
        with self.assertRaisesRegex(ValueError, "tab icon"):
            self.validate()
        self.config = load(ROOT / "behavior_pack/netease_tab/category_config.json")
        self.config["category"][0]["sort_by_identifier"] = True
        with self.assertRaisesRegex(ValueError, "group order"):
            self.validate()

    def test_all_573_items_and_37_groups_share_one_tab_with_247_hidden_blocks(self):
        bp, rp = ROOT / "behavior_pack", ROOT / "resource_pack"
        descriptions = [load(path)["minecraft:block"]["description"] for path in bp.joinpath("blocks").glob("*.json")]
        descriptions += [load(path)["minecraft:item"]["description"]
                         for path in bp.joinpath("netease_items_beh").glob("*.json")]
        groups = load(bp / "netease_group/group_config.json")["groups"]
        labels = {code: dict(line.split("=", 1) for line in (rp / "texts" / (code + ".lang")).read_text(
                            encoding="utf8").splitlines() if "=" in line and not line.startswith("#"))
                  for code in ("en_US", "zh_CN")}
        self.assertEqual(check_creative_tab(self.config, descriptions, groups, labels, rp), 573)
        self.assertEqual(len(groups), 37)
        self.assertEqual(sum(entry["category"] == "none" for entry in descriptions), 247)

    def test_macaw_item_generator_uses_shared_tab_and_versions_match(self):
        for path in (ROOT / "behavior_pack/netease_items_beh").glob("mcw_*.json"):
            with patch("build_macaw_doors.dump") as output:
                make_item(path.stem.removeprefix("mcw_"))
            generated_path, generated = output.call_args_list[0].args
            self.assertEqual(generated_path, path)
            self.assertEqual(generated, load(path))
        self.assertEqual(GLASS_VERSION, load(ROOT / "behavior_pack/manifest.json")["header"]["version"])
        self.assertEqual(MACAW_VERSION, GLASS_VERSION)
        self.assertEqual(MORE_VERSION, GLASS_VERSION)
        for pack in ("behavior_pack", "resource_pack"):
            self.assertEqual(load(ROOT / pack / "manifest.json")["header"]["version"], GLASS_VERSION)

    def test_1_2_3_pack_changes_only_categories_labels_tab_item_size_and_versions(self):
        counts = {"categories": 0, "tabs": 0, "locales": 0, "geometry": 0, "versions": 0}
        frozen = archived_1_2_5(ROOT)
        with zipfile.ZipFile(ROOT / "dist/MenPro_NetEase_1.2.3_LocalTest.mcaddon") as addon:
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
                            expected["header"]["version"] = [1, 2, 5]
                            for entry in expected["modules"] + expected.get("dependencies", []):
                                entry["version"] = [1, 2, 5]
                            self.assertEqual(json.loads(current), expected, path)
                            counts["versions"] += 1
                        elif path == "glassDoorsScripts/server.py":
                            self.assertEqual(current.decode("utf8"), previous.decode("utf8").replace(
                                "[GlassDoors] loaded 1.2.3:", "[GlassDoors] loaded 1.2.5:"))
                            counts["versions"] += 1
                        elif assert_creative_tab_change(self, path, current, previous):
                            kind = "tabs" if path.startswith("netease_tab/") else (
                                "locales" if path.startswith("texts/") else "categories")
                            counts[kind] += 1
                        elif assert_glass_item_geometry_change(self, path, current, previous):
                            counts["geometry"] += 1
                        else:
                            self.fail("Unrelated pack change: " + str(pack_dir / path))
        self.assertEqual(counts, {"categories": 559, "tabs": 1, "locales": 2, "geometry": 1, "versions": 3})


if __name__ == "__main__":
    unittest.main()
