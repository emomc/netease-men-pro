"""Offline textured More Trapdoor QA, including upper/lower states and item views."""

import argparse
import itertools
import json
import math

import numpy as np
from PIL import Image, ImageDraw

from build_glass_doors import BP, RP, ROOT
from preview_macaw_models import NORMALS, rasterize, vertices


def rotation(angles):
    x, y, z = [math.radians(sign * value) for sign, value in zip((-1, 1, -1), angles)]
    rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    return rz @ ry @ rx


def texture_image(path, vanilla, animated=False):
    file = next((base / (path + suffix) for base in (RP, vanilla) for suffix in (".png", ".tga")
                 if (base / (path + suffix)).is_file()), None)
    if file is None:
        raise ValueError("Missing preview texture: " + path)
    image = Image.open(file).convert("RGBA")
    if animated:
        side = image.width // 2 if path.endswith("lava_flow") else image.width
        image = image.crop((0, 0, side, side))
    return np.array(image)


def render(entry, facing, opened, half, models, vanilla, back=False, size=(200, 180)):
    block = json.loads((BP / "blocks" / ("mt_" + entry["name"] + ".json")).read_text())["minecraft:block"]
    visual = block["permutations"][facing * 4 + opened * 2 + half]["components"]
    bone = models[visual["minecraft:geometry"]]["bones"][0]
    texture = texture_image(entry["texture"], vanilla, entry["animated"])
    blend = block["components"]["minecraft:material_instances"]["*"]["render_method"] == "blend"
    yaw = rotation(bone["rotation"])
    nodes = []
    for cube in bone["cubes"]:
        local = rotation(cube.get("rotation", [0, 0, 0]))
        pivot = np.array(cube.get("pivot", [0, 0, 0]))
        for direction, face in cube["uv"].items():
            points = (np.array(vertices(cube, direction)) - pivot) @ local.T + pivot
            points = points @ yaw.T
            normal = np.array(NORMALS[direction]) @ local.T @ yaw.T
            nodes.append((points, normal, face, direction))
    points = np.concatenate([node[0] for node in nodes])
    box = visual["minecraft:selection_box"]
    if not (np.allclose(points.min(axis=0), box["origin"]) and
            np.allclose(points.max(axis=0) - points.min(axis=0), box["size"])):
        raise ValueError("Preview geometry differs from selection box: " + entry["name"])
    width, height = size
    canvas = np.full((height, width, 4), [228, 234, 237, 255], dtype=np.uint8)
    depth = np.full((height, width), -np.inf)
    view = np.array([-0.5, 0.65, 1.0] if back else [0.5, 0.65, -1.0])
    view /= np.linalg.norm(view)
    right = np.cross(view, [0, 1, 0])
    right /= np.linalg.norm(right)
    up = np.cross(right, view)
    camera = np.array([right, -up, view])
    for points, normal, face, direction in sorted(nodes, key=lambda n: np.mean(n[0] @ view)):
        if np.dot(normal, view) <= 0:
            continue
        projected = (points - [0, 8, 0]) @ camera.T
        projected[:, :2] *= min(width, height) / 30
        projected[:, 0] += width / 2
        projected[:, 1] += height / 2
        uv = [value * texture.shape[1] / 16 for value in face["uv"] + face["uv_size"]]
        if direction in ("up", "down"):
            uv = [uv[0] + uv[2], uv[1] + uv[3], -uv[2], -uv[3]]
        rasterize(canvas, depth, projected, uv, texture, 0.85 + 0.15 * max(0, normal[1]), blend)
    count = int(np.isfinite(depth).sum())
    if count < 50:
        raise ValueError("Blank More Trapdoor preview: " + entry["name"])
    return Image.fromarray(canvas), count


def preview(vanilla):
    report = json.loads((ROOT / "docs/moretrapdoor_upstream.json").read_text())
    entries = {entry["name"]: entry for entry in report["trapdoors"]}
    models = {m["description"]["identifier"]: m for m in json.loads(
        (RP / "models/blocks/more_trapdoors.geo.json").read_text())["minecraft:geometry"]}
    names = ["stone_trapdoor", "oak_log_trapdoor", "cherry_wood_trapdoor", "blue_stained_glass_trapdoor",
             "glass_trapdoor", "iron_block_trapdoor", "sea_lantern_trapdoor", "lava_flow_trapdoor",
             "campfire_fire_trapdoor", "black_glazed_terracotta_trapdoor", "s_trapdoor", "sculk_trapdoor"]
    sheet = Image.new("RGB", (1200, len(names) * 180 + 40), "#ffffff")
    draw = ImageDraw.Draw(sheet)
    draw.text((12, 12), "OFFLINE QA | lower / upper / open lower / open upper / rear / rear upper | NOT in-game", fill="#202020")
    counts = {}
    views = [(0, 0, False), (0, 1, False), (1, 0, False), (1, 1, False), (1, 0, True), (1, 1, True)]
    for row, name in enumerate(names):
        for col, (opened, half, back) in enumerate(views):
            image, count = render(entries[name], 0, opened, half, models, vanilla, back)
            sheet.paste(image, (col * 200, row * 180 + 40))
            counts[name + "_%d_%d_%s" % (opened, half, back)] = count
        draw.text((8, row * 180 + 44), name, fill="#202020")
    sheet.save(ROOT / "docs/moretrapdoor-models-preview.png")
    icons = Image.new("RGB", (1200, 25 * 100 + 40), "#ffffff")
    draw = ImageDraw.Draw(icons)
    draw.text((12, 12), "ALL 300 MORE TRAPDOORS | offline 3D item preview | native textures, not bundled", fill="#202020")
    for index, entry in enumerate(entries.values()):
        image, count = render(entry, 0, 0, 0, models, vanilla, size=(100, 80))
        x, y = index % 12 * 100, index // 12 * 100 + 40
        icons.paste(image, (x, y))
        draw.text((x + 2, y + 80), entry["name"][:16], fill="#202020")
        counts[entry["name"] + "_item"] = count
    icons.save(ROOT / "docs/moretrapdoor-items-preview.png")
    # Every orientation and half gets a pixel check, beyond the representative sheet.
    for name in names:
        for facing, opened, half in itertools.product(range(4), range(2), range(2)):
            _, count = render(entries[name], facing, opened, half, models, vanilla)
            counts[name + "_state_%d_%d_%d" % (facing, opened, half)] = count
    (ROOT / "docs/moretrapdoor-preview-validation.json").write_text(json.dumps(counts, indent=2) + "\n")
    print("OFFLINE MORE TRAPDOOR QA: %d nonblank renders, including all 300 item materials; NOT game screenshots" % len(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    from pathlib import Path
    parser.add_argument("--vanilla", type=Path, required=True)
    preview(parser.parse_args().vanilla)
