"""template.html 渲染: 所有静态数字从 CD(+meta) 计算, 格式与原站逐字节一致(黄金测试保证)。"""
import json
from datetime import datetime

from . import scoring as sc
from .indicators import ttm

# ── 格式化 ──────────────────────────────────────────────

def fb(x, dp=2):
    v = x / 1e9
    return f"-${abs(v):.{dp}f}B" if v < 0 else f"${v:.{dp}f}B"


def fm(x, dp=1):
    return f"${x/1e6:.{dp}f}M"


def pct(x, dp=2, sign=True):
    v = round(x, dp)
    if v == 0:
        v = 0.0  # 避免 -0.00%
    s = "+" if (sign and v >= 0) else ""
    return f"{s}{v:.{dp}f}%"


def cls(v):
    return "up" if v >= 0 else "down"


def spark_svg(series, stroke):
    """90 点 sparkline: x=round(i*120/89,1), y=round(28-26*(v-min)/(max-min),1)。"""
    w = series[-90:]
    mn, mx = min(w), max(w)
    rng = (mx - mn) or 1.0
    pts = " ".join(
        f"{round(i*120/89, 1):.1f},{round(28 - 26*(v-mn)/rng, 1):.1f}"
        for i, v in enumerate(w))
    return ('<svg width="120" height="30" viewBox="0 0 120 30" preserveAspectRatio="none" '
            'style="display:block;width:100%;height:30px;" aria-hidden="true">\n    '
            f'<polyline points="{pts}" fill="none" stroke="{stroke}" stroke-width="1.5" '
            'stroke-linejoin="round" opacity="0.9"/>\n  </svg>')


def nn(x, fmt):
    """None 安全格式化: 数据缺失显示 —。"""
    return format(x, fmt) if x is not None else "—"


def rint(x):
    return round(x) if x is not None else "—"


def zone_of(cd, score):
    if score is None:
        return cd["scoring"]["zones"][-1]
    for z in cd["scoring"]["zones"]:
        if score >= z["min"]:
            return z
    return cd["scoring"]["zones"][-1]


def _last_raws(cd):
    """末日三层原始值(未取整): 用于临界提示与分解条。"""
    i = len(cd["d"]) - 1
    d = cd["d"][i]
    t = ttm(cd["quarters"], d, mode="reported")
    ps = cd["close"][i] * cd["meta"]["shares"]["ps"] / t
    val = sc.val_layer(ps)
    fear = sc.fear_layer(cd["rsi"][i])
    u180 = cd["meta"]["g_usdc_180d"]
    fund = sc.fund_layer(u180)
    return ps, val, fear, fund, t


def _val_to_ps(v):
    """估值层得分 → 对应 P/S (反插值)。"""
    for (x1, y1), (x2, y2) in zip(sc.VAL_ANCHORS, sc.VAL_ANCHORS[1:]):
        if y1 <= v <= y2:
            return x1 - (v - y1) / (y2 - y1) * (x1 - x2)
    return 2.5 if v >= 80 else 8.0


# ── 各 token ──────────────────────────────────────────────

def hero(cd):
    m = cd["meta"]
    last = m["last_date"]
    dt = datetime.strptime(last, "%Y-%m-%d")
    qd = f"{dt:%b} {dt.day}, {dt.year}"
    z = zone_of(cd, cd["st"][-1])
    return {
        "hero.date": (f'<div class="date">Nasdaq 即时报价 {qd} · 日线截至 {last} · '
                      f'上市 {cd["ipoDate"]}</div>'),
        "hero.price": f'<div class="hero-price">${m["price"]:.2f}</div>',
        "hero.chg": (f'<div class="hero-chip"><span class="{cls(m["change_pct"])}">'
                     f'{pct(m["change_pct"])}</span></div>'),
        "hero.score_chip": (f'<a class="hero-chip" href="#s0" style="color:{z["color"]};'
                            f'font-size:17px;">● 收盘信号分 {rint(cd["st"][-1])} · {z["name"]}</a>'),
        "hero.sub": (f'<div class="hero-sub">Nasdaq 即时报价相对 {last} 收盘 '
                     f'${m["last_close"]:.2f} 变化 {pct(m["change_pct"])}。'
                     f'信号分与技术指标仍按完整日线计算;当前估值按即时报价计算。</div>'),
        "hero.metrics": _hero_metrics(cd),
    }


