"""宏观水温站点构建入口: (可选)刷新 data.json → 复制页面文件到 dist/。

用法:
  python -X utf8 build.py              # 用当前 data.json 构建 → dist/
  python -X utf8 build.py --force      # 先跑 fetch_data.py 刷新 data.json, 再构建
  python -X utf8 build.py --offline    # 不联网(等价于默认), 供上级 build_all.py 统一传参

本目录是 market-dashboards 的子项目之一; 上级 build_all.py 会把 dist/ 整个目录拷进站点并注入顶部菜单。
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# 页面运行所需的全部文件(白名单, 避免把脚本/测试/日志带进产物)
SITE_FILES = ("index.html", "style.css", "app.js", "data.json")


def fetch(root: Path) -> None:
    """子进程跑 fetch_data.py(写 root/data.json); 单源失败不会非零退出, 页面会标注。"""
    subprocess.run([sys.executable, "-X", "utf8", "fetch_data.py"], cwd=root, check=True)


def build(force: bool = False, offline: bool = False, root: Path = ROOT) -> Path:
    if force and not offline:
        fetch(root)
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    for name in SITE_FILES:
        shutil.copyfile(root / name, dist / name)
    print(f"OK {dist / 'index.html'}")
    return dist / "index.html"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="先跑 fetch_data.py 刷新 data.json")
    ap.add_argument("--offline", action="store_true", help="不联网(等价于默认)")
    a = ap.parse_args()
    build(force=a.force, offline=a.offline)


if __name__ == "__main__":
    main()
