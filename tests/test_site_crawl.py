"""Website crawling into the knowledge base (`kb_add_site`)."""

from __future__ import annotations

import json
from collections.abc import Callable
from unittest.mock import MagicMock

import httpx
import pytest

from olano.memory import site_crawl
from olano.memory.site_crawl import CrawlError, CrawlerServerError, Page, Scope, crawl_site

HOME = """<html><head><title>Docs</title></head><body>
<nav><a href="/docs/a?utm_source=x#top">A</a><a href="/docs/a/">A again</a>
<a href="/docs/shell">Shell</a><a href="/docs/private/x">Private</a>
<a href="/blog">Blog</a><a href="https://other.test/docs">Other</a>
<a href="/docs/file.pdf">PDF</a><a href="mailto:a@b.c">Mail</a><a href="http://[bad">Bad</a></nav>
<main><h1>Docs home</h1><p>How the widget is installed on a server, step by step.</p></main>
</body></html>"""
PAGE_A = """<html><head><title>Alpha</title></head><body><header>Site menu</header><main>
<div class="overflow-hidden"><p>Refunds take five working days to arrive. <a href="b">Next</a></p></div>
<div class="hidden">Invisible words</div></main><footer>Imprint</footer></body></html>"""
PAGE_B = (
    "<html><body><p>The second page describes the export limits of each plan.</p></body></html>"
)
SHELL = '<html><body><div id="root"></div><script>draw()</script></body></html>'

_HTTPX_CLIENT = httpx.Client

SITE = {
    "/robots.txt": "User-agent: *\nDisallow: /docs/private",
    "/docs": HOME,
    "/docs/a": PAGE_A,
    "/docs/b": PAGE_B,
    "/docs/shell": SHELL,
    "/blog": PAGE_B,
}


@pytest.fixture(autouse=True)
def _quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CRAWL4AI_URL", "CRAWL4AI_API_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(site_crawl.time, "sleep", lambda _s: None)
    # Names resolve to a public address, so no test depends on DNS.
    monkeypatch.setattr(
        "olano.security.ssrf.socket.getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))],
    )


@pytest.fixture
def serve(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[str]]:
    """Answer the crawler's own requests from a dict; returns the paths asked for."""

    def install(handler: Callable[[httpx.Request], httpx.Response] | None = None) -> list[str]:
        seen: list[str] = []

        def default(request: httpx.Request) -> httpx.Response:
            body = SITE.get(request.url.path)
            if body is None:
                return httpx.Response(404)
            kind = "text/plain" if request.url.path == "/robots.txt" else "text/html"
            return httpx.Response(200, text=body, headers={"content-type": kind})

        def record(request: httpx.Request) -> httpx.Response:
            seen.append(request.url.path)
            return (handler or default)(request)

        monkeypatch.setattr(
            site_crawl.httpx,
            "Client",
            lambda **kw: _HTTPX_CLIENT(transport=httpx.MockTransport(record), **kw),
        )
        return seen

    return install


def _crawl(url: str = "https://site.test/docs", **kw: object) -> tuple[list[Page], object]:
    pages: list[Page] = []
    return pages, crawl_site(url, pages.append, **kw)  # type: ignore[arg-type]


def test_crawl_stays_in_scope_and_reads_each_page_once(serve) -> None:
    seen = serve()
    pages, report = _crawl()
    assert [p.url for p in pages] == [
        "https://site.test/docs",
        "https://site.test/docs/a",
        "https://site.test/docs/b",
    ]
    assert seen == ["/robots.txt", "/docs", "/docs/a", "/docs/shell", "/docs/b"]
    assert report.empty == ["https://site.test/docs/shell"]
    assert report.robots_blocked == 1


def test_page_text_drops_the_menu_and_hidden_text_but_not_overflow_hidden(serve) -> None:
    serve()
    pages, _ = _crawl()
    alpha = pages[1]
    assert alpha.title == "Alpha"
    assert "Refunds take five working days" in alpha.text
    assert "https://site.test/docs/b" in alpha.text  # relative links are made absolute
    for gone in ("Site menu", "Invisible words", "Imprint"):
        assert gone not in alpha.text


def test_limits(serve) -> None:
    serve()
    pages, report = _crawl(max_pages=1)
    assert len(pages) == 1
    assert report.stopped == "the page limit" and report.not_visited == 2
    pages, _ = _crawl(max_depth=0)
    assert len(pages) == 1


def test_time_limit_ends_the_crawl(serve, monkeypatch: pytest.MonkeyPatch) -> None:
    serve()
    monkeypatch.setattr(site_crawl, "MAX_CRAWL_SECONDS", -1.0)
    _, report = _crawl()
    assert report.stopped == "the time limit"


def test_include_still_follows_links_and_exclude_does_not(serve) -> None:
    serve()
    pages, _ = _crawl(include="/docs/b")
    assert [p.url for p in pages] == ["https://site.test/docs/b"]
    seen = serve()
    pages, _ = _crawl(exclude="/docs/a*")
    assert [p.url for p in pages] == ["https://site.test/docs"]
    assert "/docs/a" not in seen
    with pytest.raises(CrawlError, match="include takes URL paths"):
        _crawl(include="docs")


def test_robots_can_refuse_the_start_page_or_be_down(serve) -> None:
    serve()
    with pytest.raises(CrawlError, match="robots.txt"):
        _crawl("https://site.test/docs/private/x")
    seen = serve(lambda _r: httpx.Response(503))
    with pytest.raises(CrawlError, match="HTTP 503 for robots.txt"):
        _crawl()
    assert seen == ["/robots.txt"]


