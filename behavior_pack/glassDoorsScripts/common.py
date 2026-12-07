# -*- coding: utf-8 -*-
NS = "emoemcmenpro:"
MATERIALS = ("oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "iron")
FACING, OPEN, HINGE, UPPER, POWERED, HALF = [NS + value for value in ("facing", "open", "hinge", "upper", "powered", "half")]
PART = NS + "part"
FACE_OFFSETS = ((0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1), (-1, 0, 0), (1, 0, 0))
LEFT = ((1, 0, 0), (0, 0, 1), (-1, 0, 0), (0, 0, -1))
ITEMS, BLOCKS, VANILLA = {}, {}, {}
REPLACEABLE = set(("minecraft:air", "minecraft:water", "minecraft:flowing_water", "minecraft:tallgrass",
                   "minecraft:short_grass", "minecraft:fern", "minecraft:deadbush", "minecraft:dead_bush", "minecraft:snow_layer"))
LIQUIDS = set(("minecraft:water", "minecraft:flowing_water", "minecraft:lava", "minecraft:flowing_lava"))
for material in MATERIALS:
    for trap in (False, True):
        item = NS + material + ("_glasstrapdoor" if trap else "_glassdoor")
        block = item if trap else item + "_block"
        info = {"material": material, "trap": trap, "item": item, "block": block}
        ITEMS[item] = info
        BLOCKS[block] = info
        vanilla = "minecraft:" + material + ("_trapdoor" if trap else "_door")
        VANILLA[vanilla] = info
        if material == "oak":
            VANILLA["minecraft:trapdoor" if trap else "minecraft:wooden_door"] = info

from .macaw_catalogue import DOORS
for info in DOORS.values():
    ITEMS[info["item"]] = info
    BLOCKS[info["block"]] = info

from .moretrapdoor_catalogue import TRAPDOORS
for info in TRAPDOORS.values():
    ITEMS[info["item"]] = info
    BLOCKS[info["block"]] = info


def add(pos, offset):
    return tuple(pos[i] + offset[i] for i in range(3))


def item_name(item):
    return (item or {}).get("newItemName") or (item or {}).get("itemName")


def defaults(trap):
    data = {FACING: 0, OPEN: 0, POWERED: 0}
    if trap:
        data[HALF] = 0
    else:
        data.update({HINGE: 0, UPPER: 0})
    return data
