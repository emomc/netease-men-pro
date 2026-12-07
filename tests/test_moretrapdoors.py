"""More Trapdoor catalogue, single-block behavior and local-test packaging contracts."""

import copy
import hashlib
import io
import itertools
import json
import math
import sys
import unittest
import zipfile
from pathlib import Path

import test_doors as harness
from test_doors import common

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_more_trapdoors import model, local_id, recipe_entry
from build_glass_doors import rotate_box
from package_addon import require_distribution_permission
from pack_preservation import (assert_creative_tab_change, assert_glass_item_geometry_change,
                               fix_archived_creative_category, fix_archived_water_components, archived_1_2_5)
from validate_pack import check_geometry_bounds


class MoreTrapdoorBehaviorTests(unittest.TestCase):
    setUp = harness.DoorTests.setUp
    held = harness.DoorTests.held
    data = harness.DoorTests.data
    break_at = harness.DoorTests.break_at

    def place(self, name, facing=0, half=0, dim=0):
        item = self.held(name=local_id(name))
        self.sdk.yaw = facing * 90
        self.sdk.put((0, 0, 0), dim=dim)
        args = dict(entityId="p", x=0, y=0, z=0, dimensionId=dim, face=0 if half else 1,
                    itemDict=self.sdk.inventory["p"])
        self.server.handle_item_use(args)
        return (0, -1 if half else 1, 0), args

    def test_all_300_types_all_facings_and_halves_place_consume_and_dedupe(self):
        for name in common.TRAPDOORS:
            for facing, half in itertools.product(range(4), range(2)):
                with self.subTest(name=name, facing=facing, half=half):
                    self.setUp()
                    pos, args = self.place(name, facing, half)
                    self.assertEqual(self.server.name(pos, 0), local_id(name))
                    self.assertEqual(self.data(pos)[common.FACING], facing)
                    self.assertEqual(self.data(pos)[common.HALF], half)
                    self.assertEqual(self.sdk.inventory["p"]["count"], 7)
                    self.server.handle_item_use(dict(args, face=4))
                    self.assertEqual(self.sdk.inventory["p"]["count"], 7)

    def test_every_type_is_manual_including_iron_and_redstone_and_drops_once(self):
        for name in common.TRAPDOORS:
            with self.subTest(name=name):
                self.setUp()
                pos, _ = self.place(name)
                self.server.tick += 6
                self.server.use_custom("p", pos, 0)
                self.assertEqual(self.data(pos)[common.OPEN], 1)
                self.assertEqual(len(self.server.sounds), 1)
                self.server.use_custom("p", pos, 0)
                self.assertEqual(self.data(pos)[common.OPEN], 1)
                self.server.apply_power(self.sdk.key(pos), 15)
                self.assertEqual(self.data(pos)[common.POWERED], 1)
                self.server.apply_power(self.sdk.key(pos), 0)
                self.assertEqual(self.data(pos)[common.OPEN], 0)
                self.held(name="minecraft:air")
                self.break_at(pos)
                self.assertEqual(len(self.server.drops), 1)
                self.assertEqual(self.server.drops[0][0]["newItemName"], local_id(name))

    def test_side_placement_orientation_and_click_height(self):
        for face, facing in ((2, 0), (3, 2), (4, 3), (5, 1)):
            for half in (0, 1):
                self.setUp()
                self.held(name=local_id("stone_trapdoor"))
                self.server.handle_item_use(dict(entityId="p", x=0, y=0, z=0, dimensionId=0,
                    face=face, clickY=0.75 if half else 0.25, itemDict=self.sdk.inventory["p"]))
                target = common.add((0, 0, 0), common.FACE_OFFSETS[face])
                self.assertEqual(self.data(target)[common.FACING], facing)
                self.assertEqual(self.data(target)[common.HALF], half)

    def test_all_types_preserve_water_on_placement_toggle_power_and_removal(self):
        for name, facing, half in itertools.product(common.TRAPDOORS, range(4), range(2)):
            with self.subTest(name=name, facing=facing, half=half):
                self.setUp()
                pos = (0, -1 if half else 1, 0)
                self.sdk.put(pos, "minecraft:water")
                water = self.sdk.GetLiquidBlock(pos, 0)
                self.place(name, facing, half)
                self.assertEqual(self.sdk.GetLiquidBlock(pos, 0), water)
                for opened in (1, 0):
                    self.server.tick += 6
                    self.server.use_custom("p", pos, 0)
                    self.assertEqual(self.data(pos)[common.OPEN], opened)
                    self.assertEqual(self.sdk.GetLiquidBlock(pos, 0), water)
                for strength in (15, 0):
                    self.server.apply_power(self.sdk.key(pos), strength)
                    self.assertEqual(self.data(pos)[common.OPEN], int(bool(strength)))
                    self.assertEqual(self.sdk.GetLiquidBlock(pos, 0), water)
                self.server.remove_pair(self.sdk.key(pos), common.TRAPDOORS[name])
                self.assertEqual(self.sdk.GetBlockNew(pos, 0), water)

    def test_failed_waterlogged_placement_restores_water_without_consuming_or_dropping(self):
        for name in common.TRAPDOORS:
            for failure in ("write", "consume"):
                with self.subTest(name=name, failure=failure):
                    self.setUp()
                    pos = (0, 1, 0)
                    self.sdk.put(pos, "minecraft:water")
                    water = self.sdk.GetLiquidBlock(pos, 0)
                    if failure == "write":
                        self.sdk.fail_pos = pos
                    else:
                        self.sdk.fail_consume = True
                    self.place(name)
                    self.server.on_tick()
                    self.assertEqual(self.sdk.GetBlockNew(pos, 0), water)
                    self.assertEqual(self.sdk.inventory["p"]["count"], 8)
                    self.assertFalse(self.server.drops)

    def test_creative_adventure_and_dimension_isolation(self):
        self.sdk.modes["p"] = 1
        pos, _ = self.place("iron_block_trapdoor", dim=1)
        self.assertEqual(self.sdk.inventory["p"]["count"], 8)
        self.assertEqual(self.server.name(pos, 0), "minecraft:air")
        self.server.tick += 6
        self.server.use_custom("p", pos, 1)
        self.assertEqual(self.data(pos, 1)[common.OPEN], 1)
        self.sdk.modes["p"] = 2
        self.server.tick += 10
        self.server.use_custom("p", pos, 1)
        self.assertEqual(self.data(pos, 1)[common.OPEN], 1)
        self.assertFalse(self.server.drop_allowed(common.TRAPDOORS["iron_block_trapdoor"], "p"))

    def test_failed_consume_or_write_rolls_back_and_never_drops(self):
        for failure in ("write", "consume"):
            self.setUp()
            if failure == "write":
                self.sdk.fail_pos = (0, 1, 0)
            else:
                self.sdk.fail_consume = True
            pos, _ = self.place("stone_trapdoor")
            self.server.on_tick()
            self.assertEqual(self.server.name(pos, 0), "minecraft:air")
            self.assertEqual(self.sdk.inventory["p"]["count"], 8)
            self.assertFalse(self.server.drops)

    def test_no_double_pairing_and_no_vanilla_conversion_override(self):
        pos, _ = self.place("glass_trapdoor")
        pair = self.server.pair(pos, 0)
        self.assertIsNone(self.server.double_partner(pair, 0))
        self.assertEqual(len(self.server.door_group(pair, 0)), 1)
        self.assertTrue(all(":mt_" not in info["item"] for info in common.VANILLA.values()))

    def test_glass_uses_existing_native_hit_sound_and_iron_stays_manual(self):
        pos, _ = self.place("blue_stained_glass_trapdoor")
        self.server.tick += 6
        self.server.use_custom("p", pos, 0)
        self.assertEqual(self.server.sounds[-1]["sound"], "hit.stone")
        self.assertTrue(common.TRAPDOORS["iron_block_trapdoor"]["manual"])

    def test_every_type_opens_closes_and_reopens_through_use_events_without_consuming(self):
        for name in common.TRAPDOORS:
            for facing, half, hand in itertools.product(range(4), range(2), ("empty", "custom", "ordinary")):
                with self.subTest(name=name, facing=facing, half=half, hand=hand):
                    self.setUp()
                    dim = half
                    pos, _ = self.place(name, facing, half, dim)
                    if hand != "custom":
                        self.held(name="minecraft:air" if hand == "empty" else "minecraft:stone")
                    before = dict(self.sdk.inventory["p"])
                    original = self.data(pos, dim)
                    for index, opened in enumerate((1, 0, 1)):
                        self.server.tick += 6
                        block_args = dict(zip(("x", "y", "z"), pos), playerId="p", dimensionId=dim,
                                          blockName=local_id(name), aux=self.sdk.GetBlockNew(pos, dim)["aux"])
                        item_args = dict(block_args, entityId="p", itemDict=self.sdk.inventory["p"])
                        callbacks = [(self.server.handle_block_use, block_args), (self.server.handle_item_use, item_args)]
                        if (index + facing) % 2:
                            callbacks.reverse()
                        for callback, args in callbacks:
                            callback(args)
                        self.assertTrue(block_args["cancel"])
                        if hand == "custom":
                            self.assertTrue(item_args["ret"])
                        self.assertEqual(self.data(pos, dim), dict(original, **{common.OPEN: opened}))
                        self.assertEqual(self.sdk.inventory["p"], before)
                        self.assertEqual(len(self.server.sounds), index + 1)
                    self.assertFalse(self.server.drops)

    def test_held_use_is_deduped_but_next_click_can_close_the_reported_trapdoor(self):
        for facing, half in itertools.product(range(4), range(2)):
            self.setUp()
            pos, _ = self.place("black_glazed_terracotta_trapdoor", facing, half)
            self.server.tick += 6
            args = dict(zip(("x", "y", "z"), pos), playerId="p", dimensionId=0)
            for _ in range(30):
                self.server.tick += 1
                self.server.handle_block_use(dict(args))
                self.server.handle_item_use(dict(args, entityId="p", itemDict=self.sdk.inventory["p"]))
                self.assertEqual(self.data(pos)[common.OPEN], 1)
            self.assertEqual(len(self.server.sounds), 1)
            self.server.tick += 6
            self.server.handle_block_use(dict(args))
            self.assertEqual(self.data(pos)[common.OPEN], 0)
            self.assertEqual(self.sdk.inventory["p"]["count"], 7)
            self.assertEqual(len(self.server.sounds), 2)


class MoreTrapdoorAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((ROOT / "docs/moretrapdoor_upstream.json").read_text())
        cls.models = {entry["description"]["identifier"]: entry for entry in json.loads(
            (ROOT / "resource_pack/models/blocks/more_trapdoors.geo.json").read_text())["minecraft:geometry"]}

    def block(self, name):
        return json.loads((ROOT / "behavior_pack/blocks" / ("mt_" + name + ".json")).read_text())["minecraft:block"]

    def test_registered_catalogue_excludes_orphan_but_includes_repaired_strange(self):
        self.assertEqual(len(common.TRAPDOORS), 300)
        self.assertNotIn("end_portal_side_trapdoor", common.TRAPDOORS)
        self.assertIn("s_trapdoor", common.TRAPDOORS)
        self.assertEqual(len(self.report["excluded"]), 1)
        self.assertTrue(self.report["repairs"])

    def test_16_models_match_generator_all_six_faces_and_uv_in_texture(self):
        for values in itertools.product(range(4), range(2), range(2)):
            generated = model(*values)
            self.assertEqual(self.models[generated["description"]["identifier"]], generated)
            cube = generated["bones"][0]["cubes"][0]
            self.assertEqual(set(cube["uv"]), {"north", "south", "west", "east", "up", "down"})
            for face in cube["uv"].values():
                for start, size in zip(face["uv"], face["uv_size"]):
                    self.assertGreaterEqual(min(start, start + size), 0)
                    self.assertLessEqual(max(start, start + size), 16)

    def test_all_4800_visual_states_have_correct_rotated_collision_and_item_visual(self):
        for name in common.TRAPDOORS:
            block = self.block(name)
            self.assertEqual(block["components"]["minecraft:item_visual"]["geometry"], "geometry.moretrapdoor.0_0_0")
            self.assertEqual(len(block["permutations"]), 16)
            for permutation, (facing, opened, half) in zip(block["permutations"], itertools.product(range(4), range(2), range(2))):
                visual = permutation["components"]
                box = rotate_box([-8, 0, 5] if opened else [-8, 13 if half else 0, -8],
                                 [16, 16, 3] if opened else [16, 3, 16], facing)
                self.assertEqual(visual["minecraft:collision_box"], box)
                self.assertEqual(visual["minecraft:selection_box"], box)
                self.assertIn(visual["minecraft:geometry"], self.models)

    def test_open_rotated_cube_bounds_exactly_match_collision(self):
        for half in (0, 1):
            cube = model(0, 1, half)["bones"][0]["cubes"][0]
            # Bedrock X rotation is clockwise in JSON model space.
            angle = math.radians(-cube["rotation"][0])
            corners = []
            for offset in itertools.product(*[(0, size) for size in cube["size"]]):
                x, y, z = [a + b - p for a, b, p in zip(cube["origin"], offset, cube["pivot"])]
                corners.append([x + cube["pivot"][0], y * math.cos(angle) - z * math.sin(angle) + cube["pivot"][1],
                                y * math.sin(angle) + z * math.cos(angle) + cube["pivot"][2]])
            low = [round(min(c[i] for c in corners), 6) for i in range(3)]
            high = [round(max(c[i] for c in corners), 6) for i in range(3)]
            self.assertEqual(low, [-8, 0, 5])
            self.assertEqual(high, [8, 16, 8])

    def test_every_geometry_matches_selection_and_collision_in_engine_coordinates(self):
        for values in itertools.product(range(4), range(2), range(2)):
            generated = model(*values)
            low, high = check_geometry_bounds(generated)
            actual = {"origin": [round(value, 6) for value in low],
                      "size": [round(b - a, 6) for a, b in zip(low, high)]}
            for name in common.TRAPDOORS:
                visual = self.block(name)["permutations"][values[0] * 4 + values[1] * 2 + values[2]]["components"]
                self.assertEqual(actual, visual["minecraft:selection_box"], (name, values))
                self.assertEqual(actual, visual["minecraft:collision_box"], (name, values))

    def test_stained_glass_blending_emission_and_animation_registry(self):
        for entry in self.report["trapdoors"]:
            block = self.block(entry["name"])
            components = block["components"]
            self.assertEqual(components["minecraft:light_emission"], entry["light"])
            if "stained_glass" in entry["name"]:
                self.assertEqual(components["minecraft:material_instances"]["*"]["render_method"], "blend")
        animations = json.loads((ROOT / "resource_pack/textures/flipbook_textures.json").read_text())
        self.assertEqual(len(animations), 11)
        self.assertEqual({entry["atlas_tile"] for entry in animations}, {entry["item"] for entry in self.report["trapdoors"] if entry["animated"]})

    def test_310_recipes_cover_all_trapdoors_and_frame_with_mushroom_aux(self):
        recipes = []
        for path in (ROOT / "behavior_pack/recipes").glob("mt_*.json"):
            data = json.loads(path.read_text())
            recipes.append(data.get("minecraft:recipe_shapeless", data.get("minecraft:recipe_shaped")))
        self.assertEqual(len(recipes), 310)
        self.assertEqual({recipe["result"]["item"] for recipe in recipes},
                         {info["item"] for info in common.TRAPDOORS.values()} | {local_id("trapdoor_frame")})
        native = {"minecraft:brown_mushroom_block:14"}
        self.assertEqual(recipe_entry("minecraft:brown_mushroom_block", native), {"item": "minecraft:brown_mushroom_block", "data": 14})

    def test_creative_groups_and_bilingual_labels_cover_all_new_items(self):
        groups = json.loads((ROOT / "behavior_pack/netease_group/group_config.json").read_text())["groups"]
        identifiers = [item for group in groups if group["group_name"].startswith("itemGroup.name.moretrapdoor.") for item in group["list"]]
        self.assertEqual(len(identifiers), 301)
        self.assertEqual(len(set(identifiers)), 301)
        for code in ("en_US", "zh_CN"):
            text = (ROOT / "resource_pack/texts" / (code + ".lang")).read_text(encoding="utf8")
            for identifier in identifiers:
                self.assertIn("tile." + identifier + ".name=", text)
                self.assertIn("item." + identifier + ".name=", text)

    def test_no_native_textures_bundled_and_frame_icon_has_original_hash(self):
        terrain = json.loads((ROOT / "resource_pack/textures/terrain_texture.json").read_text())["texture_data"]
        for entry in self.report["trapdoors"]:
            self.assertEqual(terrain[entry["item"]]["textures"], entry["texture"])
            if entry["native_tile"]:
                self.assertFalse((ROOT / "resource_pack" / (entry["texture"] + ".png")).exists())
        icon = ROOT / "resource_pack/textures/items/moretrapdoor/trapdoor_frame.png"
        self.assertEqual(hashlib.sha256(icon.read_bytes()).hexdigest(),
                         self.report["resource_sha256"]["assets/moretrapdoor/textures/item/trapdoor_frame.png"])

    def test_all_rights_reserved_license_retained_and_public_packaging_blocked(self):
        self.assertFalse(self.report["redistribution_authorized"])
        for pack in ("behavior_pack", "resource_pack"):
            text = (ROOT / pack / "LICENSE_MORE_TRAPDOOR.txt").read_text()
            self.assertIn("All Rights Reserved", text)
        with self.assertRaisesRegex(ValueError, "author permission"):
            require_distribution_permission(False)
        require_distribution_permission(True)

    def test_existing_assets_preserved_except_explicit_loading_and_water_fixes(self):
        from pack_preservation import assert_preserved
        frozen = archived_1_2_5(ROOT)
        with zipfile.ZipFile(ROOT / "dist/MenPro_NetEase_1.1.0.mcaddon") as addon:
            for name in addon.namelist():
                pack_dir = ROOT / ("behavior_pack" if "Behavior" in name else "resource_pack")
                with zipfile.ZipFile(io.BytesIO(addon.read(name))) as pack:
                    for path in pack.namelist():
                        if path.endswith("/"):
                            continue
                        if (path.startswith(("blocks/", "models/", "recipes/", "textures/blocks/", "textures/items/", "sounds/macaw/")) or
                                path == "glassDoorsScripts/macaw_catalogue.py"):
                            assert_preserved(self, path, frozen[pack_dir.name][path], pack.read(path))

    def test_1_2_1_pack_changes_are_only_rotation_listener_water_tab_item_size_and_versions(self):
        frozen = archived_1_2_5(ROOT)
        with zipfile.ZipFile(ROOT / "dist/MenPro_NetEase_1.2.1_LocalTest.mcaddon") as addon:
            for name in addon.namelist():
                pack_dir = ROOT / ("behavior_pack" if "Behavior" in name else "resource_pack")
                with zipfile.ZipFile(io.BytesIO(addon.read(name))) as pack:
                    previous_paths = {path for path in pack.namelist() if not path.endswith("/")}
                    current_paths = set(frozen[pack_dir.name])
                    self.assertEqual(current_paths, previous_paths)
                    for path in sorted(previous_paths):
                        current, previous = frozen[pack_dir.name][path], pack.read(path)
                        if path == "models/blocks/more_trapdoors.geo.json":
                            expected = json.loads(previous)
                            changed = 0
                            for geometry in expected["minecraft:geometry"]:
                                cube = geometry["bones"][0]["cubes"][0]
                                if "rotation" in cube:
                                    cube["rotation"][0] *= -1
                                    changed += 1
                            self.assertEqual(changed, 8)
                            self.assertEqual(json.loads(current), expected)
                        elif path == "glassDoorsScripts/server.py":
                            expected = previous.decode("utf8").replace(
                                "whitelist.AddBlockItemListenForUseEvent(block)",
                                'whitelist.AddBlockItemListenForUseEvent(block + ":*")').replace(
                                "[GlassDoors] loaded 1.2.1:", "[GlassDoors] loaded 1.2.5:")
                            self.assertEqual(current.decode("utf8"), expected)
                        elif path == "manifest.json":
                            expected = copy.deepcopy(json.loads(previous))
                            expected["header"]["version"] = [1, 2, 5]
                            for entry in expected["modules"] + expected.get("dependencies", []):
                                entry["version"] = [1, 2, 5]
                            self.assertEqual(json.loads(current), expected)
                        elif path.startswith("blocks/mt_") or (path.startswith("blocks/") and path.endswith("_glasstrapdoor.json")):
                            expected = json.loads(previous)
                            fix_archived_water_components(self, path, expected)
                            fix_archived_creative_category(self, path, expected)
                            self.assertEqual(json.loads(current), expected, path)
                        elif assert_creative_tab_change(self, path, current, previous):
                            pass
                        elif assert_glass_item_geometry_change(self, path, current, previous):
                            pass
                        else:
                            self.assertEqual(current, previous, path)

    def test_1_2_2_pack_changes_are_only_307_water_components_tab_item_size_and_versions(self):
        changed_blocks = 0
        frozen = archived_1_2_5(ROOT)
        with zipfile.ZipFile(ROOT / "dist/MenPro_NetEase_1.2.2_LocalTest.mcaddon") as addon:
            for name in addon.namelist():
                pack_dir = ROOT / ("behavior_pack" if "Behavior" in name else "resource_pack")
                with zipfile.ZipFile(io.BytesIO(addon.read(name))) as pack:
                    previous_paths = {path for path in pack.namelist() if not path.endswith("/")}
                    current_paths = set(frozen[pack_dir.name])
                    self.assertEqual(current_paths, previous_paths)
                    for path in sorted(previous_paths):
                        current, previous = frozen[pack_dir.name][path], pack.read(path)
                        if path.startswith("blocks/mt_") or (path.startswith("blocks/") and path.endswith("_glasstrapdoor.json")):
                            expected = json.loads(previous)
                            fix_archived_water_components(self, path, expected)
                            fix_archived_creative_category(self, path, expected)
                            self.assertEqual(json.loads(current), expected, path)
                            changed_blocks += 1
                        elif path == "glassDoorsScripts/server.py":
                            self.assertEqual(current.decode("utf8"), previous.decode("utf8").replace(
                                "[GlassDoors] loaded 1.2.2:", "[GlassDoors] loaded 1.2.5:"))
                        elif path == "manifest.json":
                            expected = json.loads(previous)
                            expected["header"]["version"] = [1, 2, 5]
                            for entry in expected["modules"] + expected.get("dependencies", []):
                                entry["version"] = [1, 2, 5]
                            self.assertEqual(json.loads(current), expected, path)
                        elif assert_creative_tab_change(self, path, current, previous):
                            pass
                        elif assert_glass_item_geometry_change(self, path, current, previous):
                            pass
                        else:
                            self.assertEqual(current, previous, path)
        self.assertEqual(changed_blocks, 307)


if __name__ == "__main__":
    unittest.main()
