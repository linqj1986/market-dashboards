"""v6 买入信号分与回测 —— 公式已用原站 253 个可打分日全量验证(零误差)。

三层: 估值层(实时口径P/S, 发布日对齐) 0-80 + 恐慌层(RSI14) 0-20 + 基本面层(USDC180天) ±10
总分 = (三层之和) × 1.3 × 否决乘数, 封顶 130。否决只看市占率 90 天 pp 变化。
"""
from bisect import bisect_right
from datetime import date, timedelta

from .indicators import pct_change, ttm

VAL_ANCHORS = [(8, 0), (6, 30), (4.5, 50), (3.5, 65), (2.5, 80)]


def val_layer(ps: float) -> float:
    if ps >= 8:
        return 0.0
    if ps <= 2.5:
        return 80.0
    for (x1, y1), (x2, y2) in zip(VAL_ANCHORS, VAL_ANCHORS[1:]):
        if x2 <= ps <= x1:
            return y1 + (x1 - ps) / (x1 - x2) * (y2 - y1)
    return 0.0


def fear_layer(rsi: float) -> float:
    return min(max((45 - rsi) / 15 * 20, 0), 20)


def fund_layer(usdc_chg180_pct: float) -> float:
    return min(max(usdc_chg180_pct / 15 * 10, -10), 10)


def veto_mult(share_drop90_pp: float) -> float:
    """share_drop90_pp 为负表示市占率下滑(百分点差值, 非相对变化)。"""
    drop = -share_drop90_pp
    if drop <= 2.5:
        return 1.0
    return max(0.8, 1.0 - (drop - 2.5) / 1.5 * 0.2)


def score(ps: float, rsi: float, usdc_chg180: float, share_drop90_pp: float) -> float:
    total = (val_layer(ps) + fear_layer(rsi) + fund_layer(usdc_chg180)) * 1.3
    return min(round(total * veto_mult(share_drop90_pp), 1), 130.0)


def _share_drop_pp(share_points: dict, d: str, days: int = 90) -> float | None:
    keys = sorted(share_points)
    i = bisect_right(keys, d) - 1
    if i < 0:
        return None
    now = share_points[keys[i]]
    tgt = (date(*map(int, d.split("-"))) - timedelta(days=days)).isoformat()
    j = bisect_right(keys, tgt) - 1
    if j < 0:
        return None
    return now - share_points[keys[j]]


def score_history(dates, closes, rsi_arr, usdc_points, share_points,
                  quarters, shares, gate: str):
    """返回 (st, sb): st=每日总分(1位小数), sb=[round(估值),round(恐慌),round(基本面)]。"""
    st, sb = [None] * len(dates), [None] * len(dates)
    for i, d in enumerate(dates):
        if d < gate or rsi_arr[i] is None or closes[i] is None:
            continue
        t = ttm(quarters, d, mode="reported")
        if not t:
            continue
        v = val_layer(closes[i] * shares / t)
        f = fear_layer(rsi_arr[i])
        u180 = pct_change(usdc_points, d, 180)
        if u180 is None:
            continue
        fd = fund_layer(u180)
        drop = _share_drop_pp(share_points, d)
        veto = veto_mult(drop) if drop is not None else 1.0
        st[i] = min(round((v + f + fd) * 1.3 * veto, 1), 130.0)
        sb[i] = [round(v), round(f), round(fd)]
    return st, sb


def _segments(idx_hit: list[int]) -> int:
    """独立段: 连续触发日游程, 间隔 ≤3 个交易日的相邻游程合并为一段 (原站口径)。"""
    if not idx_hit:
        return 0
    seg = 1
    for a, b in zip(idx_hit, idx_hit[1:]):
        if b - a > 4:  # 中间隔了 >3 个交易日
            seg += 1
    return seg


def backtest(dates, closes, st, now_close, thresholds=(30, 40, 45, 55, 65, 85)):
    """按分数纪律定投回测: cost = 触发日收盘的调和平均(等额定投成本);
    vsNowPct = 现价相对成本的涨跌幅 (62.2/66.4-1 = -6.3% 表示现价低于成本6.3%)。"""
    idx = [i for i, s in enumerate(st) if s is not None]
    closes_scored = [closes[i] for i in idx]
    out = {
        "from": dates[idx[0]],
        "to": dates[idx[-1]],
        "scoredDays": len(idx),
        "baselineCost": len(closes_scored) / sum(1 / c for c in closes_scored),
    }
    out["baselineVsNowPct"] = (now_close / out["baselineCost"] - 1) * 100
    rows = []
    for th in thresholds:
        hit_idx = [i for i in idx if st[i] >= th]
        hit = [closes[i] for i in hit_idx]
        if hit:
            cost = len(hit) / sum(1 / c for c in hit)
            rows.append({"th": th, "days": len(hit), "segments": _segments(hit_idx), "cost": cost,
                         "vsNowPct": (now_close / cost - 1) * 100,
                         "minClose": min(hit), "maxClose": max(hit)})
        else:
            rows.append({"th": th, "days": 0, "segments": 0, "cost": None,
                         "vsNowPct": None, "minClose": None, "maxClose": None})
    out["thresholds"] = rows
    return out
