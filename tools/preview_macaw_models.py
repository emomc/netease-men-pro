"""Offline orthographic asset QA; not a screenshot of the NetEase runtime."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from build_glass_doors import BP, RP, ROOT
from validate_pack import geometry_identifier

NORMALS = {"north": (0, 0, -1), "south": (0, 0, 1), "west": (-1, 0, 0),
           "east": (1, 0, 0), "up": (0, 1, 0), "down": (0, -1, 0)}


def vertices(cube, direction):
    x, y, z = cube["origin"]
    xx, yy, zz = [a + b for a, b in zip(cube["origin"], cube["size"])]
    return {
        "north": [(xx, yy, z), (x, yy, z), (x, y, z), (xx, y, z)],
        "south": [(x, yy, zz), (xx, yy, zz), (xx, y, zz), (x, y, zz)],
        "east": [(xx, yy, zz), (xx, yy, z), (xx, y, z), (xx, y, zz)],
        "west": [(x, yy, z), (x, yy, zz), (x, y, zz), (x, y, z)],
        "up": [(x, yy, z), (xx, yy, z), (xx, yy, zz), (x, yy, zz)],
        "down": [(x, y, zz), (xx, y, zz), (xx, y, z), (x, y, z)],
    }[direction]


def rasterize(canvas, depth, points, uv, texture, shade, blend=False):
    xy = points[:, :2]
    low = np.maximum(0, np.floor(xy.min(axis=0)).astype(int))
    high = np.minimum([canvas.shape[1] - 1, canvas.shape[0] - 1], np.ceil(xy.max(axis=0)).astype(int))
    if np.any(high < low):
        return
    basis = np.column_stack([xy[1] - xy[0], xy[3] - xy[0]])
    if abs(np.linalg.det(basis)) < 1e-8:
        return
    yy, xx = np.mgrid[low[1]:high[1] + 1, low[0]:high[0] + 1]
    local = np.stack([xx + 0.5 - xy[0, 0], yy + 0.5 - xy[0, 1]], axis=-1) @ np.linalg.inv(basis).T
    a, b = local[:, :, 0], local[:, :, 1]
    visible = (a >= 0) & (a <= 1) & (b >= 0) & (b <= 1)
    z = points[0, 2] + a * (points[1, 2] - points[0, 2]) + b * (points[3, 2] - points[0, 2])
    old_depth = depth[low[1]:high[1] + 1, low[0]:high[0] + 1]
    visible &= z > old_depth
    u = np.floor(uv[0] + a * uv[2]).astype(int).clip(0, texture.shape[1] - 1)
    v = np.floor(uv[1] + b * uv[3]).astype(int).clip(0, texture.shape[0] - 1)
    colors = texture[v, u].copy()
    visible &= colors[:, :, 3] >= (1 if blend else 128)
    colors[:, :, :3] = (colors[:, :, :3].astype(float) * shade).astype(np.uint8)
    tile = canvas[low[1]:high[1] + 1, low[0]:high[0] + 1]
    if blend:
        alpha = colors[:, :, 3:4].astype(float) / 255
        colors[:, :, :3] = (colors[:, :, :3] * alpha + tile[:, :, :3] * (1 - alpha)).astype(np.uint8)
        colors[:, :, 3] = 255
    tile[visible] = colors[visible]
    old_depth[visible] = z[visible]


def render(name, opened, models, vanilla, size=(300, 280), back=False, facing=0, part=None):
    block = json.loads((BP / "blocks" / ("mcw_" + name + "_block.json")).read_text())["minecraft:block"]
    materials = block["components"]["minecraft:material_instances"]
    textures = {}
    terrain = json.loads((RP / "textures/terrain_texture.json").read_text())["texture_data"]
    for slot, definition in materials.items():
        path = terrain[definition["texture"]]["textures"]
        file = RP / (path + ".png")
        if not file.is_file():
            file = vanilla / (path + ".png")
        textures[slot] = np.array(Image.open(file).convert("RGBA"))
    garage = ":part" in " ".join(block["description"]["states"])
    nodes = []
    fully_retracted = True
    for half in ((part,) if part is not None else range(3 if garage else 2)):
        values = {"facing": facing, "open": opened, "part" if garage else "upper": half}
        if not garage:
            values["hinge"] = 1
        selected = next(p for p in block["permutations"] if all("'emoemcmenpro:%s') == %d" % (key, value)
                        in p["condition"] for key, value in values.items()))
        reference = selected["components"]["minecraft:geometry"]
        bone = models[geometry_identifier(reference)]["bones"][0]
        visibility = reference.get("bone_visibility", {}) if isinstance(reference, dict) else {}
        if visibility.get(bone["name"]) is False:
            continue
        fully_retracted = False
        angle = math.radians(-bone["rotation"][1])
        rotation = np.array([[math.cos(angle), 0, -math.sin(angle)], [0, 1, 0], [math.sin(angle), 0, math.cos(angle)]])
        for cube in bone["cubes"]:
            for direction, face in cube["uv"].items():
                points = np.array(vertices(cube, direction)) @ rotation.T
                points[:, 1] += half * 16
                normal = np.array(NORMALS[direction]) @ rotation.T
                nodes.append((points, normal, face, direction))
    width, height = size
    canvas = np.zeros((height, width, 4), dtype=np.uint8)
    canvas[:, :, :] = [228, 234, 237, 255]
    depth = np.full((height, width), -np.inf)
    view = np.array([-0.4, 0.22, 1.0] if back else [0.4, 0.22, -1.0])
    view /= np.linalg.norm(view)
    right = np.cross(view, [0, 1, 0])
    right /= np.linalg.norm(right)
    up = np.cross(right, view)
    camera = np.array([right, -up, view])
    center = [0, 24 if garage else 16, 0]
    scale = 4.0 if garage else 5.0
    for points, normal, face, direction in nodes:
        if np.dot(normal, view) <= 0:
            continue
        projected = (points - center) @ camera.T
        projected[:, :2] *= scale
        projected[:, 0] += width / 2
        projected[:, 1] += height / 2
        texture = textures[face.get("material_instance", "*")]
        uv = face["uv"] + face["uv_size"]
        if face.get("material_instance", "*") != "*":
            uv = [value * texture.shape[1] / 256 for value in uv]
        if direction in ("up", "down"):
            uv = [uv[0] + uv[2], uv[1] + uv[3], -uv[2], -uv[3]]
        shade = 0.85 + 0.15 * max(0, normal[1])
        rasterize(canvas, depth, projected, uv, texture, shade)
    covered = int(np.isfinite(depth).sum())
    if fully_retracted:
        if not (garage and opened and part in (0, 1) and covered == 0):
            raise ValueError("Unexpected invisible model preview: " + name)
        return Image.fromarray(canvas), covered
    if covered < 100:
        raise ValueError("Blank model preview: " + name)
    return Image.fromarray(canvas), covered


def preview(vanilla):
    models = {m["description"]["identifier"]: m for m in json.loads(
        (RP / "models/blocks/macaw_doors.geo.json").read_text())["minecraft:geometry"]}
    names = ["oak_barn_door", "oak_barn_glass_door", "oak_modern_door", "oak_japanese_door", "oak_japanese2_door",
             "oak_stable_door", "oak_stable_head_door", "oak_western_door", "oak_bark_glass_door",
             "metal_warning_door", "garage_white_door", "iron_portcullis", "cherry_waffle_door", "oak_whispering_door"]
    sheet = Image.new("RGB", (1200, len(names) * 280 + 40), "#ffffff")
    draw = ImageDraw.Draw(sheet)
    draw.text((12, 12), "OFFLINE ASSET QA | closed / open / closed back / open back | NOT in-game screenshots", fill="#202020")
    counts = {}
    for row, name in enumerate(names):
        for col, (opened, back) in enumerate(((0, False), (1, False), (0, True), (1, True))):
            image, covered = render(name, opened, models, vanilla, back=back)
            sheet.paste(image, (col * 300, row * 280 + 40))
            counts[name + "_" + str(opened) + "_" + str(back)] = covered
        draw.text((8, row * 280 + 46), name, fill="#202020")
    output = ROOT / "docs/macaw-models-preview.png"
    sheet.save(output)
    (ROOT / "docs/macaw-preview-validation.json").write_text(json.dumps(counts, indent=2) + "\n")
    print("OFFLINE MODEL QA: 56 nonblank textured renders: " + str(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vanilla", type=Path, required=True)
    preview(parser.parse_args().vanilla)