def _hero_metrics(cd):
    m = cd["meta"]
    rows = [
        ("流通市值", fb(m["float_cap"]), f'{m["shares"]["float"]/1e6:.1f}M 股'),
        ("全流通市值 FDV", fb(m["fdv"]), f'{m["shares"]["diluted"]/1e6:.1f}M 稀释股(代理)'),
        ("P/S (TTM)", f'{m["tile_ps"]:.2f}x', "市值 ÷ 过去4季营收"),
        ("市值 / 调整后EBITDA", f'{m["tile_ps_ebitda"]:.1f}x', "TTM · 新口径"),
        ("距历史新高", pct((m["price"]/cd["ath"]-1)*100, 1),
         f'ATH ${cd["ath"]:.2f} · {cd["athDate"]}'),
        ("距上市低点", pct((m["price"]/cd["low"]-1)*100, 1),
         f'低点 ${cd["low"]:.2f} · {cd["lowDate"]}'),
    ]
    inner = "\n".join(
        f'    <div class="metric"><div class="k">{k}</div><div class="v">{v}</div>'
        f'<div class="s">{s}</div></div>' for k, v, s in rows)
    return f'<div class="metrics">\n{inner}\n  </div>'


def s0(cd):
    m = cd["meta"]
    st_last = cd["st"][-1]
    z = zone_of(cd, st_last)
    ps, val, fear, fund, t_asof = _last_raws(cd)
    return {
        "s0.today": f'<div class="k">今日信号分 · {m["last_date"]}</div>',
        "s0.num": f'<div class="score-num" style="color:{z["color"]}">{round(st_last)}</div>',
        "s0.zone": (f'<div class="score-zone" style="background:{z["color"]}1f;'
                    f'color:{z["color"]};border:1px solid {z["color"]}55">'
                    f'{z["name"]} · {z["action"]}</div>'),
        "s0.bars": _s0_bars(cd, ps, val, fear, fund),
        "s0.hint": _s0_hint(cd, ps, val, fear, fund, t_asof),
        "s0.ladder": _s0_ladder(cd, st_last),
        "s0.bt_table": _s0_bt_table(cd),
        "s0.bt_note": _s0_bt_note(cd),
        "s0.tier_table": _s0_tier_table(cd),
    }


