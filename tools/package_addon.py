"""Create separate game-import and NetEase code-review archives."""

import argparse
import io
import zipfile
from pathlib import Path

from validate_pack import BP, RP, ROOT, check, load, validate


def add_pack(archive, pack, prefix=""):
    archive.writestr(prefix, b"") if prefix else None
    for path in sorted(pack.rglob("*")):
        if "__pycache__" in path.parts or path.suffix in (".pyc", ".pyo"):
            continue
        relative = prefix + path.relative_to(pack).as_posix()
        if path.is_dir():
            archive.writestr(relative + "/", b"")
        else:
            archive.write(path, relative)


def verify_pack(archive, pack, prefix=""):
    check(archive.testzip() is None, "Archive CRC check failed")
    names = archive.namelist()
    check(len(names) == len(set(names)), "Duplicate archive entry")
    expected = {prefix} if prefix else set()
    for path in sorted(pack.rglob("*")):
        if "__pycache__" in path.parts or path.suffix in (".pyc", ".pyo"):
            continue
        relative = prefix + path.relative_to(pack).as_posix()
        if path.is_dir():
            expected.add(relative + "/")
        else:
            expected.add(relative)
            check(archive.read(relative) == path.read_bytes(), "Archive differs from workspace: " + relative)
    actual = {name for name in names if name.startswith(prefix)}
    check(actual == expected, "Archive entries differ from pack: " + str(pack))
    required_files = ["manifest.json", "LICENSE_GLASS_DOORS.txt", "LICENSE_MACAWS_DOORS.txt"]
    if (ROOT / "docs/moretrapdoor_upstream.json").exists():
        required_files.append("LICENSE_MORE_TRAPDOOR.txt")
    for required in required_files:
        check(prefix + required in actual, "Archive missing " + required)


def require_distribution_permission(local_test):
    report = ROOT / "docs/moretrapdoor_upstream.json"
    if report.exists() and not load(report).get("redistribution_authorized", False):
        check(local_test, "More Trapdoor is All Rights Reserved. Use --local-test for private testing; public redistribution needs author permission.")


def package(output, vanilla_data=None, local_test=False):
    require_distribution_permission(local_test)
    validate(vanilla_data)
    output.mkdir(parents=True, exist_ok=True)
    release = ".".join(str(value) for value in load(BP / "manifest.json")["header"]["version"])
    suffix = "_LocalTest" if local_test else ""
    game_path = output / ("MenPro_NetEase_" + release + suffix + ".mcaddon")
    review_path = output / ("MenPro_NetEase_" + release + ("_LocalTest_Source" if local_test else "_CodeReview") + ".zip")
    with zipfile.ZipFile(game_path, "w", zipfile.ZIP_DEFLATED) as addon:
        for pack, name in ((BP, "MenPro_Behavior.mcpack"), (RP, "MenPro_Resources.mcpack")):
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
                add_pack(archive, pack)
            addon.writestr(name, data.getvalue())
    with zipfile.ZipFile(review_path, "w", zipfile.ZIP_DEFLATED) as archive:
        add_pack(archive, BP, "behavior_pack/")
        add_pack(archive, RP, "resource_pack/")
    with zipfile.ZipFile(game_path) as addon:
        check(addon.testzip() is None, "Addon CRC check failed")
        check(sorted(addon.namelist()) == ["MenPro_Behavior.mcpack", "MenPro_Resources.mcpack"], "Invalid addon roots")
        for pack_dir, name in ((BP, "MenPro_Behavior.mcpack"), (RP, "MenPro_Resources.mcpack")):
            with zipfile.ZipFile(io.BytesIO(addon.read(name))) as pack:
                verify_pack(pack, pack_dir)
    with zipfile.ZipFile(review_path) as archive:
        names = archive.namelist()
        check({name.split("/")[0] for name in names} == {"behavior_pack", "resource_pack"}, "Invalid review roots")
        check("behavior_pack/entities/" in names and "resource_pack/textures/" in names, "Review directories missing")
        check(all("\\" not in name and "__pycache__" not in name for name in names), "Invalid review entry path")
        verify_pack(archive, BP, "behavior_pack/")
        verify_pack(archive, RP, "resource_pack/")
    print("ARCHIVE AUDIT OK: licenses, CRC and every pack entry match the workspace.")
    print("GAME IMPORT: " + str(game_path))
    print(("LOCAL TEST SOURCE (NOT authorized for publication): " if local_test else "CODE REVIEW: ") + str(review_path))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--vanilla-data", type=Path, help="Installed runtime data directory, for native dependency checks")
    parser.add_argument("--local-test", action="store_true", help="Private test output; not an authorization to redistribute")
    args = parser.parse_args()
    package(args.output.resolve(), args.vanilla_data, args.local_test)
