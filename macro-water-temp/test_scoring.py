# -*- coding: utf-8 -*-
"""运行: python -m unittest -v"""
import datetime as dt
import unittest

from scoring import (composite, direction_score, effective_weights, item_score,
                     mean, momentum_series, parse_farside_html, percentile_rank,
                     rolling_mean, rolling_sum, window_slice, zone_of)


def d(s):
    return dt.date.fromisoformat(s)


class PercentileTest(unittest.TestCase):
    def test_basic(self):
        vals = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        self.assertEqual(percentile_rank(vals, 10), 95.0)
        self.assertEqual(percentile_rank(vals, 1), 5.0)
        self.assertEqual(percentile_rank(vals, 0), 0.0)
        self.assertEqual(percentile_rank(vals, 11), 100.0)

    def test_ties_use_midrank(self):
        self.assertEqual(percentile_rank([5, 5, 5, 5], 5), 50.0)
        self.assertEqual(percentile_rank([1, 2, 2, 3], 2), 50.0)

    def test_none_ignored_and_empty(self):
        self.assertEqual(percentile_rank([None, 1, None, 3], 3), 75.0)
        self.assertIsNone(percentile_rank([], 1))
        self.assertIsNone(percentile_rank([None], 1))


class DirectionAndScoreTest(unittest.TestCase):
    def test_direction(self):
        self.assertEqual(direction_score(80, +1), 80)
        self.assertEqual(direction_score(80, -1), 20)
        self.assertIsNone(direction_score(None, -1))

    def test_item_score_blends(self):
        self.assertAlmostEqual(item_score(10, 50), 0.7 * 10 + 0.3 * 50)
        self.assertEqual(item_score(None, 50), 50)
        self.assertEqual(item_score(10, None), 10)
        self.assertIsNone(item_score(None, None))

    def test_mean_skips_none(self):
        self.assertEqual(mean([4, None, 6]), 5)
        self.assertIsNone(mean([None]))


class WeightsTest(unittest.TestCase):
    def test_effective_normalizes(self):
        eff = effective_weights({"a": 20, "b": 20, "c": 29, "d": 25})
        self.assertAlmostEqual(sum(eff.values()), 100.0)
        self.assertAlmostEqual(eff["c"], 29 / 94 * 100)
        self.assertEqual(effective_weights({"a": 0}), {"a": 0.0})

    def test_composite_matches_dashboard(self):
        # 原图：9.6/20, 6.9/20, 42.4/20, 2.8/25 → 生效 20/20/20/25 时 = 14.68
        scores = {"f": 9.6, "s": 6.9, "l": 42.4, "i": 2.8}
        raw = {"f": 20, "s": 20, "l": 20, "i": 25}
        self.assertAlmostEqual(composite(scores, raw), 14.68, places=2)

    def test_composite_ignores_unavailable_and_zero(self):
        self.assertAlmostEqual(composite({"a": 50, "b": None}, {"a": 10, "b": 90}), 50.0)
        self.assertAlmostEqual(composite({"a": 40, "b": 80}, {"a": 25, "b": 75}), 70.0)
        self.assertIsNone(composite({"a": None}, {"a": 10}))
        self.assertIsNone(composite({"a": 50}, {"a": 0}))

    def test_zone_of(self):
        self.assertEqual(zone_of(15.54)["status"], "冰水期")
        self.assertEqual(zone_of(25)["status"], "偏冷期")
        self.assertEqual(zone_of(49.9)["status"], "偏冷期")
        self.assertEqual(zone_of(50)["status"], "温水期")
        self.assertEqual(zone_of(75)["status"], "沸水期")
        self.assertEqual(zone_of(None)["status"], "暂无")


class SeriesTest(unittest.TestCase):
    def test_window_slice(self):
        s = [(d("2026-01-01"), 1), (d("2026-03-01"), 2), (d("2026-06-01"), 3)]
        self.assertEqual(window_slice(s, 100), s[1:])
        self.assertEqual(window_slice([]), [])

    def test_momentum_series(self):
        base = d("2026-01-01")
        s = [(base + dt.timedelta(days=i * 30), float(i)) for i in range(6)]  # 每 30 天 +1
        m = momentum_series(s, days=90)
        # 第 3 期起有 90 天前的值，动量恒为 3
        self.assertEqual([v for _, v in m], [3.0, 3.0, 3.0])

    def test_momentum_tolerates_sparse_series(self):
        s = [(d("2026-01-01"), 10.0), (d("2026-04-05"), 13.0)]  # 间隔 94 天，容差 45 天
        self.assertEqual(momentum_series(s, 90), [(d("2026-04-05"), 3.0)])

    def test_rolling(self):
        s = [(d("2026-01-0{}".format(i + 1)), float(i + 1)) for i in range(5)]  # 1..5
        self.assertEqual([v for _, v in rolling_sum(s, 3)], [6.0, 9.0, 12.0])
        self.assertEqual([v for _, v in rolling_mean(s, 2)], [1.5, 2.5, 3.5, 4.5])


FARSIDE_FIXTURE = """
<table>
<tr bgcolor="#eaeffa"><th>x</th><th>IBIT</th><th>Total</th></tr>
<tr><td><span class="tabletext">12 Nov 2026</span></td>
  <td><div align="right"><span class="tabletext"><span class="redFont">(203.8)</span></span></div></td>
  <td><div align="right"><span class="tabletext">(262.1)</span></div></td></tr>
<tr><td><span class="tabletext">13 Nov 2026</span></td>
  <td class="zero-flow"><div align="right"><span class="tabletext">0.0</span></div></td>
  <td><div align="right"><span class="tabletext">76.5</span></div></td></tr>
<tr><td><span class="tabletext">Average</span></td><td>1</td><td>2</td></tr>
</table>
"""


class FarsideParserTest(unittest.TestCase):
    def test_parses_rows(self):
        rows = parse_farside_html(FARSIDE_FIXTURE)
        self.assertEqual(rows, {d("2026-11-12"): -262.1, d("2026-11-13"): 76.5})


if __name__ == "__main__":
    unittest.main()
