"""站点装配: 导航注入 / 首页 / 汇总构建。"""
import re

import pytest

import build_all as ba

FAKE_PAGE = ('<html><head><title>x</title></head><body>\n'
             '<nav class="nav">\n<a href="#a">01 A</a>\n</nav>\n</body></html>')


def test_inject_site_nav_adds_link_per_asset_and_marks_current():
    out = ba.inject_site_nav(FAKE_PAGE, "btc")
    assert '<a class="site" href="../btc/index.html" aria-current="page">BTC</a>' in out
    assert '<a class="site" href="../crcl/index.html">CRCL</a>' in out
    assert out.count(' aria-current="page">') == 1  # 只有当前页链接带该属性(样式里的选择器不算)


def test_inject_site_nav_puts_site_links_first_inside_nav():
    out = ba.inject_site_nav(FAKE_PAGE, "crcl")
    assert out.index('href="../crcl/index.html"') < out.index('<a href="#a">01 A</a>')
    assert out.index('href="../btc/index.html"') < out.index('<a href="#a">01 A</a>')


def test_inject_site_nav_adds_style_hooking_aria_current_before_head_end():
    out = ba.inject_site_nav(FAKE_PAGE, "btc")
    assert '<style id="site-nav">' in out
    assert '[aria-current="page"]' in out
    assert out.index('<style id="site-nav">') < out.index("</head>")


def test_inject_site_nav_keeps_rest_of_page_intact():
    out = ba.inject_site_nav(FAKE_PAGE, "btc")
    stripped = out.replace(ba.STYLE, "").replace(ba.site_nav_html("btc"), "")
    assert stripped == FAKE_PAGE


def test_inject_site_nav_rejects_missing_nav_anchor():
    with pytest.raises(ValueError):
        ba.inject_site_nav("<html><head></head><body><p>no nav</p></body></html>", "btc")


def test_inject_site_nav_rejects_duplicate_nav_anchor():
    with pytest.raises(ValueError):
        ba.inject_site_nav(FAKE_PAGE + '<nav class="nav"></nav>', "btc")


def test_index_page_redirects_to_first_asset_and_links_every_asset():
    html = ba.index_page()
    assert 'content="0; url=btc/index.html"' in html
    assert 'href="btc/index.html"' in html
    assert 'href="crcl/index.html"' in html


def test_assemble_all_writes_each_asset_page_with_nav_and_root_index(tmp_path, monkeypatch):
    for key, _ in ba.ASSETS:
        d = tmp_path / key / "dist"
        d.mkdir(parents=True)
        (d / "index.html").write_text(FAKE_PAGE, encoding="utf-8")
    monkeypatch.setattr(ba, "ROOT", tmp_path)
    monkeypatch.setattr(ba, "DIST", tmp_path / "site")
    ba.assemble_all()
    site = tmp_path / "site"
    btc_html = (site / "btc" / "index.html").read_text(encoding="utf-8")
    crcl_html = (site / "crcl" / "index.html").read_text(encoding="utf-8")
    assert 'aria-current="page">BTC<' in btc_html and 'aria-current="page">CRCL<' not in btc_html
    assert 'aria-current="page">CRCL<' in crcl_html and 'aria-current="page">BTC<' not in crcl_html
    assert (site / "index.html").exists()


def test_assemble_all_copies_whole_dist_tree_and_injects_every_html_page(tmp_path, monkeypatch):
    """多文件资产(macro-water-temp): dist/ 下的 css/js/json 原样拷贝, 所有 html 都注入菜单。"""
    for key, _ in ba.ASSETS:
        d = tmp_path / key / "dist"
        d.mkdir(parents=True)
        (d / "index.html").write_text(FAKE_PAGE, encoding="utf-8")
    multi = tmp_path / ba.ASSETS[0][0] / "dist"
    (multi / "app.js").write_text("console.log(1)", encoding="utf-8")
    (multi / "nested").mkdir()
    (multi / "nested" / "other.html").write_text(FAKE_PAGE, encoding="utf-8")
    monkeypatch.setattr(ba, "ROOT", tmp_path)
    monkeypatch.setattr(ba, "DIST", tmp_path / "site")
    ba.assemble_all()
    site = tmp_path / "site" / ba.ASSETS[0][0]
    assert (site / "app.js").read_text(encoding="utf-8") == "console.log(1)"
    assert 'id="site-nav"' in (site / "nested" / "other.html").read_text(encoding="utf-8")


def test_site_nav_style_does_not_require_ink_variable():
    """macro-water-temp 等深色页没有 --ink, 当前页颜色必须带回退, 否则文字不可见。"""
    assert re.search(r"var\(\s*--ink\s*,", ba.STYLE), "当前页颜色必须给 --ink 提供回退值"


def test_each_asset_source_page_is_injectable():
    """各子项目根目录的源 html(模板/静态页)锚点必须合法, 否则构建到该资产才失败。"""
    checked = 0
    for key, _ in ba.ASSETS:
        for page in (ba.ROOT / key).glob("*.html"):
            ba.inject_site_nav(page.read_text(encoding="utf-8"), key)
            checked += 1
    assert checked >= len(ba.ASSETS)


def test_build_asset_runs_subproject_build_with_flags(tmp_path):
    asset = tmp_path / "foo"
    asset.mkdir()
    (asset / "build.py").write_text(
        "import sys, pathlib\n"
        "p = pathlib.Path('dist'); p.mkdir(exist_ok=True)\n"
        "(p / 'index.html').write_text(' '.join(sys.argv[1:]), encoding='utf-8')\n",
        encoding="utf-8")
    out = ba.build_asset(tmp_path, "foo", force=True, offline=True)
    assert out == asset / "dist" / "index.html"
    assert out.read_text(encoding="utf-8") == "--force --offline"
