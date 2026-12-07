"""Convert the user-provided More Trapdoor release for local NetEase testing."""

import argparse
import copy
import hashlib
import io
import itertools
import json
import pprint
import re
import subprocess
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

from build_glass_doors import BP, RP, ROOT, NS, STATE, dump, rotate_box

VERSION = [1, 2, 12]
SHA256 = "a90d6ccf69b973d2b66a53e7aa1c01083952000297ac6f3c020a4cec6c7bff47"
PREFIX = NS + ":mt_"
COLORS = ("white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray",
          "light_gray", "cyan", "purple", "blue", "brown", "green", "red", "black")
TEXTURE_ALIASES = {
    "bricks": ("brick", 0), "brown_mushroom_block": ("mushroom_block", 0),
    "red_mushroom_block": ("mushroom_block", 1), "mushroom_stem": ("mushroom_stem_north", 0),
    "chiseled_quartz_block": ("chiseled_quartz_block_side", 0),
    "dried_kelp_side": ("dried_kelp_block_side_a", 0), "dried_kelp_top": ("dried_kelp_block_top", 0),
    "end_stone_bricks": ("end_bricks", 0), "hay_block_side": ("hayblock_side", 0),
    "hay_block_top": ("hayblock_top", 0), "honey_block_top": ("honey_top", 0),
    "nether_bricks": ("nether_brick", 0), "red_nether_bricks": ("red_nether_brick", 0),
    "nether_quartz_ore": ("quartz_ore", 0), "nether_portal": ("portal", 0),
    "lava_flow": ("flowing_lava", 0), "lava_still": ("still_lava", 0),
    "packed_ice": ("ice_packed", 0), "podzol_top": ("dirt_podzol_top", 0),
    "purpur_block": ("flattened_purpur_block", 0), "purpur_pillar": ("purpur_pillar_side", 0),
    "quartz_pillar": ("quartz_pillar_side", 0), "red_sandstone": ("flattened_redsandstone", 0),
    "red_sandstone_top": ("flattened_redsandstone_top", 0),
    "rooted_dirt": ("dirt_with_roots", 0), "sandstone": ("flattened_sandstone", 0),
    "sandstone_top": ("flattened_sandstone_top", 0), "spawner": ("mob_spawner", 0),
    "terracotta": ("hardened_clay", 0), "crimson_nylium": ("crimson_nylium_top", 0),
    "warped_nylium": ("warped_nylium_top", 0), "crimson_stem": ("crimson_log_side", 0),
    "crimson_stem_top": ("crimson_log_top", 0), "warped_stem": ("warped_stem_side", 0),
    "stripped_crimson_stem": ("stripped_crimson_stem_side", 0),
    "stripped_warped_stem": ("stripped_warped_stem_side", 0),
    "mossy_cobblestone": ("cobblestone_mossy", 0),
    "light_gray_glazed_terracotta": ("silver_glazed_terracotta", 0),
}
ITEM_ALIASES = {
    "bricks": "brick_block", "brown_mushroom_block": "brown_mushroom_block",
    "red_mushroom_block": "red_mushroom_block", "end_stone_bricks": "end_bricks",
    "light_gray_glazed_terracotta": "silver_glazed_terracotta", "magma_block": "magma",
    "melon": "melon_block", "nether_bricks": "nether_brick", "nether_quartz_ore": "quartz_ore",
    "oak_trapdoor": "trapdoor", "red_nether_bricks": "red_nether_brick",
    "rooted_dirt": "dirt_with_roots", "slime_block": "slime", "terracotta": "hardened_clay",
}
GROUPS = {
    "wood": ("Wood and Plants", "\u6728\u6750\u4e0e\u690d\u7269"),
    "stone": ("Stone and Building", "\u77f3\u6750\u4e0e\u5efa\u7b51"),
    "ores": ("Ores and Metals", "\u77ff\u77f3\u4e0e\u91d1\u5c5e"),
    "glass": ("Glass and Ice", "\u73bb\u7483\u4e0e\u51b0"),
    "wool": ("Wool", "\u7f8a\u6bdb"), "concrete": ("Concrete", "\u6df7\u51dd\u571f"),
    "powder": ("Concrete Powder", "\u6df7\u51dd\u571f\u7c89\u672b"),
    "terracotta": ("Terracotta", "\u9676\u74e6"), "glazed": ("Glazed Terracotta", "\u5e26\u91c9\u9676\u74e6"),
    "special": ("Special and Frame", "\u7279\u6b8a\u4e0e\u6846\u67b6"),
}
SOUND_MAP = {"WOOD": "wood", "BAMBOO": "wood", "CHERRY_WOOD": "wood", "GLASS": "glass",
             "METAL": "metal", "CHAIN": "metal", "COPPER": "metal", "NETHERITE_BLOCK": "metal",
             "WOOL": "cloth", "GRASS": "grass", "MOSS": "grass", "SAND": "sand", "SNOW": "snow",
             "SLIME_BLOCK": "slime", "HONEY_BLOCK": "slime"}


