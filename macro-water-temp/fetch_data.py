#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""宏观水温 · 数据抓取与评分。

用法:
    python fetch_data.py          # 拉数据、算分，写入 data.json

说明:
- 仅依赖 Python 标准库（3.9+）。
- 网络受限时设置环境变量 HTTPS_PROXY（或开启系统代理），urllib 会自动使用。
- 每个指标独立容错：某个数据源拉不到不影响其他指标，页面会标注"数据源不可用"。
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from scoring import (MOMENTUM_DAYS, composite, direction_score, item_score, mean,
                     momentum_series, parse_farside_html, percentile_rank,
                     rolling_mean, rolling_sum, window_slice, zone_of)

HERE = Path(__file__).resolve().parent
OUT_FILE = HERE / "data.json"
TODAY = dt.datetime.now(dt.timezone.utc).date()

# 普通标识即可。FRED 的 CDN 会丢弃"浏览器 UA + 非 Chrome TLS 指纹"的请求（Python 直连/走代理都会超时），
# 用朴素 UA 反而 1 秒返回。只有 Farside 有 Cloudflare 校验，需要浏览器 UA。
UA = "macro-water-temp/1.0 (https://github.com/linqj1986/macro-water-temp)"
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# 评分窗口
W10 = 3650   # 10 年：宏观指标
W3 = 1095    # 3 年：加密指标


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def rnd(x: Optional[float], nd: int = 1) -> Optional[float]:
    return None if x is None else round(x, nd)


# ---------------------------------------------------------------- HTTP

def http_get(url: str, timeout: int = 60, retries: int = 3,
             headers: Optional[dict] = None) -> bytes:
    hdrs = {"User-Agent": UA, "Accept": "*/*"}
    if headers:
        hdrs.update(headers)
    last: Exception = RuntimeError("unreachable")
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code < 500:          # 4xx 是服务端的明确答复（如序列不存在），重试无意义
                raise
            last = e
            log(f"  重试 {attempt + 1}/{retries} {url.split('?')[0]}: HTTP {e.code}")
            time.sleep(1.5 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            log(f"  重试 {attempt + 1}/{retries} {url.split('?')[0]}: {e}")
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"GET {url} 失败: {last}")


def http_json(url: str, **kw) -> object:
    return json.loads(http_get(url, **kw).decode("utf-8", "replace"))


# ---------------------------------------------------------------- FRED / 财政部

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
_fred_cache: dict = {}
_fred_fails = 0          # 连续失败次数：FRED 整体不可达时快速跳过，避免逐个超时
FRED_TIMEOUT = 60
FRED_MAX_FAILS = 2


def parse_date(s: str) -> dt.date:
    return dt.date.fromisoformat(s[:10])


def fred_series(sid: str) -> list:
    """FRED 公开 CSV（无需 key）→ [(date, value)] 升序，自动去缺失值。"""
    global _fred_fails
    if sid in _fred_cache:
        return _fred_cache[sid]
    if _fred_fails >= FRED_MAX_FAILS:
        raise RuntimeError("FRED 不可达（本次运行已跳过后续 FRED 请求）")
    try:
        text = http_get(FRED_CSV.format(sid=sid), timeout=FRED_TIMEOUT, retries=2).decode("utf-8", "replace")
    except urllib.error.HTTPError:
        raise                      # 序列不存在 ≠ FRED 不可达
    except Exception:
        _fred_fails += 1
        raise
    rows = list(csv.reader(io.StringIO(text)))
    if len(rows) < 3:
        raise RuntimeError(f"FRED {sid}: 响应为空（{text[:80]!r}）")
    out = []
    for row in rows[1:]:
        if len(row) < 2:
            continue
        try:
            out.append((parse_date(row[0]), float(row[1])))
        except ValueError:
            continue  # 缺失值 "."
    out.sort()
    if len(out) < 30:
        raise RuntimeError(f"FRED {sid}: 观测不足（{len(out)}）")
    _fred_cache[sid] = out
    _fred_fails = 0
    return out


