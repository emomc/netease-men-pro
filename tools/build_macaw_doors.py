"""Convert the pinned official Macaw's Doors release without replacing Glass Doors."""

import argparse
import copy
import hashlib
import io
import itertools
import json
import math
import pprint
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

from build_glass_doors import BP, RP, ROOT, NS, STATE, dump, rotate_box

VERSION = [1, 2, 12]
SHA1 = "075515c10b36421ec898783b7714ed83d7fd4eb2"
COMMIT = "24b5b4ae1a93c60774f63bd620c53f009e0be7ae"
URL = "https://cdn.modrinth.com/data/kNxa8z3e/versions/9owIUfur/mcw-doors-1.1.5-mc1.20.4forge.jar"
WOODS = ("dark_oak", "oak", "spruce", "birch", "jungle", "acacia", "crimson", "warped", "mangrove", "bamboo", "cherry")
VANILLA_TEXTURES = {
    "glass": "textures/blocks/glass", "oak_log": "textures/blocks/log_oak",
    "spruce_log": "textures/blocks/log_spruce", "birch_log": "textures/blocks/log_birch",
    "jungle_log": "textures/blocks/log_jungle", "acacia_log": "textures/blocks/log_acacia",
    "dark_oak_log": "textures/blocks/log_big_oak", "cherry_log": "textures/blocks/cherry_log_side",
    "mangrove_log": "textures/blocks/mangrove_log_side",
    "crimson_stem": "textures/blocks/huge_fungus/crimson_log_side",
    "warped_stem": "textures/blocks/huge_fungus/warped_stem_side",
}
GROUP_LABELS = {
    "bamboo_door": ("Mesh Doors", "\u7f51\u683c\u95e8"),
    "bark_glass_door": ("Bark Glass Doors", "\u6811\u76ae\u73bb\u7483\u95e8"),
    "barn_door": ("Barn Doors", "\u8c37\u4ed3\u95e8"),
    "barn_glass_door": ("Barn Glass Doors", "\u73bb\u7483\u8c37\u4ed3\u95e8"),
    "beach_door": ("Beach Doors", "\u6c99\u6ee9\u95e8"),
    "classic_door": ("Classic Doors", "\u7ecf\u5178\u95e8"),
    "cottage_door": ("Cottage Doors", "\u5c0f\u5c4b\u95e8"),
    "four_panel_door": ("Four Panel Doors", "\u56db\u6247\u677f\u95e8"),
    "glass_door": ("Glass Doors", "\u73bb\u7483\u95e8"),
    "japanese2_door": ("Whole Shoji Doors", "\u6574\u7248\u62c9\u95e8"),
    "japanese_door": ("Shoji Doors", "\u65e5\u5f0f\u62c9\u95e8"),
    "modern_door": ("Modern Doors", "\u73b0\u4ee3\u95e8"),
    "mystic_door": ("Mystic Doors", "\u795e\u79d8\u95e8"),
    "nether_door": ("Nether Doors", "\u4e0b\u754c\u95e8"),
    "paper_door": ("Paper Doors", "\u7eb8\u95e8"),
    "prints": ("Door Prints", "\u95e8\u7684\u56fe\u7eb8"),
    "special": ("Garage and Special Doors", "\u8f66\u5e93\u4e0e\u7279\u6b8a\u95e8"),
    "stable_door": ("Stable Doors", "\u9a6c\u53a9\u95e8"),
    "stable_head_door": ("Stable Horse Doors", "\u9a6c\u53a9\u9a6c\u95e8"),
    "stem_glass_door": ("Stem Glass Doors", "\u83cc\u67c4\u73bb\u7483\u95e8"),
    "swamp_door": ("Swamp Doors", "\u6cbc\u6cfd\u95e8"),
    "tropical_door": ("Tropical Doors", "\u70ed\u5e26\u95e8"),
    "waffle_door": ("Waffle Doors", "\u534e\u592b\u683c\u95e8"),
    "western_door": ("Western Doors", "\u897f\u90e8\u95e8"),
    "whispering_door": ("Whispering Doors", "\u4f4e\u8bed\u95e8"),
}


