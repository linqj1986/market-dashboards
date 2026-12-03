"""技术指标与估值序列 —— 公式已用原站 364 天黄金数据逐一验证:

- ma: 简单算术平均, 窗口不足为 None (ref ma120 首值在索引 119)
- rsi: Wilder 平滑 (ref 350 点零误差)
- ttm(mode='end'): 季度末对齐 —— psTTM 用 (max err 0.0012%)
- ttm(mode='reported'): 财报发布日对齐 —— 信号分估值层用 (口径说明)
- 隐含股数: 常数 256.55M (fit_shares 拟合, 全程常数)
- psProxy = close*shares / (USDC * 10Y% * 1.2)
"""
from bisect import bisect_right
from statistics import median


def ma(closes: list, n: int) -> list:
    out = [None] * len(closes)
    s = 0.0
    for i, c in enumerate(closes):
        if c is None:
            continue
        s += c
        if i >= n:
            s -= closes[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def rsi(closes: list, n: int = 14) -> list:
    """Wilder RSI: 前 n 日简单平均初始化, 之后指数平滑。首个值在索引 n。"""
    out = [None] * len(closes)
    gains = losses = 0.0
    ag = al = None
    for i in range(1, len(closes)):
        ch = closes[i] - closes[i - 1]
        g, l = max(ch, 0.0), max(-ch, 0.0)
        if i <= n:
            gains += g
            losses += l
            if i == n:
                ag, al = gains / n, losses / n
                out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
        elif ag is not None:
            ag = (ag * (n - 1) + g) / n
            al = (al * (n - 1) + l) / n
            out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def ttm(quarters: list[dict], d: str, mode: str = "end") -> float | None:
    """最近 4 个已发布季度的 total 之和。
    mode='end': 季度 end <= d 即计入 (psTTM 口径)
    mode='reported': reportedOn <= d 才计入 (信号分实时口径, 不偷看未来)
    """
    key = "end" if mode == "end" else "reportedOn"
    avail = [q for q in quarters if q.get("reported") and q.get(key) and q[key] <= d]
    if len(avail) < 4:
        return None
    avail.sort(key=lambda q: q["end"])
    return sum(q["total"] for q in avail[-4:])


def fit_shares(dates: list[str], closes: list, ps_ref: list, quarters: list[dict]) -> float:
    """中位数拟合常数隐含股数: shares_i = psTTM_i * TTM_i / close_i"""
    implied = []
    for i, ds in enumerate(dates):
        t = ttm(quarters, ds, mode="end")
        if t and closes[i] and ps_ref[i]:
            implied.append(ps_ref[i] * t / closes[i])
    return median(implied)


def ps_series(dates: list[str], closes: list, shares: float,
              quarters: list[dict], mode: str = "end") -> list:
    out = []
    for ds, c in zip(dates, closes):
        t = ttm(quarters, ds, mode=mode)
        out.append(c * shares / t if (t and c) else None)
    return out


def ps_proxy(closes: list, shares: float, usdc: list, teny_pct: list) -> list:
    """日频 P/S 代理 = 市值 / (USDC × 10Y% × 1.2)"""
    return [
        c * shares / (u * t / 100 * 1.2) if (c and u and t) else None
        for c, u, t in zip(closes, usdc, teny_pct)
    ]


def align_daily(points: dict[str, float], dates: list[str]) -> list:
    """把 {date: val} 对齐到 dates 网格: 前值填充, 首值之前为 None。"""
    sorted_keys = sorted(points)
    out = []
    last = None
    for d in dates:
        if d in points:
            last = points[d]
        else:
            i = bisect_right(sorted_keys, d)
            if i > 0:
                # d 不在 points 但可能落在两个点之间 → 取前值
                prev = sorted_keys[i - 1]
                if prev < d:
                    last = points[prev]
        out.append(last)
    return out


def pct_change(points: dict[str, float], d: str, days: int) -> float | None:
    """自然日回看变化%: 基准 = d-days 当日或之前最近的值; 任一缺失返回 None。"""
    sorted_keys = sorted(points)
    i = bisect_right(sorted_keys, d) - 1
    if i < 0:
        return None
    now = points[sorted_keys[i]]
    # 回看基准日
    y, m, dd = map(int, d.split("-"))
    from datetime import date, timedelta
    target = date(y, m, dd) - timedelta(days=days)
    j = bisect_right(sorted_keys, target.isoformat()) - 1
    if j < 0:
        return None
    base = points[sorted_keys[j]]
    if base in (None, 0):
        return None
    return (now / base - 1) * 100