TREASURY_CSV = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
                "daily-treasury-rates.csv/{year}/all?type={typ}&field_tdr_date_value={year}&page&_format=csv")


def treasury_series(typ: str, column: str, years: range) -> list:
    """美国财政部日度收益率曲线 CSV（FRED 的备用源）→ [(date, value)]。"""
    out = []
    for y in years:
        text = http_get(TREASURY_CSV.format(year=y, typ=typ), timeout=60).decode("utf-8", "replace")
        for row in csv.DictReader(io.StringIO(text)):
            try:
                m, d, yy = row["Date"].split("/")
                out.append((dt.date(int(yy), int(m), int(d)), float(row[column])))
            except (KeyError, ValueError, AttributeError):
                continue
    out.sort()
    if len(out) < 30:
        raise RuntimeError("财政部收益率数据不足")
    return out


def fred_or_treasury(sid: str, typ: str, column: str) -> list:
    try:
        return fred_series(sid)
    except Exception as e:
        log(f"  FRED {sid} 失败，改用财政部: {e}")
        return treasury_series(typ, column, range(TODAY.year - 10, TODAY.year + 1))


# ---------------------------------------------------------------- 稳定币（DefiLlama）

def stablecoin_history() -> list:
    data = http_json("https://stablecoins.llama.fi/stablecoincharts/all", timeout=60)
    out = []
    for pt in data:
        tot = pt.get("totalCirculatingUSD") or {}
        v = sum(x for x in tot.values() if isinstance(x, (int, float)))
        if v > 0:
            out.append((dt.datetime.fromtimestamp(int(pt["date"]), dt.timezone.utc).date(), v))
    out.sort()
    if len(out) < 120:
        raise RuntimeError("稳定币历史不足")
    return out


def growth_series(series: list, days: int) -> list:
    """(v_t / v_{t-days} - 1) * 100，取 days 天前容差内最近一期。"""
    dates = [d for d, _ in series]
    import bisect
    out = []
    for d, v in series:
        target = d - dt.timedelta(days=days)
        j = bisect.bisect_right(dates, target) - 1
        if j >= 0 and (target - dates[j]).days <= 10 and series[j][1] > 0:
            out.append((d, (v / series[j][1] - 1.0) * 100.0))
    return out


# ---------------------------------------------------------------- ETF（Farside）

FARSIDE = "https://farside.co.uk/{page}/"
FARSIDE_PAGES = {"btc": "bitcoin-etf-flow-all-data", "eth": "ethereum-etf-flow-all-data"}


def farside_daily_total(asset: str) -> dict:
    """Farside 全量历史页（首页只给最近十几天，不够算 30 日滚动）。"""
    html = http_get(FARSIDE.format(page=FARSIDE_PAGES[asset]), timeout=90,
                    headers={"User-Agent": BROWSER_UA,
                             "Accept": "text/html,application/xhtml+xml"}).decode("utf-8", "replace")
    rows = parse_farside_html(html)
    if len(rows) < 60:
        raise RuntimeError(f"farside {asset}: 仅解析到 {len(rows)} 行")
    return rows


def etf_flow_series() -> list:
    """BTC+ETH 现货 ETF 逐日总净流量（百万美元）→ 30 日滚动净流量（亿美元）。"""
    btc = farside_daily_total("btc")
    eth = farside_daily_total("eth")
    daily = []
    for d in sorted(set(btc) | set(eth)):
        daily.append((d, (btc.get(d, 0.0) + eth.get(d, 0.0)) / 100.0))  # 百万 → 亿美元
    if daily[-1][0] == TODAY:           # 当天数据未收盘，剔除
        daily = daily[:-1]
    return rolling_sum(daily, 30)


def btc_eth_mcap_usd() -> Optional[float]:
    """BTC+ETH 流通市值（美元），CoinGecko；拿不到返回 None。"""
    try:
        data = http_json("https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum"
                         "&vs_currencies=usd&include_market_cap=true", timeout=30, retries=2)
        return sum(float(data[k]["usd_market_cap"]) for k in ("bitcoin", "ethereum"))
    except Exception as e:
        log(f"  CoinGecko 市值不可用: {e}")
        return None


