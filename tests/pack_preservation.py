"""Allow only enumerated loading, water, creative-tab and item-size changes."""

import copy
import hashlib
import io
import json
import zipfile


def archived_1_2_5(root):
    """Freeze previous release audits; the live pack is checked against this next."""
    return archived_pack(root, "1.2.5")


def archived_pack(root, version):
    result = {}
    with zipfile.ZipFile(root / ("dist/MenPro_NetEase_" + version + "_LocalTest.mcaddon")) as addon:
        for name in addon.namelist():
            key = "behavior_pack" if "Behavior" in name else "resource_pack"
            with zipfile.ZipFile(io.BytesIO(addon.read(name))) as pack:
                result[key] = {path: pack.read(path) for path in pack.namelist() if not path.endswith("/")}
    return result

EMPTY_ID = "geometry.macaw.aaf2fe92cee6e8dedd4c"
RETRACTED_BONE = {
    "name": "retracted_panel", "pivot": [0, 0, 0], "rotation": [0, 0, 0],
    "cubes": [{"origin": [0, 8, 0], "size": [1, 1, 1],
               "uv": {face: {"uv": [2, 2], "uv_size": [1, 1]}
                      for face in ("north", "south", "east", "west", "up", "down")}}],
}
RETRACTED_ID = "geometry.macaw." + hashlib.sha256(
    json.dumps(RETRACTED_BONE, sort_keys=True).encode()).hexdigest()[:20]
RETRACTED_COMPONENT = {"identifier": RETRACTED_ID, "bone_visibility": {"retracted_panel": False}}


def fix_archived_water_components(test, path, expected):
    test.assertTrue(path.startswith("blocks/mt_") or
                    (path.startswith("blocks/") and path.endswith("_glasstrapdoor.json")), path)
    components = expected["minecraft:block"]["components"]
    test.assertEqual(components["netease:water_source"], {"value": True}, path)
    test.assertEqual(components.pop("netease:water_destory"), {"value": False}, path)


def fix_archived_creative_category(test, path, expected):
    entry = expected.get("minecraft:block", expected.get("minecraft:item", {}))
    description = entry.get("description", {})
    category = description.get("category")
    if category not in ("macaw_doors", "moretrapdoors"):
        return False
    prefix = "mcw_" if category == "macaw_doors" else "mt_"
    test.assertTrue(path.startswith(("blocks/" + prefix, "netease_items_beh/" + prefix)), path)
    test.assertFalse(description["identifier"].endswith("_block"), path)
    description["category"] = "glass_doors"
    return True


def assert_creative_tab_change(test, path, current, previous):
    if path == "netease_tab/category_config.json":
        expected = json.loads(previous)
        test.assertEqual([entry["name"] for entry in expected["category"]],
                         ["glass_doors", "macaw_doors", "moretrapdoors"])
        expected["category"] = expected["category"][:1]
        test.assertEqual(json.loads(current), expected, path)
        return True
    if path in ("texts/zh_CN.lang", "texts/en_US.lang"):
        text = previous.decode("utf8")
        newline = "\r\n" if "\r\n" in text else "\n"
        lines = text.splitlines()
        expected = []
        changed = 0
        for line in lines:
            if line.startswith("itemCategory.name.glass_doors="):
                expected.append("itemCategory.name.glass_doors=\u95e8++")
                changed += 1
            elif line.startswith(("itemCategory.name.macaw_doors=", "itemCategory.name.moretrapdoors=")):
                changed += 1
            else:
                expected.append(line)
        test.assertEqual(changed, 3, path)
        test.assertEqual(current.decode("utf8"), newline.join(expected) + newline, path)
        return True
    if path.startswith(("blocks/", "netease_items_beh/")):
        expected = json.loads(previous)
        if fix_archived_creative_category(test, path, expected):
            test.assertEqual(json.loads(current), expected, path)
            return True
    return False


def assert_glass_item_geometry_change(test, path, current, previous, centered=True):
    if path != "models/blocks/glass_doors.geo.json":
        return False
    expected = json.loads(previous)
    item = next(m for m in expected["minecraft:geometry"]
                if m["description"]["identifier"] == "geometry.glassdoors.door_item")
    test.assertEqual(len(item["bones"]), 1, path)
    test.assertEqual(len(item["bones"][0]["cubes"]), 2, path)
    for upper, cube in enumerate(item["bones"][0]["cubes"]):
        test.assertEqual(cube["origin"], [-8, 16 * upper - (8 if centered else 0), -1.5], path)
        test.assertEqual(cube["size"], [16, 16, 3], path)
        cube["origin"] = [-7.5, 15 * upper - 7, -1.40625]
        cube["size"] = [15, 15, 2.8125]
    test.assertEqual(json.loads(current), expected, path)
    return True


def assert_preserved(test, path, current, previous):
    if path == "models/blocks/glass_doors.geo.json":
        assert_glass_item_geometry_change(test, path, current, previous, centered=False)
    elif path == "models/blocks/macaw_doors.geo.json":
        expected = json.loads(previous)
        empty = next(m for m in expected["minecraft:geometry"] if m["description"]["identifier"] == EMPTY_ID)
        test.assertEqual(empty["bones"][0]["cubes"], [])
        empty["description"]["identifier"] = RETRACTED_ID
        empty["bones"] = [copy.deepcopy(RETRACTED_BONE)]
        test.assertEqual(json.loads(current), expected, path)
    elif path.startswith("recipes/"):
        expected = json.loads(previous)
        recipe = expected.get("minecraft:recipe_shaped", expected.get("minecraft:recipe_shapeless"))
        test.assertEqual(recipe["unlock"], [{"context": "AlwaysUnlocked"}])
        recipe["unlock"] = {"context": "AlwaysUnlocked"}
        test.assertEqual(json.loads(current), expected, path)
    elif path.startswith("blocks/mcw_"):
        expected = json.loads(previous)
        block = expected["minecraft:block"]
        for visual in [block["components"]] + [p["components"] for p in block["permutations"]]:
            if visual["minecraft:geometry"] == EMPTY_ID:
                test.assertIs(visual["minecraft:collision_box"], False)
                visual["minecraft:geometry"] = copy.deepcopy(RETRACTED_COMPONENT)
        fix_archived_creative_category(test, path, expected)
        test.assertEqual(json.loads(current), expected, path)
    elif path.startswith("blocks/mt_") or (path.startswith("blocks/") and path.endswith("_glasstrapdoor.json")):
        expected = json.loads(previous)
        fix_archived_water_components(test, path, expected)
        fix_archived_creative_category(test, path, expected)
        test.assertEqual(json.loads(current), expected, path)
    elif assert_creative_tab_change(test, path, current, previous):
        pass
    else:
        test.assertEqual(current, previous, path)
