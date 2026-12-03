"""组装 CD: 顶层 schema 与原站完全一致(前端 JS 依赖), 新增 meta 供渲染。"""
from datetime import date, datetime, timedelta, timezone

from . import indicators as ind
from . import scoring as sc

ZONES = [
    {"min": 85, "name": "历史机遇", "color": "#d95926", "action": "极端错杀,历史从未出现,出现即重手到满"},
    {"min": 65, "name": "极度低估", "color": "#9085e9", "action": "重手分批"},
    {"min": 45, "name": "低估", "color": "#3987e5", "action": "加倍投入"},
    {"min": 30, "name": "偏低估", "color": "#199e70", "action": "小额分批开始"},
    {"min": 0, "name": "观望", "color": "#898781", "action": "不买,继续观察"},
]
USDC_START = "2024-01-01"


def _daily_grid(start_iso: str, end_iso: str) -> list[str]:
    out = []
    cur = date(*map(int, start_iso.split("-")))
    end = date(*map(int, end_iso.split("-")))
    while cur <= end:
        out.append(cur.isoformat())
        cur += timedelta(days=1)
    return out


def _quarters_out(fin: dict) -> list[dict]:
    out = []
    reported = [q for q in fin["quarters"] if q.get("reported")]
    for k, q in enumerate(reported):
        e = {key: q.get(key) for key in ("q", "end", "reported", "reportedOn",
                                         "reserve", "other", "total", "ebitda")}
        e.update({key: q[key] for key in q if key not in e})  # extras(usdc_avg等)
        prev = reported[k - 1]["total"] if k > 0 else None
        e["qoq"] = (q["total"] / prev - 1) * 100 if prev else None
        year_ago = None
        for p in reported:
            if p["end"][:4] == str(int(q["end"][:4]) - 1) and p["end"][5:] == q["end"][5:]:
                year_ago = p["total"]
        e["yoy"] = (q["total"] / year_ago - 1) * 100 if year_ago else None
        out.append(e)
    # 下一季占位
    last = reported[-1]
    y, qn = int(last["end"][:4]), (int(last["end"][5:7]) - 1) // 3 + 1
    ny, nq = (y + 1, 1) if qn == 4 else (y, qn + 1)
    nxt_end = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}[nq]
    out.append({"q": f"{ny}Q{nq}", "end": f"{ny}-{nxt_end}",
                "reported": False, "reportedOn": None, "reserve": None, "other": None,
                "total": None, "qoq": None, "yoy": None, "ebitda": None})
    return out


def build_cd(fin: dict, fetched: dict) -> dict:
    yh = fetched["yahoo"]
    d, close = yh["d"], yh["close"]
    llama = fetched["llama"]
    quarters = _quarters_out(fin)
    shares_ps = fin["shares"]["ps"]

    ma120 = ind.ma(close, 120)
    ma200 = ind.ma(close, 200)
    rsi = ind.rsi(close, 14)
    psTTM = ind.ps_series(d, close, shares_ps, quarters, mode="end")

    # USDC 日线(自然日, 前值填充) + 市占率
    usdc_pts = llama["usdc"]
    usdt_pts = llama["usdt"]
    total_pts = llama["total_usd"]
    ud = _daily_grid(USDC_START, max(usdc_pts))
    uv = ind.align_daily(usdc_pts, ud)
    udelta = [None] + [b - a for a, b in zip(uv, uv[1:])]

    usdc_a = ind.align_daily(usdc_pts, d)
    usdt_a = ind.align_daily(usdt_pts, d)
    total_a = ind.align_daily(total_pts, d)
    usdcShare = [u / t * 100 if (u and t) else None for u, t in zip(usdc_a, total_a)]
    usdtShare = [u / t * 100 if (u and t) else None for u, t in zip(usdt_a, total_a)]
    otherShare = [100 - a - b if (a is not None and b is not None) else None
                  for a, b in zip(usdcShare, usdtShare)]

    teny_a = ind.align_daily(fetched["treasury"], d)
    psProxy = ind.ps_proxy(close, shares_ps, usdc_a, teny_a)

    st, sb = sc.score_history(
        d, close, rsi, usdc_pts,
        {ds: s for ds, s in zip(d, usdcShare) if s is not None},
        quarters, shares_ps, fin["gate"])
    bt = sc.backtest(d, close, st, close[-1])

    ath_i = max(range(len(close)), key=lambda i: close[i])
    low_i = min(range(len(close)), key=lambda i: close[i])

    cd = {
        "d": d, "close": close, "ma120": ma120, "ma200": ma200, "rsi": rsi,
        "psTTM": psTTM, "psProxy": psProxy,
        "usdcShare": usdcShare, "usdtShare": usdtShare, "otherShare": otherShare,
        "ud": ud, "uv": uv, "udelta": udelta,
        "quarters": quarters,
        "ipoDate": fin.get("ipoDate", "2025-06-05"),
        "athDate": d[ath_i], "ath": close[ath_i],
        "lowDate": d[low_i], "low": close[low_i],
        "st": st, "sb": sb,
        "scoring": {"zones": ZONES}, "minBuy": 30, "bt": bt,
        "meta": _meta(fin, fetched, d, close, quarters, usdc_pts, total_pts,
                      usdcShare, usdtShare, otherShare, ud, uv, teny_a, shares_ps),
    }
    return cd


