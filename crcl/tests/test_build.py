"""build 端到端: 注入 ref-derived 数据 → dist/index.html 完整生成。"""
import json
from pathlib import Path

import pytest

import build as build_mod
from tests.conftest import make_fetched

ROOT = Path(__file__).resolve().parent.parent
FIN = json.loads((ROOT / "financials.json").read_text(encoding="utf-8"))




def test_build_writes_dist(ref_cd, tmp_path, monkeypatch):
    out = tmp_path / "index.html"
    monkeypatch.setattr(build_mod, "DIST", out)
    build_mod.build(fetched=make_fetched(ref_cd, FIN["shares"]["ps"]), gen_utc="2026-11-15 14:35:21")
    html = out.read_text(encoding="utf-8")
    assert "var CD =" in html and "plotly" in html.lower()
    assert "{{" not in html  # 无残留 token
    assert "今日信号分" in html and "估值档位" in html
    assert len(html) > 150000  # 单文件完整页面


def test_build_idempotent(ref_cd, tmp_path, monkeypatch):
    """同输入重跑 → 输出字节一致(幂等)。"""
    o1, o2 = tmp_path / "a.html", tmp_path / "b.html"
    monkeypatch.setattr(build_mod, "DIST", o1)
    build_mod.build(fetched=make_fetched(ref_cd, FIN["shares"]["ps"]), gen_utc="2026-11-15 14:35:21")
    monkeypatch.setattr(build_mod, "DIST", o2)
    build_mod.build(fetched=make_fetched(ref_cd, FIN["shares"]["ps"]), gen_utc="2026-11-15 14:35:21")
    assert o1.read_bytes() == o2.read_bytes()
