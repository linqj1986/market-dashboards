"""三数据源标准化: Yahoo(代理) / DefiLlama(直连) / 10Y 国债 FRED DGS10(直连, 朴素 UA)。"""
import csv
import io
from datetime import date, datetime, timezone

from . import net

IPO = date(2025, 6, 5)
FRESH = 12 * 3600  # 数据日更: 缓存 12 小时视为过期
OFFLINE_KW = {"force": False, "max_age": None}  # offline: 缓存永久有效


def _ckw(force: bool, offline: bool) -> dict:
    if offline:
        return dict(OFFLINE_KW)
    return {"force": force, "max_age": FRESH}


def _parse_yahoo(raw: dict) -> dict:
    r = raw["chart"]["result"][0]
    meta = r["meta"]
    q = r["indicators"]["quote"][0]
    d, close = [], []
    for ts, c in zip(r["timestamp"], q["close"]):
        if c is None:
            continue
        d.append(datetime.fromtimestamp(ts, timezone.utc).date().isoformat())
        close.append(float(c))
    # prev_close = 「上一收盘」: 末根 bar 是今天(盘中未完成) → 前一收盘;
    # 否则(盘后/休市)末根即最后已完成收盘。chartPreviousClose 锚定区间起点,不可用。
    today = datetime.now(timezone.utc).date().isoformat()
    prev = close[-2] if (d[-1] == today and len(close) >= 2) else close[-1]
    return {"d": d, "close": close,
            "price": float(meta["regularMarketPrice"]),
            "prev_close": prev}


def yahoo_crcl(since: date = IPO, *, force: bool = False, offline: bool = False) -> dict:
    p1 = int(datetime(since.year, since.month, since.day, tzinfo=timezone.utc).timestamp())
    p2 = int(datetime.now(timezone.utc).timestamp())
    last_err = None
    for host in ("query1", "query2"):  # runner IP 可能被 query1 封禁, 备用域名
        url = (f"https://{host}.finance.yahoo.com/v8/finance/chart/CRCL"
               f"?interval=1d&period1={p1}&period2={p2}")
        try:
            return _parse_yahoo(net.get_json(url, cache_name=f"yahoo_crcl_{host}.json",
                                             timeout=60, **_ckw(force, offline)))
        except Exception as e:  # noqa: BLE001
            last_err = e
    raise last_err


def _ts_to_date(ts) -> str:
    return datetime.fromtimestamp(int(ts), timezone.utc).date().isoformat()


def _parse_coin(raw: dict) -> dict[str, float]:
    """stablecoin/{id} 响应: 跨链按日求和 (circulating 取 USD 锚定部分)。"""
    totals: dict[str, float] = {}
    for chain in raw.get("chainBalances", {}).values():
        for pt in chain.get("tokens", []):
            v = pt.get("circulating")
            if isinstance(v, dict):
                v = v.get("peggedUSD")
            if v is None:
                continue
            ds = pt["date"]
            if isinstance(ds, str):
                ds = ds[:10]
            else:
                ds = _ts_to_date(ds)
            totals[ds] = totals.get(ds, 0.0) + float(v)
    return totals


def _parse_total(raw: list) -> dict[str, float]:
    """stablecoincharts/all: 每日 totalCirculating.peggedUSD。"""
    out = {}
    for pt in raw:
        tc = pt.get("totalCirculating") or {}
        v = tc.get("peggedUSD") if isinstance(tc, dict) else None
        if v:
            out[_ts_to_date(pt["date"])] = float(v)
    return out


def defillama_stables(*, force: bool = False, offline: bool = False) -> dict:
    usdc = _parse_coin(net.get_json("https://stablecoins.llama.fi/stablecoin/2",
                                    cache_name="llama_usdc.json", timeout=300, **_ckw(force, offline)))
    usdt = _parse_coin(net.get_json("https://stablecoins.llama.fi/stablecoin/1",
                                    cache_name="llama_usdt.json", timeout=300, **_ckw(force, offline)))
    total = _parse_total(net.get_json("https://stablecoins.llama.fi/stablecoincharts/all",
                                      cache_name="llama_total.json", timeout=120, **_ckw(force, offline)))
    out = {"usdc": usdc, "usdt": usdt, "total_usd": total}
    out.update(_parse_current(net.get_json(
        "https://stablecoins.llama.fi/stablecoins?includePrices=false",
        cache_name="llama_coins.json", timeout=60, **_ckw(force, offline))))
    return out


def _parse_current(raw: dict) -> dict:
    """stablecoins 列表: 实时快照 usdc_now / total_now。"""
    coins = raw["peggedAssets"]
    usdc = next(c for c in coins if c.get("id") == "2")
    total = sum((c.get("circulating") or {}).get("peggedUSD", 0) or 0 for c in coins)
    return {"usdc_now": float(usdc["circulating"]["peggedUSD"]), "total_now": total}


def _parse_dgs10(text: str) -> dict[str, float]:
    """FRED fredgraph CSV: observation_date,DGS10; 休市/缺失日为 '.'。"""
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        v = row.get("DGS10")
        if v and v != ".":
            out[row["observation_date"]] = float(v)
    return out


def _default_years(now: date | None = None) -> tuple:
    """IPO 年(2025) → 当前年, 跨年自动扩展。"""
    y = (now or date.today()).year
    return tuple(range(2025, y + 1))


# 10Y 国债: 财政部原 CSV 接口 (daily-treasury-rates.csv/{年}/all?...&_format=csv) 已于 2026-11 下线(404),
# 改用 FRED DGS10 —— 财政部 10 年恒定到期收益率的 H.15 镜像, 与原接口 2025-01~2026-11 重叠 467 天逐日一致。
# FRED 会拦截"浏览器 UA + 非 Chrome 指纹"的请求(表现为超时), 必须用朴素 UA。
FRED_DGS10_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10&cosd={start}-01-01"
FRED_HEADERS = {"User-Agent": "market-dashboards/1.0 (https://github.com/linqj1986/market-dashboards)"}


def treasury_10y(years=None, *, force: bool = False, offline: bool = False) -> dict[str, float]:
    """10Y 国债收益率 {YYYY-MM-DD: %}。years 只取最早一年作为起点, 一次请求拉到最新。"""
    start = min(years or _default_years())
    text = net.get(FRED_DGS10_URL.format(start=start), cache_name="dgs10.csv", timeout=60,
                   headers=FRED_HEADERS, **_ckw(force, offline)).decode("utf-8-sig")
    return _parse_dgs10(text)
