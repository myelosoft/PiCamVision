#!/usr/bin/env python3
"""Build the manual pages of the website from docs/manual/MANUAL_*.md.

  pip install markdown      (once)
  python3 tools/build_site.py

Writes docs/manual/en/index.html and docs/manual/th/index.html. The Markdown files stay the
single source (they also read well on GitHub).
"""
import html
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
try:
    import markdown
except ImportError:
    sys.exit("Install the Markdown package first:  pip install markdown")
from pcv.brand import VERSION  # noqa: E402

PAGES = {
    "en": ("MANUAL_EN.md", "PiCamVision – User manual", "ไทย", "../th/"),
    "th": ("MANUAL_TH.md", "PiCamVision – คู่มือการใช้งาน", "English", "../en/"),
}

TEMPLATE = """<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="theme-color" content="#05080f">
<link rel="icon" href="../../assets/img/icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&family=Noto+Sans+Thai:wght@400;600;700;800&family=JetBrains+Mono&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../../assets/site.css">
</head>
<body class="lang-{lang}">
<nav class="nav"><div class="wrap">
  <a class="brand" href="../../"><img src="../../assets/img/icon.png" alt=""> PiCamVision <small>NKR ESID CUEE</small></a>
  <div class="links" style="display:flex">
    <a href="../../">{home}</a>
    <a href="{other_href}">{other}</a>
    <a href="https://github.com/myelosoft/PiCamVision">GitHub ↗</a>
  </div>
</div></nav>
<div class="doc">
  <aside>{toc}</aside>
  <article>{body}</article>
</div>
<footer><div class="wrap">PiCamVision {version} · © 2026 Dr. Natthakorn Kasamsumran (NKR), Embedded Systems and IC Design (ESID)
Research Laboratory, Chulalongkorn University · MIT · <a href="https://github.com/myelosoft/PiCamVision/edit/main/docs/manual/{src}">{edit}</a></div></footer>
</body>
</html>
"""


def build(lang):
    src, title, other, other_href = PAGES[lang]
    text = open(os.path.join(ROOT, "docs", "manual", src), encoding="utf-8").read()
    # links/images relative to docs/manual/ -> relative to docs/manual/<lang>/
    text = text.replace("](../assets/", "](../../assets/")
    text = text.replace("(MANUAL_TH.md)", "(../th/)").replace("(MANUAL_EN.md)", "(../en/)")
    md = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"],
                           extension_configs={"toc": {"toc_depth": "2"}})
    body = md.convert(text)
    body = re.sub(r"<h2>", "<h2>", body)
    toc = md.toc
    out_dir = os.path.join(ROOT, "docs", "manual", lang)
    os.makedirs(out_dir, exist_ok=True)
    page = TEMPLATE.format(lang=lang, title=html.escape(title), toc=toc, body=body, version=VERSION, src=src,
                           other=other, other_href=other_href,
                           home="หน้าแรก" if lang == "th" else "Home",
                           edit="แก้ไขหน้านี้" if lang == "th" else "Edit this page")
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    print(f"wrote docs/manual/{lang}/index.html ({len(page) // 1024} KB)")


if __name__ == "__main__":
    for lg in PAGES:
        build(lg)
