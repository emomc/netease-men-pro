"""Generate the NetEase port from the pinned Glass-Doors 1.18 checkout."""

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BP = ROOT / "behavior_pack"
RP = ROOT / "resource_pack"
NS = "emoemcmenpro"
COMMIT = "75ac1330aa1ad38894777f8b8a6ebecddc4dcc55"
VERSION = [1, 2, 12]
MATERIALS = ("oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "iron")
ZH = ("\u6a61\u6728", "\u4e91\u6749\u6728", "\u767d\u6866\u6728", "\u4e1b\u6797\u6728", "\u91d1\u5408\u6b22\u6728", "\u6df1\u8272\u6a61\u6728", "\u94c1")
STATE = {key: NS + ":" + key for key in ("facing", "open", "hinge", "upper", "powered", "half")}


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def copy(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def rotate_point(x, z, facing):
    for _ in range(facing):
        x, z = -z, x
    return x, z


def rotate_box(origin, size, facing):
    x, y, z = origin
    dx, dy, dz = size
    corners = [rotate_point(a, b, facing) for a in (x, x + dx) for b in (z, z + dz)]
    xs, zs = zip(*corners)
    return {"origin": [min(xs), y, min(zs)], "size": [max(xs) - min(xs), dy, max(zs) - min(zs)]}


def uv_rect(uv, size):
    return {"uv": uv, "uv_size": size}


def cube(box, faces, facing=0):
    directions = ("north", "east", "south", "west")
    rotated = {}
    for direction, uv in faces.items():
        if direction in directions:
            direction = directions[(directions.index(direction) + facing) % 4]
        rotated[direction] = uv
    return dict(box, uv=rotated)


def door_cube(facing, opened, hinge, upper, item=False):
    v = 0 if upper else 16
    if item:
        # Scale both halves by 15/16 about y=8; the engine caps total span at 30.
        origin, size = [-7.5, 15 * upper - 7, -1.40625], [15, 15, 2.8125]
    elif opened:
        # LEFT[facing] points toward the meeting edge of a hinge=1 leaf.
        origin, size = ([-8, 0, -8] if hinge else [5, 0, -8]), [3, 16, 16]
    else:
        origin, size = [-8, 0, -8], [16, 16, 3]
    # North U starts at high X; source U=0 must stay on the outer hinge.
    mirrored = bool(hinge)
    front = uv_rect([16 if mirrored else 0, v], [-16 if mirrored else 16, 16])
    back = uv_rect([0 if mirrored else 16, v], [16 if mirrored else -16, 16])
    edge = uv_rect([0, v], [3, 16])
    if opened:
        faces = {"east": front if hinge else back, "west": back if hinge else front,
                 "north": edge, "south": edge,
                 "up": uv_rect([0, v], [3, 16]), "down": uv_rect([13, v], [3, 16])}
    else:
        faces = {"north": front, "south": back, "east": edge, "west": edge,
                 "up": uv_rect([0, v], [16, 3]), "down": uv_rect([0, v + 13], [16, 3])}
    # The two halves meet exactly; omit both internal caps to avoid Z-fighting.
    del faces["down" if upper else "up"]
    return cube(rotate_box(origin, size, facing), faces, facing)


def trap_cube(facing, opened, half):
    if opened:
        origin, size = [-8, 0, 5], [16, 16, 3]
        faces = {"north": uv_rect([0, 0], [16, 16]), "south": uv_rect([16, 0], [-16, 16]),
                 "east": uv_rect([16, 0], [3, 16]), "west": uv_rect([29, 0], [3, 16]),
                 "up": uv_rect([16, 0], [16, 3]), "down": uv_rect([16, 13], [16, 3])}
    else:
        origin, size = [-8, 13 if half else 0, -8], [16, 3, 16]
        faces = {"up": uv_rect([0, 0], [16, 16]), "down": uv_rect([0, 16], [16, -16]),
                 "north": uv_rect([16, 0], [16, 3]), "south": uv_rect([16, 0], [16, 3]),
                 "east": uv_rect([16, 0], [16, 3]), "west": uv_rect([16, 0], [16, 3])}
    return cube(rotate_box(origin, size, facing), faces, facing)


def geometry(identifier, cubes, facing=0):
    return {"description": {"identifier": identifier, "texture_width": 32, "texture_height": 32,
                            "visible_bounds_width": 2, "visible_bounds_height": 3,
                            "visible_bounds_offset": [0, 1, 0]},
            "bones": [{"name": "root", "pivot": [0, 0, 0], "rotation": [0, -90 * facing, 0], "cubes": cubes}]}


def condition(values):
    return " && ".join("q.block_state('%s') == %d" % (STATE[key], value) for key, value in values.items())


def visual_components(identifier, model, facing):
    box = rotate_box(model["origin"], model["size"], facing)
    return {"minecraft:geometry": identifier, "minecraft:collision_box": box, "minecraft:selection_box": box}


def make_block(material, trap, models):
    local = material + ("_glasstrapdoor" if trap else "_glassdoor_block")
    ident = NS + ":" + local
    texture = NS + ":" + material + ("_glasstrapdoor" if trap else "_glassdoor")
    permutations = []
    for facing in range(4):
        for opened in range(2):
            for bit in range(2):
                for upper in (range(1) if trap else range(2)):
                    values = {"facing": facing, "open": opened, "half" if trap else "hinge": bit}
                    if not trap:
                        values["upper"] = upper
                    suffix = "trap_%d_%d_%d" % (facing, opened, bit) if trap else "door_%d_%d_%d_%d" % (facing, opened, bit, upper)
                    geo_id = "geometry.glassdoors." + suffix
                    model = models[geo_id]["bones"][0]["cubes"][0]
                    visual = visual_components(geo_id, model, facing)
                    visual["netease:pathable"] = {"value": bool(opened)}
                    permutations.append({"condition": condition(values), "components": visual})
    states = {STATE["facing"]: list(range(4)), STATE["open"]: [0, 1], STATE["powered"]: [0, 1]}
    states[STATE["half" if trap else "hinge"]] = [0, 1]
    if not trap:
        states[STATE["upper"]] = [0, 1]
    # Cull inward-facing caps visible through the glass; both exterior faces remain.
    instances = {"*": {"texture": texture, "render_method": "alpha_test_single_sided", "ambient_occlusion": False}}
    components = dict(permutations[0]["components"])
    components.update({"minecraft:material_instances": instances,
                       "minecraft:destructible_by_mining": {"seconds_to_destroy": 5.0 if material == "iron" else 3.0},
                       "minecraft:destructible_by_explosion": {"explosion_resistance": 5.0 if material == "iron" else 3.0},
                       "minecraft:light_dampening": 0, "minecraft:friction": 0.6,
                       "minecraft:loot": "loot_tables/empty.json",
                       "netease:listen_block_remove": {"value": True},
                       "netease:neighborchanged_sendto_script": {"value": True},
                       "netease:redstone": {"type": "consumer", "strength": 0},
                       "netease:redstone_property": {"value": "break_on_push"},
                       "netease:solid": {"value": False}, "netease:pathable": {"value": False},
                       "netease:water_destory": {"value": False}})
    components["minecraft:item_visual"] = {"geometry": "geometry.glassdoors.trap_0_0_0" if trap else "geometry.glassdoors.door_item",
                                            "material_instances": instances}
    if trap:
        del components["netease:water_destory"]
        components["netease:water_source"] = {"value": True}
    components["netease:tier"] = {"digger": "pickaxe" if material == "iron" else "hatchet",
                                  "level": 0, "destroy_special": material == "iron"}
    dump(BP / "blocks" / (local + ".json"), {"format_version": "1.21.60", "minecraft:block": {
        "description": {"identifier": ident, "category": "glass_doors" if trap else "none", "states": states},
        "components": components, "permutations": permutations}})


def build_models():
    models = {}
    for facing in range(4):
        for opened in range(2):
            for bit in range(2):
                ident = "geometry.glassdoors.trap_%d_%d_%d" % (facing, opened, bit)
                models[ident] = geometry(ident, [trap_cube(0, opened, bit)], facing)
                for upper in range(2):
                    ident = "geometry.glassdoors.door_%d_%d_%d_%d" % (facing, opened, bit, upper)
                    models[ident] = geometry(ident, [door_cube(0, opened, bit, upper)], facing)
    ident = "geometry.glassdoors.door_item"
    models[ident] = geometry(ident, [door_cube(0, 0, 0, upper, item=True) for upper in range(2)])
    return models


def build(source, reset_shared=False):
    if (BP / "glassDoorsScripts/macaw_catalogue.py").exists() and not reset_shared:
        raise ValueError("Macaw registrations are present. Use --geometry-only, or --reset-shared-registrations "
                         "and immediately rebuild Macaw's Doors and More Trapdoor after this full generation.")
    sha = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if sha != COMMIT:
        raise ValueError("Upstream commit differs from pinned commit: " + sha)
    assets = source / "src/main/resources/assets/glassdoor"
    source_hashes, models = {}, build_models()
    dump(RP / "models/blocks/glass_doors.geo.json", {"format_version": "1.12.0", "minecraft:geometry": list(models.values())})
    terrain, item_textures, block_sounds = {}, {}, {"format_version": "1.21.60"}
    lang_en, lang_zh, door_ids, trap_ids = [], [], [], []
    for material, zh in zip(MATERIALS, ZH):
        for trap in (False, True):
            local = material + ("_glasstrapdoor" if trap else "_glassdoor")
            ident = NS + ":" + local
            (trap_ids if trap else door_ids).append(ident)
            make_block(material, trap, models)
            atlas = Image.new("RGBA", (32, 32))
            paths = [assets / "textures/block" / (material + "_glasstrapdoor.png")] if trap else [
                assets / "textures/block" / (material + "_door_top.png"), assets / "textures/block" / (material + "_door_bottom.png")]
            for index, path in enumerate(paths):
                source_hashes[path.relative_to(source).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
                with Image.open(path) as image:
                    if image.size != (16, 16):
                        raise ValueError("Expected a 16x16 upstream texture: " + str(path))
                    atlas.paste(image.convert("RGBA"), (0, index * 16))
            if trap:
                # Side faces use the solid frame, not the transparent glass face.
                edge = atlas.crop((0, 0, 16, 1)).resize((16, 16), Image.Resampling.NEAREST)
                atlas.paste(edge, (16, 0))
            destination = RP / "textures/blocks/glass_doors" / (local + ".png")
            destination.parent.mkdir(parents=True, exist_ok=True)
            atlas.save(destination)
            terrain[ident] = {"textures": "textures/blocks/glass_doors/" + local}
            block_sounds[ident if trap else ident + "_block"] = {"sound": "metal" if material == "iron" else "wood"}
            if not trap:
                icon = assets / "textures/item" / (material + "_door.png")
                copy(icon, RP / "textures/items/glass_doors" / (local + ".png"))
                source_hashes[icon.relative_to(source).as_posix()] = hashlib.sha256(icon.read_bytes()).hexdigest()
                item_textures[ident] = {"textures": "textures/items/glass_doors/" + local}
                dump(BP / "netease_items_beh" / (local + ".json"), {"format_version": "1.10", "minecraft:item": {
                    "description": {"identifier": ident, "category": "glass_doors"}, "components": {"minecraft:max_stack_size": 64}}})
                dump(RP / "netease_items_res" / (local + ".json"), {"format_version": "1.10", "minecraft:item": {
                    "description": {"identifier": ident}, "components": {"minecraft:icon": ident}}})
            english = material.replace("_", " ").title() + (" Glass Trapdoor" if trap else " Glass Door")
            chinese = zh + ("\u73bb\u7483\u6d3b\u677f\u95e8" if trap else "\u73bb\u7483\u95e8")
            for prefix in ("item", "tile"):
                lang_en.append(prefix + "." + ident + ".name=" + english)
                lang_zh.append(prefix + "." + ident + ".name=" + chinese)
            if not trap:
                lang_en.append("tile." + ident + "_block.name=" + english)
                lang_zh.append("tile." + ident + "_block.name=" + chinese)
            vanilla = "minecraft:" + ("wooden" if material == "oak" else material) + ("_trapdoor" if trap else "_door")
            if trap and material == "oak":
                vanilla = "minecraft:trapdoor"
            for reverse in (False, True):
                recipe = local + ("_reverse" if reverse else "")
                ingredients = [{"item": ident}] if reverse else [{"item": vanilla}, {"item": "minecraft:glass_pane"}]
                dump(BP / "recipes" / (recipe + ".json"), {"format_version": "1.20.10", "minecraft:recipe_shapeless": {
                    "description": {"identifier": NS + ":" + recipe}, "tags": ["crafting_table"],
                    "unlock": {"context": "AlwaysUnlocked"}, "ingredients": ingredients,
                    "result": {"item": vanilla if reverse else ident, "count": 1}}})
    dump(RP / "textures/terrain_texture.json", {"resource_pack_name": "glass_doors", "texture_name": "atlas.terrain", "padding": 8,
                                               "num_mip_levels": 4, "texture_data": terrain})
    dump(RP / "textures/item_texture.json", {"resource_pack_name": "glass_doors", "texture_name": "atlas.items", "texture_data": item_textures})
    dump(RP / "blocks.json", block_sounds)
    dump(BP / "loot_tables/empty.json", {"pools": []})
    dump(BP / "netease_tab/category_config.json", {"category": [{"name": "glass_doors", "labelText": "itemCategory.name.glass_doors",
                                                               "icon": "textures/ui/glass_doors_tab", "sort_by_identifier": False}]})
    dump(BP / "netease_group/group_config.json", {"groups": [
        {"group_name": "itemGroup.name.glass_doors.doors", "icon": door_ids[0], "list": door_ids},
        {"group_name": "itemGroup.name.glass_doors.trapdoors", "icon": trap_ids[0], "list": trap_ids}]})
    copy(assets / "textures/item/oak_door.png", RP / "textures/ui/glass_doors_tab.png")
    for code, lines, labels in (("en_US", lang_en, ("\u95e8++", "Glass Doors", "Glass Trapdoors")),
                               ("zh_CN", lang_zh, ("\u95e8++", "\u73bb\u7483\u95e8", "\u73bb\u7483\u6d3b\u677f\u95e8"))):
        lines.extend(["itemCategory.name.glass_doors=" + labels[0], "itemGroup.name.glass_doors.doors=" + labels[1],
                      "itemGroup.name.glass_doors.trapdoors=" + labels[2]])
        path = RP / "texts" / (code + ".lang")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    dump(RP / "texts/languages.json", ["en_US", "zh_CN"])
    for pack, name in ((BP, "Glass Doors - Behavior"), (RP, "Glass Doors - Resources")):
        manifest = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
        manifest["header"].update(name=name, description="Glass-Doors 1.18 NetEase port; original by kyrptonaught (MIT).",
                                  version=VERSION, min_engine_version=[1, 21, 60])
        for module in manifest["modules"]:
            module["version"] = VERSION
        if pack == BP:
            rp_manifest = json.loads((RP / "manifest.json").read_text(encoding="utf-8"))
            manifest["dependencies"] = [{"uuid": rp_manifest["header"]["uuid"], "version": VERSION}]
        manifest["metadata"] = {"authors": ["kyrptonaught", "thefirethirteen"], "url": "https://github.com/kyrptonaught/Glass-Doors"}
        dump(pack / "manifest.json", manifest)
        copy(assets / "icon.png", pack / "pack_icon.png")
        copy(source / "LICENSE", pack / "LICENSE_GLASS_DOORS.txt")
    copy(source / "LICENSE", ROOT / "THIRD_PARTY_LICENSE_GLASS_DOORS.txt")
    dump(ROOT / "docs/upstream.json", {"repository": "https://github.com/kyrptonaught/Glass-Doors", "branch": "1.18", "commit": COMMIT,
                                       "mod_version": "2.0.0-1.18", "license": "MIT", "textures_sha256": source_hashes,
                                       "trapdoor_edge_note": "Solid edge sampled from upstream frame; no Minecraft game textures redistributed."})
    print("Generated 14 blocks, 7 door items, 28 recipes, 49 geometries and upstream textures.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", help="Glass-Doors checkout pinned to the documented 1.18 commit")
    parser.add_argument("--geometry-only", action="store_true", help="Regenerate only the geometry file, without upstream assets")
    parser.add_argument("--reset-shared-registrations", action="store_true",
                        help="Allow full generation to reset shared registrations; rebuild Macaw's Doors next")
    args = parser.parse_args()
    if args.geometry_only:
        dump(RP / "models/blocks/glass_doors.geo.json", {"format_version": "1.12.0", "minecraft:geometry": list(build_models().values())})
        print("Regenerated 49 geometries only.")
    elif args.source is None:
        parser.error("source is required unless --geometry-only is used")
    else:
        build(args.source.resolve(), reset_shared=args.reset_shared_registrations)