# ---------------------------------------------------------------- Coinbase 溢价

def _coinbase_daily(start: dt.date, end: dt.date) -> dict:
    out = {}
    cur = start
    while cur < end:
        nxt = min(cur + dt.timedelta(days=200), end)
        data = http_json("https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400"
                         f"&start={cur.isoformat()}&end={nxt.isoformat()}", timeout=40)
        for ts, _lo, _hi, _op, close, _vol in data:
            out[dt.datetime.fromtimestamp(int(ts), dt.timezone.utc).date()] = float(close)
        cur = nxt
    return out


def _binance_daily(start: dt.date) -> dict:
    """币安日 K，每次最多 1000 根，从现在往前翻页直到 start。"""
    out = {}
    end_ms = int(time.time() * 1000)
    start_ms = int(dt.datetime(start.year, start.month, start.day, tzinfo=dt.timezone.utc).timestamp() * 1000)
    while True:
        data = http_json("https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1d&limit=1000"
                         f"&endTime={end_ms}", timeout=40)
        if not data:
            break
        for k in data:
            out[dt.datetime.fromtimestamp(k[0] / 1000, dt.timezone.utc).date()] = float(k[4])
        oldest = int(data[0][0])
        if oldest <= start_ms or len(data) < 1000:
            break
        end_ms = oldest - 1
    return out


def _okx_daily(start: dt.date) -> dict:
    out = {}
    after = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
    begin = int(dt.datetime(start.year, start.month, start.day, tzinfo=dt.timezone.utc).timestamp() * 1000)
    while True:
        data = http_json("https://www.okx.com/api/v5/market/history-candles?instId=BTC-USDT&bar=1D"
                         f"&after={after}&limit=100", timeout=40)
        rows = data.get("data") or []
        if not rows:
            break
        for k in rows:
            out[dt.datetime.fromtimestamp(int(k[0]) / 1000, dt.timezone.utc).date()] = float(k[4])
        after = int(rows[-1][0])
        if after <= begin or len(rows) < 100:
            break
    return out


def _bitget_daily(start: dt.date) -> dict:
    out = {}
    end = ""
    begin_ms = int(dt.datetime(start.year, start.month, start.day, tzinfo=dt.timezone.utc).timestamp() * 1000)
    while True:
        url = "https://api.bitget.com/api/v2/spot/market/candles?symbol=BTCUSDT&granularity=1day&limit=200"
        if end:
            url += f"&endTime={end}"
        data = http_json(url, timeout=40)
        rows = (data if isinstance(data, list) else data.get("data") or [])
        if not rows:
            break
        for k in rows:
            out[dt.datetime.fromtimestamp(int(k[0]) / 1000, dt.timezone.utc).date()] = float(k[4])
        oldest = int(rows[-1][0])
        if oldest <= begin_ms or len(rows) < 200:
            break
        end = str(oldest - 1)
    return out


def coinbase_premium_series() -> list:
    """Coinbase BTC-USD 收盘价 相对 币安/OKX/Bitget BTC-USDT 收盘价 的溢价（%），14 日均值。"""
    start = TODAY - dt.timedelta(days=W3 + 30)
    cb = _coinbase_daily(start, TODAY + dt.timedelta(days=1))
    other, leg = None, None
    for name, fn in (("币安", _binance_daily), ("OKX", _okx_daily), ("Bitget", _bitget_daily)):
        try:
            other = fn(start)
            if len(other) >= 30:
                leg = name
                break
        except Exception as e:
            log(f"  {name} 行情不可用: {e}")
    if not other:
        raise RuntimeError("无可用非美交易所行情")
    prem = []
    for d in sorted(cb):
        if d < TODAY and d in other and other[d] > 0:   # 剔除当日未收盘的 K 线
            prem.append((d, (cb[d] / other[d] - 1.0) * 100.0))
    if len(prem) < 60:
        raise RuntimeError("Coinbase 溢价样本不足")
    log(f"  对比交易所: {leg}")
    return rolling_mean(prem, 14)


