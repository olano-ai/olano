"""Crawl one website, page by page, for the knowledge base.

The engine behind ``kb_add_site`` (and the first thing ``kb_add_url`` asks when
a crawler server is configured). Olano owns the crawl itself, meaning which
links are followed, robots.txt, the page budget and the outbound-access checks,
and hands only "turn this URL into text and links" to one of two readers:

* the **built-in reader**, a guarded GET plus HTML to markdown, which needs no
  key, no server and no browser and is what every install uses out of the box;
* a **self-hosted Crawl4AI server** (https://github.com/unclecode/crawl4ai),
  when ``CRAWL4AI_URL`` is set, which renders each page in a real browser and
  so also reads sites that draw their text with JavaScript.

Crawl4AI is a server we call and never a dependency: its package needs a newer
Playwright than the one this project pins, brings a second browser build and a
LiteLLM fork, and its image is over 8 GB. Keeping the frontier here also means
every URL passes this agent's own checks whichever reader fetches it, which the
server's own deep crawl (off by default there) would bypass.
"""

from __future__ import annotations

import logging
import re
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urldefrag, urlencode, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx

logger = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; OlanoBot/1.0; +https://olano.ai)"
ROBOTS_AGENT = "OlanoBot"

MAX_PAGES_LIMIT = 200
MAX_DEPTH_LIMIT = 10
MAX_PAGE_BYTES = 5_000_000
#: Wall clock for one crawl, indexing included: a tool call must end.
MAX_CRAWL_SECONDS = 600.0
_REQUEST_TIMEOUT = 30.0
_RENDER_TIMEOUT = 90.0
_MIN_DELAY = 0.3
_MAX_DELAY = 10.0
#: Below this a page is a shell (a script tag and a spinner), not content.
_MIN_TEXT_CHARS = 40

_BOILERPLATE_TAGS = ("nav", "header", "footer", "aside", "form")
_DROP_TAGS = ("script", "style", "noscript", "template", "svg", "canvas", "iframe", "object")
_HIDDEN_CLASSES = frozenset({"sr-only", "visually-hidden", "d-none", "hidden", "invisible"})
_TRACKING_PARAMS = frozenset({"gclid", "fbclid", "msclkid", "mc_cid", "mc_eid"})
_SKIP_SUFFIXES = (
    ".7z .avi .bin .bmp .css .csv .dmg .doc .docx .eot .epub .exe .gif .gz .ico .iso .jpeg .jpg "
    ".js .json .m4a .mov .mp3 .mp4 .pdf .png .ppt .pptx .rar .rss .svg .tar .tgz .ttf .wav .webm "
    ".webp .woff .woff2 .xls .xlsx .xml .zip"
).split()


class CrawlError(ValueError):
    """The page or the site cannot be read; the message is for the agent."""


class CrawlerServerError(CrawlError):
    """The Crawl4AI server itself failed, so every further page would too."""


@dataclass
class Page:
    """One readable page: where it ended up, its text, and the links on it."""

    url: str
    text: str
    links: list[str] = field(default_factory=list)
    title: str = ""


@dataclass
class CrawlReport:
    """What a crawl did, for the tool to describe."""

    root: str
    reader: str
    pages: list[str] = field(default_factory=list)
    empty: list[str] = field(default_factory=list)
    failed: list[tuple[str, str]] = field(default_factory=list)
    robots_blocked: int = 0
    not_visited: int = 0
    stopped: str = ""


# ── URLs ─────────────────────────────────────────────────────────────────────


def normalize_url(url: str) -> str:
    """One spelling per page: no fragment, tracking parameters or default port."""
    parts = urlsplit(urldefrag(url.strip()).url)
    host = (parts.hostname or "").lower()
    if ":" in host:
        host = f"[{host}]"
    port = parts.port
    if port and port != {"http": 80, "https": 443}.get(parts.scheme):
        host = f"{host}:{port}"
    query = urlencode(
        [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith("utm_")
        ]
    )
    return urlunsplit((parts.scheme, host, parts.path or "/", query, ""))


def _page_key(url: str) -> str:
    """Identity for "seen already": scheme, ``www.`` and a trailing slash aside."""
    parts = urlsplit(url)
    path = parts.path.rstrip("/") or "/"
    return f"{parts.netloc.removeprefix('www.')}{path}?{parts.query}"


