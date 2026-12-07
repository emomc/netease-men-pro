"""Door seam regression tests for generated and shipped geometry."""

import copy
import itertools
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_glass_doors import build_models, door_cube, rotate_box, trap_cube
from validate_pack import check_door_faces


class GeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / "resource_pack/models/blocks/glass_doors.geo.json"
        cls.asset = json.loads(path.read_text(encoding="utf-8"))
        cls.models = {model["description"]["identifier"]: model for model in cls.asset["minecraft:geometry"]}

    def assert_caps(self, model_cube, upper, height=16):
        self.assertEqual(set(model_cube["uv"]), {"north", "south", "east", "west", "up" if upper else "down"})
        self.assertEqual(model_cube["size"][1], height)

    def test_generator_omits_internal_caps_in_every_orientation(self):
        for facing, opened, hinge, upper in itertools.product(range(4), range(2), range(2), range(2)):
            with self.subTest(facing=facing, opened=opened, hinge=hinge, upper=upper):
                model_cube = door_cube(facing, opened, hinge, upper)
                self.assert_caps(model_cube, upper)
                v = 0 if upper else 16
                cap = model_cube["uv"]["up" if upper else "down"]
                expected_uv = ([0, v] if upper else [13, v]) if opened else ([0, v] if upper else [0, v + 13])
                self.assertEqual(cap, {"uv": expected_uv, "uv_size": [3, 16] if opened else [16, 3]})

    def test_shipped_world_halves_meet_without_gap_or_overlap(self):
        for facing, opened, hinge in itertools.product(range(4), range(2), range(2)):
            with self.subTest(facing=facing, opened=opened, hinge=hinge):
                halves = []
                for upper in range(2):
                    identifier = "geometry.glassdoors.door_%d_%d_%d_%d" % (facing, opened, hinge, upper)
                    bone = self.models[identifier]["bones"][0]
                    self.assertEqual(bone["rotation"], [0, -90 * facing, 0])
                    model_cube = bone["cubes"][0]
                    self.assert_caps(model_cube, upper)
                    self.assertEqual(model_cube["origin"][1], 0)
                    origin = ([-8, 0, -8] if hinge else [5, 0, -8]) if opened else [-8, 0, -8]
                    size = [3, 16, 16] if opened else [16, 16, 3]
                    self.assertEqual(model_cube["origin"], origin)
                    self.assertEqual(model_cube["size"], size)
                    halves.append(rotate_box(origin, size, facing))
                self.assertEqual(halves[0], halves[1])
                self.assertEqual(halves[0]["origin"][1] + halves[0]["size"][1], halves[1]["origin"][1] + 16)

    def test_item_has_no_internal_caps_and_keeps_both_halves_within_30_units(self):
        cubes = self.models["geometry.glassdoors.door_item"]["bones"][0]["cubes"]
        self.assertEqual(len(cubes), 2)
        for upper, model_cube in enumerate(cubes):
            self.assert_caps(model_cube, upper, height=15)
            self.assertEqual(model_cube["origin"], [-7.5, 15 * upper - 7, -1.40625])
            self.assertEqual(model_cube["size"], [15, 15, 2.8125])
            self.assertEqual(model_cube, door_cube(0, 0, 0, upper, item=True))
            self.assertEqual(model_cube["uv"], door_cube(0, 0, 0, upper)["uv"])
        self.assertEqual(cubes[0]["origin"][1] + cubes[0]["size"][1], cubes[1]["origin"][1])
        self.assertEqual(cubes[1]["origin"][1] + cubes[1]["size"][1], 23)
        self.assertEqual(cubes[1]["origin"][1] + cubes[1]["size"][1] - cubes[0]["origin"][1], 30)

    def test_open_double_leaves_use_outer_edges_and_leave_center_clear(self):
        for facing in range(4):
            with self.subTest(facing=facing):
                boxes = []
                for hinge in (1, 0):
                    model = self.models["geometry.glassdoors.door_%d_1_%d_0" % (facing, hinge)]
                    model_cube = model["bones"][0]["cubes"][0]
                    box = rotate_box(model_cube["origin"], model_cube["size"], facing)
                    # Convert both leaf footprints back to the facing-zero frame.
                    box = rotate_box(box["origin"], box["size"], (4 - facing) % 4)
                    boxes.append(box)
                self.assertEqual(boxes[0], {"origin": [-8, 0, -8], "size": [3, 16, 16]})
                self.assertEqual(boxes[1], {"origin": [5, 0, -8], "size": [3, 16, 16]})
                self.assertEqual((16 + boxes[1]["origin"][0]) - (boxes[0]["origin"][0] + 3), 26)

    def test_trapdoors_keep_all_six_faces(self):
        for facing, opened, half in itertools.product(range(4), range(2), range(2)):
            with self.subTest(facing=facing, opened=opened, half=half):
                identifier = "geometry.glassdoors.trap_%d_%d_%d" % (facing, opened, half)
                model_cube = self.models[identifier]["bones"][0]["cubes"][0]
                self.assertEqual(set(model_cube["uv"]), {"north", "south", "east", "west", "up", "down"})
                self.assertEqual(model_cube, trap_cube(0, opened, half))

    def test_texture_hinges_follow_the_outer_pivots_and_handles_meet(self):
        for upper, hinge in itertools.product(range(2), range(2)):
            closed = door_cube(0, 0, hinge, upper)
            opened = door_cube(0, 1, hinge, upper)
            for direction in ("north", "south"):
                face = closed["uv"][direction]
                # North U starts at high X, south at low X.
                fraction = hinge if direction == "north" else 1 - hinge
                u = face["uv"][0] + fraction * face["uv_size"][0]
                self.assertEqual(u, 0, (upper, hinge, direction))
            # A rigid quarter-turn must keep each exterior face's UV unchanged.
            self.assertEqual(opened["uv"]["east" if hinge else "west"], closed["uv"]["north"])
            self.assertEqual(opened["uv"]["west" if hinge else "east"], closed["uv"]["south"])

    def test_closed_and_open_landmarks_remain_at_the_outer_pivot(self):
        for upper, hinge in itertools.product(range(2), range(2)):
            for opened in (0, 1):
                cube = door_cube(0, opened, hinge, upper)
                direction = ("east" if hinge else "west") if opened else "north"
                face = cube["uv"][direction]
                # The source hinge is near U=0; its handle is near U=14.
                positions = []
                for u in (0.5, 14.5):
                    fraction = (u - face["uv"][0]) / face["uv_size"][0]
                    if opened:
                        z = -8 + 16 * (1 - fraction if hinge else fraction)
                        positions.append(z)
                    else:
                        positions.append(8 - 16 * fraction)
                if opened:
                    self.assertEqual(positions, [-7.5, 6.5])
                else:
                    self.assertEqual(positions, [-7.5, 6.5] if hinge else [7.5, -6.5])

    def test_shipped_models_match_generator(self):
        self.assertEqual(self.asset["format_version"], "1.12.0")
        self.assertEqual(len(self.models), 49)
        self.assertEqual(self.models, build_models())

    def test_validator_rejects_internal_caps_and_missing_exterior(self):
        for upper in range(2):
            model_cube = door_cube(0, 0, 0, upper)
            check_door_faces(model_cube, upper, "test")
            bad = copy.deepcopy(model_cube)
            bad["uv"]["down" if upper else "up"] = {"uv": [0, 0], "uv_size": [16, 3]}
            with self.assertRaisesRegex(ValueError, "internal seam face"):
                check_door_faces(bad, upper, "test")
            bad = copy.deepcopy(model_cube)
            del bad["uv"]["up" if upper else "down"]
            with self.assertRaisesRegex(ValueError, "exterior faces missing"):
                check_door_faces(bad, upper, "test")


if __name__ == "__main__":
    unittest.main()
