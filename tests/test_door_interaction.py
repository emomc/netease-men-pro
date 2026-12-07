"""Client prediction cancellation and placement/use boundary regressions."""

import contextlib
import importlib
import io
import sys
import types
import unittest
from unittest.mock import patch

import test_doors as harness
from test_doors import common


class ClientSystem(harness.System):
    def __init__(self, namespace, name):
        super().__init__(namespace, name)
        self.sent = []
        self.deliver = None

    def NotifyToServer(self, event, args):
        self.sent.append((event, dict(args)))
        if self.deliver:
            self.deliver(dict(args, __id__="p"))


client_api = types.ModuleType("mod.client.extraClientApi")
client_api.GetClientSystemCls = lambda: ClientSystem
client_api.GetLocalPlayerId = lambda: "p"
client_api.GetLevelId = lambda: "level"
client_api.GetEngineNamespace = lambda: "Minecraft"
client_api.GetEngineSystemName = lambda: "Engine"
sys.modules["mod.client"] = types.ModuleType("mod.client")
sys.modules["mod.client.extraClientApi"] = client_api
DoorClient = importlib.import_module("glassDoorsScripts.client").GlassDoorsClient


class InteractionTests(unittest.TestCase):
    held = harness.DoorTests.held
    data = harness.DoorTests.data
    put_door = harness.DoorTests.put_door
    double_doors = harness.DoorTests.double_doors
    assert_open = harness.DoorTests.assert_open

    def setUp(self):
        harness.DoorTests.setUp(self)
        client_api.GetEngineCompFactory = lambda: self.sdk
        with contextlib.redirect_stdout(io.StringIO()):
            self.client = DoorClient("emoemcmenpro", "GlassDoorsClient")
        self.client.deliver = self.server.on_client_action

    def event(self, pos, face=1):
        return dict(zip(("x", "y", "z"), pos), playerId="p", entityId="p", face=face,
                    blockName=self.server.name(pos, 0), itemDict=self.sdk.inventory["p"],
                    clickX=0.75, clickY=0.75, clickZ=0.75)

    def test_client_item_cancel_still_places_once_via_server_request(self):
        args = self.event((0, 0, 0))
        self.client.on_item_use(args)
        self.assertTrue(args["ret"])
        self.assert_open([(0, 1, 0)], 0)
        self.assertEqual(self.sdk.inventory["p"]["count"], 7)
        self.client.on_item_use(dict(args))
        self.assert_open([(0, 1, 0)], 0)
        self.assertEqual(self.sdk.inventory["p"]["count"], 7)
        self.assertFalse(self.server.sounds)

    def test_placement_callbacks_on_new_halves_do_not_toggle_and_next_click_works(self):
        self.client.on_item_use(self.event((0, 0, 0)))
        for i in range(18):
            self.server.on_tick()
            pos = (0, 1 + i % 2, 0)
            self.client.on_block_use(self.event(pos))
            self.client.on_item_use(self.event(pos))
        self.assert_open([(0, 1, 0)], 0)
        self.assertFalse(self.server.sounds)
        self.server.tick += 6
        for expected in (1, 0, 1):
            self.client.on_press({})
            self.client.on_block_use(self.event((0, 2, 0)))
            self.client.on_item_use(self.event((0, 1, 0)))
            self.assert_open([(0, 1, 0)], expected)
            self.server.tick += 6
        self.assertEqual(len(self.server.sounds), 3)

    def test_pair_placement_guards_existing_leaf_and_keeps_open_state(self):
        for opened in (0, 1):
            self.setUp()
            first = self.put_door((0, 1, 0), opened=opened)
            self.sdk.put((1, 0, 0))
            self.client.on_item_use(self.event((1, 0, 0)))
            for root in (first, (1, 1, 0)):
                self.client.on_block_use(self.event(root))
            self.assert_open([first, (1, 1, 0)], opened)
            self.assertFalse(self.server.sounds)
            self.server.tick += 6
            self.client.on_press({})
            self.client.on_block_use(self.event(first))
            self.assert_open([first, (1, 1, 0)], 1 - opened)
            self.assertEqual(len(self.server.sounds), 1)

    def test_client_block_event_without_face_opens_and_closes_all_four_halves_once(self):
        roots = self.double_doors()
        for index, opened in enumerate((1, 0, 1)):
            self.client.on_press({})
            for root in roots:
                for upper in (0, 1):
                    args = self.event(common.add(root, (0, upper, 0)))
                    del args["face"]
                    self.client.on_block_use(args)
                    self.assertTrue(args["cancel"])
            self.assert_open(roots, opened)
            self.assertEqual(len(self.server.sounds), index + 1)
            self.server.tick += 6
        self.assertEqual(self.sdk.inventory["p"]["count"], 8)

    def test_sneaking_placement_is_routed_through_item_event_with_face(self):
        self.put_door((0, 1, 0))
        self.sdk.put((1, 0, 0))
        self.sdk.sneaking = True
        args = self.event((0, 1, 0), face=5)
        self.client.on_block_use(args)
        self.assertNotIn("cancel", args)
        self.assertFalse(self.client.sent)
        self.client.on_item_use(args)
        self.assertTrue(args["ret"])
        self.assert_open([(0, 1, 0), (1, 1, 0)], 0)
        self.assertEqual(self.sdk.inventory["p"]["count"], 7)

    def test_garage_building_is_not_intercepted_as_use(self):
        info = common.DOORS["garage_white_door"]
        self.held(name=info["item"])
        self.client.on_item_use(self.event((0, 0, 0)))
        self.client.sent.clear()
        args = self.event((0, 1, 0))
        self.client.on_press({})
        self.client.on_block_use(args)
        self.assertNotIn("cancel", args)
        self.assertFalse(self.client.sent)
        self.client.on_item_use(args)
        for pos in ((0, 1, 0), (0, 2, 0)):
            self.assertEqual(self.data(pos)[common.OPEN], 0)
        self.assertEqual(self.sdk.inventory["p"]["count"], 6)
        self.assertFalse(self.server.sounds)

    def test_normal_vanilla_interaction_and_ordinary_items_remain_native(self):
        for held in ("minecraft:stone", "minecraft:air"):
            self.held(name=held)
            args = self.event((0, 0, 0))
            self.client.on_item_use(args)
            self.client.on_block_use(args)
            self.assertNotIn("ret", args)
            self.assertNotIn("cancel", args)
        self.assertFalse(self.client.sent)

    def test_glass_pane_conversion_is_forwarded_without_native_door_toggle(self):
        self.held(name="minecraft:glass_pane")
        self.sdk.put((0, 1, 0), "minecraft:wooden_door",
                     {"upper_block_bit": False, "open_bit": False, "direction": 1})
        self.sdk.put((0, 2, 0), "minecraft:wooden_door",
                     {"upper_block_bit": True, "door_hinge_bit": True})
        args = self.event((0, 2, 0))
        self.client.on_block_use(args)
        self.assertTrue(args["cancel"])
        self.assert_open([(0, 1, 0)], 0)
        self.assertEqual(self.sdk.inventory["p"]["count"], 7)
        self.assertFalse(self.server.sounds)

    def test_server_rejects_stale_block_item_far_and_malformed_requests(self):
        root = self.put_door((0, 1, 0))
        valid = dict(self.event(root), action="block", __id__="p",
                     itemName=common.item_name(self.sdk.inventory["p"]),
                     session="test", sequence=1)
        for changes in ({"blockName": "minecraft:air"}, {"itemName": "minecraft:diamond"},
                        {"x": 900}, {"x": "bad"}, {"x": 0.25}, {"playerId": "unknown"},
                        {"__id__": None}, {"__id__": "other"},
                        {"face": 9}, {"clickX": float("nan")}, {"action": "invalid"},
                        {"session": None}, {"session": ""}, {"session": "x" * 65},
                        {"sequence": None}, {"sequence": 0}, {"sequence": -1},
                        {"sequence": True}, {"sequence": "1"}, {"sequence": 1.5}):
            self.server.on_client_action(dict(valid, **changes))
            self.assert_open([root], 0)
        self.assertFalse(self.server.sounds)
        self.server.on_client_action(valid)
        self.assert_open([root], 1)

    def test_server_dimension_is_used_instead_of_client_claim(self):
        root = self.put_door((0, 1, 0), dim=2)
        self.sdk.GetEntityDimensionId = lambda: 2
        self.server.on_client_action(dict(self.event(root), action="block", __id__="p",
                                         blockName=self.server.name(root, 2),
                                         dimensionId=0, itemName=common.item_name(self.sdk.inventory["p"]),
                                         session="dimension", sequence=1))
        self.assert_open([root], 1, dim=2)
        self.assertEqual(self.server.name(root, 0), "minecraft:air")

    def test_sender_cannot_claim_another_connected_player(self):
        root = self.put_door((0, 1, 0))
        with patch.object(harness.api, "GetPlayerList", return_value=["p", "other"]):
            self.server.on_client_action(dict(self.event(root), action="block", __id__="other",
                                             itemName=common.item_name(self.sdk.inventory["p"]),
                                             session="spoof", sequence=1))
        self.assert_open([root], 0)
        self.assertFalse(self.server.sounds)

    def test_all_560_types_cancel_prediction_and_roundtrip_with_empty_or_ordinary_hand(self):
        for info in common.ITEMS.values():
            for held in (None, "minecraft:stone"):
                with self.subTest(item=info["item"], held=held):
                    self.setUp()
                    self.held(name=info["item"])
                    args = self.event((0, 0, 0))
                    self.client.on_item_use(args)
                    self.assertTrue(args["ret"])
                    self.assertEqual(self.server.name((0, 1, 0), 0), info["block"])
                    self.assertEqual(self.sdk.inventory["p"]["count"], 7)
                    self.assertFalse(self.server.sounds)
                    self.sdk.inventory["p"] = None if held is None else {"newItemName": held, "count": 4}
                    manual = info.get("manual", info["material"] != "iron")
                    for index, opened in enumerate((1, 0, 1)):
                        self.server.tick += 6
                        self.client.on_press({})
                        args = self.event((0, 1, 0))
                        args.pop("face")
                        self.client.on_block_use(args)
                        self.assertTrue(args["cancel"])
                        self.assertEqual(self.data()[common.OPEN], opened if manual else 0)
                        self.assertEqual(len(self.server.sounds), index + 1 if manual else 0)
                    self.assertEqual(self.sdk.inventory["p"],
                                     None if held is None else {"newItemName": held, "count": 4})

    def test_native_and_forwarded_callbacks_have_one_authority_even_when_delayed(self):
        for native_first in (False, True):
            for delay in (0, 1, 6, 20, 100):
                with self.subTest(native_first=native_first, delay=delay):
                    self.setUp()
                    roots = self.double_doors()
                    args = self.event(roots[0])
                    callbacks = [(self.client.on_block_use, args), (self.server.on_block_use, dict(args))]
                    if native_first:
                        callbacks.reverse()
                    for callback, event in callbacks:
                        callback(event)
                        self.server.tick += delay
                    self.server.on_item_use(dict(args))
                    self.assert_open(roots, 1)
                    self.assertEqual(len(self.server.sounds), 1)

    def test_fresh_gestures_can_close_immediately_without_waiting_for_debounce(self):
        self.client.on_press({})
        self.client.on_item_use(self.event((0, 0, 0)))
        for opened in (1, 0, 1, 0):
            self.client.on_press({})
            self.client.on_block_use(self.event((0, 1, 0)))
            self.assert_open([(0, 1, 0)], opened)
        self.assertEqual(len(self.server.sounds), 4)
        self.assertEqual(self.sdk.inventory["p"]["count"], 7)
        self.assertEqual(self.server.tick, 0)

    def test_held_gesture_across_faces_halves_and_items_never_resubmits(self):
        roots = self.double_doors()
        self.client.on_press({})
        self.client.on_block_use(self.event(roots[0]))
        for tick in range(200):
            self.server.on_tick()
            pos = common.add(roots[tick % 2], (0, (tick // 2) % 2, 0))
            self.client.on_block_use(self.event(pos))
            self.client.on_item_use(self.event(pos))
            self.server.on_block_use(self.event(pos))
            self.server.on_item_use(self.event(pos))
        self.assertEqual(len(self.client.sent), 1)
        self.assert_open(roots, 1)
        self.client.on_press({})
        self.client.on_block_use(self.event(roots[1]))
        self.assert_open(roots, 0)
        self.assertEqual(len(self.client.sent), 2)

    def test_replayed_request_remains_ignored_after_long_delay_and_newer_request(self):
        root = self.put_door((0, 1, 0))
        self.client.on_press({})
        self.client.on_block_use(self.event(root))
        old = dict(self.client.sent[-1][1], __id__="p")
        self.server.tick += 200
        self.server.on_client_action(old)
        self.assert_open([root], 1)
        self.client.on_press({})
        self.client.on_block_use(self.event(root))
        self.assert_open([root], 0)
        self.server.tick += 200
        self.server.on_client_action(old)
        self.assert_open([root], 0)
        self.assertEqual(len(self.server.sounds), 2)

    def test_real_item_and_block_callbacks_use_one_gesture_request_in_either_order(self):
        for item_first in (False, True):
            self.setUp()
            roots = self.double_doors()
            callbacks = [self.client.on_block_use, self.client.on_item_use]
            if item_first:
                callbacks.reverse()
            for opened in (1, 0):
                self.client.on_press({})
                for callback in callbacks:
                    callback(self.event(roots[0]))
                self.assert_open(roots, opened)
            self.assertEqual(len(self.client.sent), 2)

    def test_custom_held_item_callback_alone_can_open_and_close_a_double(self):
        roots = self.double_doors()
        for opened in (1, 0, 1, 0):
            self.client.on_press({})
            args = self.event(roots[1])
            self.client.on_item_use(args)
            self.assertTrue(args["ret"])
            self.assert_open(roots, opened)
        self.assertEqual(len(self.client.sent), 4)
        self.assertEqual(len(self.server.sounds), 4)
        self.assertEqual(self.sdk.inventory["p"]["count"], 8)

    def test_all_247_double_types_pair_toggle_and_break_through_client_server_events(self):
        count = 0
        for info in common.ITEMS.values():
            if info["trap"] or info.get("kind") == "garage":
                continue
            count += 1
            for facing in range(4):
                for side in (-1, 1):
                    with self.subTest(item=info["item"], facing=facing, side=side):
                        self.setUp()
                        self.held(name=info["item"])
                        self.sdk.yaw = facing * 90
                        roots = [(0, 1, 0), tuple(side * v for v in common.LEFT[facing])]
                        roots[1] = common.add(roots[1], (0, 1, 0))
                        for root in roots:
                            support = common.add(root, (0, -1, 0))
                            self.sdk.put(support)
                            self.client.on_press({})
                            self.client.on_item_use(self.event(support))
                            # Repeat native packets and callbacks on freshly placed leaves.
                            self.server.on_item_use(self.event(support))
                            self.client.on_block_use(self.event(root))
                            self.server.on_block_use(self.event(root))
                        self.assert_open(roots, 0)
                        expected_hinge = int(side == 1)
                        self.assertEqual(self.data(roots[0])[common.HINGE], expected_hinge)
                        self.assertEqual(self.data(roots[1])[common.HINGE], 1 - expected_hinge)
                        self.assertEqual(self.sdk.inventory["p"]["count"], 6)
                        self.assertFalse(self.server.sounds)
                        manual = info.get("manual", info["material"] != "iron")
                        for leaf, opened in ((0, 1), (1, 0)):
                            self.client.on_press({})
                            args = self.event(common.add(roots[leaf], (0, 1, 0)))
                            self.client.on_item_use(args)
                            self.client.on_block_use(args)
                            self.assert_open(roots, opened if manual else 0)
                        self.held(name="minecraft:iron_pickaxe")
                        pos = common.add(roots[1], (0, 1, 0))
                        old = self.sdk.GetBlockNew(pos, 0)
                        args = dict(zip(("x", "y", "z"), pos), fullName=old["name"],
                                    auxData=old["aux"], dimensionId=0, playerId="p")
                        self.server.on_try_break(args)
                        self.assertTrue(args["cancel"])
                        for part in (roots[1], common.add(roots[1], (0, 1, 0))):
                            self.assertEqual(self.server.name(part, 0), "minecraft:air")
                        self.assert_open([roots[0]], 0)
                        self.assertEqual(len(self.server.drops), 1)
                        self.assertEqual(self.server.drops[0][0]["newItemName"], info["item"])
                        self.assertEqual(self.server.drops[0][0]["count"], 1)
                        self.server.on_try_break(dict(zip(("x", "y", "z"), roots[0]),
                                                      fullName=info["block"], dimensionId=0, playerId="p"))
                        for root in roots:
                            for part in (root, common.add(root, (0, 1, 0))):
                                self.assertEqual(self.server.name(part, 0), "minecraft:air")
                        self.assertEqual([entry[0]["count"] for entry in self.server.drops], [1, 1])
                        self.assertEqual(self.server.tick, 0)
        self.assertEqual(count, 247)

    def test_delayed_water_click_is_not_reinterpreted_as_a_new_door_use(self):
        self.sdk.put((0, 1, 0), "minecraft:water")
        self.held(trap=True)
        self.client.deliver = None
        self.client.on_item_use(self.event((0, 1, 0)))
        message = self.client.sent[-1][1]
        self.server.on_client_action(dict(message, __id__="p"))
        self.server.tick += 10
        self.server.on_client_action(dict(message, __id__="p"))
        self.assertEqual(self.data()[common.OPEN], 0)
        self.assertEqual(self.sdk.inventory["p"]["count"], 7)
        self.assertFalse(self.server.sounds)

    def test_post_placement_guard_does_not_block_redstone_or_other_players(self):
        self.client.on_item_use(self.event((0, 0, 0)))
        self.server.apply_power(self.sdk.key((0, 1, 0)), 15)
        self.client.on_block_use(self.event((0, 1, 0)))
        self.assert_open([(0, 1, 0)], 1, 1)
        self.assertEqual(len(self.server.sounds), 1)
        self.server.use_custom("other", (0, 1, 0), 0)
        self.assert_open([(0, 1, 0)], 0, 1)

    def test_all_client_and_server_listeners_are_removed(self):
        self.assertIn("DoorAction", self.server.registered_events)
        self.assertIn("ClientBlockUseEvent", self.client.registered_events)
        self.assertIn("ClientItemUseOnEvent", self.client.registered_events)
        self.client.Destroy()
        self.server.Destroy()
        self.assertFalse(self.client.registered_events)
        self.assertFalse(self.server.registered_events)


if __name__ == "__main__":
    unittest.main()
