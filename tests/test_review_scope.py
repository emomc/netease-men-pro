"""The upload archive must expose only the two packs and Python 2 scripts."""

import re
import unittest
import zipfile
from pathlib import Path

from audit_review_zip import FORBIDDEN_KEYWORDS, FORBIDDEN_MODULES, ROOTS, SCRIPT_ROOT

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "behavior_pack" / "glassDoorsScripts"
ARCHIVE = ROOT / "dist" / "MenPro_NetEase_1.2.12_LocalTest_Source.zip"
PY3_ONLY = (re.compile(r"""\bf['"]"""), re.compile(r":="), re.compile(r"\S[ \t]+@[ \t]+\S"))


def python2_parser():
    try:
        from lib2to3.refactor import RefactoringTool
    except ImportError:
        return None
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        return RefactoringTool([])


class ReviewScopeTests(unittest.TestCase):
    def test_addon_scripts_avoid_python3_only_features(self):
        parser = python2_parser()
        for path in sorted(SCRIPTS.glob("*.py")):
            source = path.read_text(encoding="utf-8")
            for module in FORBIDDEN_MODULES:
                self.assertNotRegex(source, r"(?m)^\s*(?:from|import)\s+" + module.split(".")[0] + r"\b", path.name)
            for keyword in FORBIDDEN_KEYWORDS:
                self.assertNotIn(keyword, source, path.name)
            for pattern in PY3_ONLY:
                self.assertIsNone(pattern.search(source), "%s: %s" % (path.name, pattern.pattern))
            if parser is not None:
                parser.refactor_string(source, path.name)   # raises on Python 3 syntax

    def test_shipped_archive_holds_only_the_two_packs(self):
        if not ARCHIVE.exists():
            self.skipTest("archive not built")
        with zipfile.ZipFile(str(ARCHIVE)) as archive:
            names = [name for name in archive.namelist() if name.strip("/")]
        self.assertEqual({name.split("/")[0] for name in names}, ROOTS)
        scripts = [name for name in names if name.endswith(".py")]
        self.assertEqual(len(scripts), 8)
        for name in scripts:
            self.assertTrue(name.startswith(SCRIPT_ROOT), name)
        self.assertIn("behavior_pack/entities/", names)

    def test_no_test_or_tool_directory_inside_the_packs(self):
        for name in ("behavior_pack", "resource_pack"):
            for folder in ("tests", "tools", "docs", "dist"):
                self.assertFalse((ROOT / name / folder).exists(), "%s/%s" % (name, folder))


if __name__ == "__main__":
    unittest.main()