def _s0_bars(cd, ps, val, fear, fund):
    m = cd["meta"]
    u180 = m["g_usdc_180d"]
    fund_fill = "#d95926" if fund < 0 else "#199e70"
    left = 50 + min(0.0, fund) * 5
    width = abs(fund) * 5
    gauge_cls = lambda v: "up" if v > 0.5 else ("down" if v < -0.5 else "flat")
    chips = [
        ("", "USDC 30天", None, pct(m["g_usdc_30d"], 1), None),
        ("", "USDC 90天", None, pct(m["g_usdc_90d"], 1), "不计分"),
        (" scored", "USDC 180天", "进分数", pct(u180, 1), f"→ 基本面层 {fund:.1f} 分"),
        ("", "USDC 365天", None, pct(m["g_usdc_365d"], 1), None),
    ]
    chip_html = []
    for extra, label, tag, gv, gn in chips:
        tag_html = f'<span class="gtag">{tag}</span>' if tag else ""
        gn_html = f'<div class="gn">{gn}</div>' if gn else ""
        v = float(gv.rstrip("%+"))
        chip_html.append(
            f'        <div class="gchip {gauge_cls(v)}{extra}"><div class="gl">{label}{tag_html}</div>'
            f'<div class="gv">{gv}</div>{gn_html}</div>')
    share90 = m["share90_usdc"]
    share_now = cd["usdcShare"][-1]
    veto_on = share90 is not None and share90 < -2.5
    veto_chip = ('        <div class="gchip down veto"><div class="gl">黑天鹅否决</div>'
                 '<div class="gv">已触发</div>'
                 '<div class="gn">市占率 90 天掉超 2.5pp,总分按比例打折</div></div>') if veto_on else \
                ('        <div class="gchip ok veto"><div class="gl">黑天鹅否决</div>'
                 '<div class="gv">未触发</div>'
                 '<div class="gn">只看市占率: 90天掉 >2.5pp 开始打折,掉 4pp 打到八折。'
                 'USDC 绝对量缩水不触发(那是周期,交给 180 天项)</div></div>')
    return f'''<div class="score-bars">
      
      <div class="sbar">
        <div class="lab"><span>估值层 · P/S 实时 {ps:.2f}x</span><span class="strong">{round(val)}<span class="mut"> / 80</span></span></div>
        <div class="track"><div class="tick" style="left:62.5%"></div><div class="fill" style="width:{val/80*100:.1f}%;background:#3987e5;"></div></div>
      </div>
      
      <div class="sbar">
        <div class="lab"><span>恐慌层 · RSI14 {nn(cd["rsi"][-1], ".1f")}</span><span class="strong">{round(fear)}<span class="mut"> / 20</span></span></div>
        <div class="track"><div class="fill" style="width:{fear/20*100:.1f}%;background:#d95926;"></div></div>
      </div>
      
      <div class="sbar">
        <div class="lab"><span>基本面层 · USDC 180天 {u180:.1f}%(横盘 0 · 涨扣分双向)</span><span class="strong">{fund:.1f}<span class="mut"> / ±10</span></span></div>
        <div class="track"><div class="tick" style="left:50%"></div><div class="fill" style="left:{left}%;width:{width:.1f}%;background:{fund_fill};"></div></div>
      </div>
      
      <div class="gauge-t">基本面仪表 · USDC 发行量变化 / 市占率 / 否决开关(仅 180 天一项进分数,其余供判断趋势)</div>
      <div class="gauge">
{chr(10).join(chip_html)}
        <div class="gchip {gauge_cls(share90 or 0)}"><div class="gl">市占率 90天</div><div class="gv">{nn(share90, "+.1f")}pp</div><div class="gn">当前 {nn(share_now, ".1f")}% · 否决看这个(>2.5pp)</div></div>
{veto_chip}
      </div>
      <div class="score-note">估值层刻度: ≥8x=0 → 6x=30 → 4.5x=50(基础满,竖线位) → 3.5x=65 → ≤2.5x=80 · 恐慌层: RSI ≥45=0 → ≤30=20 · 基本面层: USDC 180 天变化 ÷15% ×10,限 ±10 · 否决: 市占率 90 天掉 2.5→4pp 总分打到八折(USDC 绝对量不触发) · 总分 = 三层之和 ×1.3,封顶 130</div>
    </div>'''


def _s0_hint(cd, ps, val, fear, fund, t_asof):
    m = cd["meta"]
    last_close = m["last_close"]
    closes = [c for c in cd["close"] if c is not None]
    cheap = sum(1 for c in closes if c <= last_close) / len(closes) * 100
    gap = 85 - cd["st"][-1]
    # 单独触发参考: 使总分=85 的价格 / USDC 180天变化
    val_t = 85 / 1.3 - fear - fund
    ps_t = _val_to_ps(val_t)
    price_t = ps_t * t_asof / cd["meta"]["shares"]["ps"]
    fund_t = 85 / 1.3 - val - fear
    u180_t = fund_t * 1.5
    u180 = m["g_usdc_180d"]
    drag = (f'基本面层 {fund:.1f}/±10</b>(USDC 180天 {u180:.1f}%)' if fund < 0
            else f'估值层 {round(val)}/80</b>(P/S {ps:.2f}x)')
    return ('<div class="hint"><div class="hint-t">🔔 临界提示 · 每日自动更新</div>'
            f'<div class="hint-l">上市以来仅 <b>{cheap:.1f}%</b> 的交易日收盘价 ≤ 今天的 '
            f'${last_close:.2f} —— <b>价格本身已处历史便宜区</b></div>'
            '<div class="hint-l">距「历史机遇 · 极端错杀,历史从未出现,出现即重手到满」(85分)'
            f'还差 <b>{gap:.1f} 分</b> —— 单独触发参考: 价格跌到 ≈${round(price_t)}'
            f'(psTTM {ps_t:.2f}x) / USDC 180 天变化回升到 ≈{pct(u180_t, 1)}(当前 {u180:.1f}%)</div>'
            f'<div class="hint-l">当前压分主力: <b>{drag}</div></div>')


