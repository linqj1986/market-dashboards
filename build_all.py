"""多资产看板统一构建入口: 依次构建各子项目 → 注入站点导航 → 汇总到 dist/。

用法:
  python -X utf8 build_all.py              # 构建全部资产 → dist/{资产}/index.html + dist/index.html
  python -X utf8 build_all.py --force      # 忽略各子项目缓存, 重新拉取数据
  python -X utf8 build_all.py --offline    # 只用各子项目本地缓存构建(不联网)
  python -X utf8 build_all.py --serve      # 构建后起本地服务预览整站(默认 8124 端口)

新增资产: 在 ASSETS 加一行 (子目录名, 菜单名), 并保证 {子目录名}/build.py 把站点文件输出到 {子目录名}/dist/
(单文件 index.html 或多文件站点均可), 其中每个 html 含且仅含一个 <nav class="nav">(菜单挂载点)和一个 </head>(样式注入点)。
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"

# 资产清单: (子目录名, 菜单显示名), 顺序即菜单顺序, 第一个为首页跳转目标
ASSETS = [("btc", "BTC"), ("crcl", "CRCL"), ("macro-water-temp", "宏观水温")]

# 子项目模板里的菜单挂载点与样式注入点(两套模板共用)
NAV_ANCHOR = '<nav class="nav">'
HEAD_END = "</head>"
STYLE = """<style id="site-nav">
.nav a.site{font-weight:700;}
.nav a.site[aria-current="page"]{color:var(--ink,inherit);text-decoration:underline;text-underline-offset:3px;}
.nav .site-sep{flex:none;width:1px;height:14px;align-self:center;background:currentColor;opacity:.3;}
</style>"""


def _require_single(html: str, needle: str) -> None:
    n = html.count(needle)
    if n != 1:
        raise ValueError(f"页面中 {needle!r} 应恰好出现 1 次, 实际 {n} 次")


def site_nav_html(current: str) -> str:
    """站点级菜单片段: 每个资产一个链接(相对路径, 本地/线上通用), 当前页带 aria-current, 末尾一条分隔线。"""
    links = []
    for key, label in ASSETS:
        cur = ' aria-current="page"' if key == current else ""
        links.append(f'<a class="site" href="../{key}/index.html"{cur}>{label}</a>')
    return "".join(links) + '<span class="site-sep" aria-hidden="true"></span>'


def inject_site_nav(html: str, current: str) -> str:
    """把站点菜单插到子页面 <nav class="nav"> 开头, 样式插到 </head> 前。"""
    _require_single(html, NAV_ANCHOR)
    _require_single(html, HEAD_END)
    html = html.replace(NAV_ANCHOR, NAV_ANCHOR + site_nav_html(current))
    return html.replace(HEAD_END, STYLE + HEAD_END)


def index_page() -> str:
    """站点首页: 立即跳转到第一个资产, 并列出全部资产作为回退。"""
    links = " ".join(f'<a href="{key}/index.html">{label}</a>' for key, label in ASSETS)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="0; url={ASSETS[0][0]}/index.html">
<title>资产看板</title>
<style>body{{font-family:system-ui,sans-serif;max-width:32rem;margin:40px auto;padding:0 1rem;line-height:1.8}}a{{margin-right:1em}}</style>
</head>
<body>
<h1>资产看板</h1>
<p>{links}</p>
</body>
</html>
"""


def build_asset(root: Path, key: str, force: bool = False, offline: bool = False) -> Path:
    """子进程运行 {root}/{key}/build.py(各子项目的 lib 包同名, 不能同进程导入), 返回其产物路径。"""
    args = [sys.executable, "-X", "utf8", "build.py"]
    if force:
        args.append("--force")
    if offline:
        args.append("--offline")
    subprocess.run(args, cwd=root / key, check=True)
    return root / key / "dist" / "index.html"


def assemble_all() -> None:
    """把各子项目的 dist/ 整个目录汇总到站点 dist/{资产}/ (html 注入站点导航, 其余原样拷贝), 并生成首页。"""
    for key, _ in ASSETS:
        src_dir, dst_dir = ROOT / key / "dist", DIST / key
        dst_dir.mkdir(parents=True, exist_ok=True)
        for src in sorted(src_dir.rglob("*")):
            if not src.is_file():
                continue
            dst = dst_dir / src.relative_to(src_dir)
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.suffix.lower() in (".html", ".htm"):
                dst.write_text(inject_site_nav(src.read_text(encoding="utf-8"), key),
                               encoding="utf-8", newline="\n")
            else:
                shutil.copyfile(src, dst)
        print(f"OK {dst_dir.relative_to(ROOT)}")
    (DIST / "index.html").write_text(index_page(), encoding="utf-8", newline="\n")
    print(f"OK {DIST / 'index.html'}")


def serve(directory: Path, port: int) -> None:
    import functools
    import http.server
    import socketserver
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    with socketserver.TCPServer(("0.0.0.0", port), handler) as httpd:
        for key, label in ASSETS:
            print(f"{label}: http://localhost:{port}/{key}/index.html")
        httpd.serve_forever()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="忽略各子项目缓存重新拉取")
    ap.add_argument("--offline", action="store_true", help="只用本地缓存构建(不联网)")
    ap.add_argument("--serve", action="store_true", help="构建后启动本地服务预览整站")
    ap.add_argument("--port", type=int, default=8124)
    a = ap.parse_args()
    for key, label in ASSETS:
        print(f"== {label} ==", flush=True)
        build_asset(ROOT, key, force=a.force, offline=a.offline)
    assemble_all()
    if a.serve:
        serve(DIST, a.port)


if __name__ == "__main__":
    main()
