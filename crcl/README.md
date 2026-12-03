# CRCL · Circle 数据看板（crcl.seanzhao.ai 克隆）

单文件静态看板 + 每日自动构建。v6 买入信号分（估值层/恐慌层/基本面层 + 否决乘数）+ USDC 基本面 + 季度财报 + 回测。

线上：https://linqj1986.github.io/market-dashboards/crcl/

本目录是 [market-dashboards](../README.md) 的子项目之一，整站构建（含顶部菜单）在仓库根目录运行 `python -X utf8 build_all.py --serve`；下面的命令仅构建/预览本页。

## 本地运行

### 环境

- Windows / Python 3.12+（仅标准库；测试用 pytest）
- Yahoo 直连被墙，自动降级代理 `http://127.0.0.1:7890`（`HTTPS_PROXY` 可覆盖）；DefiLlama / FRED 直连

```bash
cd crcl

# 1) 安装测试工具（一次性）
python -m pip install pytest

# 2) 构建（默认拉最新数据；缓存 12 小时内直接复用）
python -X utf8 build.py

# 3) 本地预览（构建 + 起服务）
python -X utf8 build.py --serve --port 8123
```

打开 http://localhost:8123/dist/index.html（手机同 WiFi 访问 `http://本机IP:8123/dist/index.html`）。

### 常用命令

| 命令 | 说明 |
|---|---|
| `python -X utf8 build.py` | 构建 `dist/index.html`（12h 缓存） |
| `python -X utf8 build.py --force` | 忽略缓存重拉 |
| `python -X utf8 build.py --offline` | 纯缓存构建，不联网 |
| `python -X utf8 build.py --serve` | 构建 + 本地服务 |
| `python -m pytest -q` | 全部离线测试（38 个，三层黄金回归） |
| `python -m pytest -m network` | 网络冒烟（真实拉数，约 1-2 分钟） |

## 目录结构

```
crcl/
├── build.py            # 构建入口
├── lib/                # net / fetchers / indicators / scoring / assemble / render
├── template.html       # 页面模板(29 个数字注入点, 与原站逐字节一致)
├── financials.json     # 季度财报人工核录(财报季更新)
├── cache/  dist/  tests/
```

## 财报季维护（唯一人工环节）

Circle 发财报后（下一份 2026Q4，约 2027-02），从 [IR 新闻稿](https://circle.com/newsroom) / SEC EDGAR 把该季度数字录入 `financials.json`：

- 必填：`reserve` / `other` / `total` / `ebitda` / `reportedOn`（财报生效交易日，盘后发布=次日）
- 选填（IR 卡片指标，缺失显示 —）：`usdc_avg` / `reserve_yield` / `rldc` / `nrm` / `opex` / `volume` / `wallets` 等
- 股本有变化时更新 `shares.float` / `diluted`

push 即自动重建上线。

## 数据口径

- 股价/实时价：Yahoo Finance（原站同源）；历史市值的隐含股数为常数近似（原站同口径）
- USDC/USDT/稳定币总量：DefiLlama；10Y 国债：FRED `DGS10`（财政部原 CSV 接口 2026-11 下线；DGS10 是财政部 10Y 恒定到期收益率的 H.15 镜像，与原接口 2025-01~2026-11 重叠 467 天逐日一致，但比财政部官网晚约一个工作日更新。页脚与 `tests/fixtures/original.html` 已同步改为 FRED，逐字节黄金比对仍成立）
- 评分/回测/页面渲染三层黄金回归：重算与原站 364 天数据、253 天信号分、页面字节全部一致

## 免责

仅为个人研究的数据面板克隆，非投资建议。原作者：子琦 · X @Seanzhao1105（评分规则与页面设计版权归原作者）。