def local_id(name):
    return NS + ":mcw_" + name.split(":")[-1]


def door_kind(name):
    if name.startswith("garage_") or name.endswith("portcullis"):
        return "garage"
    if "japanese" in name or name in ("sliding_glass_door", "jail_door"):
        return "sliding"
    if "stable" in name:
        return "stable"
    return "swing"


def metadata(name):
    kind = door_kind(name)
    material = next((wood for wood in WOODS if name.startswith(wood + "_")), "iron")
    if name == "wooden_portcullis":
        material = "oak"
    iron = name.startswith("metal_") or name in ("store_door", "sliding_glass_door", "jail_door")
    return {"item": local_id(name), "block": local_id(name) + ("" if kind == "garage" else "_block"),
            "trap": False, "material": material, "kind": kind, "manual": not iron,
            "digger": "pickaxe" if material == "iron" else "hatchet", "requires_tool": iron,
            "sound": "emoemcmenpro.macaw.garage" if kind == "garage" else
                     "emoemcmenpro.macaw.shoji" if kind in ("sliding", "stable") else None}


class Source:
    def __init__(self, path):
        data = path.read_bytes()
        if hashlib.sha1(data).hexdigest() != SHA1:
            raise ValueError("The official release hash differs from pinned 1.1.5")
        self.jar = zipfile.ZipFile(io.BytesIO(data))
        if self.jar.testzip() is not None:
            raise ValueError("Corrupted release archive")
        self.models = {}
        self.hashes = {}
        self.repairs = set()

    def read(self, path):
        data = self.jar.read(path)
        self.hashes[path] = hashlib.sha256(data).hexdigest()
        return data

    def load(self, path):
        return json.loads(self.read(path))

    def model(self, identifier, stack=()):
        if identifier == "minecraft:block/air":
            return {"textures": {}, "elements": []}
        if identifier in stack:
            raise ValueError("Cyclic model parent: " + identifier)
        if identifier not in self.models:
            namespace, name = identifier.split(":")
            path = "assets/" + namespace + "/models/" + name + ".json"
            if path not in self.jar.namelist() and name.startswith("block/waffle/cherry_waffle_door_"):
                child = self.load(path.replace("cherry_", "birch_"))
                child["textures"] = {key: value.replace("birch_", "cherry_") for key, value in child["textures"].items()}
                self.repairs.add("cherry_waffle_door: same-series model and birch waffle pixels tinted with original cherry wood palette")
            else:
                child = self.load(path)
            parent = child.get("parent")
            resolved = copy.deepcopy(self.model(parent, stack + (identifier,))) if parent else {"textures": {}}
            textures = dict(resolved.get("textures", {}))
            textures.update(child.get("textures", {}))
            resolved.update(child)
            resolved["textures"] = textures
            self.models[identifier] = resolved
        return self.models[identifier]

    def texture(self, model, reference):
        seen = set()
        while reference.startswith("#"):
            if reference in seen:
                raise ValueError("Cyclic texture binding")
            seen.add(reference)
            reference = model["textures"][reference[1:]]
        return reference

    def image(self, texture):
        path = "assets/" + texture.split(":")[0] + "/textures/" + texture.split(":")[1] + ".png"
        if path not in self.jar.namelist() and texture.startswith("mcwdoors:block/cherry_waffle_door_"):
            with Image.open(io.BytesIO(self.read(path.replace("cherry_", "birch_")))) as source:
                image = source.convert("RGBA")
            palettes = []
            for wood in ("birch", "cherry"):
                palette = Image.open(io.BytesIO(self.read("assets/mcwdoors/textures/block/" + wood + "_barn_door_lower.png"))).convert("RGBA")
                pixels = [palette.getpixel((x, y)) for y in range(palette.height) for x in range(palette.width)]
                pixels = [pixel for pixel in pixels if pixel[3] and max(pixel[:3]) > 70]
                palettes.append([sum(pixel[i] for pixel in pixels) / len(pixels) for i in range(3)])
            channels = image.split()
            tinted = [channels[i].point([min(255, round(v * palettes[1][i] / palettes[0][i])) for v in range(256)]) for i in range(3)]
            return Image.merge("RGBA", tinted + [channels[3]])
        with Image.open(io.BytesIO(self.read(path))) as image:
            return image.convert("RGBA")


