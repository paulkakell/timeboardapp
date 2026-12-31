"""Check the deployed HTML, independently of the header generator."""
import hashlib
from html.parser import HTMLParser
from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / "docs"
LINKS = [
    ("Home", "/"),
    ("Docs", "/docs/"),
    ("Get started", "/docs/getting-started.html"),
    ("Deploy", "/docs/deployment.html"),
    ("API", "/docs/api.html"),
    ("ChatGPT", "/docs/chatgpt.html"),
    ("Demo", "/docs/demo.html"),
    ("Reference", "/docs/reference.html"),
    ("GitHub", "https://github.com/paulkakell/timeboardapp"),
]


class Header(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.tags = []
        self.links = []
        self.current = []
        self.in_header = self.in_nav = False
        self.label = None
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "header":
            self.in_header = True
        if self.in_header or tag in ("link", "script"):
            self.tags.append((tag, attrs))
        if self.in_header and tag == "nav":
            self.in_nav = True
        if self.in_nav and tag == "a":
            self.label = ""
            self.href = attrs["href"]
            if "aria-current" in attrs:
                self.current.append((self.href, attrs["aria-current"]))

    def handle_data(self, data):
        if self.label is not None:
            self.label += data

    def handle_endtag(self, tag):
        if tag == "a" and self.label is not None:
            self.links.append((" ".join(self.label.split()), self.href))
            self.label = None
        if tag == "nav":
            self.in_nav = False
        if tag == "header":
            self.in_header = False

    def elements(self, name):
        return [attrs for tag, attrs in self.tags if tag == name]


def test_all_pages_share_navigation_and_current_location():
    pages = set(SITE.rglob("*.html"))
    assert {SITE / "404.html", SITE / "license.html", SITE / "docs/reference.html"} <= pages
    for path in sorted(pages):
        header = Header(path)
        assert len(header.elements("header")) == len(header.elements("nav")) == 1, path
        assert header.links == LINKS, path
        url = "/" + path.relative_to(SITE).as_posix().removesuffix("index.html")
        expected = []
        if any(href == url for _, href in LINKS):
            expected = [(url, "page")]
        elif url.startswith("/docs/"):
            expected = [("/docs/", "location")]
        assert header.current == expected, path


def test_all_pages_have_accessible_mobile_controls_and_root_relative_assets():
    # A 404 can be served from a URL of arbitrary depth.
    for path in sorted(SITE.rglob("*.html")):
        header = Header(path)
        toggles = [tag for tag in header.elements("button") if "data-nav-toggle" in tag]
        assert len(toggles) == 1, path
        toggle = toggles[0]
        (nav,) = header.elements("nav")
        assert nav.get("aria-label") or nav.get("aria-labelledby"), path
        assert toggle["type"] == "button" and toggle["aria-expanded"] == "false", path
        assert nav["id"] and toggle["aria-controls"] == nav["id"] and "data-nav" in nav, path
        assert [img["src"] for img in header.elements("img")] == ["/assets/img/pwa-192.png"], path
        scripts = [s.get("src", "") for s in header.elements("script")]
        styles = [s["href"] for s in header.elements("link") if s.get("rel") == "stylesheet"]
        for urls, asset in ((scripts, "assets/js/site.js"), (styles, "assets/css/styles.css")):
            digest = hashlib.sha256((SITE / asset).read_bytes()).hexdigest()[:16]
            matches = [url for url in urls if url.partition("?")[0] == "/" + asset]
            assert matches == [f"/{asset}?v={digest}"], path