# ---------------------------------------------------------------- 指标构建

def window_note(win: list, label: str, extra: str = "") -> str:
    if not win:
        return extra
    note = f"水位参照 {win[0][0].isoformat()} 起，{len(win)} 个有效观测，{label}"
    if (win[-1][0] - win[0][0]).days < 0.95 * {"10 年窗": W10, "3 年窗": W3}[label]:
        note += f"，实际跨度未满 {label.replace('窗', '')}"
    return note + extra


def build_item(key: str, name: str, series: list, direction: int, window_days: int,
               label: str, fmt: Callable[[float], str], source: str,
               stale_days: Optional[int] = None, extra_note: str = "") -> dict:
    series = [(d, v) for d, v in series if v is not None]
    if len(series) < 20:
        raise RuntimeError("观测不足")
    last_date, last_val = series[-1]
    win = window_slice(series, window_days)
    level = direction_score(percentile_rank([v for _, v in win], last_val), direction)
    mom = momentum_series(series)
    mom_win = window_slice(mom, window_days)
    last_mom = mom[-1][1] if mom and mom[-1][0] == last_date else None
    momentum = direction_score(percentile_rank([v for _, v in mom_win], last_mom), direction) \
        if last_mom is not None else None
    status = "ok"
    if stale_days and (TODAY - last_date).days > stale_days:
        status = "stale"
    return {
        "id": key, "name": name, "status": status,
        "value": round(last_val, 6), "display": fmt(last_val),
        "score": rnd(item_score(level, momentum)), "level": rnd(level), "momentum": rnd(momentum),
        "direction": direction, "as_of": last_date.isoformat(),
        "source": source, "note": window_note(win, label, extra_note),
        "level_weight": 0.7, "momentum_days": MOMENTUM_DAYS,
    }


def unavailable(key: str, name: str, e: Exception, source: str) -> dict:
    reason = str(e).splitlines()[0][:160]
    log(f"  [FAIL] {name}: {reason}")
    return {"id": key, "name": name, "status": "unavailable", "reason": reason,
            "value": None, "display": "—", "score": None, "level": None, "momentum": None,
            "source": source, "note": f"数据源不可用：{reason}"}


def pct(v: float, nd: int = 2) -> str:
    return ("−" if v < 0 else "") + f"{abs(v):.{nd}f}%"


def num(v: float, nd: int = 1) -> str:
    return ("−" if v < 0 else "") + f"{abs(v):.{nd}f}"


# --- 各指标

def item_real_10y() -> dict:
    s = fred_or_treasury("DFII10", "daily_treasury_real_yield_curve", "10 YR")
    return build_item("real10y", "10 年期实际利率", s, -1, W10, "10 年窗", lambda v: pct(v),
                      "FRED · DFII10（10 年期 TIPS 实际收益率）", stale_days=10)


def item_real_2y() -> dict:
    s = fred_or_treasury("DGS2", "daily_treasury_yield_curve", "2 Yr")
    return build_item("yield2y", "2 年期美债收益率", s, -1, W10, "10 年窗", lambda v: pct(v),
                      "FRED · DGS2", stale_days=10)


def item_fed_liquidity() -> dict:
    walcl = fred_series("WALCL")                         # 美联储总资产，百万美元，周
    try:
        tga = fred_series("WTREGEN")                     # TGA，百万美元，周
    except Exception:
        tga = fred_series("WDTGAL")
    rrp = fred_series("RRPONTSYD")                       # 隔夜逆回购，十亿美元，日
    rrp_dates = [d for d, _ in rrp]
    tga_dates = [d for d, _ in tga]
    import bisect
    out = []
    for i, (d, w) in enumerate(walcl):
        j = bisect.bisect_right(rrp_dates, d) - 1
        k = bisect.bisect_right(tga_dates, d) - 1
        if j < 0 or k < 0:
            continue
        out.append((d, w / 1000.0 - tga[k][1] / 1000.0 - rrp[j][1]))   # 十亿美元
    return build_item("fedliq", "美联储净流动性", out, +1, W10, "10 年窗",
                      lambda v: f"{v / 1000:.2f} 万亿美元",
                      "FRED · 美联储总资产 − TGA − 隔夜逆回购，周频", stale_days=35)


