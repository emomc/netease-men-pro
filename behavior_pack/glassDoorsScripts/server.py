# -*- coding: utf-8 -*-
import math
import mod.server.extraServerApi as serverApi
from .common import (ITEMS, BLOCKS, VANILLA, FACING, OPEN, HINGE, UPPER, POWERED, HALF,
                     FACE_OFFSETS, LEFT, REPLACEABLE, LIQUIDS, add, item_name, defaults)
from .garage import GarageDoorsMixin

try:
    INTEGER_TYPES = (int, long)
except NameError:
    INTEGER_TYPES = (int,)


class GlassDoorsServer(GarageDoorsMixin, serverApi.GetServerSystemCls()):
    def __init__(self, namespace, name):
        super(GlassDoorsServer, self).__init__(namespace, name)
        self.level = serverApi.GetLevelId()
        self.factory = serverApi.GetEngineCompFactory()
        self.blocks = self.factory.CreateBlockInfo(self.level)
        self.states = self.factory.CreateBlockState(self.level)
        self.game = self.factory.CreateGame(self.level)
        self.redstone = self.factory.CreateRedStone(self.level)
        self.tick = 0
        self.busy = set()
        self.actions = {}
        self.requests = {}
        self.removals = {}
        self.break_context = {}
        self.recent_drops = {}
        self.power = {}
        self.written = {}
        self.stale = {}
        self.blind = set()
        self.completed_removals = set()
        self.pending_neighbors = set()
        self.pending_power = {}
        self.listeners = (("ServerItemUseOnEvent", self.on_item_use), ("ServerBlockUseEvent", self.on_block_use),
                          ("BlockStrengthChangedServerEvent", self.on_strength), ("BlockNeighborChangedServerEvent", self.on_neighbor),
                          ("BlockRemoveServerEvent", self.on_remove), ("ServerPlayerTryDestroyBlockEvent", self.on_try_break),
                          ("DestroyBlockEvent", self.on_destroy), ("OnScriptTickServer", self.on_tick))
        for event, callback in self.listeners:
            self.ListenForEvent(serverApi.GetEngineNamespace(), serverApi.GetEngineSystemName(), event, self, callback)
        self.ListenForEvent("emoemcmenpro", "GlassDoorsClient", "DoorAction", self, self.on_client_action)
        whitelist = self.factory.CreateBlockUseEventWhiteList(self.level)
        for block in list(BLOCKS) + list(VANILLA):
            whitelist.AddBlockItemListenForUseEvent(block + ":*")
        print("[GlassDoors] loaded 1.2.12: redstone edge cache + builtin integer validation + repaired pairs")

    def Destroy(self):
        for event, callback in self.listeners:
            self.UnListenForEvent(serverApi.GetEngineNamespace(), serverApi.GetEngineSystemName(), event, self, callback)
        self.UnListenForEvent("emoemcmenpro", "GlassDoorsClient", "DoorAction", self, self.on_client_action)
        self.removals.clear()
        self.pending_neighbors.clear()
        self.pending_power.clear()
        self.power.clear()
        self.written.clear()
        self.stale.clear()
        self.blind.clear()
        self.actions.clear()
        self.requests.clear()
        self.completed_removals.clear()

    def position(self, args):
        for keys in (("x", "y", "z"), ("posX", "posY", "posZ")):
            if all(args.get(key) is not None for key in keys):
                return tuple(int(args[key]) for key in keys)
        return None

    def dimension(self, args):
        return args.get("dimensionId", args.get("dimension", 0))

    def block(self, pos, dim):
        return self.blocks.GetBlockNew(pos, dim)

    def name(self, pos, dim):
        return (self.block(pos, dim) or {}).get("name")

    def get_states(self, pos, dim):
        return self.states.GetBlockStates(pos, dim) or {}

    def write(self, pos, dim, name, states, notify=True):
        if self.name(pos, dim) == name:
            if self.get_states(pos, dim) == states:
                return True
            result = bool(self.states.SetBlockStates(pos, states, dim))
            if result:
                self.written[(dim,) + tuple(pos)] = self.tick
            return result
        aux = self.states.GetBlockAuxValueFromStates(name, states)
        if aux is None or aux < 0:
            print("[GlassDoors] invalid states for %s: %s" % (name, states))
            return False
        liquid = self.blocks.GetLiquidBlock(pos, dim) if BLOCKS.get(name, {}).get("trap") else None
        result = self.blocks.SetBlockNew(pos, {"name": name, "aux": aux}, 0, dim, True, updateNeighbors=notify)
        if liquid and liquid.get("name") in ("minecraft:water", "minecraft:flowing_water"):
            self.blocks.SetLiquidBlock(pos, liquid, dim)
        result = bool(result) or (self.name(pos, dim) == name and self.get_states(pos, dim) == states)
        if result:
            self.written[(dim,) + tuple(pos)] = self.tick
        return result

    def clear(self, pos, dim):
        liquid = self.blocks.GetLiquidBlock(pos, dim)
        replacement = liquid if liquid else {"name": "minecraft:air", "aux": 0}
        return self.blocks.SetBlockNew(pos, replacement, 0, dim, True, updateNeighbors=True)

    def carried(self, player):
        return self.factory.CreateItem(player).GetPlayerItem(serverApi.GetMinecraftEnum().ItemPosType.CARRIED, 0, True)

    def mode(self, player):
        return self.game.GetPlayerGameType(player)

    def can_consume(self, player, expected):
        mode, item = self.mode(player), self.carried(player)
        return mode in (0, 1) and item_name(item) == expected and item.get("count", 0) > 0

    def consume(self, player, expected):
        if self.mode(player) == 1:
            return True
        carried = self.carried(player)
        if item_name(carried) != expected or not carried or carried.get("count", 0) < 1:
            return False
        item = dict(carried)
        item["count"] -= 1
        return bool(self.factory.CreateItem(player).SpawnItemToPlayerCarried(item, player))

    def duplicate(self, action, player, pos, dim):
        # One held use can report different faces; callbacks share this key.
        key = (action, player, dim) + pos
        previous = self.actions.get(key, -100)
        self.actions[key] = self.tick
        return self.tick - previous < 6

    def transact(self, writes, player, expected, dim, conversion=False):
        if not self.can_consume(player, expected):
            return False
        snapshots = []
        for pos, name, data in writes:
            old = self.block(pos, dim)
            if old is None:
                return False
            snapshots.append((pos, old, self.get_states(pos, dim), self.blocks.GetLiquidBlock(pos, dim)))
        keys = [(dim,) + pos for pos, _, _ in writes]
        if any(key in self.busy for key in keys):
            return False
        self.busy.update(keys)
        try:
            # Suppress vanilla half-removal callbacks until both halves are replaced.
            success = all(self.write(pos, dim, name, data, notify=not conversion) for pos, name, data in writes)
            if success:
                success = self.consume(player, expected)
            if not success:
                for pos, old, data, liquid in reversed(snapshots):
                    if data:
                        self.write(pos, dim, old["name"], data, notify=False)
                    else:
                        self.blocks.SetBlockNew(pos, old, 0, dim, True, updateNeighbors=False)
                    if liquid:
                        self.blocks.SetLiquidBlock(pos, liquid, dim)
            return success
        finally:
            self.busy.difference_update(keys)

    def replaceable(self, pos, dim, wet=False):
        name = self.name(pos, dim)
        return name in REPLACEABLE and (wet or name not in LIQUIDS)

    def supported(self, pos, dim):
        name = self.name(add(pos, (0, -1, 0)), dim)
        if name is None:
            return None
        if name in REPLACEABLE or name in LIQUIDS or name in BLOCKS:
            return False
        basic = self.blocks.GetBlockBasicInfo(name) or {}
        return bool(basic.get("solid", False))

    def facing(self, player):
        rot = self.factory.CreateRot(player).GetRot()
        return int(math.floor(((rot or (0, 0))[1] + 45.0) / 90.0)) % 4

    def choose_hinge(self, pos, dim, facing, click):
        left = LEFT[facing]
        lp, rp = add(pos, left), add(pos, tuple(-v for v in left))

        def obstruction(p):
            return sum(self.name(add(p, (0, y, 0)), dim) not in REPLACEABLE for y in (0, 1))

        ls, rs = obstruction(lp), obstruction(rp)
        if ls != rs:
            return 0 if ls > rs else 1
        local_x, local_z = click
        return 0 if (local_x - 0.5) * left[0] + (local_z - 0.5) * left[2] > 0 else 1

    def on_client_action(self, args):
        player, action = args.get("__id__"), args.get("action")
        if (player not in serverApi.GetPlayerList() or player != args.get("playerId") or
                action not in ("item", "block")):
            return
        try:
            pos = self.position(args)
        except (TypeError, ValueError, OverflowError):
            return
        if pos is None or any(args.get(axis) != pos[i] for i, axis in enumerate(("x", "y", "z"))):
            return
        location = self.factory.CreatePos(player).GetPos()
        dim = self.factory.CreateDimension(player).GetEntityDimensionId()
        if location is None or dim is None or sum((pos[i] + 0.5 - location[i]) ** 2 for i in range(3)) > 64:
            return
        item = self.carried(player)
        name = self.name(pos, dim)
        # Never reinterpret an old air/water click as use on a newly placed door.
        if args.get("blockName") != name or args.get("itemName") != item_name(item):
            return
        event = dict((key, args[key]) for key in ("x", "y", "z", "face", "clickX", "clickY", "clickZ")
                     if key in args)
        if (action == "item" or "face" in event) and event.get("face") not in range(6):
            return
        for key in ("clickX", "clickY", "clickZ"):
            value = event.get(key, 0.5)
            if not isinstance(value, (int, float)) or not 0 <= value <= 1:
                return
        session, sequence = args.get("session"), args.get("sequence")
        if (not isinstance(session, (str, type(u""))) or not 0 < len(session) <= 64 or
                not isinstance(sequence, INTEGER_TYPES) or isinstance(sequence, bool) or sequence < 1):
            return
        request_key = (player, session)
        if sequence <= self.requests.get(request_key, 0):
            return
        self.requests[request_key] = sequence
        event.update(playerId=player, entityId=player, dimensionId=dim, itemDict=item,
                     blockName=name, _gesture=True)
        if action == "item" and item_name(item) in ITEMS:
            self.handle_item_use(event)
        elif action == "block" and (name in BLOCKS or
                                    (name in VANILLA and item_name(item) == "minecraft:glass_pane")):
            self.handle_block_use(event)

    def mark_placed(self, player, pos, dim):
        pair = self.pair(pos, dim)
        if pair:
            for leaf in self.door_group(pair, dim):
                self.blind.discard((dim,) + leaf[1])
                for part, _ in leaf[2]:
                    self.power.pop((dim,) + tuple(part), None)
                self.actions[("placed", player, dim) + leaf[1]] = self.tick
                self.completed_removals.discard((dim,) + leaf[1] + (leaf[0]["block"],))
                self.removals.pop((dim,) + leaf[1], None)
                self.recent_drops.pop((dim,) + leaf[1], None)

    def on_item_use(self, args):
        if item_name(args.get("itemDict")) in ITEMS:
            args["ret"] = True

    def handle_item_use(self, args):
        item = item_name(args.get("itemDict"))
        if item not in ITEMS:
            return
        args["ret"] = True
        player = args.get("entityId") or args.get("playerId")
        pos, dim = self.position(args), self.dimension(args)
        if player is None or pos is None:
            return
        clicked = self.name(pos, dim)
        info = ITEMS[item]
        building_garage = info.get("kind") == "garage" and clicked == info["block"]
        if clicked in BLOCKS and not self.factory.CreatePlayer(player).isSneaking() and not building_garage:
            self.use_custom(player, pos, dim, gesture=args.get("_gesture", False))
            return
        if not args.get("_gesture", False) and self.duplicate("place", player, pos, dim):
            return
        face = args.get("face")
        if face not in range(6):
            return
        info = ITEMS[item]
        target = pos if self.replaceable(pos, dim, info["trap"]) else add(pos, FACE_OFFSETS[face])
        if not self.replaceable(target, dim, info["trap"]):
            return
        data = defaults(info["trap"])
        data[FACING] = self.facing(player)
        if info.get("kind") == "garage":
            self.place_garage(player, item, info, target, dim, data[FACING])
            return
        if info["trap"]:
            if face in (2, 3, 4, 5):
                data[FACING] = {2: 0, 3: 2, 4: 3, 5: 1}[face]
            data[HALF] = int(face == 0 or (face > 1 and args.get("clickY", 0.5) > 0.5))
            writes = [(target, info["block"], data)]
        else:
            above = add(target, (0, 1, 0))
            if target[1] >= 319 or not self.replaceable(above, dim) or not self.supported(target, dim):
                return
            partner = self.placement_partner(info, target, dim, data[FACING])
            if partner:
                neighbor, data[HINGE] = partner
                data[FACING] = neighbor[2][0][1][FACING]
                data[OPEN] = int(bool(neighbor[2][0][1].get(OPEN, 0)))
                data[POWERED] = int(bool(neighbor[2][0][1].get(POWERED, 0)))
            else:
                data[HINGE] = self.choose_hinge(target, dim, data[FACING],
                                               (args.get("clickX", 0.5), args.get("clickZ", 0.5)))
            upper = dict(data)
            upper[UPPER] = 1
            writes = [(target, info["block"], data), (above, info["block"], upper)]
            if partner:
                for part, old in neighbor[2]:
                    updated = dict(old)
                    updated.update({FACING: data[FACING], HINGE: 1 - data[HINGE],
                                    OPEN: data[OPEN], POWERED: data[POWERED]})
                    writes.append((part, info["block"], updated))
        if self.transact(writes, player, item, dim):
            self.mark_placed(player, target, dim)
            self.recent_drops.pop((dim,) + target, None)
            self.pending_power.setdefault((dim,) + target, None)

    def on_block_use(self, args):
        name = args.get("blockName")
        if name is None:
            pos = self.position(args)
            name = self.name(pos, self.dimension(args)) if pos is not None else None
        if name in BLOCKS or (name in VANILLA and
                             item_name(self.carried(args.get("playerId"))) == "minecraft:glass_pane"):
            args["cancel"] = True

    def handle_block_use(self, args):
        player, pos, dim = args.get("playerId"), self.position(args), self.dimension(args)
        if player is None or pos is None:
            return
        name = self.name(pos, dim)
        if name in VANILLA and item_name(self.carried(player)) == "minecraft:glass_pane":
            args["cancel"] = True
            self.convert(player, pos, dim, VANILLA[name])
        elif name in BLOCKS:
            held = item_name(self.carried(player))
            info = ITEMS.get(held, {})
            building_garage = info.get("kind") == "garage" and name == info.get("block")
            if (self.factory.CreatePlayer(player).isSneaking() or building_garage) and held:
                if held in ITEMS:
                    args["cancel"] = True
                    event = dict(args, entityId=player, itemDict=self.carried(player))
                    self.handle_item_use(event)
                return
            args["cancel"] = True
            self.use_custom(player, pos, dim, gesture=args.get("_gesture", False))

    def pair(self, pos, dim):
        name = self.name(pos, dim)
        info = BLOCKS.get(name)
        if info is None:
            return None
        data = self.get_states(pos, dim)
        if info["trap"] or info.get("kind") == "garage":
            return info, pos, [(pos, data)]
        root = add(pos, (0, -1, 0)) if data.get(UPPER, 0) else pos
        upper = add(root, (0, 1, 0))
        if self.name(root, dim) != name or self.name(upper, dim) != name:
            return None
        lower_data, upper_data = self.get_states(root, dim), self.get_states(upper, dim)
        if lower_data.get(UPPER, 0) or not upper_data.get(UPPER, 0):
            return None
        return info, root, [(root, lower_data), (upper, upper_data)]

    def double_partner(self, pair, dim):
        info, root, pairs = pair
        if info["trap"] or info.get("kind") == "garage":
            return None
        data = pairs[0][1]
        facing, hinge = data.get(FACING), data.get(HINGE)
        if facing not in range(4) or hinge not in (0, 1):
            return None
        if any(old.get(FACING) != facing or old.get(HINGE) != hinge for _, old in pairs):
            return None
        # Hinges stay on the outer edges; only the meeting edge can pair a leaf.
        offset = LEFT[facing] if hinge else tuple(-v for v in LEFT[facing])
        neighbor = self.pair(add(root, offset), dim)
        if neighbor is None or neighbor[0]["block"] != info["block"] or neighbor[1] != add(root, offset):
            return None
        if any(old.get(FACING) != facing or old.get(HINGE) != 1 - hinge for _, old in neighbor[2]):
            return None
        return neighbor

    def door_group(self, pair, dim):
        if pair[0].get("kind") == "garage":
            return self.garage_group(pair, dim)
        partner = self.double_partner(pair, dim)
        return sorted([pair, partner], key=lambda leaf: leaf[1]) if partner else [pair]

    def placement_partner(self, info, root, dim, facing):
        left = LEFT[facing]
        candidates = []
        for offset in (left, tuple(-v for v in left)):
            neighbor = self.pair(add(root, offset), dim)
            if neighbor is None or neighbor[0]["block"] != info["block"] or neighbor[1] != add(root, offset):
                continue
            if any(old.get(FACING) not in (facing, (facing + 2) % 4) for _, old in neighbor[2]):
                continue
            if self.double_partner(neighbor, dim) is not None:
                continue
            neighbor_facing = neighbor[2][0][1].get(FACING)
            neighbor_left = LEFT[neighbor_facing]
            hinge = int(add(root, neighbor_left) == neighbor[1])
            candidates.append((neighbor, hinge))
        for neighbor, hinge in candidates:
            if all(old.get(HINGE) == 1 - hinge for _, old in neighbor[2]):
                return neighbor, hinge
        return candidates[0] if candidates else None

    def repair_candidate(self, pair, dim):
        info, root, parts = pair
        if info["trap"] or info.get("kind") == "garage":
            return None
        facing = parts[0][1].get(FACING)
        if facing not in range(4):
            return None
        if any(old.get(FACING) not in (facing, (facing + 2) % 4) for _, old in parts):
            return None
        candidates = []
        for offset in (LEFT[facing], tuple(-v for v in LEFT[facing])):
            neighbor = self.pair(add(root, offset), dim)
            if (neighbor and neighbor[0]["block"] == info["block"] and
                    all(old.get(FACING) in (facing, (facing + 2) % 4) for _, old in neighbor[2]) and
                    self.double_partner(neighbor, dim) is None):
                candidates.append((neighbor, int(offset == LEFT[facing])))
        if len(candidates) != 1:
            return None
        neighbor, hinge = candidates[0]
        # Do not guess a pair in a row of three or more unpaired leaves.
        for offset in (LEFT[facing], tuple(-v for v in LEFT[facing])):
            other = self.pair(add(neighbor[1], offset), dim)
            if (other and other[1] != root and other[0]["block"] == info["block"] and
                    all(old.get(FACING) in (facing, (facing + 2) % 4) for _, old in other[2]) and
                    self.double_partner(other, dim) is None):
                return None
        return neighbor, hinge

    def repair_group(self, pair, dim):
        info, root, parts = pair
        group = self.door_group(pair, dim)
        if info["trap"] or info.get("kind") == "garage" or len(group) != 1:
            return group
        candidate = self.repair_candidate(pair, dim)
        if candidate is None:
            return [pair]
        neighbor, hinge = candidate
        facing = parts[0][1][FACING]
        snapshots = parts + neighbor[2]
        writes = [(pos, info["block"], dict(old, **{FACING: facing, HINGE: bit}))
                  for leaf, bit in ((pair, hinge), (neighbor, 1 - hinge)) for pos, old in leaf[2]]
        keys = [(dim,) + pos for pos, _ in snapshots]
        if any(key in self.busy for key in keys):
            return []
        self.busy.update(keys)
        try:
            if not all(self.write(pos, dim, name, data) for pos, name, data in writes):
                for pos, old in reversed(snapshots):
                    self.write(pos, dim, info["block"], old)
                return []
        finally:
            self.busy.difference_update(keys)
        print("[GlassDoors] repaired pair at %s dim=%s" % (root, dim))
        return self.door_group(self.pair(root, dim), dim)

    def set_pair(self, info, pairs, dim, updates):
        keys = [(dim,) + pos for pos, _ in pairs]
        if any(key in self.busy for key in keys):
            return False
        self.busy.update(keys)
        try:
            for pos, old in pairs:
                data = dict(old)
                data.update(updates)
                if not self.write(pos, dim, info["block"], data):
                    for old_pos, old_data in reversed(pairs):
                        self.write(old_pos, dim, info["block"], old_data)
                    return False
            return True
        finally:
            self.busy.difference_update(keys)

    def use_custom(self, player, pos, dim, gesture=False):
        pair = self.pair(pos, dim)
        if pair is None or self.mode(player) not in (0, 1):
            return
        info, root, pairs = pair
        group = self.repair_group(pair, dim)
        if not group:
            return
        guards = [(action, player, dim) + leaf[1] for action in ("convert", "placed") for leaf in group]
        active = [key for key in guards if self.tick - self.actions.get(key, -100) < 6]
        if active and not gesture:
            for key in active:
                self.actions[key] = self.tick
            return
        duplicates = [] if gesture else [self.duplicate("use", player, leaf[1], dim) for leaf in group]
        if any(duplicates) or not info.get("manual", info["material"] != "iron"):
            return
        opened = 1 - int(bool(pairs[0][1].get(OPEN, 0)))
        parts = [part for leaf in group for part in leaf[2]]
        if self.set_pair(info, parts, dim, {OPEN: opened}):
            self.sound(root, dim, opened)

    def sound(self, pos, dim, opened):
        info = BLOCKS.get(self.name(pos, dim))
        if not info:
            return
        kind = ("iron" if info["material"] == "iron" else "wooden") + ("_trapdoor" if info["trap"] else "_door")
        sound = info.get("sound") or (("open." if opened else "close.") + kind)
        self.BroadcastToAllClient("DoorSound", {"pos": [v + 0.5 for v in pos], "dimensionId": dim,
                                               "sound": sound})

    def convert(self, player, pos, dim, info):
        data = self.get_states(pos, dim)
        if not data:
            return
        custom = defaults(info["trap"])
        if info["trap"]:
            if self.duplicate("convert", player, pos, dim):
                return
            custom[FACING] = {0: 0, 1: 2, 2: 3, 3: 1}.get(data.get("direction", 0), 0)
            custom[HALF] = int(bool(data.get("upside_down_bit", 0)))
            custom[OPEN] = int(bool(data.get("open_bit", 0)))
            custom[POWERED] = int(bool(self.redstone.GetStrength(pos, dim)))
            writes = [(pos, info["block"], custom)]
        else:
            root = add(pos, (0, -1, 0)) if data.get("upper_block_bit", 0) else pos
            if self.duplicate("convert", player, root, dim):
                return
            upper_pos = add(root, (0, 1, 0))
            if VANILLA.get(self.name(root, dim)) != info or VANILLA.get(self.name(upper_pos, dim)) != info:
                return
            lower, upper = self.get_states(root, dim), self.get_states(upper_pos, dim)
            if lower.get("upper_block_bit", 0) or not upper.get("upper_block_bit", 0):
                return
            cardinal = lower.get("minecraft:cardinal_direction")
            custom[FACING] = {"south": 0, "west": 1, "north": 2, "east": 3}.get(
                cardinal, (int(lower.get("direction", 0)) + 3) % 4)
            custom[OPEN] = int(bool(lower.get("open_bit", 0)))
            custom[HINGE] = int(bool(upper.get("door_hinge_bit", 0)))
            custom[POWERED] = int(bool(self.redstone.GetStrength(root, dim) or self.redstone.GetStrength(upper_pos, dim)))
            top = dict(custom)
            top[UPPER] = 1
            writes = [(root, info["block"], custom), (upper_pos, info["block"], top)]
        if self.transact(writes, player, "minecraft:glass_pane", dim, conversion=True):
            self.mark_placed(player, writes[0][0], dim)
            self.pending_power.setdefault((dim,) + writes[0][0], None)

    def on_strength(self, args):
        pos, dim = self.position(args), self.dimension(args)
        if pos is None:
            return
        name = args.get("blockName") or self.name(pos, dim)
        if name not in BLOCKS:
            return
        value = max(0, int(args.get("newStrength", 0) or 0))
        key = (dim,) + pos
        previous = self.power.get(key)
        self.power[key] = value
        self.stale.pop(key, None)
        self.pending_power[key] = value
        if previous != value:
            print("[GlassDoors] redstone %s -> %s at %s dim=%s" % (previous, value, pos, dim))

    def live_read(self, pos, dim):
        return max(0, int(self.redstone.GetStrength(tuple(pos), dim) or 0))

    def input_power(self, part, key, strength, signals):
        # A strength event is the authoritative edge. A live read is only a
        # fallback for halves the engine never reported, because reading a
        # consumer's own input right after our state write can still return 0.
        part_key = (key[0],) + tuple(part)
        if part_key == key and strength is not None:
            return int(strength)
        if signals is not None and signals.get(part_key) is not None:
            return int(signals[part_key])
        if part_key in self.power:
            return self.power[part_key]
        return self.live_read(part, key[0])

    def quiet_writes(self, dim, parts, ticks=3):
        # Our own state write can echo back as a neighbour or strength update.
        return all(self.tick - self.written.get((dim,) + tuple(part), -100) >= ticks for part, _ in parts)

    def stale_drop(self, key, root, parts, reads):
        # A recorded edge can outlive its source when the falling edge is lost.
        # Accept the drop only when the engine itself reads 0 for every half on
        # several quiet ticks, and never for a door whose reads are unreliable.
        root_key = (key[0],) + tuple(root)
        if root_key in self.blind or any(reads) or not self.quiet_writes(key[0], parts):
            self.stale.pop(root_key, None)
            return False
        count = self.stale.get(root_key, 0) + 1
        if count < 3:
            self.stale[root_key] = count
            # Keep the check alive even when no further event arrives.
            self.pending_power.setdefault(key, None)
            return False
        self.stale.pop(root_key, None)
        return True

    def apply_power(self, key, strength, signals=None):
        dim, pos = key[0], key[1:]
        pair = self.pair(pos, dim)
        if pair is None:
            return
        info, root, _ = pair
        parts = [part for leaf in self.repair_group(pair, dim) for part in leaf[2]]
        if not parts:
            return
        affected = set((dim,) + part for part, _ in parts)
        root_key = (dim,) + tuple(root)
        signals = self.pending_power if signals is None else signals
        reads = [self.live_read(part, dim) for part, _ in parts]
        powered, cached_only = 0, True
        for part, _ in parts:
            if not self.input_power(part, key, strength, signals):
                continue
            powered = 1
            part_key = (dim,) + tuple(part)
            if (part_key == key and strength is not None) or (
                    signals is not None and signals.get(part_key) is not None):
                cached_only = False
        if powered and not cached_only and not any(reads):
            # An explicit edge contradicted by a zero read means this runtime
            # cannot report the door's input; never let reads close it later.
            self.blind.add(root_key)
        if powered and cached_only and self.stale_drop(key, root, parts, reads):
            for part, _ in parts:
                self.power.pop((dim,) + tuple(part), None)
            powered = 0
        same_power = all(int(bool(data.get(POWERED, 0))) == powered for _, data in parts)
        opened = powered if powered or not same_power else int(bool(parts[0][1].get(OPEN, 0)))
        changed = any(int(bool(data.get(OPEN, 0))) != opened for _, data in parts)
        if not changed and same_power:
            return affected
        if self.set_pair(info, parts, dim, {POWERED: powered, OPEN: opened}):
            if changed:
                self.sound(root, dim, opened)
            return affected

    def on_neighbor(self, args):
        pos, dim = self.position(args), self.dimension(args)
        if pos is not None and args.get("blockName") in BLOCKS:
            self.pending_neighbors.add((dim,) + pos)

    def drop_allowed(self, info, player=None):
        if player is not None and self.mode(player) != 0:
            return False
        if player is not None and info.get("requires_tool", info["material"] == "iron"):
            held = item_name(self.carried(player))
            basic = self.factory.CreateItem(player).GetItemBasicInfo(held) if held else None
            if not basic or basic.get("itemType") != "pickaxe":
                return False
        rules = self.game.GetGameRulesInfoServer() or {}
        return rules.get("option_info", {}).get("tile_drops", True)

    def drop(self, info, root, dim, player=None, count=1):
        key = (dim,) + root
        if self.tick - self.recent_drops.get(key, -100) < 4:
            return
        self.recent_drops[key] = self.tick
        if self.drop_allowed(info, player):
            self.CreateEngineItemEntity({"newItemName": info["item"], "newAuxValue": 0, "count": count}, dim,
                                        tuple(v + 0.5 for v in root))

    def on_try_break(self, args):
        if args.get("fullName") not in BLOCKS or args.get("cancel", False):
            return
        pos, dim = self.position(args), self.dimension(args)
        if pos is not None:
            self.break_context[(dim,) + pos] = (self.tick, args.get("playerId"))
            pair = self.pair(pos, dim)
            if pair and not pair[0]["trap"] and pair[0].get("kind") != "garage":
                if self.mode(args.get("playerId")) not in (0, 1):
                    return
                # This event occurs at mining completion, not at mining start.
                args["cancel"] = True
                args["spawnResources"] = False
                self.remove_pair((dim,) + pair[1], pair[0], pos, args.get("playerId"))

    def queue_removal(self, args, player=None):
        name = args.get("fullName")
        info = BLOCKS.get(name)
        pos, dim = self.position(args), self.dimension(args)
        if info is None or pos is None or (dim,) + pos in self.busy:
            return
        aux = args.get("auxValue", args.get("auxData", 0))
        data = self.states.GetBlockStatesFromAuxValue(name, aux) or {}
        root = add(pos, (0, -1, 0)) if not info["trap"] and data.get(UPPER, 0) else pos
        key = (dim,) + root
        if key + (name,) in self.completed_removals and self.name(pos, dim) != name:
            return
        context = self.break_context.get((dim,) + pos)
        if player is None and context and self.tick - context[0] <= 1:
            player = context[1]
        previous = self.removals.get(key)
        if previous and player is None:
            player = previous[2]
        self.removals[key] = (info, pos, player)
        if self.name(pos, dim) != name:
            self.removals.pop(key, None)
            if not self.remove_pair(key, info, pos, player):
                self.removals[key] = (info, pos, player)

    def on_remove(self, args):
        self.queue_removal(args)

    def on_destroy(self, args):
        self.queue_removal(args, args.get("playerId"))

    def remove_pair(self, key, info, removed=None, player=None):
        if info.get("kind") == "garage":
            self.remove_garage(key, info, player)
            if self.name(key[1:], key[0]) != info["block"]:
                self.completed_removals.add(key + (info["block"],))
            return True
        dim, root = key[0], key[1:]
        positions = [root] if info["trap"] else [root, add(root, (0, 1, 0))]
        if key + (info["block"],) in self.completed_removals and not any(
                self.name(pos, dim) == info["block"] for pos in positions):
            return True
        snapshots = [(pos, self.block(pos, dim), self.get_states(pos, dim)) for pos in positions]
        keys = [(dim,) + pos for pos in positions]
        if any(key in self.busy for key in keys):
            return False
        self.busy.update(keys)
        try:
            for pos in positions:
                if self.name(pos, dim) == info["block"]:
                    self.clear(pos, dim)
            if any(self.name(pos, dim) == info["block"] for pos in positions):
                for pos, block, data in snapshots:
                    if block and block["name"] == info["block"]:
                        self.write(pos, dim, block["name"], data)
                return False
            self.drop(info, root, dim, player)
            self.completed_removals.add(key + (info["block"],))
            self.removals.pop(key, None)
            self.blind.discard(key)
            for pos in positions:
                self.power.pop((dim,) + pos, None)
            if not info["trap"]:
                # Re-read survivor power without extending the destruction scope.
                for offset in ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1)):
                    neighbor = self.pair(add(root, offset), dim)
                    if neighbor and neighbor[0]["block"] == info["block"]:
                        self.pending_power.setdefault((dim,) + neighbor[1], None)
            return True
        finally:
            self.busy.difference_update(keys)

    def validate_neighbor(self, key):
        dim, pos = key[0], key[1:]
        name = self.name(pos, dim)
        info = BLOCKS.get(name)
        if info is None or info["trap"] or key in self.busy:
            return
        if info.get("kind") == "garage":
            return self.refresh_garage(self.pair(pos, dim), dim)
        data = self.get_states(pos, dim)
        root = add(pos, (0, -1, 0)) if data.get(UPPER, 0) else pos
        upper = add(root, (0, 1, 0))
        if self.name(root, dim) is None or self.name(upper, dim) is None:
            return
        if self.pair(pos, dim) is None or self.supported(root, dim) is False:
            self.remove_pair((dim,) + root, info)
        else:
            group = self.repair_group(self.pair(pos, dim), dim)
            if group:
                self.pending_power.setdefault((dim,) + group[0][1], None)

    def on_tick(self, args=None):
        self.tick += 1
        removals, self.removals = self.removals, {}
        for key, (info, removed, player) in removals.items():
            # Aux/state changes can also emit remove callbacks; a healthy pair remains.
            if self.name(removed, key[0]) == info["block"] and self.pair(removed, key[0]) is not None:
                continue
            if not self.remove_pair(key, info, removed, player):
                self.removals[key] = (info, removed, player)
        neighbors, self.pending_neighbors = self.pending_neighbors, set()
        visited = set()
        for key in neighbors:
            if key not in visited:
                visited.update(self.validate_neighbor(key) or [])
        power, self.pending_power = self.pending_power, {}
        visited = set()
        for key, strength in power.items():
            if key not in visited:
                visited.update(self.apply_power(key, strength, power) or [])
        if self.tick % 60 == 0:
            self.actions = dict((key, value) for key, value in self.actions.items() if self.tick - value < 30)
            self.break_context = dict((key, value) for key, value in self.break_context.items() if self.tick - value[0] < 30)
            self.recent_drops = dict((key, value) for key, value in self.recent_drops.items() if self.tick - value < 30)
            self.written = dict((key, value) for key, value in self.written.items() if self.tick - value < 30)
            self.stale = dict((key, value) for key, value in self.stale.items()
                              if self.tick - self.written.get(key, -100) < 30)
