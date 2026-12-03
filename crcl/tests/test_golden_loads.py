"""黄金基线完整性: reference_cd.json 与 original.html 的 schema 固定下来。"""

EXPECTED_KEYS = {
    "d", "close", "ma120", "ma200", "rsi", "psTTM", "psProxy",
    "usdcShare", "usdtShare", "otherShare",
    "ud", "uv", "udelta",
    "quarters", "ipoDate", "athDate", "ath", "lowDate", "low",
    "st", "sb", "scoring", "minBuy", "bt",
}


def test_ref_cd_schema(ref_cd):
    assert set(ref_cd.keys()) == EXPECTED_KEYS
    assert len(ref_cd["d"]) == 364
    assert all(len(ref_cd[k]) == 364 for k in (
        "close", "ma120", "ma200", "rsi", "psTTM", "psProxy",
        "usdcShare", "usdtShare", "otherShare", "st", "sb"))
    assert len(ref_cd["ud"]) == 1050
    assert len(ref_cd["uv"]) == 1050
    assert len(ref_cd["udelta"]) == 1050
    assert len(ref_cd["quarters"]) == 12  # 2024Q1..2026Q3(11个已发布) + 2026Q4占位
    assert ref_cd["ipoDate"] == "2025-06-05"
    assert ref_cd["minBuy"] == 30


def test_orig_html_contains_cd(orig_html):
    assert "var CD = {" in orig_html
    assert "plotly" in orig_html.lower()
    assert orig_html.count("<html") == 1