def local_id(name):
    return PREFIX + name.split(":")[-1]


def read_lang(path):
    result = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            result[key] = value.split("\t", 1)[0].strip()
    return result


def registrations(release):
    """Read registration facts without loading Java code or requiring its game dependencies."""
    text = subprocess.check_output(["javap", "-classpath", str(release), "-c", "-p",
                                    "blackwolf00.moretrapdoor.init.BlockInit"], text=True)
    methods = re.findall(r"(?ms)^  private static ([^\n]+)\n    Code:\n(.*?)(?=^  (?:private|static)|\Z)", text)
    lights = {}
    for head, body in methods:
        if "ireturn" in body:
            value = re.search(r"(?:iconst_([0-5])|bipush\s+(\d+))", body)
            lights[int(re.search(r"lambda\$static\$(\d+)", head)[1])] = int(next(v for v in value.groups() if v))
    result = {}
    for head, body in methods:
        names = re.findall(r"// String ([a-z_0-9]+)", body)
        if not names:
            continue
        name = names[-1]
        index = int(re.search(r"lambda\$static\$(\d+)", head)[1])
        sound = re.search(r"SoundType\.([^:]+)", body)
        block_set = re.search(r"(?:ModBlockSetType|properties/BlockSetType)\.([^:]+)", body)
        sound = sound[1] if sound else "GLASS"
        result[name] = {"java_sound": sound, "block_set": block_set[1] if block_set else "GLASS",
                        "light": lights[index + 1] if "Properties.lightLevel" in body else 0,
                        "stained_glass": "TrapdoorModGlass" in head}
    registered = re.findall(r"// String ([a-z_0-9]+)", text[text.index("  static {};"):])
    if set(result) != set(registered) or len(result) != 300:
        raise ValueError("Unexpected More Trapdoor registration catalogue")
    return result


