import json
import struct
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
BRAND = ROOT / "assets/brand"
UI = ROOT / "src/ai_black_box/ui"


def test_visual_tokens_and_mark():
    css = (UI / "style.css").read_text("utf8")
    tokens = json.loads((BRAND / "tokens.json").read_text("utf8"))
    for key, color in tokens.items():
        assert f"--{key}: {color};" in css
    logo = ElementTree.parse(BRAND / "logo-dark.svg")
    html = (UI / "index.html").read_text("utf8")
    for path in logo.getroot():
        assert path.attrib["d"] in html
        assert path.attrib["fill"] in tokens.values()


def test_windows_icon_and_social_preview():
    icon = (BRAND / "icon.ico").read_bytes()
    reserved, kind, count = struct.unpack_from("<HHH", icon)
    assert (reserved, kind) == (0, 1)
    sizes = set()
    for i in range(count):
        width, height, length, start = struct.unpack_from("<BB6xII", icon, 6 + 16 * i)
        assert width == height and 0 < length <= len(icon) - start
        sizes.add(width or 256)
    assert {16, 20, 24, 32, 40, 48, 64, 96, 128, 256} <= sizes
    for name, size in [("github-preview", (1280, 640)), ("og-image", (1200, 630))]:
        png = (ROOT / f"assets/social/{name}.png").read_bytes()
        assert len(png) < 1_000_000
        assert struct.unpack_from(">II", png, 16) == size
