"""Embed the course font in a generated standalone page."""
import argparse
import base64
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("page", type=Path)
page = parser.parse_args().page
html = page.read_text(encoding="utf-8")
marker = "url(assets/shanhaijing.ttf)"
if marker in html:
    font = Path(__file__).resolve().parents[1] / "assets" / "shanhaijing.ttf"
    encoded = base64.b64encode(font.read_bytes()).decode("ascii")
    page.write_text(html.replace(marker, f"url(data:font/ttf;base64,{encoded})"), encoding="utf-8")
elif "url(data:font/ttf;base64," not in html:
    parser.error("页面缺少模板中的山海经字体声明")