def item_dollar() -> dict:
    s = fred_series("DTWEXBGS")
    return build_item("dollar", "广义美元指数", s, -1, W10, "10 年窗", lambda v: num(v, 1),
                      "FRED · DTWEXBGS（Nominal Broad U.S. Dollar Index）", stale_days=20)


M2_PARTS = {  # 国家: (候选 FRED 序列, 近似美元市值权重)。FRED 上非美 M2 序列多为 OECD/IMF 口径，部分已停更
    "美国": (["M2SL"], 0.24),
    "欧元区": (["MABMM202EZM189S", "MYAGM2EZM196N"], 0.19),
    "中国": (["MABMM202CNM189S", "MYAGM2CNM189N", "MANMM101CNM189S"], 0.49),
    "日本": (["MABMM202JPM189S", "MYAGM2JPM189S"], 0.08),
}
M2_STALE_DAYS = 550


def yoy_series(series: list) -> list:
    """同比 %：与 12 个月前同一月份比较。"""
    by_month = {}
    for d, v in series:
        by_month[(d.year, d.month)] = (d, v)
    out = []
    for (y, m), (d, v) in sorted(by_month.items()):
        prev = by_month.get((y - 1, m))
        if prev and prev[1] > 0:
            out.append((d, (v / prev[1] - 1.0) * 100.0))
    return out


def item_global_m2() -> dict:
    parts = {}
    for name, (sids, w) in M2_PARTS.items():
        for sid in sids:
            try:
                s = fred_series(sid)
                if (TODAY - s[-1][0]).days > M2_STALE_DAYS:
                    raise RuntimeError(f"已停更（最新 {s[-1][0]}）")
                parts[name] = (yoy_series(s), w)
                break
            except Exception as e:
                log(f"  M2 {name} ({sid}) 不可用: {str(e).splitlines()[0][:100]}")
    if not parts:
        raise RuntimeError("M2 数据全部不可用")
    months = sorted({(d.year, d.month) for yoy, _ in parts.values() for d, _ in yoy})
    out = []
    for y, m in months:
        num_, den, last = 0.0, 0.0, None
        for name, (yoy, w) in parts.items():
            for d, g in yoy:
                if (d.year, d.month) == (y, m):
                    num_ += g * w
                    den += w
                    last = max(last, d) if last else d
                    break
        if den:
            out.append((last, num_ / den))
    names = " / ".join(parts)
    scope = "四大经济体本币 M2 同比加权" if len(parts) == len(M2_PARTS) else         f"近似口径：FRED 非美 M2 序列多数已停更，当前仅 {names} M2 同比"
    return build_item("m2", "全球 M2 同比", out, +1, W10, "10 年窗", lambda v: pct(v),
                      f"FRED · {names} M2 同比（按美元市值近似加权）", stale_days=120,
                      extra_note=f"；{scope}")


def item_stablecoin(days: int) -> dict:
    key = "sc30" if days == 30 else "sc90"
    name = f"稳定币市值 · {days} 日增速"
    s = growth_series(stablecoin_history(), days)
    return build_item(key, name, s, +1, W3, "3 年窗", lambda v: pct(v),
                      "DefiLlama · 稳定币总市值", stale_days=10)


def item_etf_flow() -> dict:
    s = etf_flow_series()
    mcap = btc_eth_mcap_usd()
    extra = ""
    if mcap and s[-1][1]:
        ratio = s[-1][1] * 1e8 / mcap * 100.0   # 亿美元 → 美元
        extra = f"；占 BTC+ETH 流通市值 {pct(ratio, 4)}（CoinGecko）"
    return build_item("etf", "现货 ETF · 30 日净流量", s, +1, W3, "3 年窗",
                      lambda v: f"{num(v, 2)} 亿美元", "Farside · BTC+ETH 现货 ETF 日净流量合计", extra_note=extra)


