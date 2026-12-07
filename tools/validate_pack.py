"""Validate resource closure, state budgets, Python 2 grammar and the pinned port."""

import argparse
import itertools
import json
import math
import re
import warnings
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BP, RP = ROOT / "behavior_pack", ROOT / "resource_pack"
BASELINE = (1, 21, 120)
WATER_COMPONENTS = ("netease:water_destory", "netease:water_only",
                    "netease:water_source", "netease:water_flow_source")


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def version(value):
    if isinstance(value, str):
        value = value.split(".")
    return tuple(int(v) for v in value[:3])


def check_door_faces(model_cube, upper, identifier):
    faces = set(model_cube["uv"])
    internal = "down" if upper else "up"
    exterior = "up" if upper else "down"
    check(internal not in faces, "Door has an internal seam face: " + identifier)
    check(faces == {"north", "south", "east", "west", exterior}, "Door exterior faces missing: " + identifier)


def check_glass_material(instances, identifier):
    for instance in instances.values():
        check(instance.get("render_method") == "alpha_test_single_sided",
              "Glass must cull backfaces to hide inward caps: " + identifier)
        check(instance.get("ambient_occlusion") is False, "Glass must disable ambient occlusion: " + identifier)


def check_water_components(block, identifier):
    base = block["components"]
    # A false value still registers a component; check effective permutations too.
    for override in [{}] + [entry["components"] for entry in block.get("permutations", [])]:
        effective = dict(base, **override)
        active = [key for key in WATER_COMPONENTS if key in effective]
        check(len(active) <= 1, "Conflicting water components (WaterDestroyComponent): " +
              identifier + " " + ", ".join(active))
        for key in active:
            value = effective[key]
            check(isinstance(value, dict) and type(value.get("value")) is bool,
                  "Invalid water component value: " + identifier + " " + key)


def check_recipe_unlock(recipe, format_version, identifier):
    unlock = recipe.get("unlock")
    if version(format_version) < (1, 20, 0) and unlock is None:
        return
    check(bool(unlock), "Recipe unlock missing: " + identifier)
    if isinstance(unlock, dict):
        check(version(format_version) >= (1, 20, 10) and unlock == {"context": "AlwaysUnlocked"},
              "Invalid recipe unlock context: " + identifier)
        return
    check(isinstance(unlock, list), "Invalid recipe unlock shape: " + identifier)
    for ingredient in unlock:
        check(isinstance(ingredient, dict) and "context" not in ingredient and
              len(set(ingredient) & {"item", "tag"}) == 1 and
              isinstance(ingredient.get("item", ingredient.get("tag")), str) and
              bool(ingredient.get("item", ingredient.get("tag"))),
              "Invalid recipe unlock ingredient (context must be an object): " + identifier)


def check_creative_tab(config, descriptions, groups, localizations, resource_pack):
    categories = config["category"]
    check(len(categories) == 1, "Expected one creative tab")
    tab = categories[0]
    check(tab["name"] == "glass_doors" and tab["labelText"] == "itemCategory.name.glass_doors",
          "Unexpected creative tab name or label key")
    check(tab.get("sort_by_identifier") is False, "Creative group order must be retained")
    check((resource_pack / (tab["icon"] + ".png")).is_file(), "Missing creative tab icon")
    visible = set()
    for description in descriptions:
        ident = description["identifier"]
        expected = "none" if ident.endswith("_block") else tab["name"]
        check(description.get("category") == expected, "Wrong creative category: " + ident)
        if expected != "none":
            visible.add(ident)
    grouped = [ident for group in groups for ident in group["list"]]
    check(len(grouped) == len(set(grouped)), "Duplicate creative group item")
    check(set(grouped) == visible, "Creative groups must cover every visible item exactly once")
    check(all(group["icon"] in visible for group in groups), "Invalid creative group icon")
    for code, labels in localizations.items():
        category_keys = {key for key in labels if key.startswith("itemCategory.name.")}
        check(category_keys == {tab["labelText"]} and labels.get(tab["labelText"]) == "\u95e8++",
              "Creative tab must be named \u95e8++ in every locale: " + code)
        check(all(labels.get(group["group_name"]) for group in groups),
              "Missing creative group localization: " + code)
    return len(visible)


