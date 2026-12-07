"""Check block-space panels against placement, without editor-only mirroring."""

import itertools
import json
import math
import unittest
from unittest.mock import patch

import test_doors as harness
from pack_preservation import archived_pack
from build_glass_doors import make_block, build_models

ROOT = harness.ROOT


def block_points(model):
    bone = model["bones"][0]
    angle = math.radians(bone["rotation"][1])
    points = []
    for cube in bone["cubes"]:
        for offset in itertools.product(*[(0, value) for value in cube["size"]]):
            x, y, z = [a + b for a, b in zip(cube["origin"], offset)]
            points.append([round(x * math.cos(angle) + z * math.sin(angle), 6), y,
                           round(-x * math.sin(angle) + z * math.cos(angle), 6)])
    return points


def footprint(model, facing):
    # Independent inverse of the four world-facing bases, including odd facings.
    reverse = (lambda x, z: (x, z), lambda x, z: (z, -x),
               lambda x, z: (-x, -z), lambda x, z: (-z, x))[facing]
    points = [reverse(p[0], p[2]) for p in block_points(model)]
    return min(p[0] for p in points), max(p[0] for p in points)


class BlockDoorGeometryTests(unittest.TestCase):
    setUp = harness.DoorTests.setUp
    held = harness.DoorTests.held
    data = harness.DoorTests.data
    place_door = harness.DoorTests.place_door

    @classmethod
    def setUpClass(cls):
        cls.models = {m["description"]["identifier"]: m for m in json.loads(
            (ROOT / "resource_pack/models/blocks/glass_doors.geo.json").read_bytes())["minecraft:geometry"]}
        cls.old = {m["description"]["identifier"]: m for m in json.loads(archived_pack(
            ROOT, "1.2.9")["resource_pack"]["models/blocks/glass_doors.geo.json"])["minecraft:geometry"]}

    def test_previous_block_space_open_pair_places_panels_at_the_center(self):
        left = footprint(self.old["geometry.glassdoors.door_0_1_1_0"], 0)
        right = footprint(self.old["geometry.glassdoors.door_0_1_0_0"], 0)
        self.assertEqual(left, (5, 8))
        self.assertEqual(tuple(x + 16 for x in right), (8, 11))
        self.assertEqual((8 + left[0], 24 + right[1]), (13, 19))

    def test_open_pair_leaves_26_units_clear_in_all_facings(self):
        for facing, upper in itertools.product(range(4), range(2)):
            left = footprint(self.models["geometry.glassdoors.door_%d_1_1_%d" % (facing, upper)], facing)
            right = footprint(self.models["geometry.glassdoors.door_%d_1_0_%d" % (facing, upper)], facing)
            self.assertEqual(left, (-8, -5))
            self.assertEqual(right, (5, 8))
            self.assertEqual(16 + right[0] - left[1], 26)

    def test_block_bounds_match_unchanged_collision_and_selection_all_states(self):
        for material in harness.common.MATERIALS:
            block = json.loads((ROOT / "behavior_pack/blocks" / (material + "_glassdoor_block.json")).read_bytes())["minecraft:block"]
            for permutation in block["permutations"]:
                components = permutation["components"]
                points = block_points(self.models[components["minecraft:geometry"]])
                low = [min(p[i] for p in points) for i in range(3)]
                size = [max(p[i] for p in points) - low[i] for i in range(3)]
                expected = {"origin": low, "size": size}
                self.assertEqual(components["minecraft:collision_box"], expected)
                self.assertEqual(components["minecraft:selection_box"], expected)

    def test_generator_keeps_every_glass_block_definition_identical(self):
        for material, trap in itertools.product(harness.common.MATERIALS, (False, True)):
            with patch("build_glass_doors.dump") as output:
                make_block(material, trap, build_models())
            path, generated = output.call_args.args
            self.assertEqual(generated, json.loads(path.read_bytes()))

    def test_mock_placement_hinges_select_the_outer_panels(self):
        for material, facing, order in itertools.product(harness.common.MATERIALS, range(4), (0, 1)):
            self.setUp()
            roots = [(0, 1, 0), harness.common.add((0, 1, 0), harness.common.LEFT[facing])]
            for root in (roots[order], roots[1 - order]):
                self.place_door(root, material, facing)
            self.server.apply_power(self.sdk.key(roots[0]), 15)
            for index, root in enumerate(roots):
                data = self.data(root)
                model = self.models["geometry.glassdoors.door_%d_%d_%d_0" % (
                    data[harness.common.FACING], data[harness.common.OPEN], data[harness.common.HINGE])]
                low, high = footprint(model, facing)
                self.assertEqual((index * 16 + low, index * 16 + high),
                                 (-8, -5) if index == 0 else (21, 24))

    def test_all_macaw_swing_doors_already_use_outer_block_space_panels(self):
        models = {m["description"]["identifier"]: m for m in json.loads(
            (ROOT / "resource_pack/models/blocks/macaw_doors.geo.json").read_bytes())["minecraft:geometry"]}
        checked = 0
        for info in harness.common.ITEMS.values():
            if info.get("kind") != "swing":
                continue
            block = json.loads((ROOT / "behavior_pack/blocks" /
                                (info["block"].split(":")[1] + ".json")).read_bytes())["minecraft:block"]
            for facing, hinge, upper in itertools.product(range(4), range(2), range(2)):
                values = {"facing": facing, "open": 1, "hinge": hinge, "upper": upper}
                selected = next(p for p in block["permutations"] if all(
                    "'emoemcmenpro:%s') == %d" % (key, value) in p["condition"]
                    for key, value in values.items()))
                low, high = footprint(models[selected["components"]["minecraft:geometry"]], facing)
                self.assertLess(high, 0, info["item"]) if hinge else self.assertGreater(low, 0, info["item"])
                checked += 1
        self.assertEqual(checked, 194 * 16)


if __name__ == "__main__":
    unittest.main()
