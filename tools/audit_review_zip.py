"""Audit an upload archive the way the NetEase code review reads it.

Error 18 (code review) scans every .py it is given with the Python 2 parser
and flags imports that do not exist in 2.7. Submit only an archive whose root
holds behavior_pack/ and resource_pack/; the workspace also contains Python 3
tests and build tools that are not part of the addon.
"""

import argparse
import re
import sys
import warnings
import zipfile
from pathlib import Path

warnings.filterwarnings("ignore", category=DeprecationWarning)

FORBIDDEN_MODULES = ("pathlib", "unittest.mock", "builtins", "dataclasses", "typing",
                     "asyncio", "concurrent.futures", "enum", "ipaddress", "secrets",
                     "statistics", "subprocess.run", "shutil.which", "os.scandir")
FORBIDDEN_KEYWORDS = ("sort_dicts", "exist_ok", "capture_output", "text=True", "encoding=")
SCRIPT_ROOT = "behavior_pack/glassDoorsScripts/"
ROOTS = {"behavior_pack", "resource_pack"}
LICENSES = ("LICENSE_GLASS_DOORS.txt", "LICENSE_MACAWS_DOORS.txt", "LICENSE_MORE_TRAPDOOR.txt")


def python2_parser():
    try:
        from lib2to3.refactor import RefactoringTool
    except ImportError:
        return None
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        return RefactoringTool([])


def py2_ok(source, parser):
    if parser is None:
        return None
    try:
        parser.refactor_string(source, "<audit>")
    except Exception as error:            # noqa: BLE001 - the review reports any parse failure
        return str(error)
    return ""


def audit_entries(names, open_file, parser):
    problems = []
    roots = {name.split("/")[0] for name in names if name.strip("/")}
    if roots != ROOTS:
        problems.append("archive root must be exactly %s, found %s" % (sorted(ROOTS), sorted(roots)))
    for pack in ("behavior_pack", "resource_pack"):
        for needed in ("manifest.json",) + LICENSES:
            if pack + "/" + needed not in names:
                problems.append("missing %s/%s" % (pack, needed))
    if "behavior_pack/entities/" not in names:
        problems.append("missing empty behavior_pack/entities/ directory entry")
    scripts = 0
    for name in sorted(names):
        if not name.endswith(".py"):
            continue
        scripts += 1
        if not name.startswith(SCRIPT_ROOT):
            problems.append("script outside the addon: " + name)
            continue
        source = open_file(name).decode("utf8")
        error = py2_ok(source, parser)
        if error is None:
            problems.append("no Python 2 parser available; run this audit with Python 3.12")
            return problems, scripts
        if error:
            problems.append("Python 2 parse failed: %s: %s" % (name, error.splitlines()[0]))
            continue
        for module in FORBIDDEN_MODULES:
            if re.search(r"^\s*(?:from|import)\s+" + re.escape(module.split(".")[0]) + r"\b", source, re.M):
                problems.append("Python 3 only module '%s' in %s" % (module, name))
        for keyword in FORBIDDEN_KEYWORDS:
            if keyword in source:
                problems.append("Python 3 only keyword '%s' in %s" % (keyword, name))
    return problems, scripts


def audit_workspace(root):
    parser = python2_parser()
    names = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            names.append(path.relative_to(root).as_posix())
    return audit_entries(set(names), lambda name: (root / name).read_bytes(), parser), len(names)


def audit_zip(path):
    parser = python2_parser()
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        return audit_entries(names, archive.read, parser), len(names)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", type=Path, help="upload archive (zip)")
    parser.add_argument("--workspace", type=Path, help="audit the project directory instead")
    args = parser.parse_args()
    if args.workspace:
        (problems, scripts), total = audit_workspace(args.workspace)
        label = str(args.workspace)
    else:
        if not args.archive:
            parser.error("give an archive path or --workspace")
        (problems, scripts), total = audit_zip(args.archive)
        label = str(args.archive)
    print("%s: %d entries, %d python scripts" % (label, total, scripts))
    if problems:
        for problem in problems:
            print("  FAIL " + problem)
        print("REVIEW SCOPE ERROR: %d problem(s)" % len(problems))
        return 1
    print("REVIEW SCOPE OK: only behavior_pack/ and resource_pack/; every script parses as Python 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