def rotate_vertex(point, node):
    pivot = node.get("pivot", [0, 0, 0])
    x, y, z = [a - b for a, b in zip(point, pivot)]
    # Convert Bedrock JSON angles to a right-handed matrix in JSON model space.
    rx, ry, rz = [math.radians(sign * value) for sign, value in
                  zip((-1, 1, -1), node.get("rotation", [0, 0, 0]))]
    y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
    x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
    x, y = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
    return [x + pivot[0], y + pivot[1], z + pivot[2]]


def check_geometry_bounds(model, item=False):
    identifier = model["description"]["identifier"]
    boxes = []
    for bone in model["bones"]:
        check("parent" not in bone, "Geometry bounds checker requires root bones: " + identifier)
        for cube in bone.get("cubes", []):
            check(all(math.isfinite(value) for value in cube["origin"] + cube["size"]) and
                  all(value >= 0 for value in cube["size"]), "Invalid geometry dimensions: " + identifier)
            points = [rotate_vertex(rotate_vertex([a + b for a, b in zip(cube["origin"], offset)], cube), bone)
                      for offset in itertools.product(*[(0, size) for size in cube["size"]])]
            boxes.append(([min(p[i] for p in points) for i in range(3)],
                          [max(p[i] for p in points) for i in range(3)]))
    check(boxes, "Empty block geometry: " + identifier)
    low = [min(box[0][i] for box in boxes) for i in range(3)]
    high = [max(box[1][i] for box in boxes) for i in range(3)]
    # Block space 0..1 maps to model space x/z=-8..8 and y=0..16.
    check(all(low[i] <= limit + 1e-6 and high[i] >= start - 1e-6
              for i, (start, limit) in enumerate(((-8, 8), (0, 16), (-8, 8)))),
          "Geometry does not intersect the unit cube: " + identifier)
    if item:
        limits = ((-22, 22), (-14, 30), (-22, 22))
        check(all(start - 1e-6 <= low[i] and high[i] <= limit + 1e-6
                  for low, high in boxes for i, (start, limit) in enumerate(limits)),
              "Item geometry exceeds engine bounds: " + identifier)
    # Translation cannot fix total span; include every cube after both rotations.
    for axis, start, end in zip("xyz", low, high):
        check(end - start <= 30 + 1e-6,
              "Geometry total span exceeds 30 model units on axis " + axis + ": " + identifier)
    return low, high


def geometry_identifier(reference):
    return reference["identifier"] if isinstance(reference, dict) else reference


def check_geometry_reference(reference, models):
    identifier = geometry_identifier(reference)
    check(identifier in models, "Missing geometry: " + str(identifier))
    names = {bone["name"] for bone in models[identifier]["bones"]}
    visibility = reference.get("bone_visibility", {}) if isinstance(reference, dict) else {}
    check(set(visibility) <= names, "Unknown visibility bone: " + identifier)
    check(all(isinstance(value, (bool, str)) for value in visibility.values()),
          "Invalid bone visibility: " + identifier)
    if "retracted_panel" in names:
        check(visibility.get("retracted_panel") is False, "Retracted panel must be hidden: " + identifier)
    return identifier