def test_private_addresses_are_refused_first_and_on_a_redirect(serve) -> None:
    seen = serve()
    with pytest.raises(ValueError, match="private or special-use"):
        _crawl("http://10.0.0.5/docs")
    assert seen == []

    def redirect(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest"})

    seen = serve(redirect)
    with pytest.raises(CrawlError, match="169.254.169.254"):
        _crawl()
    assert "/latest" not in seen


@pytest.mark.parametrize(
    ("start", "inside", "outside"),
    [
        ("https://a.test/docs", "https://www.a.test/docs/x", "https://a.test/docs-old"),
        ("https://a.test/docs/index.html", "https://a.test/docs/x", "https://a.test/blog"),
        ("https://a.test/", "https://a.test/anything", "https://b.test/"),
    ],
)
def test_scope(start: str, inside: str, outside: str) -> None:
    scope = Scope.of(start)
    assert scope.covers(inside)
    assert not scope.covers(outside)


# ── Crawl4AI ─────────────────────────────────────────────────────────────────


def _crawl4ai(monkeypatch: pytest.MonkeyPatch, answer: Callable[[str], httpx.Response]) -> list:
    monkeypatch.setenv("CRAWL4AI_URL", "http://crawler:11235/")
    monkeypatch.setenv("CRAWL4AI_API_TOKEN", "tok")
    calls: list = []

    def post(url: str, **kw):
        calls.append((url, kw))
        return answer(kw["json"]["urls"][0])

    monkeypatch.setattr(site_crawl.httpx, "post", post)
    return calls


def _result(url: str, html: str, **extra: object) -> httpx.Response:
    row = {"url": url, "html": html, "success": True, "status_code": 200, **extra}
    return httpx.Response(200, json={"success": True, "results": [row]})


def test_crawl4ai_reads_the_pages_when_configured(serve, monkeypatch) -> None:
    seen = serve()
    rendered = "<main><p>Only a browser sees this paragraph about quarterly invoices.</p></main>"
    calls = _crawl4ai(
        monkeypatch, lambda u: _result(u, HOME if u.endswith("/docs") else f"<body>{rendered}")
    )
    pages, report = _crawl()
    assert report.reader == "Crawl4AI"
    assert "quarterly invoices" in {p.url: p.text for p in pages}["https://site.test/docs/shell"]
    assert seen == ["/robots.txt"]  # the box itself fetched nothing else
    url, kw = calls[0]
    assert url == "http://crawler:11235/crawl"
    assert kw["headers"] == {"Authorization": "Bearer tok"}
    assert "follow_redirects" not in kw
    json.dumps(kw["json"])


def test_crawl4ai_redirect_to_a_private_address_is_dropped(serve, monkeypatch) -> None:
    serve()
    _crawl4ai(monkeypatch, lambda u: _result(u, HOME, redirected_url="http://10.0.0.5/admin"))
    with pytest.raises(CrawlError, match="private"):
        _crawl()


@pytest.mark.parametrize(
    ("status", "message"), [(401, "CRAWL4AI_API_TOKEN"), (404, "does not answer like")]
)
def test_crawl4ai_misconfiguration_names_the_setting(serve, monkeypatch, status, message) -> None:
    serve()
    calls = _crawl4ai(monkeypatch, lambda _u: httpx.Response(status, json={}))
    with pytest.raises(CrawlerServerError, match=message):
        _crawl()
    assert len(calls) == 1


# ── The tool ─────────────────────────────────────────────────────────────────


def test_kb_add_site_indexes_every_page_under_its_own_url(serve, monkeypatch) -> None:
    from olano.tools import knowledge_tools

    serve()
    rag = MagicMock()
    rag.ingest_text.return_value = 2
    monkeypatch.setattr(knowledge_tools, "_rag", rag)
    out = knowledge_tools.kb_add_site.invoke({"url": "site.test/docs", "collection": "docs"})
    assert "Added 3 pages" in out and "(6 chunks indexed, read with built-in reader)" in out
    call = rag.ingest_text.call_args_list[1]
    assert call.kwargs == {"source_id": "https://site.test/docs/a", "collection": "docs"}
    assert call.args[0].startswith("Alpha\n\n")


def test_kb_add_site_explains_a_javascript_only_site(serve, monkeypatch) -> None:
    from olano.tools import knowledge_tools

    serve()
    monkeypatch.setattr(knowledge_tools, "_rag", MagicMock())
    out = knowledge_tools.kb_add_site.invoke({"url": "https://site.test/docs/shell"})
    assert out.startswith("Error: no readable pages") and "CRAWL4AI_URL" in out


def test_kb_add_url_uses_crawl4ai_and_falls_back_when_it_fails(
    serve, monkeypatch, tmp_path
) -> None:
    from olano.memory.rag_memory import RAGMemory

    serve(lambda _r: httpx.Response(200, text="<p>plain fetch</p>"))
    monkeypatch.delenv("FIRECRAWL_API_KEY", raising=False)
    rag = RAGMemory(persist_dir=tmp_path / "rag")
    _crawl4ai(monkeypatch, lambda u: _result(u, PAGE_A))
    assert "Refunds take five" in rag._fetch_url("https://site.test/docs/a")
    _crawl4ai(monkeypatch, lambda _u: httpx.Response(500))
    assert "plain fetch" in rag._fetch_url("https://site.test/docs/a")
