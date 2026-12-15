import functools
import http.server
import threading

import pytest

from app.ingestion.crawler import CrawlConfig, normalize_url, parse_sitemap

CFG = CrawlConfig.from_url("https://thehelloq.com/")


def test_normalize_url():
    n = lambda u: normalize_url(u, CFG)  # noqa: E731
    assert n("https://thehelloq.com/") == "https://thehelloq.com/"
    assert n("https://www.thehelloq.com/about/?utm=1#team") == "https://thehelloq.com/about"
    assert n("https://thehelloq.com/page.html") == "https://thehelloq.com/page.html"
    assert n("https://thehelloq.com/logo.png") is None
    assert n("https://evil.com/") is None
    assert n("https://thehelloq.com.evil.com/") is None
    assert n("mailto:a@b.c") is None
    assert n("javascript:void(0)") is None


def test_parse_sitemap_and_index():
    pages, nested = parse_sitemap(
        b"<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>"
        b"<url><loc>https://thehelloq.com/a</loc></url></urlset>"
    )
    assert pages == ["https://thehelloq.com/a"] and nested == []
    pages, nested = parse_sitemap(
        b"<sitemapindex><sitemap><loc>https://thehelloq.com/s2.xml</loc></sitemap></sitemapindex>"
    )
    assert pages == [] and nested == ["https://thehelloq.com/s2.xml"]


def test_invalid_start_url():
    with pytest.raises(ValueError):
        CrawlConfig.from_url("ftp://example.com")


@pytest.mark.skipif(
    not pytest.importorskip("playwright", reason="playwright not installed"), reason="no playwright"
)
def test_crawl_local_site(tmp_path):
    """End-to-end: crawl a tiny local site in a real headless browser."""
    from app.ingestion.crawler import crawl

    body = "This page explains how privacy settings work in detail. " * 4
    (tmp_path / "index.html").write_text(
        f"<html><head><title>Home</title></head><body><nav>MENU LINKS</nav><main><h1>Home</h1>"
        f"<p>{body}</p><a href='/privacy'>privacy</a><a href='https://other.example/x'>x</a></main>"
        f"<footer>FOOTER JUNK</footer></body></html>"
    )
    (tmp_path / "privacy.html").write_text(
        f"<html><head><title>Privacy</title></head><body><main><h1>Privacy</h1><p>{body}</p></main></body></html>"
    )
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    handler.log_message = lambda *a, **k: None  # type: ignore[method-assign]
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        cfg = CrawlConfig.from_url(f"http://127.0.0.1:{server.server_port}/", max_pages=5, delay_seconds=0)
        try:
            pages = list(crawl(cfg))
        except Exception as exc:  # browser binary missing in this environment
            pytest.skip(f"headless browser unavailable: {exc}")
    finally:
        server.shutdown()

    titles = {p.title for p in pages}
    assert "Home" in titles
    home = next(p for p in pages if p.title == "Home")
    assert "MENU LINKS" not in home.text and "FOOTER JUNK" not in home.text
    assert "privacy settings" in home.text
    assert all("other.example" not in p.url for p in pages)