def validate(vanilla_data=None):
    files = []
    for pack in (BP, RP):
        for path in pack.rglob("*.json"):
            data = load(path)
            files.append(path)
            if isinstance(data, dict) and "format_version" in data and isinstance(data["format_version"], str):
                check(version(data["format_version"]) <= BASELINE, "Content version exceeds runtime: " + str(path))
    bp_manifest, rp_manifest = load(BP / "manifest.json"), load(RP / "manifest.json")
    check(bp_manifest["header"]["version"] == rp_manifest["header"]["version"], "Pack versions differ")
    for manifest in (bp_manifest, rp_manifest):
        check(version(manifest["header"]["min_engine_version"]) <= BASELINE, "Pack requires a newer runtime")
        check(all(module["version"] == manifest["header"]["version"] for module in manifest["modules"]), "Module version mismatch")
    check(bp_manifest["dependencies"] == [{"uuid": rp_manifest["header"]["uuid"], "version": rp_manifest["header"]["version"]}], "Resource dependency mismatch")
    uuids = [data["header"]["uuid"] for data in (bp_manifest, rp_manifest)]
    uuids += [module["uuid"] for data in (bp_manifest, rp_manifest) for module in data["modules"]]
    check(len(uuids) == len(set(uuids)), "Duplicate pack UUID")
    geometry, geometry_bounds = {}, {}
    for path in RP.joinpath("models/blocks").glob("*.geo.json"):
        for entry in load(path)["minecraft:geometry"]:
            ident = entry["description"]["identifier"]
            check(ident not in geometry, "Duplicate geometry: " + ident)
            geometry[ident] = entry
            geometry_bounds[ident] = check_geometry_bounds(entry)
    check(sum(ident.startswith("geometry.glassdoors.") for ident in geometry) == 49, "Expected 49 Glass Doors geometries")
    for identifier, model in geometry.items():
        cubes = model["bones"][0]["cubes"]
        if identifier == "geometry.glassdoors.door_item":
            check(len(cubes) == 2, "Door item must contain both halves")
            for upper, model_cube in enumerate(cubes):
                check_door_faces(model_cube, upper, identifier)
        elif identifier.startswith("geometry.glassdoors.door_"):
            check(len(cubes) == 1, "Door state must contain one half: " + identifier)
            check_door_faces(cubes[0], int(identifier.rsplit("_", 1)[1]), identifier)
    terrain = load(RP / "textures/terrain_texture.json")["texture_data"]
    items = load(RP / "textures/item_texture.json")["texture_data"]
    more_report_path = ROOT / "docs/moretrapdoor_upstream.json"
    more_report = load(more_report_path) if more_report_path.exists() else None
    vanilla_dependencies = set()
    for definition in list(terrain.values()) + list(items.values()):
        texture_path = RP / (definition["textures"] + ".png")
        if not texture_path.is_file():
            from build_macaw_doors import VANILLA_TEXTURES
            allowed = set(VANILLA_TEXTURES.values())
            if more_report:
                allowed.update(more_report["native_texture_paths"])
            check(definition["textures"] in allowed, "Missing atlas texture: " + definition["textures"])
            vanilla_dependencies.add(definition["textures"])
            if vanilla_data is not None:
                native_path = vanilla_data / "resource_packs/vanilla" / definition["textures"]
                check(native_path.with_suffix(".png").is_file() or native_path.with_suffix(".tga").is_file(),
                      "Installed vanilla texture missing: " + definition["textures"])
    for path in RP.joinpath("textures").rglob("*.png"):
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            if "glass_doors" in path.parts and "blocks" in path.parts:
                check(image.size == (32, 32), "Block atlas must be 32x32")
                alpha = image.convert("RGBA").getchannel("A")
                check(alpha.getextrema() == (0, 255), "Glass must preserve transparent and opaque pixels")
            if "macaw" in path.parts and "blocks" in path.parts:
                check(image.size == (256, 256), "Macaw atlas must be 256x256")
                if "bark_glass" not in path.name and "stem_glass" not in path.name:
                    check(image.convert("RGBA").getchannel("A").getextrema() == (0, 255), "Macaw atlas is empty")
    block_ids, item_ids = set(), set()
    descriptions = []
    max_bits, water_source_blocks = 0, 0
    for path in BP.joinpath("blocks").glob("*.json"):
        block = load(path)["minecraft:block"]
        description, components = block["description"], block["components"]
        descriptions.append(description)
        ident = description["identifier"]
        macaw = ":mcw_" in ident
        more_trapdoor = ":mt_" in ident
        check_water_components(block, ident)
        trapdoor = more_trapdoor or ident.endswith("_glasstrapdoor")
        water_component = "netease:water_source" if trapdoor else "netease:water_destory"
        check(components.get(water_component) == {"value": trapdoor},
              "Door water policy changed: " + ident)
        water_source_blocks += int(trapdoor)
        check(ident not in block_ids, "Duplicate block identifier")
        block_ids.add(ident)
        if not ident.endswith("_block"):
            item_ids.add(ident)
        states = description["states"]
        check(all(0 < len(values) <= 16 for values in states.values()), "Invalid state enum")
        bits = sum((len(values) - 1).bit_length() for values in states.values())
        max_bits = max(max_bits, bits)
        check(bits <= 16, "Exceeded state budget")
        check((BP / components["minecraft:loot"]).is_file(), "Missing loot table")
        for visual in [components] + [p["components"] for p in block["permutations"]]:
            model_identifier = check_geometry_reference(visual["minecraft:geometry"], geometry)
            box = visual["minecraft:collision_box"]
            selection = visual["minecraft:selection_box"]
            if any(bone["name"] == "retracted_panel" for bone in geometry[model_identifier]["bones"]):
                check(box is False, "Retracted panel must not collide: " + ident)
            for volume in (box, selection):
                if volume is False:
                    check(macaw, "Unexpected disabled glass collision")
                    continue
                check(all(0 < size <= 16 for size in volume["size"]), "Invalid collision size")
                check(-8 <= volume["origin"][0] <= 8 and -8 <= volume["origin"][2] <= 8, "Collision exceeds block")
            if more_trapdoor:
                check(box == selection, "Trapdoor collision and selection differ: " + ident)
                low, high = geometry_bounds[model_identifier]
                check(all(math.isclose(a, b, abs_tol=1e-6) for a, b in zip(low, box["origin"])) and
                      all(math.isclose(b - a, size, abs_tol=1e-6) for a, b, size in zip(low, high, box["size"])),
                      "Trapdoor geometry and selection/collision are on different sides: " + model_identifier)
                continue
            if macaw:
                continue
            check(box == selection, "Collision and selection differ")
            if not trapdoor:
                low, high = geometry_bounds[model_identifier]
                expected = {"origin": low, "size": [b - a for a, b in zip(low, high)]}
                check(all(math.isclose(a, b, abs_tol=1e-6)
                          for key in ("origin", "size") for a, b in zip(box[key], expected[key])),
                      "Glass door geometry and collision differ: " + model_identifier)
                continue
            model = geometry[model_identifier]["bones"][0]
            model_cube = model["cubes"][0]
            from build_glass_doors import rotate_box
            facing = -model["rotation"][1] // 90
            check(box == rotate_box(model_cube["origin"], model_cube["size"], facing), "Geometry/collision rotation differs")
        visuals = [components["minecraft:material_instances"]]
        if "minecraft:item_visual" in components:
            visuals.append(components["minecraft:item_visual"]["material_instances"])
            item_identifier = check_geometry_reference(components["minecraft:item_visual"]["geometry"], geometry)
            check_geometry_bounds(geometry[item_identifier], item=True)
        else:
            check(macaw and ident.endswith("_block"), "Missing block item visual")
        for instances in visuals:
            check(all(instance["texture"] in terrain for instance in instances.values()), "Missing material texture")
            if more_trapdoor:
                check(all(instance["render_method"] in ("blend", "alpha_test_single_sided") and
                          instance.get("ambient_occlusion") is False for instance in instances.values()),
                      "Invalid More Trapdoor transparent material: " + ident)
            else:
                check_glass_material(instances, ident)
        rendered_states = {key: value for key, value in states.items() if not key.endswith(":powered")}
        for values in itertools.product(*rendered_states.values()):
            current = dict(zip(rendered_states, values))
            matches = 0
            for permutation in block["permutations"]:
                tests = re.findall(r"q\.block_state\('([^']+)'\) == (\d+)", permutation["condition"])
                check(tests, "Empty or unsupported permutation")
                matches += all(current.get(key) == int(value) for key, value in tests)
            check(matches == 1, "State does not have exactly one visual: " + ident + str(current))
    for path in BP.joinpath("netease_items_beh").glob("*.json"):
        item = load(path)["minecraft:item"]
        descriptions.append(item["description"])
        ident = item["description"]["identifier"]
        check(ident not in item_ids, "Item identifier collision")
        item_ids.add(ident)
        resource = load(RP / "netease_items_res" / path.name)["minecraft:item"]
        check(resource["description"]["identifier"] == ident, "Item identifier differs across packs")
        check(resource["components"]["minecraft:icon"] in items, "Missing item icon")
    macaw_report = load(ROOT / "docs/macaw_upstream.json")
    extra_blocks = more_report["registered_trapdoors"] if more_report else 0
    extra_items = extra_blocks + (more_report["frame_items"] if more_report else 0)
    check(len(block_ids) == 260 + extra_blocks and len(item_ids) == 272 + extra_items, "Block/item counts differ from reports")
    check(water_source_blocks == 7 + extra_blocks, "Waterlogged trapdoor count differs from reports")
    if more_report:
        check(extra_blocks == 300 and more_report["frame_items"] == 1, "Incomplete More Trapdoor catalogue")
        for entry in more_report["trapdoors"]:
            check(entry["item"] in item_ids and entry["block"] in block_ids, "More Trapdoor catalogue is not registered")
    check(len({entry["item"] for entry in macaw_report["doors"]}) == 246, "Incomplete Macaw door catalogue")
    for entry in macaw_report["doors"]:
        check(entry["item"] in item_ids and entry["block"] in block_ids, "Macaw catalogue is not registered")
    recipes = list(BP.joinpath("recipes").glob("*.json"))
    check(len(recipes) == 28 + macaw_report["recipe_count"] + (more_report["recipe_count"] if more_report else 0),
          "Recipe count differs from migration report")
    native_recipe_items = set()
    for path in recipes:
        data = load(path)
        recipe = data.get("minecraft:recipe_shapeless", data.get("minecraft:recipe_shaped"))
        check(recipe is not None, "Unsupported recipe type")
        check_recipe_unlock(recipe, data["format_version"], recipe["description"]["identifier"])
        ingredients = recipe.get("ingredients", list(recipe.get("key", {}).values()))
        for entry in ingredients + [recipe["result"]]:
            check(entry["item"].startswith("minecraft:") or entry["item"] in item_ids, "Recipe references an unregistered item")
            if entry["item"].startswith("minecraft:"):
                native_recipe_items.add(entry["item"] + (":" + str(entry["data"]) if "data" in entry else ""))
    if vanilla_data is not None:
        catalog = load(vanilla_data / "behavior_packs/vanilla/item_catalog/crafting_item_catalog.json")
        native_items = {item for category in catalog["minecraft:crafting_items_catalog"]["categories"]
                        for group in category["groups"] for item in group["items"]}
        check(native_recipe_items <= native_items,
              "Installed vanilla recipe items missing: " + ", ".join(sorted(native_recipe_items - native_items)))
        print("NATIVE DEPENDENCIES OK: %d recipe items; %d texture paths." %
              (len(native_recipe_items), len(vanilla_dependencies)))
    groups = load(BP / "netease_group/group_config.json")["groups"]
    for group in groups:
        check(group["icon"] in item_ids and set(group["list"]) <= item_ids, "Invalid creative group")
    localizations = {}
    for lang in ("zh_CN", "en_US"):
        text = (RP / "texts" / (lang + ".lang")).read_text(encoding="utf-8")
        entries = [line.split("=", 1) for line in text.splitlines() if "=" in line and not line.startswith("#")]
        keys = [key for key, value in entries]
        check(len(keys) == len(set(keys)), "Duplicate localization key: " + lang)
        localizations[lang] = dict(entries)
        for ident in item_ids:
            check("tile." + ident + ".name=" in text and "item." + ident + ".name=" in text, "Item lacks localization")
        for ident in block_ids:
            check("tile." + ident + ".name=" in text, "Block lacks localization")
    creative_items = check_creative_tab(load(BP / "netease_tab/category_config.json"), descriptions,
                                       groups, localizations, RP)
    check(creative_items == len(item_ids), "Creative item count differs from registered items")
    scripts = list(BP.joinpath("glassDoorsScripts").glob("*.py"))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        from lib2to3.refactor import RefactoringTool
        parser = RefactoringTool([])
    for path in scripts:
        source = path.read_text(encoding="utf-8")
        compile(source, str(path), "exec")
        parser.refactor_string(source, str(path))
    check((BP / "glassDoorsScripts/__init__.py").is_file(), "Python package missing")
    check(load(ROOT / "studio.json")["CodeEnable"], "Mod Python is disabled")
    for pack in (BP, RP):
        check((pack / "LICENSE_GLASS_DOORS.txt").is_file(), "Upstream license missing")
        check((pack / "LICENSE_MACAWS_DOORS.txt").is_file(), "Macaw license missing")
        if more_report:
            check((pack / "LICENSE_MORE_TRAPDOOR.txt").is_file(), "More Trapdoor license missing")
    sound_defs = load(RP / "sounds/sound_definitions.json")["sound_definitions"]
    for sound in sound_defs.values():
        for name in sound["sounds"]:
            check((RP / (name + ".ogg")).is_file(), "Missing Macaw sound")
    flipbook_path = RP / "textures/flipbook_textures.json"
    if flipbook_path.exists():
        for entry in load(flipbook_path):
            check(entry["atlas_tile"] in terrain, "Animated tile is not registered")
            if vanilla_data is not None:
                native = vanilla_data / "resource_packs/vanilla" / entry["flipbook_texture"]
                check(native.with_suffix(".png").is_file() or native.with_suffix(".tga").is_file(), "Missing animation texture")
    print("VALIDATION OK: %d JSON files; %d blocks; %d items; %d recipes; %d geometries; max %d state bits; %d Python 2-compatible scripts." %
          (len(files), len(block_ids), len(item_ids), len(recipes), len(geometry), max_bits, len(scripts)))
    return {"json_files": len(files), "blocks": len(block_ids), "items": len(item_ids), "recipes": len(recipes), "geometries": len(geometry),
            "max_state_bits": max_bits, "scripts": len(scripts), "runtime_baseline": "1.21.120",
            "native_dependencies_checked": vanilla_data is not None,
            "native_recipe_items": len(native_recipe_items), "vanilla_texture_paths": len(vanilla_dependencies),
            "recipe_unlock_schema_checked": True, "geometry_engine_bounds_checked": True,
            "geometry_total_span_checked": True, "geometry_max_axis_span": 30,
            "water_component_policy_checked": True, "water_source_blocks": water_source_blocks,
            "water_destory_blocks": len(block_ids) - water_source_blocks,
            "creative_tab_count": 1, "creative_tab_label": "\u95e8++",
            "creative_visible_items": creative_items, "creative_groups": len(groups),
            "bedrock_rotation_convention_checked": True,
            "moretrapdoor_selection_collision_checked": bool(more_report),
            "empty_block_geometries": 0, "retracted_panel_visibility_checked": True,
            "door_seam_internal_faces": 0, "glass_render_method": "alpha_test_single_sided", "game_tested": False}


