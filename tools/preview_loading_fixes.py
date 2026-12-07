"""Offline pixel QA for glass item bounds and invisible panel fixes."""

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from build_glass_doors import ROOT, RP, MATERIALS, dump
from preview_macaw_models import NORMALS, rasterize, render, vertices


def render_glass_item(material, model, back=False):
    texture = np.array(Image.open(RP / "textures/blocks/glass_doors" / (material + "_glassdoor.png")).convert("RGBA"))
    canvas = np.full((280, 300, 4), [228, 234, 237, 255], dtype=np.uint8)
    depth = np.full((280, 300), -np.inf)
    view = np.array([-0.4, 0.22, 1.0] if back else [0.4, 0.22, -1.0])
    view /= np.linalg.norm(view)
    right = np.cross(view, [0, 1, 0])
    right /= np.linalg.norm(right)
    camera = np.array([right, -np.cross(right, view), view])
    for cube in model["bones"][0]["cubes"]:
        for direction, face in cube["uv"].items():
            normal = np.array(NORMALS[direction])
            if np.dot(normal, view) <= 0:
                continue
            points = (np.array(vertices(cube, direction)) - [0, 8, 0]) @ camera.T
            points[:, :2] *= 5
            points[:, :2] += [150, 140]
            uv = face["uv"] + face["uv_size"]
            if direction in ("up", "down"):
                uv = [uv[0] + uv[2], uv[1] + uv[3], -uv[2], -uv[3]]
            rasterize(canvas, depth, points, uv, texture, 0.85 + 0.15 * max(0, normal[1]))
    count = int(np.isfinite(depth).sum())
    if count < 100 or np.isfinite(depth[[0, -1], :]).any() or np.isfinite(depth[:, [0, -1]]).any():
        raise ValueError("Blank or clipped glass item preview: " + material)
    return Image.fromarray(canvas), count


def preview(vanilla):
    glass = json.loads((RP / "models/blocks/glass_doors.geo.json").read_text())["minecraft:geometry"]
    item = next(m for m in glass if m["description"]["identifier"] == "geometry.glassdoors.door_item")
    models = {m["description"]["identifier"]: m for m in json.loads(
        (RP / "models/blocks/macaw_doors.geo.json").read_text())["minecraft:geometry"]}
    report = json.loads((ROOT / "docs/macaw_upstream.json").read_text())
    panels = [entry["name"] for entry in report["doors"] if entry["kind"] == "garage"]
    sheet = Image.new("RGB", (1200, len(MATERIALS) * 280 + 40), "#ffffff")
    draw = ImageDraw.Draw(sheet)
    draw.text((12, 12), "OFFLINE QA, NOT in-game | full glass item front/back | closed panel/retracted panel", fill="#202020")
    counts, hidden, controls = {}, {}, {}
    for row, material in enumerate(MATERIALS):
        for col, back in enumerate((False, True)):
            image, count = render_glass_item(material, item, back)
            sheet.paste(image, (col * 300, row * 280 + 40))
            counts[material + "_" + str(back)] = count
        draw.text((8, row * 280 + 46), material, fill="#202020")
    for row, name in enumerate(panels):
        for col, opened in enumerate((0, 1)):
            image, _ = render(name, opened, models, vanilla, part=0)
            sheet.paste(image, (600 + col * 300, row * 280 + 40))
        draw.text((608, row * 280 + 46), name, fill="#202020")
        for facing, part in itertools.product(range(4), range(2)):
            key = name + "_%d_%d" % (facing, part)
            _, hidden[key] = render(name, 1, models, vanilla, facing=facing, part=part)
            _, controls[key] = render(name, 0, models, vanilla, facing=facing, part=part)
    if len(hidden) != 48 or any(hidden.values()) or not all(count >= 100 for count in controls.values()):
        raise ValueError("Retracted panel pixel QA failed")
    sheet.save(ROOT / "docs/loading-fixes-preview.png")
    dump(ROOT / "docs/loading-fixes-preview-validation.json", {
        "game_screenshots": False, "glass_item_nonblank_unclipped_views": counts,
        "hidden_panel_zero_pixel_views": hidden, "closed_panel_nonblank_control_views": controls})
    print("OFFLINE LOADING FIX QA: 14 unclipped glass item views; 48 invisible panels (0 pixels); 48 visible closed controls.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vanilla", type=Path, required=True)
    preview(parser.parse_args().vanilla)
