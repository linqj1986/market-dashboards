"""CRCL 数据看板构建入口。

用法:
  python -X utf8 build.py            # 拉最新数据 → dist/index.html
  python -X utf8 build.py --force    # 忽略缓存重拉
  python -X utf8 build.py --serve    # 构建后起本地服务(局域网可访问)
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from lib import assemble, fetchers, render

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist" / "index.html"
TEMPLATE = (ROOT / "template.html").read_text(encoding="utf-8")


def fetch_all(force: bool = False, offline: bool = False) -> dict:
    return {
        "yahoo": fetchers.yahoo_crcl(force=force, offline=offline),
        "llama": fetchers.defillama_stables(force=force, offline=offline),
        "treasury": fetchers.treasury_10y(force=force, offline=offline),
    }


def build(fetched: dict | None = None, gen_utc: str | None = None,
          fin_path: Path | None = None, force_fetch: bool = False,
          offline: bool = False) -> Path:
    fin = json.loads((fin_path or ROOT / "financials.json").read_text(encoding="utf-8"))
    if fetched is None:
        fetched = fetch_all(force=force_fetch, offline=offline)
    cd = assemble.build_cd(fin, fetched)
    cd["meta"]["gen_utc"] = gen_utc or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    DIST.parent.mkdir(parents=True, exist_ok=True)
    DIST.write_text(render.render(cd, TEMPLATE), encoding="utf-8")
    # 摘要
    m = cd["meta"]
    print(f"OK dist/index.html | 日线至 {m['last_date']} 收盘 ${m['last_close']:.2f} "
          f"| 即时 ${m['price']:.2f} | 信号分 {cd['st'][-1]} | USDC ${m['usdc_now']/1e9:.2f}B")
    return DIST


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="忽略缓存重新拉取")
    ap.add_argument("--offline", action="store_true", help="只用本地缓存构建(不联网)")
    ap.add_argument("--serve", action="store_true", help="构建后启动本地 HTTP 服务")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    build(force_fetch=a.force, offline=a.offline)
    if a.serve:
        import http.server
        import socketserver
        import functools
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
        with socketserver.TCPServer(("0.0.0.0", a.port), handler) as httpd:
            print(f"服务已启动: http://localhost:{a.port}/dist/index.html (局域网同地址+本机IP)")
            httpd.serve_forever()


if __name__ == "__main__":
    main()