@dataclass(frozen=True)
class Scope:
    """The part of a site a crawl may visit: one host, at or under one path."""

    host: str
    path: str

    @classmethod
    def of(cls, url: str) -> Scope:
        parts = urlsplit(url)
        path = parts.path or "/"
        last = path.rsplit("/", 1)[-1]
        if "." in last:  # /docs/index.html starts a crawl of /docs/
            path = path[: -len(last)]
        return cls(parts.netloc.removeprefix("www."), path.rstrip("/"))

    def covers(self, url: str) -> bool:
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"}:
            return False
        if parts.netloc.removeprefix("www.") != self.host:
            return False
        return parts.path == self.path or parts.path.startswith(f"{self.path}/")


def _crawlable(url: str) -> bool:
    return not urlsplit(url).path.lower().endswith(tuple(_SKIP_SUFFIXES))


def _absolute(base: str, href: str) -> str:
    """*href* resolved against its page, or ``""`` when it is not a URL at all."""
    try:
        return urljoin(base, href.strip())
    except ValueError:  # e.g. an unclosed IPv6 bracket; one bad link is not a bad page
        return ""


# ── Readers ──────────────────────────────────────────────────────────────────


def _egress_lists() -> tuple[list[str], list[str]]:
    from olano.security.request_context import get_request_context

    security = dict(get_request_context().metadata.get("security", {}) or {})
    return (
        list(security.get("ssrf_allowlist", []) or []),
        list(security.get("ssrf_blocklist", []) or []),
    )


def _check_url(url: str) -> None:
    from olano.security.ssrf import assert_safe_outbound_url

    allowlist, blocklist = _egress_lists()
    assert_safe_outbound_url(url, allowlist=allowlist, blocklist=blocklist)


def _guarded_client() -> httpx.Client:
    from olano.security.ssrf import redirect_guard

    allowlist, blocklist = _egress_lists()
    return httpx.Client(
        timeout=_REQUEST_TIMEOUT,
        follow_redirects=True,
        max_redirects=5,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html, text/markdown, text/plain"},
        event_hooks={"request": [redirect_guard(allowlist=allowlist, blocklist=blocklist)]},
    )


def _get(client: httpx.Client, url: str) -> tuple[httpx.Response, str]:
    """GET *url*, reading no more than ``MAX_PAGE_BYTES`` of the body."""
    with client.stream("GET", url) as response:
        body = bytearray()
        for chunk in response.iter_bytes():
            body += chunk
            if len(body) >= MAX_PAGE_BYTES:
                break
        encoding = response.charset_encoding or "utf-8"
    try:
        return response, bytes(body[:MAX_PAGE_BYTES]).decode(encoding, errors="replace")
    except LookupError:  # a charset the page made up
        return response, bytes(body[:MAX_PAGE_BYTES]).decode("utf-8", errors="replace")


def html_to_page(html: str, url: str) -> Page:
    """The main text of an HTML page as markdown, plus every link on it.

    Links are collected before navigation is removed (that is where a site's
    links are) and the text after, or each chunk of the index would repeat the
    menu. Hidden elements go by exact class name, so ``overflow-hidden`` stays.
    """
    from bs4 import BeautifulSoup

    from olano.tools.web_fetch import _html_to_markdown

    soup = BeautifulSoup(html, "html.parser")
    base_tag = soup.find("base", href=True)
    base = (_absolute(url, str(base_tag["href"])) or url) if base_tag else url
    links = [_absolute(base, str(a["href"])) for a in soup.find_all("a", href=True)]
    title = soup.title.get_text(" ", strip=True) if soup.title else ""

    main = soup.find("main") or soup.find(attrs={"role": "main"})
    if main is None:
        articles = soup.find_all("article")
        main = articles[0] if len(articles) == 1 else (soup.body or soup)
    for tag in main.find_all([*_DROP_TAGS, *_BOILERPLATE_TAGS]):
        # An <article> keeps its own <header>: that is the headline.
        if tag.name == "header" and tag.find("h1"):
            continue
        tag.decompose()
    for tag in main.find_all(True):
        if tag.decomposed:
            continue
        style = str(tag.get("style") or "").replace(" ", "").lower()
        if (
            tag.has_attr("hidden")
            or tag.get("aria-hidden") == "true"
            or _HIDDEN_CLASSES.intersection(tag.get("class") or [])
            or "display:none" in style
        ):
            tag.decompose()
        else:
            # A relative link means nothing once the text leaves its page.
            tag.attrs = {"href": _absolute(base, str(tag["href"]))} if tag.has_attr("href") else {}
    text, _ = _html_to_markdown(str(main))
    return Page(url=url, text=text, links=links, title=title)