def _s0_ladder(cd, st_last):
    zones = list(reversed(cd["scoring"]["zones"]))  # 升序: 0,30,45,65,85
    chips = []
    for i, z in enumerate(zones):
        lo = z["min"]
        hi = zones[i + 1]["min"] if i + 1 < len(zones) else None
        if hi is None:
            label = f"≥{lo}"
        elif lo == 0:
            label = f"&lt;{hi}"
        else:
            label = f"{lo}–{hi}"
        cur = st_last >= lo and (hi is None or st_last < hi)
        extra = f';background:{z["color"]}26;font-weight:600' if cur else ""
        sep = "" if i == 0 else "\n    "
        chips.append(f'{sep}<span class="zone-chip" style="color:{z["color"]};'
                     f'border-color:{z["color"]}55{extra};">{label} {z["name"]} · {z["action"]}</span>')
    return '<div class="zone-ladder">' + "".join(chips) + "</div>"


def _s0_bt_table(cd):
    bt = cd["bt"]
    m = cd["meta"]
    head = ('<thead><tr><th>买入纪律</th><th>触发天数(独立段)</th><th>定投成本</th>'
            f'<th>对现价 ${m["last_close"]:.2f}</th><th>买入价范围</th></tr></thead>')
    base = (f'      <tr><td class="mut">同期每天都买(对照)</td><td>{bt["scoredDays"]} 天</td>'
            f'<td>${bt["baselineCost"]:.2f}</td><td><span class="{cls(bt["baselineVsNowPct"])}">'
            f'{pct(bt["baselineVsNowPct"])}</span></td><td>—</td></tr>')
    rows = [head, "    <tbody>", base]
    for k, r in enumerate(bt["thresholds"]):
        z = zone_of(cd, r["th"])
        if r["days"] == 0:
            rows.append(f'<tr class="pending"><td><span style="color:{z["color"]}">'
                        f'≥{r["th"]} 分才买</span></td><td colspan="4">从未触发 —— '
                        f'历史机遇区,留给极端错杀</td></tr>')
            continue
        ind = "      " if k == 0 else ""
        rows.append(
            f'''{ind}<tr>
        <td><span style="color:{z["color"]}">≥{r["th"]} 分才买</span></td>
        <td>{r["days"]} 天({r["segments"]} 段)</td>
        <td class="strong">${r["cost"]:.2f}</td>
        <td><span class="{cls(r["vsNowPct"])}">{pct(r["vsNowPct"])}</span></td>
        <td>${round(r["minClose"])} – ${round(r["maxClose"])}</td>
      </tr>''')
    rows.append("    </tbody>")
    return "\n".join(rows)


def _s0_bt_note(cd):
    return ('<div class="tbl-note">诚实声明: '
            f'可打分历史仅 {cd["bt"]["scoredDays"]} 个交易日、独立低估段只有 3–4 段,'
            '阈值用同一段历史校准(样本内),数字不必迷信到小数点。'
            '分数高 ≠ 不再跌(2026-01 那段 60+ 分买入后最深仍再跌 21%)——'
            '它保证的是纪律,不是抄底。</div>')


TIER_MEANINGS = [
    "计分起点 —— 回测里 ≥8x 买入为负期望(买入后中位再跌 25%)",
    "便宜边界 —— 回测 &lt;6x 买入 30 日胜率 100%",
    "基础满分 —— 2026-02 大底的实时口径水平",
    "超频区 —— 历史从未到过",
    "超频满分 —— 极端错杀",
]


def _s0_tier_table(cd):
    m = cd["meta"]
    ttm_total = m["ttm_total"]
    head = ('<thead><tr><th>估值档位</th>'
            f'<th>对应股价(按当前 TTM 营收 {fb(ttm_total)})</th><th>估值层得分</th>'
            '<th style="text-align:left">档位含义</th></tr></thead>')
    rows = []
    for (ps, score), meaning in zip(sc.VAL_ANCHORS, TIER_MEANINGS):
        price = round(ps * ttm_total / m["shares"]["float"])
        sep = "" if not rows else "\n"
        rows.append(f'{sep}<tr><td>{ps}x</td><td class="strong">${price}</td><td>{score} 分</td>'
                    f'<td class="mut" style="text-align:left">{meaning}</td></tr>')
    return head + "\n    <tbody>" + "".join(rows) + "</tbody>"


