"""Behavior contracts with a synchronous NetEase SDK double."""

import copy
import contextlib
import importlib
import io
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "behavior_pack"))


class System:
    def __init__(self, namespace, name):
        self.registered_events, self.sounds, self.drops = [], [], []

    def ListenForEvent(self, ns, system, event, owner, callback):
        self.registered_events.append(event)

    def UnListenForEvent(self, ns, system, event, owner, callback):
        self.registered_events.remove(event)

    def BroadcastToAllClient(self, event, args):
        self.sounds.append(args)

    def CreateEngineItemEntity(self, item, dim, pos):
        self.drops.append((item, dim, pos))
        return "drop"


class SDK:
    def __init__(self):
        self.world, self.liquids, self.strength = {}, {}, {}
        self.aux_states, self.next_aux = {0: {}}, 1
        self.inventory = {"p": {"newItemName": "emoemcmenpro:oak_glassdoor", "count": 8, "newAuxValue": 0}}
        self.modes, self.yaw = {"p": 0}, 0
        self.sneaking, self.tile_drops = False, True
        self.fail_pos, self.fail_consume = None, False
        self.fail_after_write = None
        self.fail_clear = None
        self.system, self.whitelist, self.writes = None, set(), []

    def key(self, pos, dim=0):
        return (dim,) + tuple(pos)

    def put(self, pos, name="minecraft:stone", states=None, dim=0):
        aux = self.GetBlockAuxValueFromStates(name, states or {})
        self.world[self.key(pos, dim)] = {"name": name, "aux": aux}

    def GetBlockNew(self, pos, dim):
        return dict(self.world.get(self.key(pos, dim), {"name": "minecraft:air", "aux": 0}))

    def SetBlockNew(self, pos, block, old, dim, legacy, updateNeighbors=True):
        if tuple(pos) == self.fail_clear and block["name"] == "minecraft:air":
            return False
        if tuple(pos) == self.fail_pos and block["name"].startswith("emoemcmenpro:"):
            return False
        previous = self.GetBlockNew(pos, dim)
        if previous == block:
            return False
        self.world[self.key(pos, dim)] = dict(block)
        self.liquids.pop(self.key(pos, dim), None)
        self.writes.append((tuple(pos), dict(block), updateNeighbors))
        if self.system and previous["name"].startswith("emoemcmenpro:"):
            self.system.on_remove(dict(zip(("x", "y", "z"), pos), fullName=previous["name"],
                                       auxValue=previous["aux"], dimension=dim))
        return True

    def GetBlockStates(self, pos, dim):
        return dict(self.aux_states[self.GetBlockNew(pos, dim)["aux"]])

    def GetBlockAuxValueFromStates(self, name, data):
        for aux, states in self.aux_states.items():
            if states == data:
                return aux
        aux = self.next_aux
        self.next_aux += 1
        self.aux_states[aux] = dict(data)
        return aux

    def GetBlockStatesFromAuxValue(self, name, aux):
        return dict(self.aux_states.get(aux, {}))

    def SetBlockStates(self, pos, data, dim):
        key = self.key(pos, dim)
        current = self.GetBlockNew(pos, dim)
        if tuple(pos) == self.fail_pos:
            return False
        aux = self.GetBlockAuxValueFromStates(current["name"], data)
        self.world[key] = {"name": current["name"], "aux": aux}
        if tuple(pos) == self.fail_after_write:
            self.fail_after_write = None
            return False
        return True

    def GetLiquidBlock(self, pos, dim):
        if self.GetBlockNew(pos, dim)["name"] in ("minecraft:water", "minecraft:flowing_water"):
            return self.GetBlockNew(pos, dim)
        return self.liquids.get(self.key(pos, dim))

    def SetLiquidBlock(self, pos, block, dim):
        self.liquids[self.key(pos, dim)] = dict(block)
        return True

    def GetBlockBasicInfo(self, name):
        return {"solid": name not in ("minecraft:torch", "minecraft:redstone_wire", "minecraft:air")}

    def GetPlayerGameType(self, player):
        return self.modes.get(player, 0)

    def GetGameRulesInfoServer(self):
        return {"option_info": {"tile_drops": self.tile_drops}}

    def GetPlayerItem(self, pos, slot, userdata):
        return copy.deepcopy(self.inventory["p"])

    def SpawnItemToPlayerCarried(self, item, player):
        if self.fail_consume:
            return False
        self.inventory[player] = dict(item)
        return True

    def GetItemBasicInfo(self, name):
        return {"itemType": "pickaxe" if name and name.endswith("_pickaxe") else "", "itemTierLevel": 0}

    def GetRot(self):
        return 0, self.yaw

    def GetPos(self):
        return (0, 2, 0)

    def GetEntityDimensionId(self):
        return 0

    def GetCarriedItem(self):
        return copy.deepcopy(self.inventory["p"])

    def GetStrength(self, pos, dim):
        return self.strength.get(self.key(pos, dim), 0)

    def isSneaking(self):
        return self.sneaking

    def AddBlockItemListenForUseEvent(self, name):
        self.whitelist.add(name)

    def __getattr__(self, name):
        if name.startswith("Create"):
            return lambda *args: self
        raise AttributeError(name)


