#!/usr/bin/env python3
"""Make a frontend build fully offline: strip external scripts, web fonts and analytics from index.html,
then verify that no file in the build loads anything from the internet at runtime.

Usage: python3 deploy/offline_assets.py <build_dir>     (exit code 1 if an external runtime asset remains)
"""
import re
import sys
from pathlib import Path

EXTERNAL = re.compile(r"""(?:src|href)\s*=\s*["'](https?:)?//(?!localhost|127\.0\.0\.1)""", re.I)
CSS_URL = re.compile(r"""@import\s+url\(\s*["']?https?://|url\(\s*["']?https?://""", re.I)
JS_LOAD = re.compile(r"""(fonts\.googleapis\.com|fonts\.gstatic\.com|cdn\.jsdelivr\.net|unpkg\.com|cdnjs\.cloudflare\.com|assets\.emergent\.sh|posthog)""", re.I)


def strip_html(html: str) -> str:
    html = re.sub(r"<link[^>]+href=[\"']https?://[^>]*>\s*", "", html, flags=re.I)
    html = re.sub(r"<script[^>]+src=[\"']https?://[^>]*>\s*</script>\s*", "", html, flags=re.I)
    html = re.sub(r"<script>(?:(?!</script>).)*?(posthog|emergent)(?:(?!</script>).)*?</script>\s*", "", html, flags=re.I | re.S)
    html = re.sub(r"<title>.*?</title>", "<title>Talmtijd</title>", html, flags=re.S)
    html = re.sub(r'<meta name="description"[^>]*>', '<meta name="description" content="Talmtijd – countdown voor technische nummers" />', html)
    return html


def check(build: Path):
    problems = []
    for f in build.rglob("*"):
        if f.suffix not in (".html", ".css", ".js") or not f.is_file():
            continue
        text = f.read_text("utf-8", "ignore")
        if f.suffix == ".html" and EXTERNAL.search(text):
            problems.append(f"{f.name}: external src/href")
        if f.suffix == ".css" and CSS_URL.search(text):
            problems.append(f"{f.name}: external url() in CSS")
        if f.suffix in (".js", ".html") and JS_LOAD.search(text):
            problems.append(f"{f.name}: reference to {JS_LOAD.search(text).group(1)}")
    return problems


def main():
    build = Path(sys.argv[1] if len(sys.argv) > 1 else "frontend/build")
    index = build / "index.html"
    if not index.exists():
        sys.exit(f"{index} not found - run yarn build first")
    index.write_text(strip_html(index.read_text("utf-8")), "utf-8")
    problems = check(build)
    for p in problems:
        print("EXTERNAL:", p)
    print("offline check:", "OK - no external runtime assets" if not problems else f"{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
