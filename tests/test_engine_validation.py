"""Regression guards for the real engine errors in the 2026-10-11 user log."""

import copy
import itertools
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_glass_doors import build_models, geometry
from build_macaw_doors import convert_model, geometry_component
from build_more_trapdoors import model as trapdoor_model
from pack_preservation import RETRACTED_BONE, RETRACTED_COMPONENT, RETRACTED_ID
from validate_pack import (WATER_COMPONENTS, check_geometry_bounds, check_geometry_reference,
                           check_recipe_unlock, check_water_components, rotate_vertex)


class EngineValidationTests(unittest.TestCase):
    def test_water_components_reject_duplicate_policies_even_when_false(self):
        for first, second in itertools.combinations(WATER_COMPONENTS, 2):
            for values in itertools.product((False, True), repeat=2):
                components = dict(zip((first, second), ({"value": value} for value in values)))
                with self.subTest(components=components), self.assertRaisesRegex(ValueError, "WaterDestroyComponent"):
                    check_water_components({"components": components}, "bad")

    def test_water_components_validate_effective_permutations(self):
        block = {"components": {"netease:water_source": {"value": True}},
                 "permutations": [{"components": {"netease:water_destory": {"value": False}}}]}
        with self.assertRaisesRegex(ValueError, "WaterDestroyComponent"):
            check_water_components(block, "bad")
        block["permutations"][0]["components"] = {"netease:water_source": {"value": True}}
        check_water_components(block, "good")

    def test_water_components_allow_single_policy_and_require_boolean_value(self):
        check_water_components({"components": {}}, "none")
        for key in WATER_COMPONENTS:
            for value in (False, True):
                check_water_components({"components": {key: {"value": value}}}, "good")
            for value in ({}, {"value": 0}, {"value": "false"}, False):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, "Invalid water"):
                    check_water_components({"components": {key: value}}, "bad")

    def test_all_560_blocks_use_one_water_policy_and_307_trapdoors_keep_water_source(self):
        counts = {"netease:water_source": 0, "netease:water_destory": 0}
        for path in (ROOT / "behavior_pack/blocks").glob("*.json"):
            block = json.loads(path.read_text())["minecraft:block"]
            check_water_components(block, path.name)
            active = set(block["components"]) & set(WATER_COMPONENTS)
            expected = "netease:water_source" if (path.name.startswith("mt_") or
                                                 path.name.endswith("_glasstrapdoor.json")) else "netease:water_destory"
            self.assertEqual(active, {expected}, path.name)
            self.assertEqual(block["components"][expected], {"value": expected == "netease:water_source"}, path.name)
            counts[expected] += 1
        self.assertEqual(counts, {"netease:water_source": 307, "netease:water_destory": 253})

    def test_context_array_from_user_log_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "context must be an object"):
            check_recipe_unlock({"unlock": [{"context": "AlwaysUnlocked"}]}, "1.20.10", "bad")

    def test_native_always_unlocked_object_and_ingredient_arrays_are_accepted(self):
        for unlock in ({"context": "AlwaysUnlocked"}, [{"item": "minecraft:oak_planks"}],
                       [{"tag": "minecraft:planks"}]):
            check_recipe_unlock({"unlock": unlock}, "1.20.10", "good")

    def test_malformed_unlock_and_context_version_are_rejected(self):
        for unlock in (None, [], {}, "AlwaysUnlocked", [{"item": ""}], [{"context": "Other"}],
                       [{"item": "minecraft:stone", "tag": "minecraft:planks"}]):
            with self.subTest(unlock=unlock), self.assertRaises(ValueError):
                check_recipe_unlock({"unlock": unlock}, "1.20.10", "bad")
        with self.assertRaisesRegex(ValueError, "unlock context"):
            check_recipe_unlock({"unlock": {"context": "AlwaysUnlocked"}}, "1.20.0", "bad")

    def test_all_shipped_recipes_match_native_unlock_object(self):
        paths = list((ROOT / "behavior_pack/recipes").glob("*.json"))
        self.assertEqual(len(paths), 606)
        for path in paths:
            data = json.loads(path.read_text())
            recipe = data.get("minecraft:recipe_shaped", data.get("minecraft:recipe_shapeless"))
            self.assertEqual(recipe["unlock"], {"context": "AlwaysUnlocked"}, path.name)
            check_recipe_unlock(recipe, data["format_version"], path.name)

    def test_original_item_placement_is_rejected_but_scaled_centered_model_fits(self):
        current = build_models()["geometry.glassdoors.door_item"]
        low, high = check_geometry_bounds(current, item=True)
        self.assertEqual(low, [-7.5, -7, -1.40625])
        self.assertEqual(high, [7.5, 23, 1.40625])
        previous = copy.deepcopy(current)
        for upper, cube in enumerate(previous["bones"][0]["cubes"]):
            cube["origin"] = [-8, 16 * upper, -1.5]
            cube["size"] = [16, 16, 3]
        with self.assertRaisesRegex(ValueError, "Item geometry exceeds engine bounds"):
            check_geometry_bounds(previous, item=True)

    def test_previous_centered_32_unit_item_is_rejected_in_both_contexts(self):
        previous = copy.deepcopy(build_models()["geometry.glassdoors.door_item"])
        for upper, cube in enumerate(previous["bones"][0]["cubes"]):
            cube["origin"] = [-8, 16 * upper - 8, -1.5]
            cube["size"] = [16, 16, 3]
        for item in (False, True):
            with self.subTest(item=item), self.assertRaisesRegex(ValueError, "total span.*axis y"):
                check_geometry_bounds(previous, item=item)

    def test_total_span_checks_every_axis_even_within_item_position_limits(self):
        for axis, center in enumerate((0, 8, 0)):
            cube = {"origin": [-1, 7, -1], "size": [2, 2, 2]}
            cube["origin"][axis] = center - 15.5
            cube["size"][axis] = 31
            for item in (False, True):
                with self.subTest(axis=axis, item=item), self.assertRaisesRegex(
                        ValueError, "total span.*axis " + "xyz"[axis]):
                    check_geometry_bounds(geometry("geometry.oversized", [cube]), item=item)

    def test_total_span_includes_separated_cubes_and_root_bones(self):
        for axis, center in enumerate((0, 8, 0)):
            cubes = [{"origin": [-1, 7, -1], "size": [2, 2, 2]} for _ in range(2)]
            for cube, offset in zip(cubes, (-16, 2)):
                cube["origin"][axis] = center + offset
                cube["size"][axis] = 14
            for separate_bones, item in itertools.product((False, True), repeat=2):
                model = geometry("geometry.separated", copy.deepcopy(cubes))
                if separate_bones:
                    model["bones"] = [{"name": str(i), "cubes": [cube]} for i, cube in enumerate(cubes)]
                with self.subTest(axis=axis, bones=separate_bones, item=item), self.assertRaisesRegex(
                        ValueError, "total span.*axis " + "xyz"[axis]):
                    check_geometry_bounds(model, item=item)

    def test_total_span_uses_cube_and_bone_rotations(self):
        for node, item in itertools.product(("cube", "bone"), (False, True)):
            cube = {"origin": [-11, -3, -1], "size": [22, 22, 2]}
            model = geometry("geometry.rotated_span", [cube])
            rotating = cube if node == "cube" else model["bones"][0]
            rotating.update(pivot=[0, 8, 0], rotation=[0, 0, 45])
            with self.subTest(node=node, item=item), self.assertRaisesRegex(ValueError, "total span"):
                check_geometry_bounds(model, item=item)

    def test_exact_30_unit_spans_are_accepted_including_cardinal_rotation(self):
        for facing, item in itertools.product(range(4), (False, True)):
            model = geometry("geometry.limit", [{"origin": [-15, -7, -15], "size": [30, 30, 30]}])
            model["bones"][0]["rotation"] = [0, -90 * facing, 0]
            low, high = check_geometry_bounds(model, item=item)
            for start, end in zip(low, high):
                self.assertAlmostEqual(end - start, 30)

    def test_all_326_shipped_geometries_fit_total_span(self):
        count = 0
        for path in (ROOT / "resource_pack/models/blocks").glob("*.geo.json"):
            for model in json.loads(path.read_text())["minecraft:geometry"]:
                low, high = check_geometry_bounds(model)
                self.assertLessEqual(max(end - start for start, end in zip(low, high)), 30 + 1e-6)
                count += 1
        self.assertEqual(count, 326)

    def test_empty_and_disjoint_geometries_are_rejected(self):
        empty = geometry("geometry.empty", [])
        with self.assertRaisesRegex(ValueError, "Empty block geometry"):
            check_geometry_bounds(empty)
        disjoint = geometry("geometry.disjoint", [{"origin": [24, 0, 0], "size": [1, 1, 1]}])
        with self.assertRaisesRegex(ValueError, "does not intersect the unit cube"):
            check_geometry_bounds(disjoint)

    def test_item_bounds_use_rotated_cube_and_bone_coordinates(self):
        for facing in range(4):
            for half in (0, 1):
                self.assertEqual(check_geometry_bounds(trapdoor_model(facing, 1, half), item=True)[0][1], 0)
        item = geometry("geometry.rotated", [{"origin": [-8, 0, -1], "size": [16, 32, 2]}])
        item["bones"][0]["rotation"] = [0, 0, 90]
        with self.assertRaisesRegex(ValueError, "Item geometry exceeds engine bounds"):
            check_geometry_bounds(item, item=True)

    def test_bedrock_cardinal_rotation_directions_and_nonzero_pivot(self):
        cases = (
            ([90, 0, 0], [0, 0, 1], [0, 1, 0]),
            ([-90, 0, 0], [0, 0, 1], [0, -1, 0]),
            ([0, 90, 0], [0, 0, 1], [1, 0, 0]),
            ([0, -90, 0], [0, 0, 1], [-1, 0, 0]),
            ([0, 0, 90], [1, 0, 0], [0, -1, 0]),
            ([0, 0, -90], [1, 0, 0], [0, 1, 0]),
        )
        for rotation, point, expected in cases:
            for pivot in ([0, 0, 0], [3, 5, 7]):
                actual = rotate_vertex([a + b for a, b in zip(point, pivot)],
                                       {"rotation": rotation, "pivot": pivot})
                for value, offset, coordinate in zip(actual, pivot, expected):
                    self.assertAlmostEqual(value, offset + coordinate)

    def test_original_open_rotation_is_on_the_opposite_side_of_the_selection_box(self):
        for half in (0, 1):
            previous = copy.deepcopy(trapdoor_model(0, 1, half))
            cube = previous["bones"][0]["cubes"][0]
            cube["rotation"][0] = 90 if half else -90
            low, high = check_geometry_bounds(previous)
            self.assertEqual([round(value, 6) for value in low], [-8, 0, -8])
            self.assertEqual([round(value, 6) for value in high], [8, 16, -5])

    def test_java_air_becomes_nonempty_bone_and_requires_explicit_visibility(self):
        class AirSource:
            def model(self, identifier):
                return {"elements": [], "textures": {}}

        bone = convert_model(AirSource(), None, {"model": "minecraft:block/air", "y": 270})
        self.assertEqual(bone, RETRACTED_BONE)
        reference = geometry_component(RETRACTED_ID, bone)
        self.assertEqual(reference, RETRACTED_COMPONENT)
        model = geometry(RETRACTED_ID, [])
        model["bones"] = [bone]
        check_geometry_bounds(model)
        models = {RETRACTED_ID: model}
        self.assertEqual(check_geometry_reference(reference, models), RETRACTED_ID)
        for bad in (RETRACTED_ID, {"identifier": RETRACTED_ID},
                    {"identifier": RETRACTED_ID, "bone_visibility": {"retracted_panel": True}}):
            with self.assertRaisesRegex(ValueError, "must be hidden"):
                check_geometry_reference(bad, models)
        with self.assertRaisesRegex(ValueError, "Unknown visibility bone"):
            check_geometry_reference({"identifier": RETRACTED_ID, "bone_visibility": {"missing": False}}, models)


if __name__ == "__main__":
    unittest.main()
