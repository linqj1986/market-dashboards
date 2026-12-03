"""assemble.build_cd: schema 与 ref 完全一致, 数组与 ref 黄金对齐。"""
import json
from pathlib import Path

import pytest

from lib import assemble
from tests.conftest import make_fetched

FIN = json.loads((Path(__file__).parent.parent / "financials.json").read_text(encoding="utf-8"))


def test_cd_schema_and_golden(ref_cd):
    fetched = make_fetched(ref_cd, FIN["shares"]["ps"])
    cd = assemble.build_cd(FIN, fetched)
    ref_keys = set(ref_cd.keys())
    assert set(cd.keys()) == ref_keys | {"meta"}
    # 数组长度对齐
    n = len(cd["d"])
    assert n == len(cd["close"]) == len(cd["st"]) == len(cd["sb"]) == len(cd["usdcShare"])
    assert n == len(ref_cd["d"])
    # 逐数组黄金对比
    assert cd["d"] == ref_cd["d"] and cd["close"] == ref_cd["close"]
    assert cd["sb"] == ref_cd["sb"]
    for key in ("ma120", "ma200", "rsi", "psTTM", "st"):
        pairs = [(a, b) for a, b in zip(cd[key], ref_cd[key])
                 if a is not None and b is not None]
        assert len(pairs) > 100, key
        worst = max(abs(a - b) / (abs(b) if key != "st" else 1) for a, b in pairs)
        assert worst < 0.01, (key, worst)
    assert cd["st"] == ref_cd["st"]
    assert cd["ud"] == ref_cd["ud"]
    assert cd["uv"] == ref_cd["uv"]
    assert cd["udelta"][1:] == ref_cd["udelta"][1:]
    # 市占率: roundtrip 构造, 1% 内一致
    pairs = [(a, b) for a, b in zip(cd["usdcShare"], ref_cd["usdcShare"]) if a and b]
    assert max(abs(a - b) for a, b in pairs) < 0.1
    # psProxy: 10Y 反解 roundtrip
    pairs = [(a, b) for a, b in zip(cd["psProxy"], ref_cd["psProxy"]) if a and b]
    assert max(abs(a - b) / b for a, b in pairs) < 1e-6
    # 关键标量
    assert cd["ipoDate"] == ref_cd["ipoDate"] == "2025-06-05"
    assert cd["ath"] == pytest.approx(ref_cd["ath"]) and cd["athDate"] == ref_cd["athDate"]
    assert cd["low"] == pytest.approx(ref_cd["low"]) and cd["lowDate"] == ref_cd["lowDate"]
    assert cd["scoring"] == ref_cd["scoring"] and cd["minBuy"] == 30
    assert cd["bt"]["scoredDays"] == 253
    # quarters: qoq/yoy 计算值与 ref 一致
    for mine, ref in zip(cd["quarters"], ref_cd["quarters"]):
        for k in ("qoq", "yoy"):
            if ref[k] is None:
                assert mine.get(k) is None, (mine["q"], k)
            else:
                assert mine[k] == pytest.approx(ref[k], rel=1e-6), (mine["q"], k)
    # meta 必要字段(T7 render 依赖)
    for k in ("price", "prev_close", "usdc_now", "total_now", "ttm_total", "tile_ps", "teny_now", "fin_updated", "gate"):
        assert k in cd["meta"], k


def test_meta_tiles_math(ref_cd):
    fetched = make_fetched(ref_cd, FIN["shares"]["ps"])
    cd = assemble.build_cd(FIN, fetched)
    m = cd["meta"]
    # 流通市值 = float股本 × 即时价; tile P/S = 流通市值 / TTM(QE)
    assert m["price"] == 62.21
    assert m["float_cap"] == pytest.approx(FIN["shares"]["float"] * 62.21)
    assert m["ttm_total"] == pytest.approx(770232000 + 694133000 + 701315000 + 864888000)
    assert m["ttm_ebitda"] == pytest.approx(175910000 + 151401000 + 143478000 + 316662000)
    assert m["tile_ps"] == pytest.approx(FIN["shares"]["float"] * 62.21 / m["ttm_total"], rel=1e-4)
    assert m["coinbase_ttm"] == pytest.approx(m["ttm_reserve"] * 0.624, rel=1e-3)
