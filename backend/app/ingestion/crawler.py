"""A polite website crawler that renders pages in a headless browser (Playwright).

Rendering matters because many sites build their content with JavaScript. The crawler
respects robots.txt, stays on the allowed hosts, ignores query strings and binary
files, and waits between pages.
"""

from __future__ import annotations

import contextlib
import logging
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

logger = logging.getLogger(__name__)

SKIP_EXTENSIONS = (
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".css",
    ".js",
    ".zip",
    ".ico",
    ".mp4",
    ".mp3",
    ".woff",
    ".woff2",
    ".xml",
    ".json",
    ".txt",
)
MAX_SITEMAP_BYTES = 5_000_000

# Removes site chrome so menus and footers are not indexed as content.
_EXTRACT_TEXT_JS = """
() => {
  document.querySelectorAll(
    "nav, footer, aside, script, style, noscript, form, [role=navigation], [aria-hidden=true]"
  ).forEach((el) => el.remove());
  const main = document.querySelector("main, article, [role=main]");
  return (main && main.innerText.trim().length > 80 ? main : document.body).innerText;
}
"""


@dataclass(frozen=True)
class CrawlConfig:
    base_url: str
    allowed_hosts: frozenset[str]  # host[:port], lower-case
    max_pages: int = 300
    delay_seconds: float = 0.5
    user_agent: str = "HelloQSupportBot/2.0"

    @property
    def scheme(self) -> str:
        return urlparse(self.base_url).scheme or "https"

    @property
    def canonical_host(self) -> str:
        return urlparse(self.base_url).netloc.lower()

    @classmethod
    def from_url(
        cls,
        base_url: str,
        extra_hosts: tuple[str, ...] = (),
        **kwargs: object,
    ) -> CrawlConfig:
        parsed = urlparse(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(f"Not a valid http(s) URL: {base_url}")
        host = parsed.netloc.lower()
        hosts = {host, *(h.lower() for h in extra_hosts)}
        if host.startswith("www."):
            hosts.add(host[4:])
        else:
            hosts.add("www." + host)
        return cls(base_url=base_url.rstrip("/") + "/", allowed_hosts=frozenset(hosts), **kwargs)  # type: ignore[arg-type]


@dataclass(frozen=True)
class Page:
    url: str
    title: str
    text: str


def normalize_url(url: str, cfg: CrawlConfig) -> str | None:
    """Canonical form of an on-site page URL, or None if it should not be crawled."""
    try:
        parsed = urlparse(urldefrag(url.strip())[0])
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https"):
        return None
    if parsed.netloc.lower() not in cfg.allowed_hosts:
        return None
    path = parsed.path or "/"
    if path.lower().endswith(SKIP_EXTENSIONS):
        return None
    if path != "/":
        path = path.rstrip("/")
    return f"{cfg.scheme}://{cfg.canonical_host}{path}"


def parse_sitemap(content: bytes) -> tuple[list[str], list[str]]:
    """Return (page urls, nested sitemap urls) from a sitemap or sitemap index."""
    root = ET.fromstring(content)
    pages: list[str] = []
    sitemaps: list[str] = []
    for node in root.iter():
        if not node.tag.endswith("loc") or not node.text:
            continue
        loc = node.text.strip()
        (sitemaps if urlparse(loc).path.lower().endswith(".xml") else pages).append(loc)
    return pages, sitemaps


def _fetch(url: str, cfg: CrawlConfig, timeout: float = 20.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": cfg.user_agent})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (http/https only)
        return response.read(MAX_SITEMAP_BYTES + 1)[:MAX_SITEMAP_BYTES]


def load_robots(cfg: CrawlConfig) -> RobotFileParser:
    """Read robots.txt. A missing file (404) means everything is allowed."""
    parser = RobotFileParser()
    robots_url = urljoin(cfg.base_url, "robots.txt")
    try:
        parser.parse(_fetch(robots_url, cfg).decode("utf-8", "replace").splitlines())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            parser.parse([])
        else:
            raise
    return parser


def discover_sitemap_urls(cfg: CrawlConfig, robots: RobotFileParser) -> set[str]:
    pending = deque([urljoin(cfg.base_url, "sitemap.xml"), *(robots.site_maps() or [])])
    checked: set[str] = set()
    found: set[str] = set()
    while pending and len(checked) < 20:
        sitemap = pending.popleft()
        if sitemap in checked or not robots.can_fetch(cfg.user_agent, sitemap):
            continue
        checked.add(sitemap)
        try:
            pages, nested = parse_sitemap(_fetch(sitemap, cfg))
        except (OSError, ET.ParseError) as exc:
            logger.info("Skipping sitemap %s: %s", sitemap, exc)
            continue
        pending.extend(nested)
        found.update(u for u in (normalize_url(p, cfg) for p in pages) if u)
    return found


def crawl(cfg: CrawlConfig) -> Iterator[Page]:
    """Yield pages with readable text, following sitemap entries and on-site links."""
    from playwright.sync_api import sync_playwright

    robots = load_robots(cfg)
    queue = deque(sorted(discover_sitemap_urls(cfg, robots)))
    queue.append(normalize_url(cfg.base_url, cfg) or cfg.base_url)
    visited: set[str] = set()
    yielded = 0

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(user_agent=cfg.user_agent)
            while queue and yielded < cfg.max_pages:
                url = normalize_url(queue.popleft(), cfg)
                if not url or url in visited:
                    continue
                visited.add(url)
                if not robots.can_fetch(cfg.user_agent, url):
                    logger.info("Blocked by robots.txt: %s", url)
                    continue
                try:
                    response = page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                    if response and response.status >= 400:
                        logger.info("HTTP %s: %s", response.status, url)
                        continue
                    with contextlib.suppress(Exception):  # empty pages are skipped below
                        page.wait_for_function(
                            "() => document.body && document.body.innerText.trim().length > 0",
                            timeout=15_000,
                        )

                    final_url = normalize_url(page.url, cfg)
                    if not final_url:
                        logger.info("Redirected off-site: %s", page.url)
                        continue
                    visited.add(final_url)

                    hrefs = page.locator("a[href]").evaluate_all("(els) => els.map((a) => a.href)")
                    for href in hrefs:
                        link = normalize_url(urljoin(final_url, href), cfg)
                        if link and link not in visited:
                            queue.append(link)

                    title = (page.title() or final_url).strip()[:300]
                    text = page.evaluate(_EXTRACT_TEXT_JS)
                except Exception as exc:  # noqa: BLE001 (one bad page must not stop the crawl)
                    logger.warning("Skipping %s: %s", url, exc)
                    continue
                finally:
                    time.sleep(cfg.delay_seconds)

                if len((text or "").strip()) < 80:
                    logger.info("Too little text, skipping: %s", final_url)
                    continue
                yielded += 1
                yield Page(url=final_url, title=title, text=text)
        finally:
            browser.close()
