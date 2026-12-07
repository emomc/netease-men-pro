"""Offline double-door UV comparison, not a NetEase game screenshot."""

import io
import json
import math
import zipfile

import numpy as np
from PIL import Image, ImageDraw

from build_glass_doors import MATERIALS, ROOT, RP, dump
from preview_macaw_models import NORMALS, rasterize, vertices


def block_rotation(bone):
    angle = math.radians(bone["rotation"][1])
    return np.array([[math.cos(angle), 0, math.sin(angle)], [0, 1, 0],
                     [-math.sin(angle), 0, math.cos(angle)]])


def check_landmarks(models):
    checked = 0
    for facing in range(4):
        for opened in (0, 1):
            for hinge in (0, 1):
                for upper in (0, 1):
                    model = models["geometry.glassdoors.door_%d_%d_%d_%d" % (facing, opened, hinge, upper)]
                    cube = model["bones"][0]["cubes"][0]
                    for direction in (("east", "west") if opened else ("north", "south")):
                        points = np.array(vertices(cube, direction))
                        face = cube["uv"][direction]
                        positions = []
                        for u in (0.5, 14.5):
                            fraction = (u - face["uv"][0]) / face["uv_size"][0]
                            point = points[0] + (points[1] - points[0]) * fraction + (points[3] - points[0]) * 0.5
                            positions.append(float(point[2 if opened else 0]))
                        expected = [-7.5, 6.5] if opened or hinge else [7.5, -6.5]
                        if positions != expected:
                            raise ValueError("Hinge/handle UV reversal: " + model["description"]["identifier"])
                        checked += 1
    return checked


def render_pair(models, texture, opened, back=False, facing=0):
    angle = math.radians(facing * 90)
    rotation = np.array([[math.cos(angle), 0, -math.sin(angle)], [0, 1, 0],
                         [math.sin(angle), 0, math.cos(angle)]])
    canvas = np.full((300, 360, 4), [228, 234, 237, 255], dtype=np.uint8)
    depth = np.full(canvas.shape[:2], -np.inf)
    view = np.array([-0.35, 0.25, 1.0] if back else [0.35, 0.25, -1.0]) @ rotation.T
    view /= np.linalg.norm(view)
    right = np.cross(view, [0, 1, 0])
    right /= np.linalg.norm(right)
    camera = np.array([right, -np.cross(right, view), view])
    center = np.array([8, 16, 0]) @ rotation.T
    for leaf, hinge in enumerate((1, 0)):
        for upper in (0, 1):
            model = models["geometry.glassdoors.door_%d_%d_%d_%d" % (facing, opened, hinge, upper)]
            cube = model["bones"][0]["cubes"][0]
            model_rotation = block_rotation(model["bones"][0])
            for direction, face in cube["uv"].items():
                normal = np.array(NORMALS[direction]) @ model_rotation.T
                if np.dot(normal, view) <= 0:
                    continue
                points = np.array(vertices(cube, direction)) @ model_rotation.T
                points += np.array([leaf * 16, upper * 16, 0]) @ rotation.T
                projected = (points - center) @ camera.T
                projected[:, :2] = projected[:, :2] * 6 + [180, 150]
                uv = face["uv"] + face["uv_size"]
                if direction in ("up", "down"):
                    uv = [uv[0] + uv[2], uv[1] + uv[3], -uv[2], -uv[3]]
                rasterize(canvas, depth, projected, uv, texture, 0.85 + 0.15 * max(0, normal[1]))
    count = int(np.isfinite(depth).sum())
    if count < 100 or np.isfinite(depth[[0, -1], :]).any() or np.isfinite(depth[:, [0, -1]]).any():
        raise ValueError("Blank or clipped double-door view")
    return Image.fromarray(canvas), count


def preview():
    with zipfile.ZipFile(ROOT / "dist/MenPro_NetEase_1.2.9_LocalTest.mcaddon") as addon:
        with zipfile.ZipFile(io.BytesIO(addon.read("MenPro_Resources.mcpack"))) as pack:
            previous = json.loads(pack.read("models/blocks/glass_doors.geo.json"))
    current = json.loads((RP / "models/blocks/glass_doors.geo.json").read_text())
    models = [{m["description"]["identifier"]: m for m in data["minecraft:geometry"]}
              for data in (previous, current)]
    landmarks = check_landmarks(models[1])
    views = [(0, 1, False), (1, 0, False), (1, 1, False), (1, 0, True), (1, 1, True)]
    sheet = Image.new("RGB", (1800, len(MATERIALS) * 300 + 60), "#ffffff")
    draw = ImageDraw.Draw(sheet)
    draw.text((10, 8), "OFFLINE MODEL QA, NOT in-game screenshots | outer pivots, center handles", fill="#202020")
    labels = ("1.2.9 OPEN", "1.2.10 CLOSED", "1.2.10 OPEN", "1.2.10 CLOSED BACK", "1.2.10 OPEN BACK")
    for col, label in enumerate(labels):
        draw.text((col * 360 + 10, 30), label, fill="#202020")
    counts = {}
    for row, material in enumerate(MATERIALS):
        texture = np.array(Image.open(RP / "textures/blocks/glass_doors" /
                                      (material + "_glassdoor.png")).convert("RGBA"))
        for version in (0, 1):
            for facing in range(4):
                for opened in (0, 1):
                    for back in (False, True):
                        image, count = render_pair(models[version], texture, opened, back, facing)
                        counts["%s_%d_%d_%d_%s" % (material, version, facing, opened, back)] = count
                        if facing == 0 and (version, opened, back) in views:
                            col = views.index((version, opened, back))
                            sheet.paste(image, (col * 360, row * 300 + 60))
        draw.text((10, row * 300 + 65), material, fill="#202020")
    sheet.save(ROOT / "docs/double-doors-preview-1.2.10.png")
    dump(ROOT / "docs/double-doors-preview-validation-1.2.10.json",
         {"game_screenshots": False, "hinge_handle_face_checks": landmarks,
          "coordinate_space": "Block JSON model space, same as collision; no Blockbench editor X reflection",
          "engine_rendering_verified": False,
          "nonblank_unclipped_views": counts})
    print("OFFLINE DOUBLE-DOOR QA: %d nonblank, unclipped views; %d hinge/handle face checks." %
          (len(counts), landmarks))


if __name__ == "__main__":
    preview()
