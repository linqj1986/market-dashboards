# market-dashboards

多资产看板站：一个 GitHub Pages 站点，各资产页面顶部菜单互相切换。

线上：https://linqj1986.github.io/market-dashboards/

| 资产 | 目录 | 页面 | 产物形态 |
|---|---|---|---|
| BTC 底部信号看板 | `btc/` | `/btc/index.html` | 单文件（`build.py` 渲染模板） |
| CRCL 数据看板 | `crcl/` | `/crcl/index.html` | 单文件（`build.py` 渲染模板） |
| 宏观水温 | `macro-water-temp/` | `/macro-water-temp/index.html` | 多文件（`build.py` 拷贝 html/css/js/json） |

## 结构

```
market-dashboards/
├── build_all.py          # 统一构建: 依次跑各子项目 build.py → 注入顶部菜单 → 汇总到 dist/
├── tests/                # 站点装配测试(菜单注入 / 首页 / 汇总)
├── .github/workflows/deploy.yml
├── btc/                  # 子项目, 可独立运行(见 btc/README.md)
├── crcl/                 # 子项目, 可独立运行(见 crcl/README.md)
└── macro-water-temp/     # 子项目, 可独立运行(见 macro-water-temp/README.md)
```

每个子项目保持独立：自己的 `build.py` 把站点文件输出到 `{子目录}/dist/`，自己的测试。
`build_all.py` 用子进程调用它们（各子项目的 `lib`/模块同名，不能同进程导入），再把 `dist/` 整个目录拷到站点 `dist/{资产}/`（html 注入顶部菜单，其余原样），并生成跳转到第一个资产的首页。

## 本地运行

环境：Python 3.12+，仅标准库；btc/crcl/站点测试用 pytest，macro-water-temp 用 unittest。

```bash
python -m pip install pytest           # 一次性

python -X utf8 build_all.py            # 构建整站(btc/crcl 12h 内复用缓存; macro 用仓库里的 data.json)
python -X utf8 build_all.py --force    # 忽略缓存重拉(macro 会先跑 fetch_data.py 刷新 data.json)
python -X utf8 build_all.py --offline  # 全部只用本地数据(各子项目需至少成功构建/抓取过一次)
python -X utf8 build_all.py --serve    # 构建 + 预览 http://localhost:8124/btc/index.html
```

测试（四个套件各自在各自目录运行，子项目的 `tests`/模块同名，不能混跑）：

```bash
python -X utf8 -m pytest -q                                           # 站点装配
cd btc  && python -X utf8 -m pytest -q && cd ..                       # btc
cd crcl && python -X utf8 -m pytest -q && cd ..                       # crcl
cd macro-water-temp && python -X utf8 -m unittest -v && cd ..         # macro-water-temp
```

## 新增一个资产

1. 新建子目录 `xxx/`，含 `build.py`，把站点文件输出到 `xxx/dist/`（单文件 `index.html` 或多文件站点均可），支持 `--force`（重拉数据）和 `--offline`（不联网）两个参数。
2. 每个 html 页面含且仅含一个 `<nav class="nav">`（菜单挂载点）和一个 `</head>`（样式注入点）。页面没有自己的 `.nav` 样式时，参考 `macro-water-temp/style.css` 的 `.nav` 几行；注入的样式只用 `.nav a.site` / `.nav .site-sep` 两个类。
3. `build_all.py` 的 `ASSETS` 加一行 `("xxx", "显示名")`。
4. CI 的测试步骤加一行（如需）。

菜单、首页回退链接、CI 构建都会自动包含它。

## 部署

GitHub Actions：每日 22:30 UTC（北京 06:30）自动构建全部资产；push 到 master 立即构建。
仓库 Settings → Pages → Source 选 **GitHub Actions**。
任一资产构建失败会阻塞整站部署（测试或数据源问题修好后 push 即可重建）。