def s1(cd):
    m = cd["meta"]
    d7, d30 = m["usdc_delta7"], m["usdc_delta30"]
    p7 = m["usdc_7d"]
    p30 = m["usdc_30d"]
    from .indicators import align_daily
    usdc_td = cd["meta"].get("_usdc_td") or align_daily(dict(zip(cd["ud"], cd["uv"])), cd["d"])
    total_td = cd["meta"].get("_total_td") or [u / s * 100 if (u and s) else None
                                               for u, s in zip(usdc_td, cd["usdcShare"])]
    share = cd["usdcShare"][-1]
    s30u, s30t, s30o = m["share30_usdc"], m["share30_usdt"], m["share30_other"]
    tiles = f'''<div class="tiles">
    <div class="tile">
      <div class="k">USDC 供应量</div>
      <div class="v">{fb(m["usdc_now"])}</div>
      <div class="rows">
        <div><span>7 天净变化</span><span><span class="{cls(d7)}">{fb(d7)}</span> <span class="mut">({pct(p7)})</span></span></div>
        <div><span>30 天净变化</span><span><span class="{cls(d30)}">{fb(d30)}</span> <span class="mut">({pct(p30)})</span></span></div>
      </div>
      <div class="spark">{spark_svg(usdc_td, "#3987e5")}</div>
    </div>
    <div class="tile">
      <div class="k">稳定币市占率</div>
      <div class="v">{share:.1f}%<span style="font-size:14px;color:var(--mut);font-weight:400;"> USDC</span></div>
      <div class="rows">
        <div><span>USDC {share:.1f}%</span><span>30d <span class="{cls(s30u)}">{s30u:+.2f}pp</span></span></div>
        <div><span>USDT {cd["usdtShare"][-1]:.1f}%</span><span>30d <span class="{cls(s30t)}">{s30t:+.2f}pp</span></span></div>
        <div><span>其他 {cd["otherShare"][-1]:.1f}%</span><span>30d <span class="{cls(s30o)}">{s30o:+.2f}pp</span></span></div>
      </div>
    </div>
    <div class="tile">
      <div class="k">美元稳定币总量</div>
      <div class="v">{fb(m["total_now"])}</div>
      <div class="rows">
        <div><span>30 天变化</span><span><span class="{cls(m["total_30d"])}">{pct(m["total_30d"])}</span></span></div>
      </div>
      <div class="spark">{spark_svg([v for v in total_td if v is not None], "#898781")}</div>
    </div>
  </div>'''
    return {"s1.tiles": tiles}