def item_coinbase_premium() -> dict:
    s = coinbase_premium_series()
    return build_item("cbpremium", "Coinbase 溢价 · 14 日均值", s, +1, W3, "3 年窗",
                      lambda v: pct(v, 4), "Coinbase BTC-USD vs 币安/OKX BTC-USDT 日收盘", stale_days=10)


# ---------------------------------------------------------------- 组装

def run_item(fn: Callable[[], dict], key: str, name: str, source: str) -> dict:
    t0 = time.time()
    try:
        item = fn()
        log(f"  [ok] {name}: {item['display']}  分 {item['score']}  ({time.time() - t0:.1f}s)")
        return item
    except Exception as e:
        return unavailable(key, name, e, source)


def main() -> int:
    log(f"开始: {TODAY.isoformat()} UTC")
    items = {
        "real10y": run_item(item_real_10y, "real10y", "10 年期实际利率", "FRED/财政部"),
        "yield2y": run_item(item_real_2y, "yield2y", "2 年期美债收益率", "FRED/财政部"),
        "fedliq": run_item(item_fed_liquidity, "fedliq", "美联储净流动性", "FRED"),
        "dollar": run_item(item_dollar, "dollar", "广义美元指数", "FRED"),
        "m2": run_item(item_global_m2, "m2", "全球 M2 同比", "FRED"),
        "sc30": run_item(lambda: item_stablecoin(30), "sc30", "稳定币 30 日增速", "DefiLlama"),
        "sc90": run_item(lambda: item_stablecoin(90), "sc90", "稳定币 90 日增速", "DefiLlama"),
        "etf": run_item(item_etf_flow, "etf", "现货 ETF 30 日净流量", "Farside"),
        "cbpremium": run_item(item_coinbase_premium, "cbpremium", "Coinbase 溢价", "Coinbase/币安/OKX/Bitget"),
    }

    groups = {
        "funding": {"id": "funding", "title": "资金成本", "weight_default": 20,
                    "items": [items["real10y"], items["yield2y"]]},
        "liquidity": {"id": "liquidity", "title": "广义与美元流动性", "weight_default": 20,
                      "items": [items["fedliq"], items["dollar"], items["m2"]]},
        "stablecoin": {"id": "stablecoin", "title": "稳定币资金", "weight_default": 29,
                       "items": [items["sc30"], items["sc90"]]},
        "institutional": {"id": "institutional", "title": "机构买盘", "weight_default": 25,
                          "items": [items["etf"], items["cbpremium"]]},
    }
    scores = {}
    for g in groups.values():
        g["score"] = rnd(mean([it["score"] for it in g["items"]]))
        scores[g["id"]] = g["score"]
    raw = {gid: g["weight_default"] for gid, g in groups.items()}
    total = rnd(composite(scores, raw), 2)

    as_of = max((it["as_of"] for it in items.values() if it.get("as_of")), default=None)
    unavailable_n = sum(1 for it in items.values() if it["status"] == "unavailable")
    data = {
        "title": "宏观水温",
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "as_of": as_of,
        "score": total,
        "zone": zone_of(total),
        "level_weight": 0.7,
        "momentum_days": MOMENTUM_DAYS,
        "columns": [
            {"id": "left", "sections": [
                {"title": "外部宏观", "groups": [groups["funding"]]},
                {"title": None, "groups": [groups["liquidity"]]},
            ]},
            {"id": "right", "sections": [
                {"title": "加密资金", "groups": [groups["stablecoin"], groups["institutional"]]},
            ]},
        ],
        "items_status": {k: {"status": v["status"], "source": v["source"],
                             "reason": v.get("reason")} for k, v in items.items()},
    }
    OUT_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"总分 {total}（{data['zone']['status']}）· 写入 {OUT_FILE.name} · 不可用指标 {unavailable_n} 个")
    if unavailable_n:
        log("警告：部分指标不可用，页面会标注；GitHub Action 环境通常可拿到全部数据")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
