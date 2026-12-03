# -*- coding: utf-8 -*-
"""运行: python -m unittest -v"""
import tempfile
import unittest
from pathlib import Path

import build as build_mod


def make_site(root: Path) -> None:
    """伪造一个子项目目录: 页面文件 + 一个不该进产物的文件。"""
    for name in build_mod.SITE_FILES:
        (root / name).write_text(f"<{name}>", encoding="utf-8")
    (root / "README.md").write_text("不应进产物", encoding="utf-8")


class BuildTest(unittest.TestCase):
    def test_build_copies_only_site_files_into_dist(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            make_site(root)
            out = build_mod.build(root=root)
            self.assertEqual(out, root / "dist" / "index.html")
            self.assertEqual(sorted(p.name for p in (root / "dist").iterdir()),
                             sorted(build_mod.SITE_FILES))
            self.assertEqual((root / "dist" / "app.js").read_text(encoding="utf-8"), "<app.js>")

    def test_build_force_runs_fetch_script_before_copy(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            make_site(root)
            (root / "fetch_data.py").write_text(
                "from pathlib import Path\nPath('data.json').write_text('fresh', encoding='utf-8')\n",
                encoding="utf-8")
            build_mod.build(force=True, root=root)
            self.assertEqual((root / "dist" / "data.json").read_text(encoding="utf-8"), "fresh")

    def test_build_offline_never_runs_fetch(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            make_site(root)
            (root / "fetch_data.py").write_text("raise SystemExit('should not run')\n", encoding="utf-8")
            build_mod.build(force=True, offline=True, root=root)
            self.assertEqual((root / "dist" / "data.json").read_text(encoding="utf-8"), "<data.json>")


if __name__ == "__main__":
    unittest.main()
