# 宏观水温

复刻「宏观水温」仪表盘的纯静态站点：顶部综合分 + 冰水/偏冷/温水/沸水刻度，下方两列因子卡片，权重可拖动、总分实时重算。数据由 Python 脚本抓取真实来源并评分，写入 `data.json`，页面只读这个文件。

线上：https://linqj1986.github.io/market-dashboards/macro-water-temp/

本目录是 [market-dashboards](../README.md) 的子项目之一，整站构建（含顶部菜单）在仓库根目录运行 `python -X utf8 build_all.py --serve`；下面的命令仅用于本页单独调试。

## 本地运行

```bash
python -X utf8 build.py         # 用当前 data.json 构建 → dist/（--force 先跑 fetch_data.py 刷新数据）
python -m http.server 8000 -d dist   # 打开 http://localhost:8000
python -m unittest -v           # 评分逻辑 + 构建脚本单元测试
```

> 不要直接双击 `index.html`，`fetch` 在 `file://` 下读不到 `data.json`。

网络：国内直连 FRED / Coinbase / 币安 很慢或被阻断，建议开代理。Python 会自动读取 Windows 系统代理（Clash 等开启"系统代理"即可），也可设置环境变量 `HTTPS_PROXY=http://127.0.0.1:7890`。注意 FRED 会拦截"浏览器 UA + 非 Chrome 指纹"的请求，脚本用朴素 UA 规避；Farside 有 Cloudflare 校验，单独用浏览器 UA。单个数据源失败不影响其他指标，页面会标注"数据源不可用"。

## 数据更新

整站 CI（仓库根目录 `.github/workflows/deploy.yml`）每天北京时间 06:30 跑 `build_all.py --force`，本目录的 `build.py --force` 会先跑 `fetch_data.py` 刷新 `data.json`，再把页面文件拷进站点产物部署；不再把 `data.json` 提交回仓库。仓库里的 `data.json` 只作为 `--offline` 构建的兜底，想手动更新就跑一次 `python fetch_data.py` 后提交。

## 数据来源

| 指标 | 来源 |
|---|---|
| 10 年期实际利率 | FRED `DFII10`（备用：美国财政部实际收益率曲线） |
| 2 年期美债收益率 | FRED `DGS2`（备用：财政部名义收益率曲线） |
| 美联储净流动性 | FRED `WALCL − WTREGEN − RRPONTSYD` |
| 广义美元指数 | FRED `DTWEXBGS` |
| 全球 M2 同比 | FRED M2 序列，本币同比按美元市值近似加权（FRED 上非美 M2 多已停更，实际多为美国 M2SL，卡片会注明口径） |
| 稳定币市值 30/90 日增速 | DefiLlama `stablecoincharts/all` |
| 现货 ETF 30 日净流量 | Farside Investors BTC + ETH 现货 ETF 日流量表（网页解析） |
| Coinbase 溢价 14 日均值 | Coinbase `BTC-USD` 日收盘 vs 币安 / OKX / Bitget `BTC-USDT` |

## 评分规则

- 宏观指标用 10 年窗口，加密指标用 3 年窗口
- 水平分 = 当前值在窗口内的百分位（利率、美元指数越高越冷，取反）
- 动量分 = 当前值 − 90 天前值 的百分位
- 指标分 = 70% 水平分 + 30% 动量分；因子组分 = 组内指标均值
- 总分 = 各因子组分按有效权重（原始权重归一化）加权
- 区间：<25 冰水期，25–50 偏冷期，50–75 温水期，≥75 沸水期