api = types.ModuleType("mod.server.extraServerApi")
api.GetServerSystemCls = lambda: System
api.GetLevelId = lambda: "level"
api.GetEngineNamespace = lambda: "Minecraft"
api.GetEngineSystemName = lambda: "Engine"
api.GetMinecraftEnum = lambda: types.SimpleNamespace(ItemPosType=types.SimpleNamespace(CARRIED=1))
api.GetPlayerList = lambda: ["p"]
for name in ("mod", "mod.server"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["mod.server.extraServerApi"] = api
common = importlib.import_module("glassDoorsScripts.common")
DoorServer = importlib.import_module("glassDoorsScripts.server").GlassDoorsServer


class DoorTests(unittest.TestCase):
    def setUp(self):
        self.sdk = SDK()
        api.GetEngineCompFactory = lambda: self.sdk
        with contextlib.redirect_stdout(io.StringIO()):
            self.server = DoorServer("emoemcmenpro", "GlassDoorsServer")
        self.sdk.system = self.server
        self.sdk.put((0, 0, 0))

    def held(self, material="oak", trap=False, name=None):
        name = name or common.NS + material + ("_glasstrapdoor" if trap else "_glassdoor")
        self.sdk.inventory["p"] = {"newItemName": name, "newAuxValue": 0, "count": 8, "userData": {"note": 1}}
        return name

    def place(self, material="oak", trap=False, **kwargs):
        name = self.held(material, trap)
        args = dict(entityId="p", x=0, y=0, z=0, dimensionId=0, face=1,
                    clickX=0.75, clickY=0.75, clickZ=0.75, itemDict={"newItemName": name, "count": 8})
        args.update(kwargs)
        self.server.handle_item_use(args)
        return args

    def data(self, pos=(0, 1, 0), dim=0):
        return self.sdk.GetBlockStates(pos, dim)

    def break_at(self, pos, player="p"):
        old = self.sdk.GetBlockNew(pos, 0)
        args = dict(zip(("x", "y", "z"), pos), fullName=old["name"], auxData=old["aux"], dimensionId=0, playerId=player)
        self.server.on_try_break(args)
        if not args.get("cancel"):
            self.sdk.SetBlockNew(pos, {"name": "minecraft:air", "aux": 0}, 0, 0, True)
            self.server.on_destroy(args)
        self.server.on_tick()

    def put_door(self, root, material="oak", facing=0, hinge=0, opened=0, powered=0, dim=0):
        name = common.NS + material + "_glassdoor_block"
        data = common.defaults(False)
        data.update({common.FACING: facing, common.HINGE: hinge, common.OPEN: opened, common.POWERED: powered})
        self.sdk.put(common.add(root, (0, -1, 0)), dim=dim)
        self.sdk.put(root, name, data, dim)
        self.sdk.put(common.add(root, (0, 1, 0)), name, dict(data, **{common.UPPER: 1}), dim)
        return root

    def place_door(self, root, material="oak", facing=0, click=0.75, dim=0):
        support = common.add(root, (0, -1, 0))
        self.sdk.put(support, dim=dim)
        self.sdk.yaw = facing * 90
        name = self.held(material)
        args = dict(zip(("x", "y", "z"), support), entityId="p", dimensionId=dim, face=1,
                    clickX=click, clickY=0.75, clickZ=click, itemDict={"newItemName": name, "count": 8})
        self.server.handle_item_use(args)
        return args

    def double_doors(self, material="oak", facing=0, dim=0):
        first = self.put_door((0, 1, 0), material, facing, 1, dim=dim)
        second = self.put_door(common.add(first, common.LEFT[facing]), material, facing, 0, dim=dim)
        return first, second

    def assert_open(self, roots, opened, powered=None, dim=0):
        for root in roots:
            for pos in (root, common.add(root, (0, 1, 0))):
                data = self.data(pos, dim)
                self.assertEqual(data[common.OPEN], opened, pos)
                if powered is not None:
                    self.assertEqual(data[common.POWERED], powered, pos)

    def test_double_placement_uses_outer_hinges_in_all_orders_and_orientations(self):
        for material in common.MATERIALS:
            for facing in range(4):
                for side in (-1, 1):
                    for click in (0.25, 0.75):
                        with self.subTest(material=material, facing=facing, side=side, click=click):
                            self.setUp()
                            first = (0, 1, 0)
                            offset = tuple(side * v for v in common.LEFT[facing])
                            second = common.add(first, offset)
                            self.place_door(first, material, facing, click)
                            self.place_door(second, material, facing, 1 - click)
                            expected = 1 if side == 1 else 0
                            self.assertEqual(self.data(first)[common.HINGE], expected)
                            self.assertEqual(self.data(common.add(first, (0, 1, 0)))[common.HINGE], expected)
                            self.assertEqual(self.data(second)[common.HINGE], 1 - expected)
                            pair = self.server.pair(first, 0)
                            self.assertEqual(self.server.double_partner(pair, 0)[1], second)
                            self.assertEqual(self.sdk.inventory["p"]["count"], 7)

    def test_double_toggle_from_any_half_emits_one_sound(self):
        for facing in range(4):
            for leaf in (0, 1):
                for upper in (0, 1):
                    with self.subTest(facing=facing, leaf=leaf, upper=upper):
                        self.setUp()
                        roots = self.double_doors(facing=facing)
                        pos = common.add(roots[leaf], (0, upper, 0))
                        self.server.use_custom("p", pos, 0)
                        self.assert_open(roots, 1)
                        self.assertEqual(len(self.server.sounds), 1)
                        self.server.tick += 6
                        self.server.use_custom("p", roots[1 - leaf], 0)
                        self.assert_open(roots, 0)
                        self.assertEqual(len(self.server.sounds), 2)

    def test_double_held_use_across_leaves_and_event_types_is_deduped(self):
        roots = self.double_doors()
        self.server.use_custom("p", roots[0], 0)
        for i in range(20):
            self.server.on_tick()
            pos = common.add(roots[i % 2], (0, (i // 2) % 2, 0))
            args = dict(zip(("x", "y", "z"), pos), playerId="p", dimensionId=0)
            self.server.handle_block_use(args)
            self.server.handle_item_use(dict(args, entityId="p", itemDict=self.sdk.inventory["p"]))
        self.assert_open(roots, 1)
        self.assertEqual(len(self.server.sounds), 1)
        self.assertEqual(self.sdk.inventory["p"]["count"], 8)
        self.assertFalse(self.server.drops)

    def test_double_partner_rejects_unrelated_or_incomplete_doors(self):
        for mismatch in ("material", "facing", "hinge", "height", "missing_top", "top_facing", "trap", "vanilla"):
            with self.subTest(mismatch=mismatch):
                self.setUp()
                first, second = self.double_doors()
                if mismatch == "material":
                    self.put_door(second, material="birch")
                elif mismatch == "facing":
                    self.put_door(second, facing=1)
                elif mismatch == "hinge":
                    self.put_door(second, hinge=1)
                elif mismatch == "height":
                    self.sdk.put(second, "minecraft:air")
                    self.put_door(common.add(second, (0, 1, 0)))
                elif mismatch in ("missing_top", "top_facing"):
                    top = common.add(second, (0, 1, 0))
                    if mismatch == "missing_top":
                        self.sdk.put(top, "minecraft:air")
                    else:
                        data = self.data(top)
                        data[common.FACING] = 1
                        self.sdk.SetBlockStates(top, data, 0)
                elif mismatch == "trap":
                    self.sdk.put(second, common.NS + "oak_glasstrapdoor", common.defaults(True))
                else:
                    self.sdk.put(second, "minecraft:wooden_door", {"upper_block_bit": False})
                self.assertIsNone(self.server.double_partner(self.server.pair(first, 0), 0))
                self.server.use_custom("p", first, 0)
                self.assert_open([first], 1)

    def test_new_partner_matches_an_open_leaf(self):
        first = self.put_door((0, 1, 0), opened=1)
        second = common.add(first, (1, 0, 0))
        self.place_door(second)
        self.server.on_tick()
        self.assert_open([first, second], 1, 0)
        self.assertEqual(self.data(first)[common.HINGE], 1)

    def test_third_leaf_does_not_steal_or_chain_an_existing_pair(self):
        first, second = self.double_doors()
        third = common.add(second, (1, 0, 0))
        self.place_door(third)
        self.server.use_custom("p", first, 0)
        self.assert_open([first, second], 1)
        self.assert_open([third], 0)
        self.assertIsNone(self.server.double_partner(self.server.pair(third, 0), 0))

    def test_double_placement_failure_restores_existing_hinges(self):
        for failure in ("new_top", "old_top", "consume"):
            with self.subTest(failure=failure):
                self.setUp()
                first = self.put_door((0, 1, 0), hinge=0, opened=1)
                before = [self.data(first), self.data(common.add(first, (0, 1, 0)))]
                if failure == "new_top":
                    self.sdk.fail_pos = (1, 2, 0)
                elif failure == "old_top":
                    self.sdk.fail_pos = (0, 2, 0)
                else:
                    self.sdk.fail_consume = True
                self.place_door((1, 1, 0))
                self.server.on_tick()
                self.assertEqual(self.data(first), before[0])
                self.assertEqual(self.data((0, 2, 0)), before[1])
                self.assertEqual(self.server.name((1, 1, 0), 0), "minecraft:air")
                self.assertEqual(self.server.name((1, 2, 0), 0), "minecraft:air")
                self.assertEqual(self.sdk.inventory["p"]["count"], 8)
                self.assertFalse(self.server.drops)

    def test_double_toggle_failure_rolls_back_all_four_halves(self):
        for failure in ((0, 1, 0), (0, 2, 0), (1, 1, 0), (1, 2, 0)):
            with self.subTest(pos=failure):
                self.setUp()
                roots = self.double_doors()
                self.sdk.fail_pos = failure
                self.server.use_custom("p", roots[0], 0)
                self.assert_open(roots, 0)
                self.assertFalse(self.server.sounds)
                self.assertFalse(self.server.busy)

    def test_iron_double_doors_only_open_with_power(self):
        roots = self.double_doors("iron")
        for root in roots:
            self.server.use_custom("p", root, 0)
        self.assert_open(roots, 0)
        self.sdk.strength[self.sdk.key(roots[1])] = 15
        self.server.apply_power(self.sdk.key(roots[1]), 15)
        self.assert_open(roots, 1, 1)

    def test_double_power_from_any_half_and_falling_edge(self):
        for facing in range(4):
            for leaf in (0, 1):
                for upper in (0, 1):
                    with self.subTest(facing=facing, leaf=leaf, upper=upper):
                        self.setUp()
                        roots = self.double_doors("iron", facing)
                        pos = common.add(roots[leaf], (0, upper, 0))
                        for value in (15, 0):
                            self.sdk.strength[self.sdk.key(pos)] = value
                            self.server.apply_power(self.sdk.key(pos), value)
                            self.assert_open(roots, int(bool(value)), int(bool(value)))
                        self.assertEqual(len(self.server.sounds), 2)

    def test_double_power_handoff_same_tick_does_not_close_between_sources(self):
        roots = self.double_doors("iron")
        self.sdk.strength[self.sdk.key(roots[0])] = 15
        self.server.apply_power(self.sdk.key(roots[0]), 15)
        for order in ((0, 1), (1, 0)):
            events = {self.sdk.key(roots[0]): 0, self.sdk.key(roots[1]): 15}
            self.server.pending_power = dict((self.sdk.key(roots[i]), events[self.sdk.key(roots[i])]) for i in order)
            # Deliberately stale SDK strength: the queued events are authoritative.
            self.sdk.strength = {}
            self.server.on_tick()
            self.assert_open(roots, 1, 1)
            self.assertEqual(len(self.server.sounds), 1)

    def test_double_partial_power_failure_keeps_both_leaves_unchanged(self):
        roots = self.double_doors("iron")
        self.sdk.fail_pos = (1, 2, 0)
        self.server.apply_power(self.sdk.key(roots[0]), 15)
        self.assert_open(roots, 0, 0)
        self.assertFalse(self.server.sounds)

    def test_double_unpowered_neighbor_update_preserves_manual_open(self):
        roots = self.double_doors()
        self.server.use_custom("p", roots[0], 0)
        for root in roots:
            self.server.pending_neighbors.add(self.sdk.key(root))
            self.server.pending_power[self.sdk.key(root)] = None
        self.server.on_tick()
        self.assert_open(roots, 1, 0)

    def test_breaking_any_double_half_removes_only_that_leaf_before_next_tick(self):
        for facing in range(4):
            for leaf in (0, 1):
                for upper in (0, 1):
                    with self.subTest(facing=facing, leaf=leaf, upper=upper):
                        self.setUp()
                        roots = self.double_doors(facing=facing)
                        pos = common.add(roots[leaf], (0, upper, 0))
                        old = self.sdk.GetBlockNew(pos, 0)
                        args = dict(zip(("x", "y", "z"), pos), fullName=old["name"],
                                    auxData=old["aux"], dimensionId=0, playerId="p")
                        self.server.on_try_break(args)
                        self.assertTrue(args["cancel"])
                        self.assertFalse(args["spawnResources"])
                        for part in (roots[leaf], common.add(roots[leaf], (0, 1, 0))):
                            self.assertEqual(self.server.name(part, 0), "minecraft:air")
                        survivor = self.server.pair(roots[1 - leaf], 0)
                        self.assertIsNotNone(survivor)
                        self.assertIsNone(self.server.double_partner(survivor, 0))
                        self.assert_open([roots[1 - leaf]], 0)
                        self.assertEqual(len(self.server.drops), 1)
                        self.assertEqual(self.server.drops[0][0]["count"], 1)
                        self.assertEqual(self.server.tick, 0)

    def test_leaf_removal_failure_restores_clicked_halves_and_keeps_partner(self):
        roots = self.double_doors()
        self.sdk.fail_clear = (0, 2, 0)
        self.break_at((0, 2, 0))
        self.assert_open(roots, 0)
        self.assertFalse(self.server.drops)
        self.assertFalse(self.server.busy)
        self.assertFalse(self.server.completed_removals)

    def test_removing_only_power_source_leaf_closes_surviving_leaf(self):
        roots = self.double_doors()
        self.sdk.strength[self.sdk.key(roots[0])] = 15
        self.server.apply_power(self.sdk.key(roots[0]), 15)
        self.assert_open(roots, 1, 1)
        self.break_at(roots[0])
        self.assertEqual(self.server.name(roots[0], 0), "minecraft:air")
        self.assert_open([roots[1]], 0, 0)
        self.assertEqual(len(self.server.drops), 1)
        self.assertEqual(self.server.drops[0][0]["count"], 1)

    def test_double_doors_are_dimension_local(self):
        first, second = self.double_doors(dim=2)
        self.double_doors(dim=0)
        self.server.use_custom("p", second, 2)
        self.assert_open([first, second], 1, dim=2)
        self.assert_open([first, second], 0, dim=0)

    def test_double_pairing_survives_server_reload(self):
        roots = self.double_doors()
        self.server.Destroy()
        with contextlib.redirect_stdout(io.StringIO()):
            self.server = DoorServer("emoemcmenpro", "GlassDoorsServer")
        self.sdk.system = self.server
        self.server.use_custom("p", roots[1], 0)
        self.assert_open(roots, 1)

    def test_double_toggle_restores_a_write_that_mutated_before_failing(self):
        roots = self.double_doors()
        self.sdk.fail_after_write = (1, 2, 0)
        self.server.use_custom("p", roots[0], 0)
        self.assert_open(roots, 0)
        self.assertFalse(self.server.sounds)

    def test_double_events_use_latest_strength_and_one_sound(self):
        roots = self.double_doors("iron")
        for value in (15, 0):
            for root in roots:
                pos = common.add(root, (0, 1, 0))
                name = self.server.name(pos, 0)
                args = dict(zip(("posX", "posY", "posZ"), pos), blockName=name, dimensionId=0)
                self.server.on_strength(dict(args, newStrength=15 - value))
                self.server.on_strength(dict(args, newStrength=value))
            self.server.on_tick()
            self.assert_open(roots, int(bool(value)), int(bool(value)))
        self.assertEqual(len(self.server.sounds), 2)

    def test_adjacent_trapdoors_stay_independent(self):
        info = common.ITEMS[common.NS + "oak_glasstrapdoor"]
        for root in ((0, 1, 0), (1, 1, 0)):
            self.sdk.put(root, info["block"], common.defaults(True))
        self.server.use_custom("p", (0, 1, 0), 0)
        self.assertEqual(self.data()[common.OPEN], 1)
        self.assertEqual(self.data((1, 1, 0))[common.OPEN], 0)

    def test_queued_power_does_not_recreate_a_removed_double_door(self):
        roots = self.double_doors("iron")
        self.server.pending_power[self.sdk.key(roots[1])] = 15
        self.break_at(roots[0])
        for pos in (roots[0], common.add(roots[0], (0, 1, 0))):
            self.assertEqual(self.server.name(pos, 0), "minecraft:air")
        self.assert_open([roots[1]], 1, 1)

    def test_converted_double_doors_preserve_hinges_and_link(self):
        self.held(name="minecraft:glass_pane")
        for root, hinge in (((0, 1, 0), True), ((1, 1, 0), False)):
            self.sdk.put(root, "minecraft:wooden_door", {"minecraft:cardinal_direction": "south",
                         "upper_block_bit": False, "open_bit": False})
            top = common.add(root, (0, 1, 0))
            self.sdk.put(top, "minecraft:wooden_door", {"upper_block_bit": True, "door_hinge_bit": hinge})
            self.server.handle_block_use(dict(zip(("x", "y", "z"), top), playerId="p", dimensionId=0))
        self.assertEqual(self.data()[common.HINGE], 1)
        self.assertEqual(self.data((1, 1, 0))[common.HINGE], 0)
        self.server.tick += 6
        self.server.use_custom("p", (1, 1, 0), 0)
        self.assert_open([(0, 1, 0), (1, 1, 0)], 1)
        self.assertEqual(self.sdk.inventory["p"]["count"], 6)

    def test_all_fourteen_variants_place_once(self):
        for material in common.MATERIALS:
            for trap in (False, True):
                with self.subTest(material=material, trap=trap):
                    self.setUp()
                    args = self.place(material, trap)
                    self.assertTrue(args["ret"])
                    self.assertEqual(self.sdk.inventory["p"]["count"], 7)
                    self.assertEqual(self.sdk.inventory["p"]["userData"], {"note": 1})
                    self.assertIn(self.server.name((0, 1, 0), 0), common.BLOCKS)
                    if not trap:
                        self.assertEqual(self.data((0, 2, 0))[common.UPPER], 1)

    def test_repeated_use_changed_face_does_not_consume_twice(self):
        args = self.place()
        for face in (2, 3, 4, 5):
            self.server.handle_item_use(dict(args, face=face))
        self.assertEqual(self.sdk.inventory["p"]["count"], 7)
        self.assertEqual(len([b for b in self.sdk.world.values() if b["name"] in common.BLOCKS]), 2)

    def test_held_click_extends_debounce(self):
        args = self.place()
        for _ in range(20):
            self.server.on_tick()
            self.server.handle_item_use(args)
        self.assertEqual(self.sdk.inventory["p"]["count"], 7)

    def test_blocked_upper_refuses_placement(self):
        self.sdk.put((0, 2, 0))
        self.place()
        self.assertEqual(self.server.name((0, 1, 0), 0), "minecraft:air")
        self.assertEqual(self.sdk.inventory["p"]["count"], 8)

    def test_non_solid_support_refuses_placement(self):
        self.sdk.put((0, 0, 0), "minecraft:torch")
        self.place()
        self.assertEqual(self.sdk.inventory["p"]["count"], 8)

    def test_upper_write_failure_rolls_back(self):
        self.sdk.fail_pos = (0, 2, 0)
        self.place()
        self.server.on_tick()
        self.assertEqual(self.server.name((0, 1, 0), 0), "minecraft:air")
        self.assertEqual(self.sdk.inventory["p"]["count"], 8)
        self.assertFalse(self.server.drops)

    def test_failed_inventory_write_rolls_back_both_halves(self):
        self.sdk.fail_consume = True
        self.place()
        self.assertEqual(self.server.name((0, 1, 0), 0), "minecraft:air")
        self.assertEqual(self.server.name((0, 2, 0), 0), "minecraft:air")

    def test_creative_placement_does_not_consume(self):
        self.sdk.modes["p"] = 1
        self.place()
        self.assertEqual(self.sdk.inventory["p"]["count"], 8)

    def test_adventure_placement_rejected(self):
        self.sdk.modes["p"] = 2
        self.place()
        self.assertEqual(self.server.name((0, 1, 0), 0), "minecraft:air")

    def test_upper_click_synchronizes_lower_and_dedupes(self):
        self.place()
        self.server.tick += 6
        args = dict(playerId="p", x=0, y=2, z=0, dimensionId=0)
        self.server.handle_block_use(args)
        self.server.handle_block_use(dict(args, y=1))
        self.server.on_tick()
        self.assertEqual(self.data()[common.OPEN], 1)
        self.assertEqual(self.data((0, 2, 0))[common.OPEN], 1)
        self.assertEqual(len(self.server.sounds), 1)
        self.assertFalse(self.server.drops)

    def test_manual_open_survives_unrelated_neighbor(self):
        self.place()
        self.server.tick += 6
        self.server.use_custom("p", (0, 1, 0), 0)
        self.server.pending_neighbors.add((0, 0, 1, 0))
        self.server.on_tick()
        self.assertEqual(self.data()[common.OPEN], 1)

    def test_iron_door_rejects_manual_open(self):
        self.place("iron")
        self.server.use_custom("p", (0, 2, 0), 0)
        self.assertEqual(self.data()[common.OPEN], 0)

    def test_redstone_rising_and_falling_edge(self):
        self.place("iron")
        name = self.server.name((0, 2, 0), 0)
        for value in (15, 0):
            self.sdk.strength[(0, 0, 2, 0)] = value
            self.server.on_strength(dict(posX=0, posY=2, posZ=0, blockName=name, dimensionId=0, newStrength=value))
            self.server.on_tick()
            self.assertEqual(self.data()[common.OPEN], int(bool(value)))
            self.assertEqual(self.data((0, 2, 0))[common.OPEN], int(bool(value)))

    def test_power_on_either_half_keeps_door_open(self):
        self.place("iron")
        self.sdk.strength[(0, 0, 1, 0)] = 15
        self.server.apply_power((0, 0, 1, 0), 15)
        self.server.apply_power((0, 0, 2, 0), 0)
        self.assertEqual(self.data()[common.OPEN], 1)

    def test_break_each_half_has_one_drop(self):
        for y in (1, 2):
            self.setUp()
            self.place()
            self.break_at((0, y, 0))
            self.assertEqual(self.server.name((0, 1, 0), 0), "minecraft:air")
            self.assertEqual(self.server.name((0, 2, 0), 0), "minecraft:air")
            self.assertEqual(len(self.server.drops), 1)

    def test_creative_break_drops_nothing(self):
        self.place()
        self.sdk.modes["p"] = 1
        self.break_at((0, 2, 0))
        self.assertFalse(self.server.drops)

    def test_tile_drops_false(self):
        self.place()
        self.sdk.tile_drops = False
        self.break_at((0, 1, 0))
        self.assertFalse(self.server.drops)

    def test_iron_drops_only_with_pickaxe(self):
        for held, count in (("minecraft:stick", 0), ("minecraft:wooden_pickaxe", 1)):
            self.setUp()
            self.place("iron")
            self.held(name=held)
            self.break_at((0, 2, 0))
            self.assertEqual(len(self.server.drops), count)

    def test_support_removed_cleans_door(self):
        self.place()
        self.sdk.put((0, 0, 0), "minecraft:air")
        self.server.pending_neighbors.add((0, 0, 1, 0))
        self.server.on_tick()
        self.assertEqual(len(self.server.drops), 1)
        self.assertEqual(self.server.name((0, 2, 0), 0), "minecraft:air")

    def test_trapdoor_top_and_bottom_placement(self):
        for face, click_y, expected in ((1, 0.1, 0), (0, 0.1, 1), (2, 0.9, 1), (2, 0.1, 0)):
            self.setUp()
            args = self.place(trap=True, face=face, clickY=click_y)
            pos = common.add((0, 0, 0), common.FACE_OFFSETS[face])
            self.assertTrue(args["ret"])
            self.assertEqual(self.data(pos)[common.HALF], expected)

    def test_trapdoor_water_persists_through_toggle(self):
        for material in common.MATERIALS:
            for facing in range(4):
                for half in (0, 1):
                    with self.subTest(material=material, facing=facing, half=half):
                        self.setUp()
                        pos = (0, -1 if half else 1, 0)
                        self.sdk.yaw = facing * 90
                        self.sdk.put(pos, "minecraft:water")
                        water = self.sdk.GetLiquidBlock(pos, 0)
                        self.place(material, trap=True, face=0 if half else 1)
                        self.assertEqual(self.sdk.GetLiquidBlock(pos, 0), water)
                        if material != "iron":
                            for opened in (1, 0):
                                self.server.tick += 6
                                self.server.use_custom("p", pos, 0)
                                self.assertEqual(self.data(pos)[common.OPEN], opened)
                                self.assertEqual(self.sdk.GetLiquidBlock(pos, 0), water)
                        for strength in (15, 0):
                            self.server.apply_power(self.sdk.key(pos), strength)
                            self.assertEqual(self.data(pos)[common.OPEN], int(bool(strength)))
                            self.assertEqual(self.sdk.GetLiquidBlock(pos, 0), water)
                        info = common.BLOCKS[self.server.name(pos, 0)]
                        self.server.remove_pair(self.sdk.key(pos), info)
                        self.assertEqual(self.sdk.GetBlockNew(pos, 0), water)

    def test_cardinal_direction_conversion_preserves_open_and_hinge(self):
        for facing, cardinal in enumerate(("south", "west", "north", "east")):
            self.setUp()
            self.held(name="minecraft:glass_pane")
            self.sdk.put((0, 1, 0), "minecraft:wooden_door", {"minecraft:cardinal_direction": cardinal, "open_bit": True, "upper_block_bit": False})
            self.sdk.put((0, 2, 0), "minecraft:wooden_door", {"door_hinge_bit": True, "upper_block_bit": True})
            args = dict(playerId="p", x=0, y=2, z=0, dimensionId=0)
            self.server.handle_block_use(args)
            self.assertTrue(args["cancel"])
            self.assertEqual(self.data()[common.FACING], facing)
            self.assertEqual(self.data()[common.OPEN], 1)
            self.assertEqual(self.data()[common.HINGE], 1)
            self.assertEqual(self.sdk.inventory["p"]["count"], 7)

    def test_legacy_door_direction_conversion(self):
        self.held(name="minecraft:glass_pane")
        self.sdk.put((0, 1, 0), "minecraft:wooden_door", {"direction": 0, "open_bit": False, "upper_block_bit": False})
        self.sdk.put((0, 2, 0), "minecraft:wooden_door", {"door_hinge_bit": False, "upper_block_bit": True})
        self.server.handle_block_use(dict(playerId="p", x=0, y=1, z=0, dimensionId=0))
        self.assertEqual(self.data()[common.FACING], 3)

    def test_trapdoor_conversion_preserves_half(self):
        self.held(name="minecraft:glass_pane")
        self.sdk.put((0, 1, 0), "minecraft:trapdoor", {"direction": 2, "open_bit": True, "upside_down_bit": True})
        self.server.handle_block_use(dict(playerId="p", x=0, y=1, z=0, dimensionId=0))
        self.assertEqual(self.data()[common.HALF], 1)
        self.assertEqual(self.data()[common.OPEN], 1)

    def test_trapdoor_attachment_faces(self):
        for face, facing in ((2, 0), (3, 2), (4, 3), (5, 1)):
            self.setUp()
            self.place(trap=True, face=face)
            pos = common.add((0, 0, 0), common.FACE_OFFSETS[face])
            self.assertEqual(self.data(pos)[common.FACING], facing)

    def test_all_trapdoor_conversion_directions(self):
        for old, facing in ((0, 0), (1, 2), (2, 3), (3, 1)):
            self.setUp()
            self.held(name="minecraft:glass_pane")
            self.sdk.put((0, 1, 0), "minecraft:trapdoor", {"direction": old, "open_bit": True, "upside_down_bit": True})
            self.server.handle_block_use(dict(playerId="p", x=0, y=1, z=0, dimensionId=0))
            self.assertEqual(self.data()[common.FACING], facing)

    def test_two_removed_halves_are_coalesced(self):
        self.place()
        for pos in ((0, 1, 0), (0, 2, 0)):
            self.sdk.SetBlockNew(pos, {"name": "minecraft:air", "aux": 0}, 0, 0, True)
        self.server.on_tick()
        self.assertEqual(len(self.server.drops), 1)

    def test_async_state_remove_event_does_not_delete_door(self):
        self.place()
        self.server.tick += 6
        old = self.sdk.GetBlockNew((0, 1, 0), 0)
        self.server.use_custom("p", (0, 1, 0), 0)
        self.server.on_remove(dict(x=0, y=1, z=0, dimension=0, fullName=old["name"], auxValue=old["aux"]))
        self.server.on_tick()
        self.assertEqual(self.data()[common.OPEN], 1)
        self.assertFalse(self.server.drops)

    def test_failed_conversion_restores_vanilla_both_halves(self):
        self.held(name="minecraft:glass_pane")
        self.sdk.put((0, 1, 0), "minecraft:wooden_door", {"minecraft:cardinal_direction": "west", "upper_block_bit": False})
        self.sdk.put((0, 2, 0), "minecraft:wooden_door", {"upper_block_bit": True, "door_hinge_bit": True})
        self.sdk.fail_consume = True
        self.server.handle_block_use(dict(playerId="p", x=0, y=2, z=0, dimensionId=0))
        self.assertEqual(self.server.name((0, 1, 0), 0), "minecraft:wooden_door")
        self.assertEqual(self.server.name((0, 2, 0), 0), "minecraft:wooden_door")
        self.assertEqual(self.sdk.inventory["p"]["count"], 8)

    def test_creative_conversion_preserves_material(self):
        self.held(name="minecraft:glass_pane")
        self.sdk.modes["p"] = 1
        self.sdk.put((0, 1, 0), "minecraft:trapdoor", {"direction": 0, "open_bit": True})
        self.server.handle_block_use(dict(playerId="p", x=0, y=1, z=0, dimensionId=0))
        self.assertEqual(self.sdk.inventory["p"]["count"], 8)

    def test_held_glass_pane_does_not_toggle_after_conversion(self):
        self.held(name="minecraft:glass_pane")
        self.sdk.put((0, 1, 0), "minecraft:trapdoor", {"direction": 0, "open_bit": False})
        args = dict(playerId="p", x=0, y=1, z=0, dimensionId=0)
        self.server.handle_block_use(args)
        for _ in range(15):
            self.server.on_tick()
            self.server.handle_block_use(args)
        self.assertEqual(self.data()[common.OPEN], 0)
        self.assertEqual(self.sdk.inventory["p"]["count"], 7)

    def test_other_dimension_is_isolated(self):
        self.sdk.put((0, 0, 0), dim=2)
        self.place(dimensionId=2)
        self.assertEqual(self.server.name((0, 1, 0), 0), "minecraft:air")
        self.assertEqual(self.data((0, 1, 0), 2)[common.OPEN], 0)

    def test_all_yaw_quadrants(self):
        for yaw, expected in ((0, 0), (90, 1), (180, 2), (-90, 3)):
            self.setUp()
            self.sdk.yaw = yaw
            self.place()
            self.assertEqual(self.data()[common.FACING], expected)

    def test_missing_coordinates_are_ignored(self):
        for callback in (self.server.handle_item_use, self.server.handle_block_use, self.server.on_remove, self.server.on_strength):
            callback({})
        self.assertFalse(self.server.drops)

    def test_listener_lifecycle(self):
        self.assertEqual(len(self.server.listeners), 8)
        self.assertEqual(self.sdk.whitelist, {name + ":*" for name in list(common.BLOCKS) + list(common.VANILLA)})
        self.server.Destroy()
        self.assertFalse(self.server.registered_events)


if __name__ == "__main__":
    unittest.main()