def texture_sheet():
    materials = ("oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "iron")
    canvas = Image.new("RGB", (1008, 360), "#f3f4f5")
    draw = ImageDraw.Draw(canvas)
    draw.text((16, 12), "Glass Doors | upstream textures, nearest-neighbor preview", fill="#222222")
    for i, material in enumerate(materials):
        x = 24 + i * 140
        draw.text((x, 42), material.replace("_", " "), fill="#222222")
        for y in range(70, 334, 8):
            for dx in range(0, 96, 8):
                draw.rectangle((x + dx, y, x + dx + 7, y + 7), fill="#d5dadd" if ((y - 70) // 8 + dx // 8) % 2 else "#ffffff")
        atlas = Image.open(RP / "textures/blocks/glass_doors" / (material + "_glassdoor.png")).convert("RGBA")
        door = Image.new("RGBA", (16, 32))
        door.paste(atlas.crop((0, 0, 16, 16)), (0, 0))
        door.paste(atlas.crop((0, 16, 16, 32)), (0, 16))
        door = door.resize((96, 192), Image.Resampling.NEAREST)
        canvas.paste(door, (x, 70), door)
        trap = Image.open(RP / "textures/blocks/glass_doors" / (material + "_glasstrapdoor.png")).convert("RGBA").crop((0, 0, 16, 16))
        trap = trap.resize((64, 64), Image.Resampling.NEAREST)
        canvas.paste(trap, (x + 16, 270), trap)
    output = ROOT / "docs/textures-preview.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vanilla-data", type=Path, help="Installed runtime data directory, for native dependency checks")
    result = validate(parser.parse_args().vanilla_data)
    texture_sheet()
    (ROOT / "docs/validation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
