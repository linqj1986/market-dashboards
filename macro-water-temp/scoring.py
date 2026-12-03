# -*- coding: utf-8 -*-
"""纯计算逻辑：百分位评分、动量、权重汇总、状态分区、Farside 解析。

不依赖网络，方便单元测试。时间序列统一用 [(datetime.date, float), ...] 且按日期升序。
"""
from __future__ import annotations

import bisect
import datetime as dt
import re
from typing import Iterable, Optional, Sequence

Series = Sequence[tuple]

LEVEL_WEIGHT = 0.7      # 水平分占比，其余为 90 日动量分
MOMENTUM_DAYS = 90

ZONES = [
    {"id": "ice", "label": "冰水", "status": "冰水期", "max": 25},
    {"id": "cold", "label": "偏冷", "status": "偏冷期", "max": 50},
    {"id": "warm", "label": "温水", "status": "温水期", "max": 75},
    {"id": "boil", "label": "沸水", "status": "沸水期", "max": 101},
]


def percentile_rank(values: Iterable[Optional[float]], x: float) -> Optional[float]:
    """x 在 values 中的百分位（0-100），并列取中位秩。空序列返回 None。"""
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    lt = sum(1 for v in vals if v < x)
    eq = sum(1 for v in vals if v == x)
    return 100.0 * (lt + 0.5 * eq) / len(vals)


def direction_score(pct: Optional[float], direction: int) -> Optional[float]:
    """direction=+1 越高越热；-1 越高越冷（取反）。"""
    if pct is None:
        return None
    return pct if direction > 0 else 100.0 - pct


def item_score(level: Optional[float], momentum: Optional[float],
               level_weight: float = LEVEL_WEIGHT) -> Optional[float]:
    if level is None and momentum is None:
        return None
    if level is None:
        return momentum
    if momentum is None:
        return level
    return level_weight * level + (1.0 - level_weight) * momentum


def mean(values: Iterable[Optional[float]]) -> Optional[float]:
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if vals else None


def effective_weights(raw: dict) -> dict:
    """原始权重按比例归一化到 100%。"""
    total = sum(max(0.0, float(v)) for v in raw.values())
    return {k: (max(0.0, float(v)) / total * 100.0 if total else 0.0) for k, v in raw.items()}


def composite(group_scores: dict, raw_weights: dict) -> Optional[float]:
    """总分 = Σ(有效权重 × 因子分) / 100；没有有效因子时返回 None。"""
    keys = [k for k, s in group_scores.items()
            if s is not None and raw_weights.get(k, 0) > 0]
    if not keys:
        return None
    eff = effective_weights({k: raw_weights[k] for k in keys})
    return sum(group_scores[k] * eff[k] for k in keys) / 100.0


def zone_of(score: Optional[float]) -> dict:
    if score is None:
        return {"id": "unknown", "label": "—", "status": "暂无", "max": 0}
    for z in ZONES:
        if score < z["max"]:
            return z
    return ZONES[-1]


def window_slice(series: Series, days: int = 3650, end: Optional[dt.date] = None) -> Series:
    """取 end（默认序列最后一天）往前 days 天内的观测。"""
    if not series:
        return []
    end = end or series[-1][0]
    start = end - dt.timedelta(days=days)
    i = bisect.bisect_left([d for d, _ in series], start)
    return series[i:]


def momentum_series(series: Series, days: int = MOMENTUM_DAYS,
                    tolerance_days: int = 45) -> Series:
    """动量 = 当前值 − 约 days 天前的值（取不早于该日且容差内最近的一期）。"""
    dates = [d for d, _ in series]
    out = []
    for d, v in series:
        target = d - dt.timedelta(days=days)
        j = bisect.bisect_right(dates, target) - 1
        if j >= 0 and (target - dates[j]).days <= tolerance_days:
            out.append((d, v - series[j][1]))
    return out


def rolling_sum(series: Series, n: int) -> Series:
    """滚动 n 期求和（用于 ETF 日净流量 → 30 日净流量）。"""
    out = []
    acc = 0.0
    for i, (d, v) in enumerate(series):
        acc += v
        if i >= n:
            acc -= series[i - n][1]
        if i >= n - 1:
            out.append((d, acc))
    return out


def rolling_mean(series: Series, n: int) -> Series:
    out = []
    for i in range(n - 1, len(series)):
        out.append((series[i][0], sum(v for _, v in series[i - n + 1:i + 1]) / n))
    return out


_FARSIDE_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_FARSIDE_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
_FARSIDE_DATE = re.compile(r"(\d{1,2} [A-Z][a-z]{2} \d{4})")
_FARSIDE_NUM = re.compile(r"\(?(-?\d+(?:\.\d+)?)\)?")
_TAG = re.compile(r"<[^>]+>")


def parse_farside_html(html: str) -> dict:
    """解析 farside.co.uk/btc/ 页面：返回 {date: 当日总净流量(百万美元)}。

    每行第一个 td 是日期，最后一个 td 是 Total；负数用括号表示，如 (203.8)。
    """
    out: dict = {}
    for row in _FARSIDE_ROW.findall(html):
        cells = _FARSIDE_CELL.findall(row)
        if len(cells) < 3:
            continue
        m = _FARSIDE_DATE.search(_TAG.sub("", cells[0]))
        if not m:
            continue
        try:
            d = dt.datetime.strptime(m.group(1), "%d %b %Y").date()
        except ValueError:
            continue
        text = _TAG.sub("", cells[-1]).strip()
        mm = _FARSIDE_NUM.fullmatch(text)
        if not mm:
            continue
        v = float(mm.group(1))
        out[d] = -v if text.startswith("(") else v
    return out
