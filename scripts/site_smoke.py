"""Exercise navigation on the local static site with no external requests."""
from __future__ import annotations

import runpy
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs"
MISSING = "/does/not/exist/page.html"
SCREENSHOTS = {
    "/": "home",
    "/docs/chatgpt.html": "chatgpt",
    "/docs/deployment.html": "deployment",
    MISSING: "404",
}


class SiteHandler(SimpleHTTPRequestHandler):
    """Match GitHub Pages by serving the custom 404 under the original URL."""

    def send_error(self, code, message=None, explain=None):
        if code != 404:
            return super().send_error(code, message, explain)
        body = (SITE / "404.html").read_bytes()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, format, *args):
        pass


def check_menu(page: Page, mobile: bool) -> None:
    toggle = page.locator("header [data-nav-toggle]")
    nav = page.locator("header [data-nav]")
    expect(page.locator("header.has-menu")).to_be_visible()
    assert page.locator("header .brand img").evaluate("img => img.naturalWidth > 0"), page.url
    if mobile:
        expect(toggle).to_be_visible()
        expect(nav).to_be_hidden()
        expect(toggle).to_have_attribute("aria-expanded", "false")
        toggle.press("Enter")
        expect(nav).to_be_visible()
        expect(toggle).to_have_attribute("aria-expanded", "true")
        page.keyboard.press("Tab")
        expect(nav.get_by_role("link", name="Home", exact=True)).to_be_focused()
        page.keyboard.press("Escape")
        expect(nav).to_be_hidden()
        expect(toggle).to_be_focused()
        expect(toggle).to_have_attribute("aria-expanded", "false")
        toggle.tap()
        expect(toggle).to_have_attribute("aria-expanded", "true")
    else:
        expect(toggle).to_be_hidden()

    expect(nav).to_be_visible()
    # Every link must be in the viewport and clickable, even near the breakpoint.
    assert nav.locator("a").evaluate_all("""links => links.length > 0 && links.every(a => {
        const r = a.getBoundingClientRect();
        return r.width > 0 && r.height > 0 && r.left >= 0 && r.right <= innerWidth &&
            r.top >= 0 && r.bottom <= innerHeight &&
            a.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
    })"""), (page.url, "clipped or obstructed navigation")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (page.url, "overflow")
    if not mobile:
        assert nav.locator("a").evaluate_all("""links => {
            const row = links.map(a => a.getBoundingClientRect().y);
            return Math.max(...row) - Math.min(...row) <= 1;
        }"""), (page.url, "desktop menu wrapped")


def check_layout(page: Page, base: str, layout: str, version: str, evidence: Path) -> None:
    mobile = layout == "mobile"
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    paths = ["/" + file.relative_to(SITE).as_posix().removesuffix("index.html")
             for file in sorted(SITE.rglob("*.html"))]
    for path in [*paths, MISSING]:
        response = page.goto(base + path, wait_until="load", timeout=15000)
        assert response and response.status == (404 if path == MISSING else 200), (layout, path)
        assert version in page.locator(".release-status").inner_text()
        if mobile:
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (path, "closed menu overflow")
        if path == "/docs/chatgpt.html":
            assert page.locator("#issuer-identification").count() == 1
            assert page.locator("#troubleshooting").count() == 1
            assert "authorization_response_iss_parameter_supported" in page.locator("main").inner_text()
        if path in SCREENSHOTS:
            page.screenshot(path=str(evidence / f"site-{SCREENSHOTS[path]}-{layout}.png"))
        check_menu(page, mobile)
        if path == MISSING:
            assert "404" in page.locator("h1").inner_text()
            if mobile:
                page.screenshot(path=str(evidence / "site-404-menu-mobile.png"))
            # Follow a real header link from a deep 404, without rewriting the URL.
            docs = page.locator("header nav").get_by_role("link", name="Docs", exact=True)
            if mobile:
                docs.tap()
            else:
                docs.click()
            expect(page).to_have_url(base + "/docs/")
            expect(page.locator('header nav [aria-current="page"]')).to_have_text("Docs")
        assert not errors, (layout, path, errors)
        print(f"PASS: documentation {path}, {layout}, version {version}")


def main():
    version = runpy.run_path(str(ROOT / "app/version.py"))["APP_VERSION"]
    evidence = ROOT / "audit-evidence"
    evidence.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SiteHandler, directory=str(SITE)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                for layout, width, height in [("desktop", 1440, 1000), ("mobile", 390, 844)]:
                    context = browser.new_context(
                        viewport={"width": width, "height": height},
                        is_mobile=layout == "mobile", has_touch=layout == "mobile",
                    )
                    context.route(
                        "**/*",
                        lambda route: route.continue_()
                        if route.request.url.startswith(base + "/") else route.abort(),
                    )
                    page = context.new_page()
                    check_layout(page, base, layout, version, evidence)
                    if layout == "mobile":
                        page.set_viewport_size({"width": 980, "height": 844})
                        check_menu(page, mobile=True)
                        page.set_viewport_size({"width": 981, "height": 844})
                        check_menu(page, mobile=False)
                        page.set_viewport_size({"width": 390, "height": 844})
                        expect(page.locator("header [data-nav]")).to_be_hidden()
                        print("PASS: menu resize through the desktop breakpoint")
                        # Keep the last destination reachable on a short landscape screen.
                        page.set_viewport_size({"width": 667, "height": 375})
                        page.locator("[data-nav-toggle]").tap()
                        last = page.locator("header nav a").last
                        last.scroll_into_view_if_needed()
                        expect(last).to_be_in_viewport()
                        page.locator("[data-nav-toggle]").tap()
                        expect(page.locator("header nav")).to_be_hidden()
                        print("PASS: scrollable landscape navigation")
                        # A missing script must not strand visitors on an error page.
                        page.route("**/assets/js/site.js*", lambda route: route.abort())
                        page.set_viewport_size({"width": 390, "height": 844})
                        response = page.goto(base + MISSING, wait_until="load")
                        assert response and response.status == 404
                        expect(page.locator("header [data-nav-toggle]")).to_be_hidden()
                        expect(page.locator("header nav a")).to_have_count(9)
                        expect(page.locator("header nav a").last).to_be_visible()
                        print("PASS: deep 404 navigation without menu JavaScript")
                    context.close()
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