class BuiltinReader:
    """A plain GET with the same redirect checks as every other web tool."""

    name = "built-in reader"
    renders = False

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def read(self, url: str) -> Page:
        response, body = _get(self._client, url)
        if response.status_code >= 400:
            raise CrawlError(f"HTTP {response.status_code}")
        final = str(response.url)
        kind = response.headers.get("content-type", "text/html").split(";", 1)[0].strip().lower()
        if kind in {"text/html", "application/xhtml+xml"}:
            return html_to_page(body, final)
        if kind in {"text/plain", "text/markdown"}:
            return Page(url=final, text=body)
        raise CrawlError(f"not a web page ({kind})")


class Crawl4AIReader:
    """One page at a time through the operator's own Crawl4AI server."""

    name = "Crawl4AI"
    renders = True

    def __init__(self, base_url: str, token: str = "") -> None:
        self._endpoint = f"{base_url.rstrip('/')}/crawl"
        self._headers = {"Authorization": f"Bearer {token}"} if token else {}

    def read(self, url: str) -> Page:
        payload = {
            "urls": [url],
            "crawler_config": {
                "type": "CrawlerRunConfig",
                "params": {"cache_mode": "bypass", "wait_until": "load"},
            },
        }
        try:
            # Redirects stay off: the token must only ever reach the server named.
            response = httpx.post(
                self._endpoint, json=payload, headers=self._headers, timeout=_RENDER_TIMEOUT
            )
        except httpx.TimeoutException as exc:
            raise CrawlError("the Crawl4AI server took too long to render it") from exc
        except httpx.HTTPError as exc:
            raise CrawlerServerError(
                f"cannot reach the Crawl4AI server at CRAWL4AI_URL ({type(exc).__name__})"
            ) from exc
        if response.status_code in {401, 403}:
            raise CrawlerServerError(
                "the Crawl4AI server refused CRAWL4AI_API_TOKEN; it must match the token the "
                "server was started with"
            )
        try:
            data = response.json()
        except ValueError:
            data = None
        if response.status_code == 404 or (response.is_success and not isinstance(data, dict)):
            raise CrawlerServerError("CRAWL4AI_URL does not answer like a Crawl4AI server")
        if not response.is_success or not isinstance(data, dict):
            raise CrawlError(f"the Crawl4AI server answered HTTP {response.status_code}")
        result = next(iter(data.get("results") or []), None) or {}
        status = int(result.get("status_code") or 0)
        if status >= 400:
            raise CrawlError(f"HTTP {status}")
        if not result.get("success"):
            detail = str(result.get("error_message") or "no result").strip().splitlines()
            raise CrawlError(f"Crawl4AI could not read it: {detail[0][:200] if detail else ''}")
        return self._page(url, result)

    @staticmethod
    def _page(url: str, result: dict[str, Any]) -> Page:
        final = str(result.get("redirected_url") or result.get("url") or url)
        page = html_to_page(str(result.get("html") or ""), final)
        if len(page.text) < _MIN_TEXT_CHARS:
            markdown = result.get("markdown") or {}
            raw = markdown.get("raw_markdown") if isinstance(markdown, dict) else markdown
            page.text = str(raw or "") or page.text
        return page


def crawl4ai_reader() -> Crawl4AIReader | None:
    """The configured Crawl4AI server, or ``None`` when there is none."""
    from olano.tools._credentials import get_credential

    base_url = (get_credential("CRAWL4AI_URL") or "").strip()
    if not base_url:
        return None
    if not base_url.startswith(("http://", "https://")):
        raise CrawlerServerError("CRAWL4AI_URL must start with http:// or https://")
    return Crawl4AIReader(base_url, (get_credential("CRAWL4AI_API_TOKEN") or "").strip())


# ── The crawl ────────────────────────────────────────────────────────────────


def _load_robots(client: httpx.Client, url: str) -> RobotFileParser:
    parts = urlsplit(url)
    robots = RobotFileParser()
    try:
        response, body = _get(client, f"{parts.scheme}://{parts.netloc}/robots.txt")
    except httpx.HTTPError as exc:
        raise CrawlError(f"cannot reach {parts.netloc} ({type(exc).__name__})") from exc
    if response.status_code >= 500:
        # RFC 9309 2.3.1.4: a robots.txt that errors means "do not crawl now".
        raise CrawlError(
            f"{parts.netloc} answers HTTP {response.status_code} for robots.txt; try again later"
        )
    robots.parse(body.splitlines() if response.status_code == 200 else [])
    return robots


