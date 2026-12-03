"""fetchers 解析逻辑: 用真实 API 的小样本 fixture 测试, 不发网络。"""
import json
from datetime import date
from pathlib import Path

import pytest

from lib import fetchers

FIX = Path(__file__).parent / "fixtures" / "samples"


def test_yahoo_parse():
    raw = json.loads((FIX / "yahoo.json").read_text())
    out = fetchers._parse_yahoo(raw)
    assert out["d"][0] == "2025-11-14" and out["d"][-1] == "2026-11-13"
    assert len(out["d"]) == 6 == len(out["close"])
    assert out["close"][0] == pytest.approx(81.89, abs=0.01)
    assert out["close"][-1] == pytest.approx(62.20, abs=0.01)
    assert out["price"] == pytest.approx(62.2)
    # 末根日线(2026-11-13)早于今天 → prev_close = 最后一根已完成收盘
    assert out["prev_close"] == pytest.approx(62.20)


def test_yahoo_prev_close_intraday(monkeypatch):
    """末根 bar = 今天(盘中未完成) → prev_close = 前一收盘 close[-2]。"""
    raw = json.loads((FIX / "yahoo.json").read_text())
    from datetime import datetime, timezone
    today = datetime.now(timezone.utc).date().isoformat()
    r = raw["chart"]["result"][0]
    r["timestamp"][-1] = int(datetime.now(timezone.utc).timestamp())
    out = fetchers._parse_yahoo(raw)
    assert out["prev_close"] == pytest.approx(out["close"][-2])


def test_defillama_chain_aggregate():
    raw = json.loads((FIX / "llama_usdc.json").read_text())
    out = fetchers._parse_coin(raw)
    # 跨链按日求和; 日期为 UTC 自然日字符串
    assert all(isinstance(k, str) and len(k) == 10 for k in out)
    assert len(out) >= 8  # 两链 6+4 个点(日期部分重叠)
    recent = [v for k, v in out.items() if k >= "2026-01-01"]
    assert recent and all(v > 1e9 for v in recent)  # 近期 USDC 在百亿量级


def test_defillama_total_parse():
    raw = json.loads((FIX / "llama_all.json").read_text())
    out = fetchers._parse_total(raw)
    assert len(out) == 6
    last_date = max(out)
    assert out[last_date] == pytest.approx(287.115e9, rel=0.01)  # $287B 量级


def test_treasury_parse():
    text = (FIX / "ust.csv").read_text()
    out = fetchers._parse_treasury(text)
    assert out["2026-11-13"] == pytest.approx(5.15)
    assert out["2026-01-02"] == pytest.approx(4.19)
    assert all(isinstance(v, float) for v in out.values())


def test_current_snapshot_parse():
    raw = json.loads((FIX / "llama_coins.json").read_text())
    out = fetchers._parse_current(raw)
    assert out["usdc_now"] == pytest.approx(69.3e9, rel=0.02)
    assert out["total_now"] > 200e9  # 样本仅5币


@pytest.mark.network
def test_live_sources():
    y = fetchers.yahoo_crcl()
    assert y["d"][0] <= "2025-06-10" and y["d"][-1] >= "2026-11-01"
    assert len(y["d"]) > 300
    ll = fetchers.defillama_stables()
    assert ll["usdc"] and ll["usdt"] and ll["total_usd"]
    last = max(ll["usdc"])
    assert ll["usdc"][last] == pytest.approx(69e9, rel=0.05)
    t = fetchers.treasury_10y()
    assert 3.0 < t[max(t)] < 6.0
