"""Only the 1.2.6 world UV and authoritative interaction changes may ship."""

import ast
import json
import unittest
from pathlib import Path

from pack_preservation import archived_1_2_5, archived_pack

ROOT = Path(__file__).resolve().parents[1]


def class_node(source):
    return next(node for node in ast.parse(source).body if isinstance(node, ast.ClassDef))


def without_methods(source, names):
    tree = ast.parse(source)
    node = next(node for node in tree.body if isinstance(node, ast.ClassDef))
    node.body = [method for method in node.body if method.name not in names]
    return ast.dump(tree)


class InteractionReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous = archived_1_2_5(ROOT)
        cls.current = archived_pack(ROOT, "1.2.6")

    def test_pack_file_set_and_unrelated_content_are_byte_identical(self):
        allowed = {
            "behavior_pack": {"manifest.json", "glassDoorsScripts/client.py",
                              "glassDoorsScripts/server.py", "glassDoorsScripts/garage.py"},
            "resource_pack": {"manifest.json", "models/blocks/glass_doors.geo.json"},
        }
        for key, files in self.previous.items():
            pack = self.current[key]
            paths = set(pack)
            self.assertEqual(paths, set(files), key)
            changed = {path for path, old in files.items() if pack[path] != old}
            self.assertEqual(changed, allowed[key], key)

    def test_manifests_change_only_the_release_version(self):
        for key in self.previous:
            expected = json.loads(self.previous[key]["manifest.json"])
            self.assertEqual(expected["header"]["version"], [1, 2, 5])
            expected["header"]["version"] = [1, 2, 6]
            for entry in expected["modules"] + expected.get("dependencies", []):
                self.assertEqual(entry["version"], [1, 2, 5])
                entry["version"] = [1, 2, 6]
            self.assertEqual(json.loads(self.current[key]["manifest.json"]), expected)

    def test_world_uv_only_item_dimensions_caps_and_all_traps_unchanged(self):
        path = "models/blocks/glass_doors.geo.json"
        expected = json.loads(self.previous["resource_pack"][path])
        changed = 0
        for model in expected["minecraft:geometry"]:
            identifier = model["description"]["identifier"]
            if identifier == "geometry.glassdoors.door_item" or ".trap_" in identifier:
                continue
            _, opened, hinge, _ = map(int, identifier.split(".door_")[1].split("_"))
            if opened and hinge:
                continue
            cube = model["bones"][0]["cubes"][0]
            for face in (("east", "west") if opened else ("north", "south")):
                cube["uv"][face]["uv"][0] = 16 - cube["uv"][face]["uv"][0]
                cube["uv"][face]["uv_size"][0] *= -1
            changed += 1
        self.assertEqual(changed, 24)
        self.assertEqual(json.loads(self.current["resource_pack"][path]), expected)

    def test_server_preserves_all_existing_logic_except_enumerated_insertions(self):
        path = "glassDoorsScripts/server.py"
        old = self.previous["behavior_pack"][path].decode("utf8")
        expected = old.replace("[GlassDoors] loaded 1.2.5:", "[GlassDoors] loaded 1.2.6:")
        for verb in ("ListenForEvent", "UnListenForEvent"):
            line = "            self.%s(serverApi.GetEngineNamespace(), serverApi.GetEngineSystemName(), event, self, callback)\n" % verb
            self.assertEqual(expected.count(line), 1)
            expected = expected.replace(line, line + (
                '        self.%s("emoemcmenpro", "GlassDoorsClient", "DoorAction", self, self.on_client_action)\n' % verb))
        line = "        if self.transact(writes, player, item, dim):\n"
        self.assertEqual(expected.count(line), 1)
        expected = expected.replace(line, line + "            self.mark_placed(player, target, dim)\n")
        old_guard = ('        converted = [("convert", player, dim) + leaf[1] for leaf in group]\n'
                     '        if any(self.tick - self.actions.get(key, -100) < 6 for key in converted):\n'
                     '            for key in converted:\n')
        new_guard = ('        guards = [(action, player, dim) + leaf[1] for action in ("convert", "placed") for leaf in group]\n'
                     '        active = [key for key in guards if self.tick - self.actions.get(key, -100) < 6]\n'
                     '        if active:\n'
                     '            for key in active:\n')
        self.assertEqual(expected.count(old_guard), 1)
        expected = expected.replace(old_guard, new_guard)
        current = self.current["behavior_pack"][path].decode("utf8")
        added = {"on_client_action", "mark_placed"}
        self.assertEqual({node.name for node in class_node(current).body} -
                         {node.name for node in class_node(old).body}, added)
        self.assertEqual(without_methods(current, added), ast.dump(ast.parse(expected)))

    def test_garage_adds_only_the_post_placement_guard(self):
        path = "glassDoorsScripts/garage.py"
        old = self.previous["behavior_pack"][path].decode("utf8")
        line = "        if self.transact(writes, player, item, dim):\n"
        self.assertEqual(old.count(line), 1)
        expected = old.replace(line, line + "            self.mark_placed(player, target, dim)\n")
        self.assertEqual(ast.dump(ast.parse(self.current["behavior_pack"][path].decode("utf8"))),
                         ast.dump(ast.parse(expected)))

    def test_client_sound_and_original_registration_remain_intact(self):
        path = "glassDoorsScripts/client.py"
        old = self.previous["behavior_pack"][path].decode("utf8")
        current = self.current["behavior_pack"][path].decode("utf8")
        previous_methods = {node.name: node for node in class_node(old).body}
        current_methods = {node.name: node for node in class_node(current).body}
        self.assertEqual(set(current_methods) - set(previous_methods), {"forward", "on_item_use", "on_block_use"})
        self.assertEqual(ast.dump(previous_methods["on_sound"]), ast.dump(current_methods["on_sound"]))
        for name in ("__init__", "Destroy"):
            self.assertEqual(ast.dump(previous_methods[name].body[-1]), ast.dump(current_methods[name].body[-1]))


if __name__ == "__main__":
    unittest.main()