def _pattern(value: str, label: str) -> re.Pattern[str] | None:
    """A comma-separated list of path globs (``/docs/*, /blog/*``) as one regex."""
    globs = [g.strip() for g in value.split(",") if g.strip()]
    if not globs:
        return None
    for glob in globs:
        if not glob.startswith(("/", "*")):
            raise CrawlError(f"{label} takes URL paths such as /docs/*, not '{glob}'")
    # Runs of * collapse, so a pattern cannot backtrack its way into a hang.
    parts = (".*".join(re.escape(p) for p in re.split(r"\*+", g)) for g in globs)
    return re.compile("|".join(f"(?:{p})" for p in parts))


def crawl_site(
    url: str,
    on_page: Callable[[Page], None],
    *,
    max_pages: int = 25,
    max_depth: int = 3,
    include: str = "",
    exclude: str = "",
) -> CrawlReport:
    """Visit *url* and the pages it links to, breadth first, calling *on_page*.

    Stays on the start page's host, at or under its path. *include* and
    *exclude* choose what is kept: an excluded page is not visited, while one
    outside *include* is still read for links up to the budget. An error on the
    first page raises; later ones are recorded and the crawl goes on.
    """
    start = normalize_url(url if "://" in url else f"https://{url}")
    max_pages = max(1, min(MAX_PAGES_LIMIT, int(max_pages)))
    max_depth = max(0, min(MAX_DEPTH_LIMIT, int(max_depth)))
    wanted, unwanted = _pattern(include, "include"), _pattern(exclude, "exclude")
    _check_url(start)

    deadline = time.monotonic() + MAX_CRAWL_SECONDS
    with _guarded_client() as client:
        reader = crawl4ai_reader() or BuiltinReader(client)
        report = CrawlReport(root=start, reader=reader.name)
        robots = _load_robots(client, start)
        if not robots.can_fetch(ROBOTS_AGENT, start):
            raise CrawlError(f"robots.txt on {urlsplit(start).netloc} does not allow crawling it")
        delay = min(max(float(robots.crawl_delay(ROBOTS_AGENT) or 0), _MIN_DELAY), _MAX_DELAY)

        scope = Scope.of(start)
        queue: deque[tuple[str, int]] = deque([(start, 0)])
        queued = {_page_key(start)}
        kept: set[str] = set()
        reads = 0
        while queue:
            if len(report.pages) >= max_pages or reads >= max_pages * 3:
                report.stopped = "the page limit"
                break
            if time.monotonic() >= deadline:
                report.stopped = "the time limit"
                break
            current, depth = queue.popleft()
            if reads:
                time.sleep(delay)
            reads += 1
            try:
                _check_url(current)
                page = reader.read(current)
                final = normalize_url(page.url)
                _check_url(final)
            except CrawlerServerError:
                if not report.pages:
                    raise
                report.failed.append((current, "the Crawl4AI server stopped answering"))
                report.stopped = "a Crawl4AI server failure"
                break
            except (CrawlError, httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
                if reads == 1:
                    raise CrawlError(f"cannot read {current}: {exc or type(exc).__name__}") from exc
                report.failed.append((current, str(exc) or type(exc).__name__))
                continue

            if reads == 1 and urlsplit(final).netloc.removeprefix("www.") != scope.host:
                # docs.example.com now lives at example.com/docs: follow it there.
                scope = Scope.of(final)
                robots = _load_robots(client, final)
                if not robots.can_fetch(ROBOTS_AGENT, final):
                    raise CrawlError(f"robots.txt on {scope.host} does not allow crawling it")
            elif reads > 1 and not scope.covers(final):
                continue
            queued.add(_page_key(final))

            if _page_key(final) not in kept and (
                wanted is None or wanted.fullmatch(urlsplit(final).path)
            ):
                kept.add(_page_key(final))
                if len(page.text.strip()) < _MIN_TEXT_CHARS:
                    report.empty.append(final)
                else:
                    page.url = final
                    on_page(page)
                    report.pages.append(final)

            if depth >= max_depth:
                continue
            for link in page.links:
                try:
                    target = normalize_url(link)
                except ValueError:  # a malformed href
                    continue
                key = _page_key(target)
                if key in queued or not scope.covers(target) or not _crawlable(target):
                    continue
                queued.add(key)
                if unwanted is not None and unwanted.fullmatch(urlsplit(target).path):
                    continue
                if not robots.can_fetch(ROBOTS_AGENT, target):
                    report.robots_blocked += 1
                    continue
                queue.append((target, depth + 1))
        report.not_visited = len(queue)
    return report
