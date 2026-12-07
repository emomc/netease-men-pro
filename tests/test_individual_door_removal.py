"""Keep opening linked while removing and dropping double-door leaves separately."""

import json
import unittest
from unittest.mock import patch

import test_doors as harness
from pack_preservation import archived_pack

common = harness.common
ROOT = harness.ROOT


class IndividualDoorRemovalTests(unittest.TestCase):
    setUp = harness.DoorTests.setUp
    held = harness.DoorTests.held
    data = harness.DoorTests.data
    double_doors = harness.DoorTests.double_doors
    put_door = harness.DoorTests.put_door
    place_door = harness.DoorTests.place_door
    assert_open = harness.DoorTests.assert_open

    def break_now(self, pos, dim=0):
        old = self.sdk.GetBlockNew(pos, dim)
        args = dict(zip(("x", "y", "z"), pos), fullName=old["name"],
                    auxData=old["aux"], dimensionId=dim, playerId="p")
        self.server.on_try_break(args)
        self.assertTrue(args["cancel"])
        self.assertFalse(args["spawnResources"])

    def assert_absent(self, root, dim=0):
        for pos in (root, common.add(root, (0, 1, 0))):
            self.assertEqual(self.server.name(pos, dim), "minecraft:air")

    def test_two_leaves_break_in_either_order_in_same_tick_with_one_drop_each(self):
        for facing in range(4):
            for first in (0, 1):
                for upper in (0, 1):
                    self.setUp()
                    roots = self.double_doors(facing=facing)
                    self.break_now(common.add(roots[first], (0, upper, 0)))
                    self.assert_absent(roots[first])
                    self.assert_open([roots[1 - first]], 0)
                    self.break_now(common.add(roots[1 - first], (0, 1 - upper, 0)))
                    for root in roots:
                        self.assert_absent(root)
                    self.assertEqual([entry[0]["count"] for entry in self.server.drops], [1, 1])
                    self.assertEqual([entry[2] for entry in self.server.drops],
                                     [tuple(v + 0.5 for v in roots[index])
                                      for index in (first, 1 - first)])
                    self.assertEqual(self.server.tick, 0)

    def test_break_does_not_repair_or_write_the_neighbor_leaf(self):
        for failure in ("fail_pos", "fail_after_write", "fail_clear"):
            self.setUp()
            roots = self.double_doors()
            setattr(self.sdk, failure, common.add(roots[1], (0, 1, 0)))
            with patch.object(self.server, "repair_group", side_effect=AssertionError("Destruction must not repair")):
                self.break_now(roots[0])
            self.assert_absent(roots[0])
            self.assert_open([roots[1]], 0)
            self.assertEqual(self.server.drops[0][0]["count"], 1)
            self.assertTrue(all(pos not in (roots[1], common.add(roots[1], (0, 1, 0)))
                                for pos, _, _ in self.sdk.writes))

    def test_remaining_open_leaf_stays_open_can_close_and_repair_a_replacement(self):
        for facing in range(4):
            for clicked in (0, 1):
                self.setUp()
                roots = self.double_doors(facing=facing)
                self.server.use_custom("p", roots[0], 0, gesture=True)
                self.assert_open(roots, 1, 0)
                self.break_now(roots[clicked])
                self.server.on_tick()
                self.assert_open([roots[1 - clicked]], 1, 0)
                self.server.use_custom("p", roots[1 - clicked], 0, gesture=True)
                self.assert_open([roots[1 - clicked]], 0)
                self.place_door(roots[clicked], facing=facing)
                survivor = self.server.pair(roots[1 - clicked], 0)
                self.assertEqual(self.server.double_partner(survivor, 0)[1], roots[clicked])
                self.server.use_custom("p", roots[clicked], 0, gesture=True)
                self.assert_open(roots, 1)

    def test_remaining_leaf_with_its_own_power_stays_open(self):
        roots = self.double_doors("iron")
        self.sdk.strength[self.sdk.key(roots[1])] = 15
        self.server.apply_power(self.sdk.key(roots[1]), 15)
        self.held(name="minecraft:iron_pickaxe")
        self.break_now(roots[0])
        self.server.on_tick()
        self.assert_absent(roots[0])
        self.assert_open([roots[1]], 1, 1)
        self.sdk.strength.clear()
        self.server.apply_power(self.sdk.key(roots[1]), 0)
        self.assert_open([roots[1]], 0, 0)

    def test_pending_external_cleanup_does_not_capture_the_existing_partner(self):
        roots = self.double_doors()
        self.sdk.fail_clear = common.add(roots[0], (0, 1, 0))
        self.sdk.SetBlockNew(roots[0], {"name": "minecraft:air", "aux": 0}, 0, 0, True)
        self.assertTrue(self.server.removals)
        original = self.sdk.GetBlockNew(roots[1], 0)
        self.sdk.fail_clear = None
        self.server.on_tick()
        self.assert_absent(roots[0])
        self.assertEqual(self.sdk.GetBlockNew(roots[1], 0), original)
        self.assertEqual([entry[0]["count"] for entry in self.server.drops], [1])

    def test_break_is_dimension_local_and_preserves_both_other_world_leaves(self):
        roots = self.double_doors(dim=2)
        self.double_doors(dim=0)
        self.break_now(roots[1], dim=2)
        self.assert_absent(roots[1], dim=2)
        self.assert_open([roots[0]], 0, dim=2)
        self.assert_open(roots, 0, dim=0)
        self.assertEqual(self.server.drops[0][1], 2)


