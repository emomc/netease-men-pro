"""Old-world interaction repair, individual removal and delayed event contracts."""

import contextlib
import io
import unittest

import test_doors as harness
from test_doors import common


class GroupRegressionTests(unittest.TestCase):
    setUp = harness.DoorTests.setUp
    held = harness.DoorTests.held
    data = harness.DoorTests.data
    put_door = harness.DoorTests.put_door
    place_door = harness.DoorTests.place_door
    double_doors = harness.DoorTests.double_doors
    assert_open = harness.DoorTests.assert_open
    break_at = harness.DoorTests.break_at

    def repair(self, root):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.server.repair_group(self.server.pair(root, 0), 0)

    def removal_event(self, pos):
        block = self.sdk.GetBlockNew(pos, 0)
        return dict(zip(("x", "y", "z"), pos), fullName=block["name"],
                    auxValue=block["aux"], auxData=block["aux"], dimensionId=0, playerId="p")

    def assert_absent(self, roots):
        for root in roots:
            for pos in (root, common.add(root, (0, 1, 0))):
                self.assertEqual(self.server.name(pos, 0), "minecraft:air", pos)

    def leaf_snapshot(self, root):
        return [(self.sdk.GetBlockNew(pos, 0), self.data(pos))
                for pos in (root, common.add(root, (0, 1, 0)))]

    def legacy(self, facing=0, opposite=False, upper_mismatch=False):
        first = self.put_door((0, 1, 0), facing=facing, hinge=0, opened=0)
        second = common.add(first, common.LEFT[facing])
        self.put_door(second, facing=(facing + 2) % 4 if opposite else facing, hinge=1, opened=1)
        if upper_mismatch:
            for root in (first, second):
                pos = common.add(root, (0, 1, 0))
                data = self.data(pos)
                data.update({common.FACING: (data[common.FACING] + 2) % 4,
                             common.HINGE: 1 - data[common.HINGE]})
                self.sdk.SetBlockStates(pos, data, 0)
        return first, second

    def test_legacy_reversed_hinges_and_opposite_upper_states_repair_before_one_toggle(self):
        for facing in range(4):
            for opposite in (False, True):
                for upper_mismatch in (False, True):
                    for clicked in (0, 1):
                        with self.subTest(facing=facing, opposite=opposite,
                                          upper=upper_mismatch, clicked=clicked):
                            self.setUp()
                            roots = self.legacy(facing, opposite, upper_mismatch)
                            with contextlib.redirect_stdout(io.StringIO()):
                                self.server.use_custom("p", roots[clicked], 0, gesture=True)
                            self.assert_open(roots, 1 - clicked)
                            self.assertEqual(len(self.server.sounds), 1)
                            pair = self.server.pair(roots[clicked], 0)
                            self.assertEqual(self.server.double_partner(pair, 0)[1], roots[1 - clicked])
                            self.server.use_custom("p", roots[1 - clicked], 0, gesture=True)
                            self.assert_open(roots, clicked)
                            self.assertEqual(len(self.server.sounds), 2)

    def test_neighbor_refresh_normalizes_legacy_open_states_without_double_toggle(self):
        roots = self.legacy()
        self.server.pending_neighbors.add(self.sdk.key(roots[1]))
        with contextlib.redirect_stdout(io.StringIO()):
            self.server.on_tick()
        self.assert_open(roots, 0, 0)
        self.assertEqual(len(self.server.sounds), 1)
        for _ in range(20):
            for root in roots:
                self.server.pending_neighbors.add(self.sdk.key(root))
            self.server.on_tick()
        self.assert_open(roots, 0, 0)
        self.assertEqual(len(self.server.sounds), 1)

    def test_new_leaf_normalizes_existing_upper_facing_and_open_state(self):
        first = self.put_door((0, 1, 0), opened=1)
        top = common.add(first, (0, 1, 0))
        data = self.data(top)
        data.update({common.FACING: 2, common.OPEN: 0, common.HINGE: 1})
        self.sdk.SetBlockStates(top, data, 0)
        self.place_door((1, 1, 0))
        self.assert_open([first, (1, 1, 0)], 1)
        self.assertEqual(self.server.double_partner(self.server.pair(first, 0), 0)[1], (1, 1, 0))

    def test_repair_write_failure_prevents_partial_toggle(self):
        for failure in ("before", "after"):
            self.setUp()
            roots = self.legacy()
            snapshot = dict(self.sdk.world)
            setattr(self.sdk, "fail_pos" if failure == "before" else "fail_after_write", (1, 2, 0))
            self.server.use_custom("p", roots[0], 0, gesture=True)
            self.assertEqual(self.sdk.world, snapshot)
            self.assertFalse(self.server.drops)
            self.assertFalse(self.server.sounds)
            self.assertFalse(self.server.busy)

    def test_three_unpaired_leaves_are_not_guessed_as_a_double(self):
        roots = [(x, 1, 0) for x in range(3)]
        for root in roots:
            self.put_door(root, hinge=0)
        for root in roots:
            self.assertEqual(len(self.repair(root)), 1)
        self.break_at(roots[1])
        self.assert_absent([roots[1]])
        self.assert_open([roots[0], roots[2]], 0)
        self.assertEqual(self.server.drops[0][0]["count"], 1)

    def test_unrelated_third_leaf_does_not_change_clicked_leaf_removal(self):
        roots = self.double_doors()
        third = self.put_door((2, 1, 0), hinge=0)
        self.assertEqual(len(self.repair(third)), 1)
        self.break_at(roots[1])
        self.assert_absent([roots[1]])
        self.assert_open([roots[0], third], 0)
        self.assertEqual(self.server.drops[0][0]["count"], 1)

    def test_legacy_break_removes_only_clicked_leaf_without_repairing_partner(self):
        for facing in range(4):
            for clicked in (0, 1):
                self.setUp()
                roots = self.legacy(facing, opposite=True, upper_mismatch=True)
                survivor = self.leaf_snapshot(roots[1 - clicked])
                args = self.removal_event(common.add(roots[clicked], (0, 1, 0)))
                with contextlib.redirect_stdout(io.StringIO()):
                    self.server.on_try_break(args)
                self.assertTrue(args["cancel"])
                self.assert_absent([roots[clicked]])
                self.assertEqual(self.leaf_snapshot(roots[1 - clicked]), survivor)
                self.assertEqual(len(self.server.drops), 1)
                self.assertEqual(self.server.drops[0][0]["count"], 1)
                self.assertEqual(self.server.tick, 0)

    def test_external_removal_cleans_only_clicked_valid_or_legacy_leaf_synchronously(self):
        for legacy in (False, True):
            for clicked in (0, 1):
                for upper in (0, 1):
                    self.setUp()
                    roots = self.legacy() if legacy else self.double_doors()
                    survivor = self.leaf_snapshot(roots[1 - clicked])
                    pos = common.add(roots[clicked], (0, upper, 0))
                    self.sdk.SetBlockNew(pos, {"name": "minecraft:air", "aux": 0}, 0, 0, True)
                    self.assert_absent([roots[clicked]])
                    self.assertEqual(self.leaf_snapshot(roots[1 - clicked]), survivor)
                    self.assertEqual(len(self.server.drops), 1)
                    self.assertEqual(self.server.drops[0][0]["count"], 1)
                    self.assertEqual(self.server.tick, 0)

    def test_delayed_duplicate_remove_and_destroy_events_do_not_drop_again(self):
        roots = self.double_doors()
        events = [self.removal_event(common.add(root, (0, upper, 0)))
                  for root in roots for upper in (0, 1)]
        self.break_at(roots[0])
        for delay in (1, 5, 60, 200):
            self.server.tick += delay
            for event in reversed(events):
                self.server.on_remove(event)
                self.server.on_destroy(event)
            self.server.on_tick()
            self.assert_absent([roots[0]])
            self.assert_open([roots[1]], 0)
            self.assertEqual(len(self.server.drops), 1)
        self.assertFalse(self.server.removals)

    def test_rapid_break_replace_delayed_old_events_and_break_again(self):
        roots = self.double_doors()
        events = [self.removal_event(common.add(root, (0, upper, 0)))
                  for root in roots for upper in (0, 1)]
        self.break_at(roots[0])
        self.place_door(roots[0])
        for event in events:
            self.server.on_remove(event)
            self.server.on_destroy(event)
        self.server.on_tick()
        self.assert_open(roots, 0)
        self.assertEqual(len(self.server.drops), 1)
        self.break_at(roots[1])
        self.assert_absent([roots[1]])
        self.assert_open([roots[0]], 0)
        self.assertEqual([entry[0]["count"] for entry in self.server.drops], [1, 1])

    def test_failed_external_clear_does_not_resurrect_removed_half_and_retries(self):
        roots = self.double_doors()
        self.sdk.fail_clear = (0, 2, 0)
        self.sdk.SetBlockNew(roots[0], {"name": "minecraft:air", "aux": 0}, 0, 0, True)
        self.assertEqual(self.server.name(roots[0], 0), "minecraft:air")
        for pos in ((0, 2, 0), (1, 1, 0), (1, 2, 0)):
            self.assertEqual(self.server.name(pos, 0), common.NS + "oak_glassdoor_block")
        self.assertFalse(self.server.drops)
        self.assertTrue(self.server.removals)
        self.sdk.fail_clear = None
        self.server.on_tick()
        self.assert_absent([roots[0]])
        self.assert_open([roots[1]], 0)
        self.assertEqual(len(self.server.drops), 1)
        self.assertEqual(self.server.drops[0][0]["count"], 1)

    def test_replacing_with_another_door_type_ignores_the_old_type_removal_events(self):
        roots = self.double_doors()
        events = [self.removal_event(common.add(root, (0, upper, 0)))
                  for root in roots for upper in (0, 1)]
        self.break_at(roots[0])
        self.place_door(roots[0], material="birch")
        self.server.tick += 100
        for event in events:
            self.server.on_remove(event)
            self.server.on_destroy(event)
        self.server.on_tick()
        self.assert_open(roots, 0)
        self.assertEqual(len(self.server.drops), 1)
        self.break_at(roots[0])
        self.assert_absent([roots[0]])
        self.assert_open([roots[1]], 0)
        self.assertEqual([entry[0]["newItemName"] for entry in self.server.drops],
                         [common.NS + "oak_glassdoor", common.NS + "birch_glassdoor"])
        self.assertEqual([entry[0]["count"] for entry in self.server.drops], [1, 1])

    def test_removing_one_support_removes_only_its_leaf_once(self):
        roots = self.double_doors()
        self.sdk.put((0, 0, 0), "minecraft:air")
        self.server.pending_neighbors.update(self.sdk.key(root) for root in roots)
        self.server.on_tick()
        self.assert_absent([roots[0]])
        self.assert_open([roots[1]], 0)
        self.assertEqual(len(self.server.drops), 1)
        self.assertEqual(self.server.drops[0][0]["count"], 1)

    def test_conversion_at_a_previously_removed_position_can_drop_again(self):
        for trap in (False, True):
            self.setUp()
            root = (0, 1, 0)
            if trap:
                name = common.NS + "oak_glasstrapdoor"
                self.sdk.put(root, name, common.defaults(True))
            else:
                self.put_door(root)
            self.break_at(root)
            self.held(name="minecraft:glass_pane")
            if trap:
                self.sdk.put(root, "minecraft:trapdoor", {"direction": 0, "open_bit": False})
            else:
                self.sdk.put(root, "minecraft:wooden_door", {"upper_block_bit": False, "direction": 1})
                self.sdk.put((0, 2, 0), "minecraft:wooden_door",
                             {"upper_block_bit": True, "door_hinge_bit": False})
            self.server.handle_block_use(dict(x=0, y=1, z=0, playerId="p", dimensionId=0))
            self.break_at(root)
            self.assertEqual([entry[0]["count"] for entry in self.server.drops], [1, 1])

    def test_double_drop_rules_remain_creative_tool_and_tile_drop_aware(self):
        for material, held, creative, tiles, count in (
                ("oak", "minecraft:stick", False, True, 1),
                ("oak", "minecraft:stick", True, True, 0),
                ("oak", "minecraft:stick", False, False, 0),
                ("iron", "minecraft:stick", False, True, 0),
                ("iron", "minecraft:iron_pickaxe", False, True, 1)):
            self.setUp()
            roots = self.double_doors(material)
            self.held(name=held)
            self.sdk.modes["p"] = int(creative)
            self.sdk.tile_drops = tiles
            self.break_at(roots[1])
            self.assert_absent([roots[1]])
            self.assert_open([roots[0]], 0)
            self.assertEqual(len(self.server.drops), count)
            if count:
                self.assertEqual(self.server.drops[0][0]["count"], 1)

    def test_garage_removal_keeps_other_panels_and_does_not_retry_or_redrop(self):
        for info in common.DOORS.values():
            if info.get("kind") != "garage":
                continue
            self.setUp()
            for pos in ((0, 1, 0), (0, 2, 0), (1, 1, 0)):
                self.sdk.put(pos, info["block"], {common.FACING: 0, common.OPEN: 0,
                             common.POWERED: 0, common.PART: 2})
            event = self.removal_event((0, 1, 0))
            self.held(name="minecraft:iron_pickaxe")
            self.break_at((0, 1, 0))
            for _ in range(100):
                self.server.on_remove(event)
                self.server.on_destroy(event)
                self.server.on_tick()
            self.assertEqual(len(self.server.drops), 1)
            self.assertEqual(self.server.drops[0][0]["count"], 1)
            self.assertFalse(self.server.removals)
            for pos in ((0, 2, 0), (1, 1, 0)):
                self.assertEqual(self.server.name(pos, 0), info["block"])


if __name__ == "__main__":
    unittest.main()