def native_texture(name, terrain):
    key, index = TEXTURE_ALIASES.get(name, (name, 0))
    if name.endswith("_wool"):
        key, index = "wool", COLORS.index(name[:-5])
    for wood in ("oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "cherry", "mangrove"):
        if name == wood + "_log":
            key = wood + "_log_side"
        if name == "stripped_" + wood + "_log":
            key = "stripped_" + wood + "_log_side"
    if key not in terrain:
        raise ValueError("Missing native terrain mapping: " + name + " -> " + key)
    textures = terrain[key]["textures"]
    path = textures[index] if isinstance(textures, list) else textures
    if not isinstance(path, str):
        raise ValueError("Unsupported native texture definition: " + key)
    return path, key, index


def recipe_item(name, native_items):
    if name.startswith("moretrapdoor:"):
        return local_id(name)
    short = name.split(":")[-1]
    result = "minecraft:" + ITEM_ALIASES.get(short, short)
    if result not in native_items and result + ":14" not in native_items:
        raise ValueError("Missing native recipe material: " + name + " -> " + result)
    return result


def recipe_entry(name, native_items):
    item = recipe_item(name, native_items)
    result = {"item": item}
    if item in ("minecraft:brown_mushroom_block", "minecraft:red_mushroom_block"):
        result["data"] = 14
    return result


def model(facing, opened, half):
    # Rotate the complete horizontal panel, including its edge UV, into the hinge plane.
    face = lambda uv, size: {"uv": uv, "uv_size": size}
    faces = {"up": face([16, 0], [-16, 16]), "down": face([16, 16], [-16, -16])}
    faces.update({direction: face([0, 0], [16, 3]) for direction in ("north", "south", "east", "west")})
    cube = {"origin": [-8, 13 if half else 0, -8], "size": [16, 3, 16], "uv": faces}
    if opened:
        cube["pivot"] = [0, 8, 0]
        # Bedrock X rotation runs opposite to the standard right-handed matrix.
        cube["rotation"] = [-90 if half else 90, 0, 0]
    identifier = "geometry.moretrapdoor.%d_%d_%d" % (facing, opened, half)
    return {"description": {"identifier": identifier, "texture_width": 16, "texture_height": 16,
                            "visible_bounds_width": 2, "visible_bounds_height": 2, "visible_bounds_offset": [0, 0.5, 0]},
            "bones": [{"name": "root", "pivot": [0, 0, 0], "rotation": [0, -90 * facing, 0], "cubes": [cube]}]}


def group_for(name, meta):
    if "glazed_terracotta" in name:
        return "glazed"
    if "terracotta" in name:
        return "terracotta"
    if "concrete_powder" in name:
        return "powder"
    if "concrete" in name:
        return "concrete"
    if "wool" in name:
        return "wool"
    if any(s in name for s in ("glass", "ice", "slime", "honey_block")):
        return "glass"
    if any(s in name for s in ("ore", "copper", "iron", "gold", "diamond", "emerald", "lapis", "netherite", "coal_block")):
        return "ores"
    if meta["block_set"] in ("OAK", "CHERRY", "MANGROVE", "BAMBOO"):
        return "wood"
    if meta["light"] or name.startswith(("s_trapdoor", "campfire", "soul_campfire", "lava")):
        return "special"
    return "stone"


def chinese_label(name, material, native_en, native_zh):
    base = name.removesuffix("_trapdoor")
    special = {"s": "\u5947\u602a\u6846\u67b6", "campfire_fire": "\u706b\u7130", "soul_campfire_fire": "\u7075\u9b42\u706b\u7130",
               "lava_flow": "\u6d41\u52a8\u7194\u5ca9", "lava_still": "\u7194\u5ca9", "nether_portal": "\u4e0b\u754c\u4f20\u9001\u95e8"}
    if base in special:
        return special[base] + "\u6d3b\u677f\u95e8"
    item = material.split(":")[-1]
    candidates = ["tile." + item + ".name", "tile." + item + ".default.name", "item." + item + ".name"]
    aliases = {
        "stone": "stone.stone", "andesite": "stone.andesite", "diorite": "stone.diorite", "granite": "stone.granite",
        "polished_andesite": "stone.andesiteSmooth", "polished_diorite": "stone.dioriteSmooth", "polished_granite": "stone.graniteSmooth",
        "coarse_dirt": "dirt.coarse", "red_sand": "sand.red", "podzol": "podzol", "quartz_block": "quartz_block.default",
        "quartz_pillar": "quartz_block.lines", "chiseled_quartz_block": "quartz_block.chiseled", "smooth_sandstone": "sandstone.smooth",
        "smooth_red_sandstone": "red_sandstone.smooth", "purpur_pillar": "purpur_block.lines", "slime": "slime",
        "bone_block": "bone_block", "bricks": "brick", "brick_block": "brick", "snow": "snow", "stone_bricks": "stonebrick.default",
        "cracked_stone_bricks": "stonebrick.cracked", "mossy_stone_bricks": "stonebrick.mossy", "chiseled_stone_bricks": "stonebrick.chiseled",
        "prismarine_bricks": "prismarine.bricks", "dark_prismarine": "prismarine.dark", "prismarine": "prismarine.rough",
    }
    if item in aliases:
        candidates.insert(0, "tile." + aliases[item] + ".name")
    if item.endswith("_glazed_terracotta"):
        color = item.removesuffix("_glazed_terracotta")
        candidates.insert(0, "tile.glazedTerracotta." + ("silver" if color == "light_gray" else color) + ".name")
    for family, native in (("wool", "wool"), ("concrete", "concrete"), ("concrete_powder", "concretePowder"),
                           ("terracotta", "stained_hardened_clay"), ("stained_glass", "stained_glass")):
        for color in COLORS:
            if item == color + "_" + family:
                shade = {"light_gray": "silver", "light_blue": "lightBlue"}.get(color, color)
                candidates.insert(0, "tile." + native + "." + shade + ".name")
    for wood in ("oak", "spruce", "birch", "jungle", "acacia", "dark_oak"):
        if item == wood + "_log":
            candidates.insert(0, "tile.log." + ("big_oak" if wood == "dark_oak" else wood) + ".name")
    label = next((native_zh[key] for key in candidates if key in native_zh), None)
    if not label:
        english = item.replace("_", " ").casefold()
        keys = [key for key, value in native_en.items() if value.casefold() == english and key in native_zh]
        label = native_zh[keys[0]] if keys else None
    if not label:
        raise ValueError("Missing Chinese material label: " + name + " / " + material)
    suffix = "\u9876\u9762" if base.endswith("_top") else "\u5e95\u9762" if base.endswith("_bottom") else "\u6b63\u9762" if base.endswith("_front") else "\u4fa7\u9762" if base.endswith("_side") else ""
    return label + suffix + "\u6d3b\u677f\u95e8"


def build(release, vanilla_data):
    raw = release.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("User-supplied More Trapdoor release hash differs")
    source = zipfile.ZipFile(io.BytesIO(raw))
    if source.testzip() is not None:
        raise ValueError("Corrupted More Trapdoor JAR")
    facts = registrations(release)
    vanilla = vanilla_data / "resource_packs/vanilla"
    native_terrain = json.loads((vanilla / "textures/terrain_texture.json").read_text())["texture_data"]
    native_en, native_zh = [read_lang(vanilla / "texts" / (code + ".lang")) for code in ("en_US", "zh_CN")]
    catalog = json.loads((vanilla_data / "behavior_packs/vanilla/item_catalog/crafting_item_catalog.json").read_text())["minecraft:crafting_items_catalog"]
    native_items = {item for cat in catalog["categories"] for group in cat["groups"] for item in group["items"]}
    recipes = {name: json.loads(source.read(name)) for name in sorted(source.namelist()) if name.startswith("data/moretrapdoor/recipe/") and name.endswith(".json")}
    ingredients = {}
    for recipe in recipes.values():
        target = recipe["result"]["id"].split(":")[-1]
        entries = recipe.get("ingredients", list(recipe.get("key", {}).values()))
        materials = [entry for entry in entries if entry.startswith("minecraft:")]
        if len(materials) == 1:
            ingredients[target] = recipe_item(materials[0], native_items)
    labels = json.loads(source.read("assets/moretrapdoor/lang/en_us.json"))
    terrain = json.loads((RP / "textures/terrain_texture.json").read_text())
    terrain["texture_data"] = {key: value for key, value in terrain["texture_data"].items() if not key.startswith(PREFIX)}
    sounds = json.loads((RP / "blocks.json").read_text())
    sounds = {key: value for key, value in sounds.items() if not key.startswith(PREFIX)}
    groups = json.loads((BP / "netease_group/group_config.json").read_text())["groups"]
    groups = [group for group in groups if not group["group_name"].startswith("itemGroup.name.moretrapdoor.")]
    languages = {code: [line for line in (RP / "texts" / (code + ".lang")).read_text(encoding="utf8").splitlines()
                        if PREFIX not in line and not line.startswith(("itemGroup.name.moretrapdoor.", "itemCategory.name.moretrapdoors="))]
                 for code in ("en_US", "zh_CN")}
    native_flipbooks = json.loads((vanilla / "textures/flipbook_textures.json").read_text())
    flipbook_path = RP / "textures/flipbook_textures.json"
    flipbooks = json.loads(flipbook_path.read_text()) if flipbook_path.exists() else []
    flipbooks = [entry for entry in flipbooks if not entry["atlas_tile"].startswith(PREFIX)]
    report, runtime, dependencies, grouped = [], {}, set(), {}
    resources = {}
    repairs = ["s_trapdoor: missing minecraft:block/s replaced by an independently generated oak-colored frame"]

    def read(path):
        data = source.read(path)
        resources[path] = hashlib.sha256(data).hexdigest()
        return data

    # Preflight the complete catalogue before modifying any pack files.
    prepared = []
    for name, meta in sorted(facts.items()):
        variants = json.loads(read("assets/moretrapdoor/blockstates/" + name + ".json"))["variants"]
        texture = json.loads(read("assets/moretrapdoor/models/block/" + name + "_bottom.json"))["textures"]["texture"].split("/")[-1]
        for state in ("top", "open"):
            other = json.loads(read("assets/moretrapdoor/models/block/" + name + "_" + state + ".json"))
            if other["parent"] != "minecraft:block/template_orientable_trapdoor_" + state:
                raise ValueError("Unexpected More Trapdoor model parent")
        if len(variants) != 16:
            raise ValueError("Expected 16 trapdoor visual states")
        path, native_key, index = ("textures/blocks/moretrapdoor/strange_frame", None, 0) if texture == "s" else native_texture(texture, native_terrain)
        if native_key:
            if not any((vanilla / (path + ext)).exists() for ext in (".png", ".tga")):
                raise ValueError("Missing installed native texture: " + path)
            dependencies.add(path)
        material = ingredients.get(name, "minecraft:" + name.removesuffix("_trapdoor"))
        chinese = chinese_label(name, material, native_en, native_zh)
        prepared.append((name, meta, texture, path, native_key, index, chinese))

    models = [model(*values) for values in itertools.product(range(4), range(2), range(2))]
    dump(RP / "models/blocks/more_trapdoors.geo.json", {"format_version": "1.12.0", "minecraft:geometry": models})
    frame = Image.new("RGBA", (16, 16))
    draw = ImageDraw.Draw(frame)
    draw.rectangle((0, 0, 15, 15), outline="#695134", width=3)
    draw.rectangle((1, 1, 14, 14), outline="#b69663", width=1)
    draw.line((2, 2, 13, 13), fill="#8d7048", width=2)
    draw.line((13, 2, 2, 13), fill="#8d7048", width=2)
    frame_path = RP / "textures/blocks/moretrapdoor/strange_frame.png"
    frame_path.parent.mkdir(parents=True, exist_ok=True)
    frame.save(frame_path)
    for name, meta, texture, path, native_key, index, chinese in prepared:
        ident = local_id(name)
        terrain["texture_data"][ident] = {"textures": path}
        animation = next((entry for entry in native_flipbooks if entry["atlas_tile"] == native_key
                          and entry.get("atlas_index", 0) == index), None)
        if animation:
            animation = copy.deepcopy(animation)
            animation["atlas_tile"] = ident
            for key in ("atlas_index", "atlas_tile_variant"):
                animation.pop(key, None)
            flipbooks.append(animation)
        transparent = any(part in texture for part in ("stained_glass", "ice", "slime", "honey"))
        instances = {"*": {"texture": ident, "render_method": "blend" if transparent else "alpha_test_single_sided",
                            "ambient_occlusion": False}}
        permutations = []
        for facing, opened, half in itertools.product(range(4), range(2), range(2)):
            box = rotate_box([-8, 0, 5] if opened else [-8, 13 if half else 0, -8],
                             [16, 16, 3] if opened else [16, 3, 16], facing)
            values = {"facing": facing, "open": opened, "half": half}
            permutations.append({"condition": " && ".join("q.block_state('%s') == %d" % (STATE[key], value) for key, value in values.items()),
                                 "components": {"minecraft:geometry": "geometry.moretrapdoor.%d_%d_%d" % (facing, opened, half),
                                                "minecraft:collision_box": box, "minecraft:selection_box": box,
                                                "netease:pathable": {"value": bool(opened)}}})
        components = dict(permutations[0]["components"])
        components.update({"minecraft:material_instances": instances,
                           "minecraft:item_visual": {"geometry": "geometry.moretrapdoor.0_0_0", "material_instances": instances},
                           "minecraft:destructible_by_mining": {"seconds_to_destroy": 0.45},
                           "minecraft:destructible_by_explosion": {"explosion_resistance": 0.3},
                           "minecraft:light_dampening": 0, "minecraft:light_emission": meta["light"],
                           "minecraft:friction": 0.6, "minecraft:loot": "loot_tables/empty.json",
                           "netease:listen_block_remove": {"value": True}, "netease:neighborchanged_sendto_script": {"value": True},
                           "netease:redstone": {"type": "consumer", "strength": 0},
                           "netease:redstone_property": {"value": "break_on_push"}, "netease:solid": {"value": False},
                           "netease:water_source": {"value": True},
                           "netease:tier": {"digger": "hatchet" if meta["block_set"] in ("OAK", "BAMBOO", "CHERRY", "MANGROVE") else "pickaxe",
                                            "level": 0, "destroy_special": False}})
        dump(BP / "blocks" / ("mt_" + name + ".json"), {"format_version": "1.21.60", "minecraft:block": {
            "description": {"identifier": ident, "category": "glass_doors", "states": {
                STATE["facing"]: [0, 1, 2, 3], STATE["open"]: [0, 1], STATE["powered"]: [0, 1], STATE["half"]: [0, 1]}},
            "components": components, "permutations": permutations}})
        sounds[ident] = {"sound": SOUND_MAP.get(meta["java_sound"], "stone")}
        runtime[name] = {"item": ident, "block": ident, "trap": True, "kind": "trap", "material": "oak",
                         "manual": True, "requires_tool": False, "sound": "hit.stone" if meta["block_set"] == "GLASS" else None}
        grouped.setdefault(group_for(name, meta), []).append(ident)
        english = labels["block.moretrapdoor." + name]
        for code, label in (("en_US", english), ("zh_CN", chinese)):
            languages[code].extend([prefix + "." + ident + ".name=" + label for prefix in ("item", "tile")])
        report.append(dict(meta, name=name, item=ident, block=ident, texture=path, native_tile=native_key,
                           animated=animation is not None, state_variants=16))
    frame_id = local_id("trapdoor_frame")
    dump(BP / "netease_items_beh/mt_trapdoor_frame.json", {"format_version": "1.10", "minecraft:item": {
        "description": {"identifier": frame_id, "category": "glass_doors"}, "components": {"minecraft:max_stack_size": 64}}})
    dump(RP / "netease_items_res/mt_trapdoor_frame.json", {"format_version": "1.10", "minecraft:item": {
        "description": {"identifier": frame_id}, "components": {"minecraft:icon": frame_id}}})
    icon_path = RP / "textures/items/moretrapdoor/trapdoor_frame.png"
    icon_path.parent.mkdir(parents=True, exist_ok=True)
    icon_path.write_bytes(read("assets/moretrapdoor/textures/item/trapdoor_frame.png"))
    items = json.loads((RP / "textures/item_texture.json").read_text())
    items["texture_data"][frame_id] = {"textures": "textures/items/moretrapdoor/trapdoor_frame"}
    dump(RP / "textures/item_texture.json", items)
    for code, label in (("en_US", "Trapdoor Frame"), ("zh_CN", "\u6d3b\u677f\u95e8\u6846\u67b6")):
        languages[code].extend([prefix + "." + frame_id + ".name=" + label for prefix in ("item", "tile")])
    grouped.setdefault("special", []).append(frame_id)
    recipe_count = 0
    for path, recipe in recipes.items():
        name = Path(path).stem
        result = {"item": local_id(recipe["result"]["id"]), "count": recipe["result"]["count"]}
        body = {"description": {"identifier": local_id(name)}, "tags": ["crafting_table"],
                "unlock": {"context": "AlwaysUnlocked"}, "result": result}
        if recipe["type"] == "minecraft:crafting_shapeless":
            kind = "minecraft:recipe_shapeless"
            body["ingredients"] = [recipe_entry(entry, native_items) for entry in recipe["ingredients"]]
        else:
            kind = "minecraft:recipe_shaped"
            body["pattern"] = recipe["pattern"]
            body["key"] = {key: recipe_entry(value, native_items) for key, value in recipe["key"].items()}
        dump(BP / "recipes" / ("mt_" + name + ".json"), {"format_version": "1.20.10", kind: body})
        resources[path] = hashlib.sha256(source.read(path)).hexdigest()
        recipe_count += 1
    for key, identifiers in grouped.items():
        groups.append({"group_name": "itemGroup.name.moretrapdoor." + key, "icon": identifiers[0], "list": identifiers})
        for index, code in enumerate(languages):
            languages[code].append("itemGroup.name.moretrapdoor." + key + "=" + GROUPS[key][index])
    for code, lines in languages.items():
        (RP / "texts" / (code + ".lang")).write_text("\n".join(lines) + "\n", encoding="utf8")
    (RP / "textures/ui/moretrapdoors_tab.png").write_bytes(icon_path.read_bytes())
    dump(BP / "netease_group/group_config.json", {"groups": groups})
    dump(RP / "textures/terrain_texture.json", terrain)
    dump(RP / "textures/flipbook_textures.json", flipbooks)
    dump(RP / "blocks.json", sounds)
    (BP / "glassDoorsScripts/moretrapdoor_catalogue.py").write_text(
        "# -*- coding: utf-8 -*-\n# Generated by tools/build_more_trapdoors.py.\nTRAPDOORS = " +
        pprint.pformat(runtime, width=110, sort_dicts=True) + "\n", encoding="ascii")
    license_text = read("LICENSE_More Trapdoor")
    (ROOT / "THIRD_PARTY_LICENSE_MORE_TRAPDOOR.txt").write_bytes(license_text)
    for pack in (BP, RP):
        (pack / "LICENSE_MORE_TRAPDOOR.txt").write_bytes(license_text)
        manifest = json.loads((pack / "manifest.json").read_text())
        manifest["header"]["version"] = VERSION
        manifest["header"]["description"] = "Men Pro: Glass Doors, Macaw's Doors, More Trapdoor. LOCAL TEST; More Trapdoor redistribution requires permission."
        for entry in manifest["modules"] + manifest.get("dependencies", []):
            entry["version"] = VERSION
        manifest["metadata"]["authors"] = list(dict.fromkeys(manifest["metadata"]["authors"] + ["00theblackwolf00"]))
        dump(pack / "manifest.json", manifest)
    dump(ROOT / "docs/moretrapdoor_upstream.json", {
        "source_file": str(release), "sha256": SHA256, "mod_version": "1.4.0", "minecraft_version": "26.1.2", "loader": "NeoForge",
        "author": "00theblackwolf00", "project_url": "https://www.curseforge.com/minecraft/mc-mods/more-beautiful-trapdoors",
        "license": "All Rights Reserved unless otherwise explicitly stated", "redistribution_authorized": False,
        "registered_trapdoors": len(report), "frame_items": 1, "recipe_count": recipe_count, "geometry_count": len(models),
        "native_texture_paths": sorted(dependencies), "trapdoors": report, "resource_sha256": resources, "repairs": repairs,
        "excluded": [{"name": "end_portal_side_trapdoor", "reason": "Unregistered orphan resource, absent from BlockInit and recipes"}],
        "dependency": {"name": "Blackwolf Library", "version": "1.4.0", "inspected_only": True,
                       "sha1": "954c8226697e7afafde579ed4952f22e9938dd0b", "bundled": False},
        "limitations": ["Native textures referenced, not redistributed; animation and item rendering need in-game checks",
                        "Stained glass does not recolor beacon beams", "Narrow edge UV follows panel rotation; Java face orientation needs in-game comparison",
                        "No native fluid, portal, ore, cactus, falling-sand or slime behavior implied by decorative materials"],
        "game_tested": False})
    print("MORE TRAPDOOR GENERATED: %d trapdoors, 1 frame, %d recipes, %d native texture dependencies; LOCAL TEST ONLY" %
          (len(report), recipe_count, len(dependencies)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("--vanilla-data", type=Path, required=True)
    args = parser.parse_args()
    build(args.release, args.vanilla_data)
