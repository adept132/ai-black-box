import re
import runpy
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parents[2]
build = runpy.run_path(str(ROOT / "site/build.py"))["build"]
tag_for = runpy.run_path(str(ROOT / "tools/prepare_release.py"))["tag_for"]


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in {"src", "href", "data-src"} and value:
                self.links.append(value)


@pytest.mark.parametrize(
    "base", ["", "https://example.invalid/ai-black-box/", "https://example.invalid/"]
)
def test_routes(base):
    with TemporaryDirectory() as folder:
        out = Path(folder)
        build(out, base)
        pages = list(out.rglob("index.html"))
        assert len(pages) == 14
        assert len(ElementTree.parse(out / "sitemap.xml").getroot()) == (
            14 if base else 0
        )
        for file in pages:
            html = file.read_text("utf8")
            route = file.relative_to(out).as_posix().removesuffix("index.html")
            lang = "ru" if route.startswith("ru/") else "en"
            assert f'lang="{lang}"' in html and "PRIVATE_" not in html
            if base:
                assert f'rel="canonical" href="{base}{route}"' in html
                assert html.count('rel="alternate"') == 3
            else:
                assert "noindex" in html and "canonical" not in html
            if route.endswith("demo/"):
                assert '"demo":true' in html
            parser = Links()
            parser.feed(html)
            for href in parser.links:
                if href.startswith(("#", "https://")):
                    continue
                target = urljoin("https://example.invalid/" + route, href)
                path = out / target.split("example.invalid/")[1]
                assert (path / "index.html" if path.is_dir() else path).is_file(), href
        assert not list(out.rglob("*.json*"))
        with pytest.raises(ValueError):
            build(out, base)


def test_release_urls():
    assert tag_for("0.1.0rc6") == "v0.1.0-rc.6"
    assert tag_for("0.1.0") == "v0.1.0"
    assert tag_for("0.11.8.1") == "v0.11.8.1"
    with pytest.raises(ValueError):
        tag_for("0.11.8.1.2")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        for options in [
            dict(repo="../bad name"),
            dict(release="v1.2.3"),
            dict(base="http://wrong.host"),
        ]:
            with pytest.raises(ValueError):
                build(root, **options)
        build(root, repo="owner/repo", release="v0.1.0")
        page = (root / "index.html").read_text("utf8")
        assert re.search(
            r"owner/repo/releases/download/v0\.1\.0/AI-Black-Box-v0\.1\.0-Windows-x64.zip",
            page,
        )