def s2(cd):
    m = cd["meta"]
    q = m["latest_q"]
    p = m["prev_q"]
    ttm_qs = [x["q"] for x in cd["quarters"] if x["reported"]][-4:]
    qoq = q["qoq"] if q["qoq"] is not None else (q["total"]/p["total"]-1)*100
    yoy = q["yoy"]
    tiles1 = f'''<div class="tiles">
    <div class="tile">
      <div class="k">最新季度总营收 ({q["q"]})</div>
      <div class="v">{fm(q["total"], 0)}</div>
      <div class="rows">
        <div><span>环比 QoQ</span><span><span class="{cls(qoq)}">{pct(qoq)}</span></span></div>
        <div><span>同比 YoY</span><span><span class="{cls(yoy)}">{pct(yoy)}</span></span></div>
      </div>
    </div>
    <div class="tile">
      <div class="k">TTM 总营收</div>
      <div class="v">{fb(m["ttm_total"])}</div>
      <div class="s">{" + ".join(ttm_qs)}</div>
    </div>
    <div class="tile">
      <div class="k">最新季度调整后 EBITDA</div>
      <div class="v">{fm(q["ebitda"], 0)}</div>
      <div class="s">新口径 · TTM {fb(m["ttm_ebitda"])}</div>
    </div>
  </div>'''
    e = lambda k, f: (f(q[k]) if q.get(k) is not None else "—")
    rldc_pct = (q["rldc"] / q["total"] * 100) if q.get("rldc") else None
    tiles2 = f'''<div class="tiles">
    <div class="tile">
      <div class="k">季度 USDC 规模</div>
      <div class="v">{e("usdc_avg", lambda v: fb(v, 1))}<span style="font-size:14px;color:var(--mut);font-weight:400;"> 平均</span></div>
      <div class="rows">
        <div><span>期末</span><span>{e("usdc_end", lambda v: fb(v, 1))}</span></div>
        <div><span>期末同比</span><span><span class="{cls(q.get("usdc_end_yoy") or 0)}">{e("usdc_end_yoy", pct)}</span></span></div>
      </div>
    </div>
    <div class="tile">
      <div class="k">储备收益率</div>
      <div class="v">{e("reserve_yield", lambda v: f"{v:.2f}%")}</div>
      <div class="s">同比 {q.get("yield_bps_chg", "—")} bps</div>
    </div>
    <div class="tile">
      <div class="k">RLDC / 净储备利润率</div>
      <div class="v">{nn(rldc_pct, ".1f")}%</div>
      <div class="rows">
        <div><span>分销后收入 RLDC</span><span>{e("rldc", lambda v: fm(v, 0))}</span></div>
        <div><span>净储备利润率 NRM</span><span>{e("nrm", lambda v: f"{v:.1f}%")}</span></div>
      </div>
    </div>
    <div class="tile">
      <div class="k">调整后经营费用</div>
      <div class="v">{e("opex", lambda v: fm(v, 0))}</div>
      <div class="rows">
        <div><span>USDC 链上交易量</span><span>{e("volume", lambda v: f"${v/1e12:.1f}T")}</span></div>
        <div><span>有效钱包</span><span>{e("wallets", lambda v: f"{v/1e6:.1f}M")}</span></div>
      </div>
    </div>
  </div>'''
    nxt = [x for x in cd["quarters"] if not x["reported"]][0]
    arc = q.get("arc_presale_note")
    arc_line = (f'<div class="sec-sub">{q["q"][4:]} {arc},不能直接视为经常性业务增长。'
                'TTM 营收、P/S 与 v6 评分继续使用包含该项的官方报告口径,模型规则未调整。</div>'
                if arc else "")
    guide = cd["meta"]["guidance"]
    guide_title = f'<h3>{guide["scope"].split(" · ")[0].replace("全年", "全年指引")} · {q["q"]}</h3>'
    guide_rows = "\n        ".join(
        f'<tr><td>{r["metric"]}</td><td class="strong">{r["guide"]}</td>'
        f'<td class="mut" style="text-align:left">{r["read"]}</td></tr>'
        for r in guide["rows"])
    qrows = []
    for x in cd["quarters"]:
        if not x["reported"] or x["end"] < "2025-01-01":
            continue
        qrows.append(f'''<tr>
    <td>{x["q"]}</td>
    <td>{fm(x["reserve"])}</td>
    <td>{fm(x["other"])}</td>
    <td class="strong">{fm(x["total"])}</td>
    <td><span class="{cls(x["qoq"])}">{pct(x["qoq"])}</span></td>
    <td><span class="{cls(x["yoy"])}">{pct(x["yoy"])}</span></td>
    <td>{fm(x["ebitda"])}</td>
  </tr>''')
    qrows.append(f'<tr class="pending"><td>{nxt["q"]}</td><td colspan="5">待财报 · 待 Circle 官方定档</td><td>—</td></tr>')
    return {
        "s2.tiles1": tiles1,
        "s2.tiles2": tiles2,
        "s2.arc_note": arc_line,
        "s2.next_earn": f"下一份财报: {nxt['q']} · 待 Circle 官方定档。",
        "s2.guide_title": guide_title,
        "s2.guide_rows": guide_rows,
        "s2.q_table": "<tbody>" + qrows[0] + "\n" + "\n".join(qrows[1:]) + "</tbody>",
        "s2.fin_note": (f'<div class="tbl-note">财务数据更新于 {m["fin_updated"]} · '
                        "2024 各季数据仅参与 TTM 滚动计算 · 调整后 EBITDA 2025 起为新口径可比序列"
                        "(详见页尾口径说明)</div>"),
    }