def _meta(fin, fetched, d, close, quarters, usdc_pts, total_pts,
          usdcShare, usdtShare, otherShare, ud, uv, teny_a, shares_ps):
    reported = [q for q in quarters if q["reported"]]
    ttm_q = reported[-4:]
    price, prev = fetched["yahoo"]["price"], fetched["yahoo"]["prev_close"]
    fl = fin["shares"]["float"]
    last_i = len(d) - 1

    def chg(pts, days):
        return ind.pct_change(pts, max(pts), days)

    def base_at(pts, days):
        """实时快照的自然日回看基准(锚定最后交易日, 前值填充)。"""
        tgt = (date(*map(int, d[last_i].split("-"))) - timedelta(days=days)).isoformat()
        return ind.align_daily(pts, [tgt])[0]

    def chg_at(dstr, days):
        return ind.pct_change(usdc_pts, dstr, days)

    def pp(series, days):
        # 基准 = 回看日后第一个交易日(原站口径: 30d +0.07 / 90d -0.1 双验证)
        tgt = (date(*map(int, d[last_i].split("-"))) - timedelta(days=days)).isoformat()
        keys = sorted(k for k, v in zip(d, series) if v is not None)
        from bisect import bisect_left, bisect_right
        i = bisect_right(keys, d[last_i]) - 1
        j = bisect_left(keys, tgt)
        if j >= len(keys):
            j = len(keys) - 1
        if j < 0:
            return None
        return series[d.index(keys[i])] - series[d.index(keys[j])]

    llama = fetched["llama"]
    usdc_now = llama.get("usdc_now") or usdc_pts[max(usdc_pts)]
    total_now = llama.get("total_now") or total_pts[max(total_pts)]

    return {
        "price": price, "prev_close": prev,
        "change_pct": (price / prev - 1) * 100,
        "float_cap": fl * price, "fdv": fin["shares"]["diluted"] * price,
        "shares": fin["shares"],
        "ttm_total": sum(q["total"] for q in ttm_q),
        "ttm_reserve": sum(q["reserve"] for q in ttm_q),
        "ttm_ebitda": sum(q["ebitda"] for q in ttm_q),
        "tile_ps": fl * price / sum(q["total"] for q in ttm_q),
        "tile_ps_ebitda": fl * price / sum(q["ebitda"] for q in ttm_q),
        "coinbase_pct": fin["coinbase_pct"],
        "coinbase_ttm": sum(q["reserve"] for q in ttm_q) * fin["coinbase_pct"] / 100,
        # tile 口径: 实时值 vs 自然日回看基准
        "usdc_now": usdc_now,
        "usdc_7d": (usdc_now / base_at(usdc_pts, 7) - 1) * 100,
        "usdc_30d": (usdc_now / base_at(usdc_pts, 30) - 1) * 100,
        "usdc_delta7": usdc_now - base_at(usdc_pts, 7),
        "usdc_delta30": usdc_now - base_at(usdc_pts, 30),
        "total_now": total_now,
        "total_30d": (total_now / base_at(total_pts, 30) - 1) * 100,
        # gauge 口径: 最后交易日 vs 自然日回看(与评分一致)
        "g_usdc_30d": chg_at(d[last_i], 30), "g_usdc_90d": chg_at(d[last_i], 90),
        "g_usdc_180d": chg_at(d[last_i], 180), "g_usdc_365d": chg_at(d[last_i], 365),
        "share30_usdc": pp(usdcShare, 30), "share30_usdt": pp(usdtShare, 30),
        "share30_other": pp(otherShare, 30),
        "share90_usdc": pp(usdcShare, 90),
        "teny_now": teny_a[-1],
        "fin_updated": fin["updated"],
        "gate": fin["gate"],
        "guidance": fin["guidance"],
        "latest_q": reported[-1],
        "prev_q": reported[-2],
        "last_close": close[-1], "last_date": d[last_i],
        "ath": close[max(range(len(close)), key=lambda i: close[i])],
        "low": close[min(range(len(close)), key=lambda i: close[i])],
    }
