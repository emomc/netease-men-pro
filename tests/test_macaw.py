"""Macaw catalogue, model conversion and special-door behavior contracts."""

import io
import json
import sys
import unittest
import zipfile
from pathlib import Path

from PIL import Image

import test_doors as harness
from test_doors import DoorServer, common, api

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_glass_doors import build, rotate_box
from build_macaw_doors import GROUP_LABELS, select_variant
from validate_pack import check_geometry_bounds, check_geometry_reference, geometry_identifier
from pack_preservation import RETRACTED_COMPONENT, assert_preserved, archived_1_2_5


class MacawTests(unittest.TestCase):
    setUp = harness.DoorTests.setUp
    held = harness.DoorTests.held
    data = harness.DoorTests.data
    break_at = harness.DoorTests.break_at
    assert_open = harness.DoorTests.assert_open

    def place_macaw(self, name, root=(0, 1, 0), facing=0, click=0.75, dim=0):
        info = common.DOORS[name]
        support = common.add(root, (0, -1, 0))
        self.sdk.put(support, dim=dim)
        self.sdk.yaw = facing * 90
        self.held(name=info["item"])
        args = dict(zip(("x", "y", "z"), support), entityId="p", face=1, dimensionId=dim,
                    clickX=click, clickZ=click, itemDict=self.sdk.inventory["p"])
        self.server.handle_item_use(args)
        return args

    def put_garage(self, pos, name="garage_white_door", facing=0, opened=0, powered=0, part=2, dim=0):
        info = common.DOORS[name]
        self.sdk.put(pos, info["block"], {common.FACING: facing, common.OPEN: opened,
                     common.POWERED: powered, common.PART: part}, dim)
        return pos

    def garage(self, name="garage_white_door", facing=0, width=3, height=3):
        left = common.LEFT[facing]
        return [self.put_garage((x * left[0], y + 1, x * left[2]), name, facing)
                for x in range(width) for y in range(height)]

    def assert_panels(self, positions, opened, powered=None, dim=0):
        for pos in positions:
            self.assertEqual(self.data(pos, dim)[common.OPEN], opened)
            if powered is not None:
                self.assertEqual(self.data(pos, dim)[common.POWERED], powered)

    def test_all_246_doors_place_in_all_four_facings_and_consume_once(self):
        for name, info in common.DOORS.items():
            for facing in range(4):
                with self.subTest(name=name, facing=facing):
                    self.setUp()
                    args = self.place_macaw(name, facing=facing)
                    self.assertTrue(args["ret"])
                    self.assertEqual(self.server.name((0, 1, 0), 0), info["block"])
                    self.assertEqual(self.data()[common.FACING], facing)
                    self.assertEqual(self.sdk.inventory["p"]["count"], 7)
                    self.server.handle_item_use(dict(args, face=2))
                    self.assertEqual(self.sdk.inventory["p"]["count"], 7)
                    if info["kind"] != "garage":
                        self.assertEqual(self.data((0, 2, 0))[common.UPPER], 1)

    def test_all_two_block_doors_pair_and_obey_manual_policy(self):
        for name, info in common.DOORS.items():
            if info["kind"] == "garage":
                continue
            for facing in range(4):
                with self.subTest(name=name, facing=facing):
                    self.setUp()
                    roots = [(0, 1, 0), common.add((0, 1, 0), common.LEFT[facing])]
                    self.place_macaw(name, roots[0], facing, click=0.25)
                    self.place_macaw(name, roots[1], facing, click=0.75)
                    self.assertEqual(self.data(roots[0])[common.HINGE], 1)
                    self.assertEqual(self.data(roots[1])[common.HINGE], 0)
                    self.server.tick += 6
                    self.server.use_custom("p", common.add(roots[1], (0, 1, 0)), 0)
                    self.assert_open(roots, int(info["manual"]))
                    self.assertEqual(len(self.server.sounds), int(info["manual"]))
                    self.server.apply_power(self.sdk.key(roots[0]), 15)
                    self.assert_open(roots, 1, 1)

    def test_all_246_variants_have_correct_single_item_drop(self):
        for name, info in common.DOORS.items():
            with self.subTest(name=name):
                self.setUp()
                self.place_macaw(name)
                self.held(name="minecraft:iron_pickaxe")
                self.break_at((0, 1, 0))
                self.assertEqual(len(self.server.drops), 1)
                self.assertEqual(self.server.drops[0][0]["newItemName"], info["item"])
                if info["kind"] != "garage":
                    self.assertEqual(self.server.name((0, 2, 0), 0), "minecraft:air")

    def test_macaw_and_original_glass_door_never_pair(self):
        self.place_macaw("oak_glass_door")
        harness.DoorTests.place_door(self, (1, 1, 0))
        self.server.tick += 6
        self.server.use_custom("p", (0, 1, 0), 0)
        self.assert_open([(0, 1, 0)], 1)
        self.assert_open([(1, 1, 0)], 0)

    def test_garage_all_six_types_all_facings_link_and_debounce(self):
        for name, info in common.DOORS.items():
            if info["kind"] != "garage":
                continue
            for facing in range(4):
                with self.subTest(name=name, facing=facing):
                    self.setUp()
                    positions = self.garage(name, facing)
                    self.server.use_custom("p", positions[-1], 0)
                    self.assert_panels(positions, 1)
                    self.server.use_custom("p", positions[0], 0)
                    self.assert_panels(positions, 1)
                    self.assertEqual(len(self.server.sounds), 1)
                    self.assertEqual(self.server.sounds[0]["sound"], "emoemcmenpro.macaw.garage")

    def test_garage_connection_excludes_thickness_different_facing_and_material(self):
        positions = self.garage()
        back = self.put_garage((0, 1, 1))
        wrong_facing = self.put_garage((-1, 1, 0), facing=2)
        wrong_material = self.put_garage((3, 1, 0), name="garage_black_door")
        self.server.use_custom("p", positions[0], 0)
        self.assert_panels(positions, 1)
        self.assert_panels([back, wrong_facing, wrong_material], 0)

    def test_garage_same_item_builds_next_panel_without_sneaking(self):
        self.place_macaw("garage_white_door")
        args = dict(entityId="p", x=0, y=1, z=0, dimensionId=0, face=1, itemDict=self.sdk.inventory["p"])
        self.server.handle_item_use(args)
        self.server.handle_block_use(dict(args, playerId="p"))
        self.server.on_tick()
        self.assertEqual(self.sdk.inventory["p"]["count"], 6)
        self.assertEqual(self.data()[common.PART], 0)
        self.assertEqual(self.data((0, 2, 0))[common.PART], 2)
        self.assert_panels([(0, 1, 0), (0, 2, 0)], 0)
        self.assertFalse(self.server.sounds)

    def test_garage_parts_update_and_break_preserves_other_panels(self):
        positions = self.garage(width=1)
        self.server.pending_neighbors.add(self.sdk.key(positions[0]))
        self.server.on_tick()
        self.assertEqual([self.data(pos)[common.PART] for pos in positions], [0, 1, 2])
        self.break_at(positions[2])
        self.assertEqual(self.data(positions[1])[common.PART], 2)
        self.assertEqual(self.server.name(positions[0], 0), common.DOORS["garage_white_door"]["block"])
        self.assertEqual(len(self.server.drops), 1)

    def test_garage_redstone_batch_handoff_and_final_falling_edge(self):
        positions = self.garage()
        self.server.pending_power[self.sdk.key(positions[0])] = 15
        self.server.on_tick()
        self.assert_panels(positions, 1, 1)
        self.server.pending_power.update({self.sdk.key(positions[0]): 0, self.sdk.key(positions[-1]): 15})
        self.server.on_tick()
        self.assert_panels(positions, 1, 1)
        self.assertEqual(len(self.server.sounds), 1)
        self.server.pending_power[self.sdk.key(positions[-1])] = 0
        self.server.on_tick()
        self.assert_panels(positions, 0, 0)
        self.assertEqual(len(self.server.sounds), 2)

    def test_garage_powered_panel_removal_closes_unpowered_survivors(self):
        positions = self.garage()
        self.sdk.strength[self.sdk.key(positions[-1])] = 15
        self.server.apply_power(self.sdk.key(positions[-1]), 15)
        self.break_at(positions[-1])
        self.assert_panels(positions[:-1], 0, 0)

    def test_garage_write_failure_rolls_back_every_panel(self):
        positions = self.garage()
        self.sdk.fail_after_write = positions[4]
        self.server.use_custom("p", positions[0], 0)
        self.assert_panels(positions, 0)
        self.assertFalse(self.server.sounds)
        self.assertFalse(self.server.busy)

    def test_garage_bridge_synchronizes_previously_separate_groups(self):
        first = self.put_garage((0, 1, 0), opened=1)
        second = self.put_garage((2, 1, 0))
        self.place_macaw("garage_white_door", (1, 1, 0))
        self.server.on_tick()
        self.assert_panels([first, (1, 1, 0), second], 1)

    def test_garage_oversized_assembly_refuses_partial_toggle(self):
        positions = self.garage(width=257, height=1)
        self.server.use_custom("p", positions[0], 0)
        self.assert_panels(positions, 0)
        self.assertFalse(self.server.sounds)

    def test_garage_reload_derives_connection_from_saved_blocks(self):
        positions = self.garage()
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            self.server = DoorServer("emoemcmenpro", "GlassDoorsServer")
        self.sdk.system = self.server
        self.server.use_custom("p", positions[0], 0)
        self.assert_panels(positions, 1)

    def test_garage_bridge_failure_restores_existing_groups_and_inventory(self):
        for failure in ("consume", "panel"):
            with self.subTest(failure=failure):
                self.setUp()
                first = self.put_garage((0, 1, 0), opened=1)
                second = self.put_garage((2, 1, 0))
                before = [self.data(first), self.data(second)]
                if failure == "consume":
                    self.sdk.fail_consume = True
                else:
                    self.sdk.fail_after_write = second
                self.place_macaw("garage_white_door", (1, 1, 0))
                self.server.on_tick()
                self.assertEqual(self.server.name((1, 1, 0), 0), "minecraft:air")
                self.assertEqual([self.data(first), self.data(second)], before)
                self.assertEqual(self.sdk.inventory["p"]["count"], 8)
                self.assertFalse(self.server.drops)
                self.assertFalse(self.server.busy)

    def test_garage_manual_open_survives_unrelated_neighbor_refresh(self):
        positions = self.garage()
        self.server.use_custom("p", positions[0], 0)
        self.server.pending_neighbors.add(self.sdk.key(positions[-1]))
        self.server.on_tick()
        self.assert_panels(positions, 1, 0)
        self.assertEqual(len(self.server.sounds), 1)

    def test_garage_connections_and_power_are_dimension_local(self):
        pos = self.put_garage((0, 1, 0))
        other = self.put_garage(pos, dim=2)
        self.server.apply_power(self.sdk.key(other, 2), 15)
        self.assert_panels([pos], 0, 0)
        self.assert_panels([other], 1, 1, dim=2)

    def test_garage_creative_build_does_not_consume_and_adventure_is_rejected(self):
        for mode in (1, 2):
            with self.subTest(mode=mode):
                self.setUp()
                self.sdk.modes["p"] = mode
                self.place_macaw("garage_white_door")
                self.assertEqual(self.sdk.inventory["p"]["count"], 8)
                self.assertEqual(self.server.name((0, 1, 0), 0),
                                 common.DOORS["garage_white_door"]["block"] if mode == 1 else "minecraft:air")

    def test_garage_limit_allows_256_and_rejects_the_257th_panel(self):
        positions = self.garage(width=256, height=1)
        self.server.use_custom("p", positions[0], 0)
        self.assert_panels(positions, 1)
        self.place_macaw("garage_white_door", (256, 1, 0))
        self.assertEqual(self.server.name((256, 1, 0), 0), "minecraft:air")
        self.assertEqual(self.sdk.inventory["p"]["count"], 8)

    def test_wooden_portcullis_uses_wood_material_and_no_required_pickaxe(self):
        info = common.DOORS["wooden_portcullis"]
        self.assertEqual(info["material"], "oak")
        self.assertEqual(info["digger"], "hatchet")
        self.assertFalse(info["requires_tool"])
        self.place_macaw("wooden_portcullis")
        self.held(name="minecraft:stick")
        self.break_at((0, 1, 0))
        self.assertEqual(len(self.server.drops), 1)


class MacawResourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((ROOT / "docs/macaw_upstream.json").read_text())
        cls.models = {m["description"]["identifier"]: m for m in json.loads(
            (ROOT / "resource_pack/models/blocks/macaw_doors.geo.json").read_text())["minecraft:geometry"]}

    def block(self, name):
        return json.loads((ROOT / "behavior_pack/blocks" / ("mcw_" + name + "_block.json")).read_text())["minecraft:block"]

    def test_complete_registered_catalogue_and_original_icons(self):
        self.assertEqual(len(common.DOORS), 246)
        for entry in self.report["doors"]:
            self.assertEqual(self.block(entry["name"])["description"]["identifier"], entry["block"])
            if entry["kind"] != "garage":
                path = ROOT / "resource_pack/textures/items/macaw" / (entry["name"] + ".png")
                import hashlib
                source = "assets/mcwdoors/textures/item/" + entry["name"] + ".png"
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), self.report["resource_sha256"][source])

    def test_all_geometry_uvs_materials_dimensions_and_nonempty_closed_states(self):
        for entry in self.report["doors"]:
            block = self.block(entry["name"])
            materials = block["components"]["minecraft:material_instances"]
            for permutation in block["permutations"]:
                model = self.models[geometry_identifier(permutation["components"]["minecraft:geometry"])]
                if ":open') == 0" in permutation["condition"]:
                    self.assertTrue(model["bones"][0]["cubes"], entry["name"])
                for cube in model["bones"][0]["cubes"]:
                    self.assertTrue(all(value >= 0 for value in cube["size"]))
                    for face in cube["uv"].values():
                        self.assertIn(face.get("material_instance", "*"), materials)
                        for start, size in zip(face["uv"], face["uv_size"]):
                            self.assertGreaterEqual(min(start, start + size), 0)
                            self.assertLessEqual(max(start, start + size), 256)

    def test_special_open_states_have_no_collision_but_keep_targeting(self):
        for entry in self.report["doors"]:
            if entry["kind"] == "swing":
                continue
            for permutation in self.block(entry["name"])["permutations"]:
                visual = permutation["components"]
                if ":open') == 1" in permutation["condition"]:
                    self.assertIs(visual["minecraft:collision_box"], False)
                    self.assertIsInstance(visual["minecraft:selection_box"], dict)

    def test_swing_double_door_open_panels_stay_on_outer_edges(self):
        for facing in range(4):
            for hinge in (0, 1):
                permutations = self.block("oak_barn_door")["permutations"]
                permutation = next(p for p in permutations if all("'%s') == %d" % (common.NS + key, value) in p["condition"]
                                    for key, value in (("facing", facing), ("hinge", hinge), ("open", 1), ("upper", 0))))
                bone = self.models[geometry_identifier(permutation["components"]["minecraft:geometry"])]["bones"][0]
                cube = bone["cubes"][0]
                box = rotate_box(cube["origin"], cube["size"], (-bone["rotation"][1] // 90) % 4)
                box = rotate_box(box["origin"], box["size"], (4 - facing) % 4)
                self.assertEqual(box["origin"], [-8 if hinge else 5, 0, -8])
                self.assertEqual(box["size"], [3, 16, 16])

    def test_garage_orientation_matches_horizontal_connection_plane(self):
        for facing in range(4):
            visual = self.block("garage_white_door")["permutations"][facing * 6]["components"]
            box = visual["minecraft:collision_box"]
            self.assertEqual(box["size"], [16, 16, 4] if facing % 2 == 0 else [4, 16, 16])

    def test_retracted_states_use_valid_hidden_geometry_without_changing_targeting(self):
        hidden_count = 0
        for model in self.models.values():
            check_geometry_bounds(model)
        for entry in self.report["doors"]:
            for permutation in self.block(entry["name"])["permutations"]:
                visual = permutation["components"]
                identifier = check_geometry_reference(visual["minecraft:geometry"], self.models)
                bone = self.models[identifier]["bones"][0]
                if bone["name"] == "retracted_panel":
                    hidden_count += 1
                    self.assertEqual(entry["kind"], "garage")
                    self.assertIn(":open') == 1", permutation["condition"])
                    self.assertNotIn(":part') == 2", permutation["condition"])
                    self.assertEqual(visual["minecraft:geometry"], RETRACTED_COMPONENT)
                    self.assertIs(visual["minecraft:collision_box"], False)
                    self.assertIsInstance(visual["minecraft:selection_box"], dict)
        self.assertEqual(hidden_count, 48)

    def test_cherry_waffle_repair_is_documented_and_visible(self):
        self.assertTrue(self.report["upstream_repairs"])
        with Image.open(ROOT / "resource_pack/textures/blocks/macaw/cherry_waffle_door.png") as image:
            self.assertEqual(image.getchannel("A").getextrema(), (0, 255))

    def test_all_recipe_dependencies_have_registered_items_or_native_ids(self):
        paths = list((ROOT / "behavior_pack/recipes").glob("mcw_*.json"))
        self.assertEqual(len(paths), 268)
        results = set()
        for path in paths:
            recipe = json.loads(path.read_text())["minecraft:recipe_shaped"]
            results.add(recipe["result"]["item"])
            self.assertEqual(recipe["unlock"], {"context": "AlwaysUnlocked"})
            for item in recipe["key"].values():
                self.assertIn("item", item)
                self.assertTrue(item["item"].startswith("minecraft:") or
                                (ROOT / "behavior_pack/netease_items_beh" / (item["item"].split(":")[1] + ".json")).is_file() or
                                item["item"] in common.ITEMS)
        self.assertTrue(all(entry["item"] in results for entry in self.report["doors"]))

    def test_variant_selector_rejects_missing_or_ambiguous_states(self):
        with self.assertRaises(ValueError):
            select_variant({"open=true": {"model": "one"}}, {"open": "false"})
        with self.assertRaises(ValueError):
            select_variant({"open=true": {"model": "one"}, "": {"model": "two"}}, {"open": "true"})

    def test_language_keys_are_unique_and_creative_groups_cover_every_macaw_item(self):
        for code in ("zh_CN", "en_US"):
            text = (ROOT / "resource_pack/texts" / (code + ".lang")).read_text(encoding="utf8")
            keys = [line.split("=", 1)[0] for line in text.splitlines() if "=" in line and not line.startswith("#")]
            self.assertEqual(len(keys), len(set(keys)), code)
            for style, labels in GROUP_LABELS.items():
                self.assertIn("itemGroup.name.macaw." + style + "=" + labels[0 if code == "en_US" else 1], text)
        groups = json.loads((ROOT / "behavior_pack/netease_group/group_config.json").read_text())["groups"]
        items = [item for group in groups if group["group_name"].startswith("itemGroup.name.macaw.") for item in group["list"]]
        self.assertEqual(len(items), 258)
        self.assertEqual(len(items), len(set(items)))
        self.assertTrue(all(info["item"] in items for info in common.DOORS.values()))

    def test_full_glass_regeneration_requires_explicit_shared_reset(self):
        with self.assertRaisesRegex(ValueError, "--reset-shared-registrations"):
            build(ROOT / "unused_source")

    def test_original_glass_assets_are_preserved_except_item_bounds_correction(self):
        frozen = archived_1_2_5(ROOT)
        with zipfile.ZipFile(ROOT / "dist/GlassDoors_NetEase_1.0.3.mcaddon") as addon:
            for name in addon.namelist():
                pack_dir = ROOT / ("behavior_pack" if "Behavior" in name else "resource_pack")
                with zipfile.ZipFile(io.BytesIO(addon.read(name))) as pack:
                    for path in pack.namelist():
                        if path.endswith("/"):
                            continue
                        if (path.startswith("blocks/") and path != "blocks.json" or
                            path.startswith("models/blocks/") or path.startswith("textures/blocks/glass_doors/") or
                            path.startswith("textures/items/glass_doors/")):
                            assert_preserved(self, path, frozen[pack_dir.name][path], pack.read(path))


if __name__ == "__main__":
    unittest.main()
