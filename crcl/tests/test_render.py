"""render 黄金回归: 用 ref 数据渲染 template, 除 CD 行/时间戳外与原站逐字节一致。"""
import json
from pathlib import Path

import pytest

from lib import assemble, render
from tests.conftest import make_fetched

ROOT = Path(__file__).resolve().parent.parent
FIN = json.loads((ROOT / "financials.json").read_text(encoding="utf-8"))
TEMPLATE = (ROOT / "template.html").read_text(encoding="utf-8")
EXPECTED = json.loads((ROOT / "tests" / "fixtures" / "tokens_expected.json").read_text(encoding="utf-8"))


def _cd_from_ref(ref):
    cd = assemble.build_cd(FIN, make_fetched(ref, FIN["shares"]["ps"]))
    cd["meta"]["gen_utc"] = "2026-11-15 14:35:21"
    return cd


def _strip_cd(html: str) -> str:
    a = html.find("var CD =")
    b = html.find(";\n", a)
    return html[:a] + "<CD>" + html[b + 1:]


def test_render_reproduces_original(ref_cd):
    cd = _cd_from_ref(ref_cd)
    out = render.render(cd, TEMPLATE)
    mine, orig = _strip_cd(out), _strip_cd(ref_html := (ROOT / "tests" / "fixtures" / "original.html").read_text(encoding="utf-8"))
    if mine != orig:
        i = next(i for i, (a, b) in enumerate(zip(mine, orig)) if a != b)
        ctx = 80
        pytest.fail(
            f"首个差异@{i}\nMINE: ...{mine[max(0,i-ctx):i+ctx]!r}\nORIG: ...{orig[max(0,i-ctx):i+ctx]!r}")
    assert '<script id="unused">' not in mine  # 占位: 保证比较执行


def test_tokens_expected_all_covered(ref_cd):
    """每个 token 的渲染值都被计算(存在且非空占位)。"""
    cd = _cd_from_ref(ref_cd)
    toks = render.all_tokens(cd)
    assert set(toks.keys()) == set(EXPECTED.keys()), (
        set(toks) ^ set(EXPECTED))


def test_render_next_quarter_without_extras(ref_cd, tmp_path, monkeypatch):
    """下季度财报只有基础四字段(无 IR extras) → 不崩溃, 缺失项显示 —。"""
    import copy
    fin = copy.deepcopy(FIN)
    fin["quarters"] = [q for q in fin["quarters"] if q["q"] != "2026Q4"]
    fin["quarters"].append({
        "q": "2026Q4", "end": "2026-12-31", "reported": True, "reportedOn": "2027-02-24",
        "reserve": 7e8, "other": 5e7, "total": 7.5e8, "ebitda": 2e8})
    p = tmp_path / "fin.json"
    p.write_text(json.dumps(fin), encoding="utf-8")
    import build as build_mod
    monkeypatch.setattr(build_mod, "DIST", tmp_path / "o.html")
    build_mod.build(fetched=make_fetched(ref_cd, FIN["shares"]["ps"]), fin_path=p, gen_utc="2026-11-15 14:35:21")
    html = (tmp_path / "o.html").read_text(encoding="utf-8")
    assert "2026Q4" in html and "—" in html
    assert "KeyError" not in html


def test_render_fresh_changes_with_data(ref_cd):
    """换一份数据 → 关键 token 输出变化(证明不是硬编码原文)。"""
    import copy
    cd = copy.deepcopy(_cd_from_ref(ref_cd))  # 不得污染 session 级 ref_cd
    cd["close"][-1] = 40.0
    cd["st"][-1] = 95.0
    cd["meta"]["price"] = 41.0
    cd["meta"]["float_cap"] = cd["meta"]["shares"]["float"] * 41.0
    cd["meta"]["tile_ps"] = cd["meta"]["float_cap"] / cd["meta"]["ttm_total"]
    toks = render.all_tokens(cd)
    assert "95" in toks["hero.score_chip"]
    assert "$41.00" in toks["hero.price"]
