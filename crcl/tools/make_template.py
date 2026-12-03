"""一次性工具: 从 original.html 生成 template.html。

每个条目 = (起始锚点, 结束锚点(含), token名)。锚点在全文唯一(起始)且按序定位,
被替换区间整块换成 {{token}}, 原文记录进 tokens_expected.json 供黄金回归。
运行: python -X utf8 tools/make_template.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORIG = ROOT / "tests" / "fixtures" / "original.html"

SPANS = [
    ('<div class="date">Nasdaq', '上市 2025-06-05</div>', 'hero.date'),
    ('<div class="hero-price">', '</div>', 'hero.price'),
    ('<div class="hero-chip"><span', '</span></div>', 'hero.chg'),
    ('<a class="hero-chip"', '</a>', 'hero.score_chip'),
    ('<div class="hero-sub">', '。</div>', 'hero.sub'),
    ('<div class="metrics">', '2026-02-05</div></div>\n  </div>', 'hero.metrics'),
    ('<div class="k">今日信号分 ·', '</div>', 's0.today'),
    ('<div class="score-num"', '</div>', 's0.num'),
    ('<div class="score-zone"', '</div>', 's0.zone'),
    ('<div class="score-bars">', '封顶 130</div>\n    </div>', 's0.bars'),
    ('<div class="hint">', '</div></div>', 's0.hint'),
    ('<div class="zone-ladder">', '出现即重手到满</span></div>', 's0.ladder'),
    ('<thead><tr><th>买入纪律</th>', '</tbody>', 's0.bt_table'),
    ('<div class="tbl-note">诚实声明:', '</div>', 's0.bt_note'),
    ('<thead><tr><th>估值档位</th>', '</tbody>', 's0.tier_table'),
    ('<div class="tiles">\n    <div class="tile">\n      <div class="k">USDC 供应量</div>',
     '</svg></div>\n    </div>\n  </div>', 's1.tiles'),
    ('<div class="sec-sub">Q3 其他营收包含', '</div>', 's2.arc_note'),
    ('下一份财报: 2026Q4 · 待 Circle 官方定档。', None, 's2.next_earn'),
    ('<div class="tiles">\n    <div class="tile">\n      <div class="k">最新季度总营收',
     '新口径 · TTM $0.79B</div>\n    </div>\n  </div>', 's2.tiles1'),
    ('<div class="tiles">\n    <div class="tile">\n      <div class="k">季度 USDC 规模',
     '有效钱包</span><span>7.3M</span></div>\n      </div>\n    </div>\n  </div>', 's2.tiles2'),
    ('<h3>2026 全年指引 · 2026Q3</h3>', None, 's2.guide_title'),
    ('<tr><td>USDC 流通量</td>', '维持不变</td></tr>', 's2.guide_rows'),
    ('<tbody><tr>\n    <td>2025Q1</td>', '待 Circle 官方定档</td><td>—</td></tr></tbody>', 's2.q_table'),
    ('<div class="tbl-note">财务数据更新于', '</div>', 's2.fin_note'),
    ('<div class="tiles">\n    <div class="tile">\n      <div class="k">市值</div>',
     '分销与交易成本(大头为 Coinbase)</div>\n    </div>\n  </div>', 's3.tiles'),
    ('MA200 自 2026-03 才有值', None, 's4.ma200_since'),
    ('<div class="tiles">\n    <div class="tile">\n      <div class="k">股价 vs 均线',
     '低点 $50.23 · 2026-02-05</div>\n    </div>\n  </div>', 's4.tiles'),
    ('financials.json(更新于 2026-11-05)', None, 'footer.fin_updated'),
    ('生成于 2026-11-15 14:35:21 UTC', None, 'footer.gen_utc'),
]


def main():
    html = ORIG.read_text(encoding="utf-8")
    expected = {}
    for start, end, token in SPANS:
        assert html.count(start) == 1, f"start锚点不唯一或缺失: {token}: {start[:60]!r} x{html.count(start)}"
        i = html.index(start)
        j = html.index(end, i + len(start)) + len(end) if end else i + len(start)
        span = html[i:j]
        expected[token] = span
        html = html[:i] + "{{" + token + "}}" + html[j:]
    # CD 行
    html, n = re.subn(r"var CD = \{.*?\};", "var CD = __CD_JSON__;", html, flags=re.S)
    assert n == 1, f"CD行替换数={n}"
    (ROOT / "template.html").write_text(html, encoding="utf-8")
    (ROOT / "tests" / "fixtures" / "tokens_expected.json").write_text(
        json.dumps(expected, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"template.html 生成: {len(SPANS)} 个 token + CD 行")
    # 校验: 所有 token 都出现在模板里
    for _, _, token in SPANS:
        assert "{{" + token + "}}" in html
    print("OK")


if __name__ == "__main__":
    sys.exit(main())
