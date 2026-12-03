"""indicators 黄金回归: 用 ref 输入重算 == ref 输出。"""
import math

import pytest

from lib import indicators as ind

SHARES = 256.55e6  # 探索已证: 原站常数隐含股数


def _finite_pairs(a, b):
    return [(x, y) for x, y in zip(a, b) if x is not None and y is not None]


def test_ma_matches_ref(ref_cd):
    for n, key, expect_n in ((120, "ma120", 364 - 119), (200, "ma200", 364 - 199)):
        out = ind.ma(ref_cd["close"], n)
        assert out[: n - 1] == [None] * (n - 1)
        pairs = _finite_pairs(out, ref_cd[key])
        assert len(pairs) == expect_n
        assert max(abs(a - b) for a, b in pairs) < 1e-9


def test_rsi_wilder_matches_ref(ref_cd):
    out = ind.rsi(ref_cd["close"], 14)
    assert out[:14] == [None] * 14
    pairs = _finite_pairs(out, ref_cd["rsi"])
    assert len(pairs) == 350
    assert max(abs(a - b) for a, b in pairs) < 1e-6


def test_ttm_alignment_modes_boundary():
    quarters = [
        {"q": "Q0", "end": "2024-12-31", "reported": True, "reportedOn": "2025-02-20", "total": 50},
        {"q": "Q1", "end": "2025-03-31", "reported": True, "reportedOn": "2025-05-01", "total": 100},
        {"q": "Q2", "end": "2025-06-30", "reported": True, "reportedOn": "2025-08-07", "total": 200},
        {"q": "Q3", "end": "2025-09-30", "reported": True, "reportedOn": "2025-11-12", "total": 300},
        {"q": "Q4", "end": "2025-12-31", "reported": True, "reportedOn": "2026-02-25", "total": 400},
    ]
    # 季度末对齐: Q4 末日当天即计入
    assert ind.ttm(quarters, "2025-12-31", mode="end") == 100 + 200 + 300 + 400
    # 发布日对齐: 发布日当天才计入, 前一天仍是旧窗口
    assert ind.ttm(quarters, "2026-02-24", mode="reported") == 50 + 100 + 200 + 300
    assert ind.ttm(quarters, "2026-02-25", mode="reported") == 100 + 200 + 300 + 400
    # 不足 4 季
    assert ind.ttm(quarters, "2025-01-01", mode="end") is None
    # 未发布的季度不计入
    un = quarters + [{"q": "Q5", "end": "2026-03-31", "reported": False, "reportedOn": None, "total": 999}]
    assert ind.ttm(un, "2026-04-01", mode="end") == 100 + 200 + 300 + 400


def test_fit_shares_and_ps_series_match_ref(ref_cd):
    shares = ind.fit_shares(ref_cd["d"], ref_cd["close"], ref_cd["psTTM"], ref_cd["quarters"])
    assert abs(shares - SHARES) / SHARES < 0.005
    out = ind.ps_series(ref_cd["d"], ref_cd["close"], shares, ref_cd["quarters"], mode="end")
    pairs = _finite_pairs(out, ref_cd["psTTM"])
    assert len(pairs) == 364
    assert max(abs(a - b) / b for a, b in pairs) < 0.0001  # 原站构建时的舍入


def test_ps_proxy_formula():
    closes = [100.0, 200.0]
    usdc = [50e9, 60e9]
    teny = [4.0, 5.0]  # 百分比
    out = ind.ps_proxy(closes, 100e6, usdc, teny)
    assert out[0] == pytest.approx(100 * 100e6 / (50e9 * 0.04 * 1.2))
    assert out[1] == pytest.approx(200 * 100e6 / (60e9 * 0.05 * 1.2))


def test_align_daily_forward_fill():
    points = {"2025-01-01": 10.0, "2025-01-04": 12.0}
    dates = ["2024-12-31", "2025-01-02", "2025-01-03", "2025-01-04", "2025-01-05"]
    assert ind.align_daily(points, dates) == [None, 10.0, 10.0, 12.0, 12.0]


def test_pct_change_lookback():
    pts = {"2025-01-01": 100.0, "2025-04-01": 120.0, "2025-07-02": 90.0}
    # 目标日 2025-07-02, 回看 180 天 → 基准取 2025-01-04 之前最近 = 2025-01-01
    assert ind.pct_change(pts, "2025-07-02", 180) == pytest.approx(-10.0)
    # 目标日回看后基准缺失 → None
    assert ind.pct_change({"2025-06-01": 5.0}, "2025-06-01", 30) is None
