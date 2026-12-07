"""Regression coverage for dark backfaces seen through glass windows."""

import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_glass_doors import MATERIALS, NS, build_models, make_block
from validate_pack import check_glass_material


class MaterialTests(unittest.TestCase):
    def test_generator_and_shipped_world_item_materials_cull_backfaces(self):
        models = build_models()
        for material in MATERIALS:
            for trap in (False, True):
                local = material + ("_glasstrapdoor" if trap else "_glassdoor_block")
                with self.subTest(block=local):
                    path = ROOT / "behavior_pack/blocks" / (local + ".json")
                    with patch("build_glass_doors.dump") as output:
                        make_block(material, trap, models)
                    generated_path, generated = output.call_args.args
                    self.assertEqual(generated_path, path)
                    shipped = json.loads(path.read_text(encoding="utf-8"))
                    self.assertEqual(generated, shipped)
                    components = shipped["minecraft:block"]["components"]
                    texture = NS + ":" + material + ("_glasstrapdoor" if trap else "_glassdoor")
                    expected = {"*": {"texture": texture, "render_method": "alpha_test_single_sided",
                                      "ambient_occlusion": False}}
                    for instances in (components["minecraft:material_instances"],
                                      components["minecraft:item_visual"]["material_instances"]):
                        self.assertEqual(instances, expected)
                        check_glass_material(instances, local)

    def test_validator_rejects_double_sided_or_opaque_glass(self):
        instances = {"*": {"texture": "test", "render_method": "alpha_test_single_sided",
                           "ambient_occlusion": False}}
        check_glass_material(instances, "test")
        for mode in ("alpha_test", "opaque", "blend", "double_sided", None):
            with self.subTest(mode=mode):
                bad = copy.deepcopy(instances)
                bad["*"]["render_method"] = mode
                with self.assertRaisesRegex(ValueError, "cull backfaces"):
                    check_glass_material(bad, "test")
        bad = copy.deepcopy(instances)
        bad["*"]["ambient_occlusion"] = True
        with self.assertRaisesRegex(ValueError, "ambient occlusion"):
            check_glass_material(bad, "test")

    def test_glass_keeps_transparency_and_no_visible_black_pixels(self):
        for material in MATERIALS:
            for suffix in ("_glassdoor", "_glasstrapdoor"):
                path = ROOT / "resource_pack/textures/blocks/glass_doors" / (material + suffix + ".png")
                with self.subTest(texture=path.name), Image.open(path) as image:
                    image = image.convert("RGBA")
                    self.assertEqual(image.size, (32, 32))
                    pixels = [image.getpixel((x, y)) for y in range(32) for x in range(32)]
                    self.assertEqual(image.getchannel("A").getextrema(), (0, 255))
                    self.assertFalse(any(pixel[:3] == (0, 0, 0) and pixel[3] >= 128 for pixel in pixels))


if __name__ == "__main__":
    unittest.main()