def s3(cd):
    m = cd["meta"]
    sh = m["shares"]
    finite_ps = [p for p in cd["psTTM"] if p is not None]
    below = sum(1 for p in finite_ps if cd["psTTM"][-1] is not None and p <= cd["psTTM"][-1])
    pctile = round(below / len(finite_ps) * 100) if finite_ps and cd["psTTM"][-1] is not None else 0
    cb = m["coinbase_ttm"]
    rest = m["ttm_reserve"] - cb
    tiles = f'''<div class="tiles">
    <div class="tile">
      <div class="k">市值</div>
      <div class="v">{fb(m["float_cap"])}</div>
      <div class="rows">
        <div><span>流通 {sh["float"]/1e6:.1f}M 股</span><span>{fb(m["float_cap"])}</span></div>
        <div><span>全流通 {sh["diluted"]/1e6:.1f}M 股</span><span>{fb(m["fdv"])}</span></div>
      </div>
      <div class="s">股本截至 {sh["float_as_of"]} (流通,暂沿用 Q2,待核实 Q3 封面股本) / {sh["diluted_as_of"]} (稀释代理)(10-Q 封面页)</div>
    </div>
    <div class="tile">
      <div class="k">P/S (TTM)</div>
      <div class="v">{m["tile_ps"]:.2f}x</div>
      <div class="rows">
        <div><span>IPO 以来分位</span><span class="strong">{pctile}%</span></div>
        <div><span>P/S 日频代理</span><span>{nn(cd["psProxy"][-1], ".2f")}x</span></div>
      </div>
    </div>
    <div class="tile">
      <div class="k">市值 ÷ 调整后EBITDA (TTM)</div>
      <div class="v">{m["tile_ps_ebitda"]:.1f}x</div>
      <div class="s">TTM 调整后 EBITDA {fb(m["ttm_ebitda"])}</div>
    </div>
    <div class="tile">
      <div class="k">Coinbase 分成 (TTM)</div>
      <div class="v">{fb(cb)}</div>
      <div class="rows">
        <div><span>占储备收入</span><span class="strong">{m["coinbase_pct"]:.1f}%</span></div>
        <div><span>分成后剩余</span><span class="strong">{fb(rest)}</span></div>
      </div>
      <div class="s">口径: 分销与交易成本(大头为 Coinbase)</div>
    </div>
  </div>'''
    return {"s3.tiles": tiles}


def _ma_row(ma, close):
    """均线行: MA 值 + 相对距离, 数据缺失降级 —。"""
    if ma is None:
        label, val = "—", '<span class="mut">—</span>'
    else:
        d = (close / ma - 1) * 100
        label = f"${ma:.2f}"
        val = f'<span class="{cls(d)}">{pct(d)}</span>'
    return label, val


def s4(cd):
    m = cd["meta"]
    i = len(cd["d"]) - 1
    close = cd["close"][i]
    l120, v120 = _ma_row(cd["ma120"][i], close)
    l200, v200 = _ma_row(cd["ma200"][i], close)
    first200 = next((idx for idx, v in enumerate(cd["ma200"]) if v is not None), None)
    rsi_series = [v for v in cd["rsi"] if v is not None]
    tiles = f'''<div class="tiles">
    <div class="tile">
      <div class="k">股价 vs 均线</div>
      <div class="v">${close:.2f}</div>
      <div class="rows">
        <div><span>MA120 {l120}</span><span>{v120}</span></div>
        <div><span>MA200 {l200}</span><span>{v200}</span></div>
      </div>
    </div>
    <div class="tile">
      <div class="k">RSI 14</div>
      <div class="v">{nn(cd["rsi"][i], ".1f")}</div>
      <div class="s">30 以下常视为超卖,70 以上常视为超买</div>
      <div class="spark">{spark_svg(rsi_series, "#3987e5")}</div>
    </div>
    <div class="tile">
      <div class="k">距历史新高回撤</div>
      <div class="v">{pct((close/cd["ath"]-1)*100, 1)}</div>
      <div class="s">ATH ${cd["ath"]:.2f} · {cd["athDate"]}</div>
    </div>
    <div class="tile">
      <div class="k">距上市低点反弹</div>
      <div class="v">{pct((close/cd["low"]-1)*100, 1)}</div>
      <div class="s">低点 ${cd["low"]:.2f} · {cd["lowDate"]}</div>
    </div>
  </div>'''
    since = f'MA200 自 {cd["d"][first200][:7]} 才有值' if first200 is not None else "MA200 窗口尚不足"
    return {"s4.tiles": tiles, "s4.ma200_since": since}


def footer(cd):
    m = cd["meta"]
    return {
        "footer.fin_updated": f'financials.json(更新于 {m["fin_updated"]})',
        "footer.gen_utc": f'生成于 {m["gen_utc"]} UTC',
    }


def all_tokens(cd):
    out = {}
    for fn in (hero, s0, s1, s2, s3, s4, footer):
        out.update(fn(cd))
    return out


def render(cd: dict, template: str) -> str:
    html = template.replace("__CD_JSON__", json.dumps(cd, ensure_ascii=False, separators=(",", ":")))
    for k, v in all_tokens(cd).items():
        html = html.replace("{{" + k + "}}", v)
    assert "{{" not in html, "模板中残留未替换 token: " + html[html.index("{{"):html.index("{{")+60]
    return html
