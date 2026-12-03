"""v6 信号分黄金回归: 公式锚点来自原站页面文案, st/sb/bt 用 ref 数据全量验证。

已破解的口径(见探索记录):
- reportedOn: 2024各季+2025Q1=2025-06-05(IPO), 2025Q2=08-07, 2025Q3=11-12,
  2025Q4=2026-02-25, 2026Q1=05-12, 2026Q2=08-05, 2026Q3=11-04 (盘后发布次日生效)
- 打分起始 gate=2025-11-12 (原站FAQ口径: 首个凑齐4季财报的日子)
- st = round((估值+恐慌+基本面)*1.3*否决, 1), 封顶130
- sb = [round(估值), round(恐慌), round(基本面)]
- 否决看市占率90天 pp 差(非相对变化), 参考期内从未触发
"""
import pytest

from lib import scoring as sc

REP_ON = {
    "2024Q1": "2025-06-05", "2024Q2": "2025-06-05", "2024Q3": "2025-06-05",
    "2024Q4": "2025-06-05", "2025Q1": "2025-06-05", "2025Q2": "2025-08-07",
    "2025Q3": "2025-11-12", "2025Q4": "2026-02-25", "2026Q1": "2026-05-12",
    "2026Q2": "2026-08-05", "2026Q3": "2026-11-04",
}
GATE = "2025-11-12"
SHARES = 256553104.002572  # 原站精确隐含股数(364天反解)


def _quarters(ref_cd):
    return [{**q, "reportedOn": REP_ON[q["q"]]}
            for q in ref_cd["quarters"] if q["q"] in REP_ON]


def test_layers_match_page_copy():
    # 页面文案钉死的当日分解: P/S 5.27x→40, RSI 31.5→18, USDC180 -9.9%→-6.6, 市占率-0.1pp→不否决
    assert sc.val_layer(8) == 0 and sc.val_layer(6) == 30 and sc.val_layer(4.5) == 50
    assert sc.val_layer(3.5) == 65 and sc.val_layer(2.5) == 80
    assert sc.val_layer(5.27) == pytest.approx(39.73, abs=0.05)
    assert sc.val_layer(10) == 0 and sc.val_layer(2) == 80
    assert sc.fear_layer(45) == 0 and sc.fear_layer(30) == 20
    assert sc.fear_layer(31.5) == pytest.approx(18.0, abs=0.01)
    assert sc.fear_layer(50) == 0 and sc.fear_layer(20) == 20
    assert sc.fund_layer(-9.9) == pytest.approx(-6.6, abs=0.01)
    assert sc.fund_layer(15) == 10 and sc.fund_layer(-15) == -10
    assert sc.fund_layer(0) == 0
    assert sc.veto_mult(-0.1) == 1.0   # 掉0.1pp 不触发
    assert sc.veto_mult(-2.5) == 1.0   # 2.5pp 起扣
    assert sc.veto_mult(-4.0) == pytest.approx(0.8)
    assert sc.veto_mult(-6.0) == pytest.approx(0.8)  # 钳制


def test_score_composition():
    # (39.73 + 18 - 6.6) * 1.3 = 66.5 (页面显示的 67 为展示舍入); 封顶130
    assert sc.score(ps=5.27, rsi=31.5, usdc_chg180=-9.9, share_drop90_pp=-0.1) == pytest.approx(66.5, abs=0.1)
    assert sc.score(ps=2.0, rsi=10, usdc_chg180=20, share_drop90_pp=0) == 130.0


def test_score_history_matches_ref(ref_cd):
    qs = _quarters(ref_cd)
    st, sb = sc.score_history(
        dates=ref_cd["d"], closes=ref_cd["close"], rsi_arr=ref_cd["rsi"],
        usdc_points=dict(zip(ref_cd["ud"], ref_cd["uv"])),
        share_points=dict(zip(ref_cd["d"], ref_cd["usdcShare"])),
        quarters=qs, shares=SHARES, gate=GATE)
    # gate 之前全 None, 之后全有值 (253 天)
    first = ref_cd["d"].index(GATE)
    assert st[:first] == [None] * first and sb[:first] == [None] * first
    scored = [(m, n) for m, n in zip(st[first:], sb[first:])]
    assert len([1 for v in st[first:] if v is not None]) == 253
    # 逐日对比
    bad_st = [(i, m, ref_cd["st"][i]) for i, m in enumerate(st)
              if (m is None) != (ref_cd["st"][i] is None)
              or (m is not None and abs(m - ref_cd["st"][i]) > 0.11)]
    assert not bad_st, bad_st[:5]
    assert sb == ref_cd["sb"]


def test_backtest_matches_ref(ref_cd):
    bt = sc.backtest(ref_cd["d"], ref_cd["close"], ref_cd["st"],
                     now_close=ref_cd["close"][-1],
                     thresholds=[30, 40, 45, 55, 65, 85])
    ref_bt = ref_cd["bt"]
    assert bt["from"] == ref_bt["from"] == GATE
    assert bt["to"] == ref_bt["to"]
    assert bt["scoredDays"] == ref_bt["scoredDays"] == 253
    assert bt["baselineCost"] == pytest.approx(ref_bt["baselineCost"], rel=1e-4)
    assert bt["baselineVsNowPct"] == pytest.approx(ref_bt["baselineVsNowPct"], abs=0.01)
    assert [t["th"] for t in bt["thresholds"]] == [30, 40, 45, 55, 65, 85]
    for mine, ref in zip(bt["thresholds"], ref_bt["thresholds"]):
        assert mine["days"] == ref["days"], mine["th"]
        assert mine["segments"] == ref["segments"], mine["th"]
        if ref["cost"] is not None:
            assert mine["cost"] == pytest.approx(ref["cost"], rel=1e-4), mine["th"]
            assert mine["vsNowPct"] == pytest.approx(ref["vsNowPct"], abs=0.01)
            assert mine["minClose"] == pytest.approx(ref["minClose"], rel=1e-4)
            assert mine["maxClose"] == pytest.approx(ref["maxClose"], rel=1e-4)
        else:
            assert mine["days"] == 0 and mine["cost"] is None