class Atlas:
    SIZE = 256
    CELL = 20

    def __init__(self, source):
        self.source = source
        self.image = Image.new("RGBA", (self.SIZE, self.SIZE))
        self.slots = {}
        self.vanilla = set()

    def face(self, texture, face, direction):
        uv = face["uv"]
        rotation = face.get("rotation", 0)
        if texture.startswith("minecraft:"):
            name = texture.split("/")[-1]
            if name not in VANILLA_TEXTURES or rotation:
                raise ValueError("Unsupported vanilla texture/rotation: " + texture)
            self.vanilla.add(name)
            factor = self.SIZE / 16
            result = {"uv": [uv[0] * factor, uv[1] * factor],
                      "uv_size": [(uv[2] - uv[0]) * factor, (uv[3] - uv[1]) * factor],
                      "material_instance": "vanilla_" + name}
        else:
            key = (texture, tuple(uv), rotation)
            if key not in self.slots:
                image = self.source.image(texture)
                sx, sy = image.width / 16, image.height / 16
                width = max(1, round(abs(uv[2] - uv[0]) * sx))
                height = max(1, round(abs(uv[3] - uv[1]) * sy))
                tile = image.transform((width, height), Image.Transform.EXTENT,
                                       (uv[0] * sx, uv[1] * sy, uv[2] * sx, uv[3] * sy),
                                       resample=Image.Resampling.NEAREST)
                if rotation:
                    tile = tile.rotate(-rotation, expand=True, resample=Image.Resampling.NEAREST)
                index = len(self.slots)
                columns = self.SIZE // self.CELL
                if index >= columns ** 2 or max(tile.size) > self.CELL - 4:
                    raise ValueError("Face atlas exceeds capacity: " + texture)
                u, v = (index % columns) * self.CELL + 2, (index // columns) * self.CELL + 2
                self.image.paste(tile, (u, v))
                self.slots[key] = {"uv": [u, v], "uv_size": list(tile.size)}
            result = copy.deepcopy(self.slots[key])
        # Bedrock's top/bottom UV origin is the opposite corner of Java's.
        if direction in ("up", "down"):
            result["uv"] = [a + b for a, b in zip(result["uv"], result["uv_size"])]
            result["uv_size"] = [-value for value in result["uv_size"]]
        return result


def select_variant(variants, values):
    matches = []
    for key, variant in variants.items():
        tests = dict(pair.split("=", 1) for pair in key.split(",") if pair)
        if all(values.get(name) == value for name, value in tests.items()):
            matches.append(variant)
    if len(matches) != 1 or isinstance(matches[0], list):
        raise ValueError("Expected one deterministic upstream model for " + str(values))
    return matches[0]


def convert_model(source, atlas, variant, upper=None):
    model = source.model(variant["model"])
    cubes = []
    for element in model.get("elements", []):
        rotation = element.get("rotation", {})
        if rotation.get("angle", 0) or variant.get("x", 0):
            raise ValueError("Unsupported non-cardinal model rotation")
        origin = [element["from"][0] - 8, element["from"][1], element["from"][2] - 8]
        size = [b - a for a, b in zip(element["from"], element["to"])]
        faces = {}
        for direction, face in element["faces"].items():
            # Remove only actual coincident half boundaries, not inset/open panels.
            seam = (upper == 0 and direction == "up" and abs(element["to"][1] - 16) < 1e-6 or
                    upper == 1 and direction == "down" and abs(element["from"][1]) < 1e-6)
            if not seam:
                texture = source.texture(model, face["texture"])
                faces[direction] = atlas.face(texture, face, direction)
        cubes.append({"origin": origin, "size": size, "uv": faces})
    if not cubes:
        # Java's air model is rejected by the block loader. Hide a bounded bone instead.
        return {"name": "retracted_panel", "pivot": [0, 0, 0], "rotation": [0, 0, 0],
                "cubes": [{"origin": [0, 8, 0], "size": [1, 1, 1],
                           "uv": {face: {"uv": [2, 2], "uv_size": [1, 1]}
                                  for face in ("north", "south", "east", "west", "up", "down")}}]}
    return {"name": "root", "pivot": [0, 0, 0], "rotation": [0, -variant.get("y", 0), 0], "cubes": cubes}


def geometry_component(identifier, bone):
    if bone["name"] == "retracted_panel":
        return {"identifier": identifier, "bone_visibility": {"retracted_panel": False}}
    return identifier


def bounds(bone):
    cubes = bone["cubes"]
    if not cubes:
        return {"origin": [-8, 0, -2], "size": [16, 16, 4]}
    low = [min(c["origin"][i] for c in cubes) for i in range(3)]
    high = [max(c["origin"][i] + c["size"][i] for c in cubes) for i in range(3)]
    box = rotate_box(low, [b - a for a, b in zip(low, high)], (-bone["rotation"][1] // 90) % 4)
    # Extended sliding panels render outside the block, but targeting stays local.
    origin = [max(-8 if i != 1 else 0, min(7 if i != 1 else 15, v)) for i, v in enumerate(box["origin"])]
    size = [max(1, min(8 if i != 1 else 16, box["origin"][i] + box["size"][i]) - origin[i]) for i in range(3)]
    return {"origin": origin, "size": size}


def recipe_item(identifier):
    if identifier.startswith("mcwdoors:"):
        return local_id(identifier)
    return {"minecraft:oak_door": "minecraft:wooden_door"}.get(identifier, identifier)


def build(path, license_path, vanilla_path):
    source = Source(path)
    names = sorted(n.rsplit("/", 1)[-1][:-5] for n in source.jar.namelist()
                   if n.startswith("assets/mcwdoors/blockstates/") and n.endswith(".json"))
    if len(names) != 246:
        raise ValueError("Expected all 246 door types")
    terrain = json.loads((RP / "textures/terrain_texture.json").read_text())["texture_data"]
    item_textures = json.loads((RP / "textures/item_texture.json").read_text())["texture_data"]
    sounds = json.loads((RP / "blocks.json").read_text())
    groups = json.loads((BP / "netease_group/group_config.json").read_text())["groups"]
    groups = [g for g in groups if not g["group_name"].startswith("itemGroup.name.macaw.")]
    languages = {code: (RP / "texts" / (code + ".lang")).read_text(encoding="utf8").splitlines()
                 for code in ("zh_CN", "en_US")}
    for code in languages:
        languages[code] = [line for line in languages[code] if ":mcw_" not in line and ".macaw." not in line and
                           not line.startswith("itemCategory.name.macaw_doors=")]
    upstream_lang = {code: source.load("assets/mcwdoors/lang/" + code.lower() + ".json") for code in languages}
    catalogue, group_lists, geometries, geo_cache, report = {}, {}, {}, {}, []

    def register(bone):
        key = json.dumps(bone, sort_keys=True)
        if key not in geo_cache:
            ident = "geometry.macaw." + hashlib.sha256(key.encode()).hexdigest()[:20]
            geo_cache[key] = ident
            geometries[ident] = {"description": {"identifier": ident, "texture_width": Atlas.SIZE, "texture_height": Atlas.SIZE,
                                                "visible_bounds_width": 5, "visible_bounds_height": 4,
                                                "visible_bounds_offset": [0, 1, 0]}, "bones": [bone]}
        return geo_cache[key]

    for name in names:
        info = metadata(name)
        atlas = Atlas(source)
        variants = source.load("assets/mcwdoors/blockstates/" + name + ".json")["variants"]
        states = {STATE["facing"]: list(range(4)), STATE["open"]: [0, 1], STATE["powered"]: [0, 1]}
        if info["kind"] == "garage":
            states[NS + ":part"] = [0, 1, 2]
            combinations = itertools.product(range(4), range(2), range(3))
        else:
            states[STATE["hinge"]], states[STATE["upper"]] = [0, 1], [0, 1]
            combinations = itertools.product(range(4), range(2), range(2), range(2))
        permutations = []
        for values in combinations:
            facing, opened = values[:2]
            directions = ("east", "south", "west", "north") if info["kind"] == "garage" else ("south", "west", "north", "east")
            selected = {"facing": directions[facing], "open": str(bool(opened)).lower()}
            properties = {"facing": facing, "open": opened}
            upper = None
            if info["kind"] == "garage":
                part = values[2]
                # The release omits bottom variants; bottom shares middle's panel.
                selected["part"] = "top" if part == 2 else "middle"
                properties["part"] = part
            else:
                hinge, upper = values[2:]
                selected.update(hinge="right" if hinge else "left", half="upper" if upper else "lower")
                properties.update(hinge=hinge, upper=upper)
            variant = select_variant(variants, selected)
            bone = convert_model(source, atlas, variant, upper)
            model_id = register(bone)
            selection = bounds(bone)
            if info["kind"] in ("sliding", "stable", "garage"):
                closed = dict(selected, open="false")
                selection = bounds(convert_model(source, atlas, select_variant(variants, closed), upper))
            collision = False if opened and info["kind"] != "swing" else selection
            component = {"minecraft:geometry": geometry_component(model_id, bone), "minecraft:collision_box": collision,
                         "minecraft:selection_box": selection, "netease:pathable": {"value": bool(opened)}}
            expression = " && ".join("q.block_state('%s:%s') == %d" % (NS, key, value) for key, value in properties.items())
            permutations.append({"condition": expression, "components": component})
        texture_key = local_id(name)
        terrain[texture_key] = {"textures": "textures/blocks/macaw/" + name}
        texture_path = RP / "textures/blocks/macaw" / (name + ".png")
        texture_path.parent.mkdir(parents=True, exist_ok=True)
        atlas.image.save(texture_path)
        instances = {"*": {"texture": texture_key, "render_method": "alpha_test_single_sided", "ambient_occlusion": False}}
        for vanilla in sorted(atlas.vanilla):
            key = NS + ":mcw_vanilla_" + vanilla
            vanilla_texture = VANILLA_TEXTURES[vanilla]
            if not (vanilla_path / (vanilla_texture + ".png")).is_file() and not (vanilla_path / (vanilla_texture + ".tga")).is_file():
                raise ValueError("Installed vanilla texture is missing: " + vanilla_texture)
            terrain[key] = {"textures": vanilla_texture}
            instances["vanilla_" + vanilla] = {"texture": key, "render_method": "alpha_test_single_sided", "ambient_occlusion": False}
        components = dict(permutations[0]["components"])
        components.update({"minecraft:material_instances": instances,
                           "minecraft:destructible_by_mining": {"seconds_to_destroy": 3.0},
                           "minecraft:destructible_by_explosion": {"explosion_resistance": 5.0 if info["material"] == "iron" else 3.0},
                           "minecraft:light_dampening": 0, "minecraft:friction": 0.6,
                           "minecraft:loot": "loot_tables/empty.json", "netease:listen_block_remove": {"value": True},
                           "netease:neighborchanged_sendto_script": {"value": True},
                           "netease:redstone": {"type": "consumer", "strength": 0},
                           "netease:redstone_property": {"value": "break_on_push"}, "netease:solid": {"value": False},
                           "netease:water_destory": {"value": False},
                           "netease:tier": {"digger": info["digger"], "level": 0, "destroy_special": info["requires_tool"]}})
        item_model = source.load("assets/mcwdoors/models/item/" + name + ".json")
        if info["kind"] == "garage":
            item_bone = convert_model(source, atlas, {"model": item_model["parent"]})
            components["minecraft:item_visual"] = {"geometry": register(item_bone), "material_instances": instances}
            atlas.image.save(texture_path)
        else:
            icon_ref = item_model["textures"]["layer0"]
            icon_ns, icon_name = icon_ref.split(":")
            icon = source.read("assets/" + icon_ns + "/textures/" + icon_name + ".png")
            destination = RP / "textures/items/macaw" / (name + ".png")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(icon)
            item_textures[info["item"]] = {"textures": "textures/items/macaw/" + name}
            make_item(name)
        dump(BP / "blocks" / ("mcw_" + name + "_block.json"), {"format_version": "1.21.60", "minecraft:block": {
            "description": {"identifier": info["block"], "category": "glass_doors" if info["kind"] == "garage" else "none", "states": states},
            "components": components, "permutations": permutations}})
        sounds[info["block"]] = {"sound": "metal" if info["material"] == "iron" else "wood"}
        catalogue[name] = info
        wood = next((w for w in WOODS if name.startswith(w + "_")), None)
        style = name[len(wood) + 1:] if wood else "special"
        group_lists.setdefault(style, []).append(info["item"])
        for code in languages:
            label = upstream_lang[code].get("block.mcwdoors." + name)
            if name == "cherry_waffle_door" and not label:
                label = "Cherry Waffle Door" if code == "en_US" else "\u6a31\u6728\u534e\u592b\u683c\u95e8"
            if not label:
                raise ValueError("Missing translation: " + name)
            languages[code].extend(["item." + info["item"] + ".name=" + label, "tile." + info["item"] + ".name=" + label])
            if info["block"] != info["item"]:
                languages[code].append("tile." + info["block"] + ".name=" + label)
        report.append({"name": name, "kind": info["kind"], "item": info["item"], "block": info["block"],
                       "vanilla_texture_dependencies": sorted(atlas.vanilla), "state_variants": len(permutations)})

    prints = sorted(n.rsplit("/", 1)[-1][:-5] for n in source.jar.namelist()
                    if n.startswith("assets/mcwdoors/models/item/print_") and n.endswith(".json"))
    for name in prints:
        make_item(name)
        texture = source.load("assets/mcwdoors/models/item/" + name + ".json")["textures"]["layer0"]
        raw = source.read("assets/mcwdoors/textures/" + texture.split(":")[1] + ".png")
        (RP / "textures/items/macaw" / (name + ".png")).write_bytes(raw)
        item_textures[local_id(name)] = {"textures": "textures/items/macaw/" + name}
        group_lists.setdefault("prints", []).append(local_id(name))
        for code in languages:
            label = upstream_lang[code]["item.mcwdoors." + name]
            languages[code].extend(["item." + local_id(name) + ".name=" + label, "tile." + local_id(name) + ".name=" + label])
    recipe_paths = sorted(n for n in source.jar.namelist() if n.startswith("data/mcwdoors/recipes/") and n.endswith(".json"))
    recipe_count = 0
    for path_name in recipe_paths:
        recipe = source.load(path_name)
        key = {}
        for char, value in recipe["key"].items():
            if "tag" in value:
                if value["tag"] != "minecraft:wooden_fences":
                    raise ValueError("Unknown recipe tag")
                key[char] = {"tag": "minecraft:wooden_fences"}
            else:
                key[char] = {"item": recipe_item(value["item"])}
        name = path_name.rsplit("/", 1)[-1][:-5]
        result = dict(recipe["result"], item=recipe_item(recipe["result"]["item"]))
        fence_keys = [char for char, value in key.items() if "tag" in value]
        if fence_keys:
            (BP / "recipes" / ("mcw_" + name + ".json")).unlink(missing_ok=True)
        for wood in (WOODS if fence_keys else (None,)):
            native_key = copy.deepcopy(key)
            for char in fence_keys:
                native_key[char] = {"item": "minecraft:" + wood + "_fence"}
            native_name = name + ("_" + wood if wood else "")
            dump(BP / "recipes" / ("mcw_" + native_name + ".json"), {"format_version": "1.20.10", "minecraft:recipe_shaped": {
                "description": {"identifier": local_id(native_name)}, "tags": ["crafting_table"], "pattern": recipe["pattern"],
                "key": native_key, "unlock": {"context": "AlwaysUnlocked"}, "result": result}})
            recipe_count += 1
    cherry_recipe = source.load("data/mcwdoors/recipes/birch_waffle_door.json")
    cherry_key = {char: {"item": recipe_item(value["item"].replace("birch_planks", "cherry_planks"))}
                  for char, value in cherry_recipe["key"].items()}
    dump(BP / "recipes/mcw_cherry_waffle_door.json", {"format_version": "1.20.10", "minecraft:recipe_shaped": {
        "description": {"identifier": local_id("cherry_waffle_door")}, "tags": ["crafting_table"],
        "pattern": cherry_recipe["pattern"], "key": cherry_key, "unlock": {"context": "AlwaysUnlocked"},
        "result": {"item": local_id("cherry_waffle_door"), "count": cherry_recipe["result"]["count"]}}})
    recipe_count += 1
    source.repairs.add("cherry_waffle_door: missing recipe and names rebuilt from same-series template")
    for style, identifiers in sorted(group_lists.items()):
        groups.append({"group_name": "itemGroup.name.macaw." + style, "icon": identifiers[0], "list": identifiers})
        for code in languages:
            group_label = GROUP_LABELS[style][0 if code == "en_US" else 1]
            languages[code].append("itemGroup.name.macaw." + style + "=" + group_label)
    for code in languages:
        (RP / "texts" / (code + ".lang")).write_text("\n".join(languages[code]) + "\n", encoding="utf8")
    dump(RP / "models/blocks/macaw_doors.geo.json", {"format_version": "1.12.0", "minecraft:geometry": list(geometries.values())})
    dump(RP / "textures/terrain_texture.json", {"resource_pack_name": "men_pro", "texture_name": "atlas.terrain", "padding": 8,
                                              "num_mip_levels": 4, "texture_data": terrain})
    dump(RP / "textures/item_texture.json", {"resource_pack_name": "men_pro", "texture_name": "atlas.items", "texture_data": item_textures})
    dump(RP / "blocks.json", sounds)
    dump(BP / "netease_group/group_config.json", {"groups": groups})
    (RP / "textures/ui/macaw_doors_tab.png").write_bytes(source.read("assets/mcwdoors/textures/item/oak_barn_door.png"))
    sound_defs = {}
    for sound in ("garage", "shoji"):
        destination = RP / "sounds/macaw" / (sound + ".ogg")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read("assets/mcwdoors/sounds/block/" + sound + ".ogg"))
        sound_defs["emoemcmenpro.macaw." + sound] = {"category": "block", "sounds": ["sounds/macaw/" + sound]}
    dump(RP / "sounds/sound_definitions.json", {"format_version": "1.14.0", "sound_definitions": sound_defs})
    package = BP / "glassDoorsScripts/macaw_catalogue.py"
    package.write_text("# -*- coding: utf-8 -*-\n# Generated by tools/build_macaw_doors.py from the pinned official release.\nDOORS = " +
                       pprint.pformat(catalogue, width=110, sort_dicts=True) + "\n", encoding="ascii")
    license_text = license_path.read_bytes()
    for pack in (BP, RP):
        (pack / "LICENSE_MACAWS_DOORS.txt").write_bytes(license_text)
        manifest = json.loads((pack / "manifest.json").read_text())
        manifest["header"]["version"] = VERSION
        manifest["header"]["name"] = "Men Pro - " + ("Behavior" if pack == BP else "Resources")
        manifest["header"]["description"] = "Glass Doors and Macaw's Doors NetEase port. Original assets under MIT."
        if (BP / "glassDoorsScripts/moretrapdoor_catalogue.py").exists():
            manifest["header"]["description"] = "Men Pro LOCAL TEST: More Trapdoor redistribution requires permission."
        for module in manifest["modules"]:
            module["version"] = VERSION
        for dep in manifest.get("dependencies", []):
            dep["version"] = VERSION
        manifest["metadata"]["authors"] = list(dict.fromkeys(manifest["metadata"]["authors"] +
                                                          ["kyrptonaught", "thefirethirteen", "Sketch Macaw", "Sketch Peachy"]))
        dump(pack / "manifest.json", manifest)
    (ROOT / "THIRD_PARTY_LICENSE_MACAWS_DOORS.txt").write_bytes(license_text)
    dump(ROOT / "docs/macaw_upstream.json", {"repository": "https://github.com/sketchmacaw/MacawsDoors", "commit": COMMIT,
         "release_url": URL, "mod_version": "1.1.5", "minecraft_version": "1.20.4", "loader": "Forge", "sha1": SHA1,
         "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "license": "MIT", "door_count": len(names), "print_count": len(prints),
         "recipe_count": recipe_count, "upstream_recipe_count": len(recipe_paths), "geometry_count": len(geometries), "doors": report, "resource_sha256": source.hashes,
         "upstream_repairs": sorted(source.repairs),
         "vanilla_dependency_note": "Only 11 bark/stem glass doors reference installed vanilla textures. No Minecraft textures are redistributed.",
         "recipe_tag_note": "Java wooden_fences tag expanded into 11 native wood fence alternatives.",
         "garage_bottom_note": "Missing bottom variants in the official release use the corresponding middle panel."})
    preview_icons(names)
    print("MACAW GENERATED: %d doors, %d prints, %d recipes, %d deduplicated geometries" % (len(names), len(prints), recipe_count, len(geometries)))


def make_item(name):
    ident = local_id(name)
    dump(BP / "netease_items_beh" / ("mcw_" + name + ".json"), {"format_version": "1.10", "minecraft:item": {
        "description": {"identifier": ident, "category": "glass_doors"}, "components": {"minecraft:max_stack_size": 64}}})
    dump(RP / "netease_items_res" / ("mcw_" + name + ".json"), {"format_version": "1.10", "minecraft:item": {
        "description": {"identifier": ident}, "components": {"minecraft:icon": ident}}})


def preview_icons(names):
    icons = [name for name in names if (RP / "textures/items/macaw" / (name + ".png")).is_file()]
    sheet = Image.new("RGB", (1200, math.ceil(len(icons) / 12) * 100 + 40), "#e4e8ec")
    draw = ImageDraw.Draw(sheet)
    draw.text((12, 12), "Macaw's Doors 1.1.5 | all 240 two-block doors | original item textures", fill="#222222")
    for index, name in enumerate(icons):
        x, y = index % 12 * 100, index // 12 * 100 + 40
        icon = Image.open(RP / "textures/items/macaw" / (name + ".png")).convert("RGBA").resize((64, 64), Image.Resampling.NEAREST)
        sheet.paste(icon, (x + 18, y), icon)
        draw.text((x + 2, y + 66), name[:16], fill="#222222")
        draw.text((x + 2, y + 79), name[16:32], fill="#222222")
    sheet.save(ROOT / "docs/macaw-icons-preview.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("--license", type=Path, required=True)
    parser.add_argument("--vanilla", type=Path, required=True)
    args = parser.parse_args()
    build(args.release, args.license, args.vanilla)
