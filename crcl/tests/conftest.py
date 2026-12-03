import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def ref_cd():
    """黄金数据集: 原站内嵌 CD 的完整拷贝"""
    with open(ROOT / "reference_cd.json", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="session")
def orig_html():
    """黄金页面: 原站抓取的完整 HTML"""
    with open(ROOT / "tests" / "fixtures" / "original.html", encoding="utf-8") as f:
        return f.read()


def make_fetched(ref, fin_shares_ps):
    """由黄金数据重建 fetched 输入(模拟抓取结果; 10Y 由 psProxy 反解 roundtrip)。"""
    from lib.indicators import ttm as _  # noqa: F401  (确保可导入)
    usdc_pts = dict(zip(ref["ud"], ref["uv"]))
    total_pts, usdt_pts = {}, {}
    for i, ds in enumerate(ref["d"]):
        s, st_ = ref["usdcShare"][i], ref["usdtShare"][i]
        if s and ds in usdc_pts:
            total_pts[ds] = usdc_pts[ds] / (s / 100)
            usdt_pts[ds] = total_pts[ds] * st_ / 100
    teny = {}
    for i, ds in enumerate(ref["d"]):
        if ref["psProxy"][i] and ref["close"][i] and ds in usdc_pts:
            teny[ds] = 100 * ref["close"][i] * fin_shares_ps / (
                ref["psProxy"][i] * usdc_pts[ds] * 1.2)
    return {
        "yahoo": {"d": list(ref["d"]), "close": list(ref["close"]),
                  "price": 62.21, "prev_close": 62.20},
        "llama": {"usdc": usdc_pts, "usdt": usdt_pts, "total_usd": total_pts,
                  "usdc_now": 69.47e9, "total_now": 288.18e9},
        "treasury": teny,
    }
