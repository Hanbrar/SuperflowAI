"""Screenshot the website at phone / tablet / desktop widths.

    python tools/site_screenshots.py <out_dir>

Serves website/ on a local port, then drives headless Chromium with Playwright.
"""

from __future__ import annotations

import functools
import http.server
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(out: Path) -> None:
    from playwright.sync_api import sync_playwright

    out.mkdir(parents=True, exist_ok=True)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "website"))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/index.html"

    with sync_playwright() as p:
        browser = p.chromium.launch()
        errors: list[str] = []
        for name, w, h in (("phone", 390, 844), ("tablet", 820, 1180), ("desktop", 1440, 900)):
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 900 else 1)
            page.on("console", lambda m: errors.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.goto(url, wait_until="networkidle")
            page.wait_for_timeout(1600)  # autoplay is mid-listening here
            page.screenshot(path=str(out / f"site-{name}-hero-listening.png"))
            page.wait_for_timeout(3500)  # sentence written out
            page.screenshot(path=str(out / f"site-{name}-hero.png"))
            page.screenshot(path=str(out / f"site-{name}-full.png"), full_page=True)
            overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
            if overflow:
                errors.append(f"{name}: horizontal overflow")
            page.close()

        # keyboard: real Ctrl+Alt+Space on the page
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(url, wait_until="networkidle")
        page.wait_for_timeout(5500)
        page.keyboard.down("Control")
        page.keyboard.down("Alt")
        page.keyboard.down("Space")
        page.wait_for_timeout(900)
        page.screenshot(path=str(out / "site-desktop-keys-held.png"))
        page.keyboard.up("Space")
        page.keyboard.up("Alt")
        page.keyboard.up("Control")
        page.wait_for_timeout(2500)
        page.screenshot(path=str(out / "site-desktop-keys-released.png"))
        # keyboard focus is visible
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        page.screenshot(path=str(out / "site-desktop-focus.png"))
        browser.close()
    server.shutdown()
    print("console/page errors:", errors or "none")
    print("saved to", out)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".bench" / "site")