class IndividualRemovalReleaseTests(unittest.TestCase):
    """Frozen 1.2.11 audit: the working tree is audited by test_redstone_release."""

    @classmethod
    def setUpClass(cls):
        cls.previous = archived_pack(ROOT, "1.2.10")
        cls.current = archived_pack(ROOT, "1.2.11")

    def test_only_server_client_markers_and_manifests_change_no_resources(self):
        allowed = {"behavior_pack": {"manifest.json", "glassDoorsScripts/server.py", "glassDoorsScripts/client.py"},
                   "resource_pack": {"manifest.json"}}
        for key, files in self.previous.items():
            current = self.current[key]
            self.assertEqual(set(current), set(files))
            self.assertEqual({path for path in files if current[path] != files[path]}, allowed[key])

    def test_manifests_only_bump_versions_and_client_only_changes_marker(self):
        for key, files in self.previous.items():
            expected = json.loads(files["manifest.json"])
            for entry in [expected["header"]] + expected["modules"] + expected.get("dependencies", []):
                self.assertEqual(entry["version"], [1, 2, 10])
                entry["version"] = [1, 2, 11]
            self.assertEqual(json.loads(self.current[key]["manifest.json"]), expected)
        path = "glassDoorsScripts/client.py"
        expected = self.previous["behavior_pack"][path].decode("utf8").replace("loaded 1.2.10:", "loaded 1.2.11:")
        self.assertEqual(self.current["behavior_pack"][path].decode("utf8"), expected)

    def test_server_methods_other_than_removal_and_startup_are_byte_identical(self):
        path = "glassDoorsScripts/server.py"
        previous = self.previous["behavior_pack"][path].decode("utf8")
        current = self.current["behavior_pack"][path].decode("utf8")

        def methods(source):
            sections = source.split("\n    def ")
            return sections[0], {section.split("(", 1)[0]: section for section in sections[1:]}

        old_header, old = methods(previous)
        new_header, new = methods(current)
        self.assertEqual(old_header, new_header)
        self.assertEqual(set(old), set(new))
        changed = {name for name in old if old[name] != new[name]}
        self.assertEqual(changed, {"__init__", "on_try_break", "queue_removal", "remove_pair", "on_tick"})


if __name__ == "__main__":
    unittest.main()
