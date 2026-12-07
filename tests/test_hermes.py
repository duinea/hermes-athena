from unittest.mock import patch

import pytest

from apps.hermes.backend.collector import checked, extract, links, resolve

DOMAINS = ["news.example"]


@pytest.mark.parametrize(
    "url",
    [
        "ftp://news.example/a",
        "https://news.example:22/",
        "https://news.example@internal/",
        "https://evil.example/",
        "http://127.0.0.1/",
    ],
)
def test_allowed_hosts(url):
    with pytest.raises(ValueError):
        checked(url, DOMAINS)


def test_internal_dns_rejected():
    with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 443))]):
        with pytest.raises(ValueError):
            resolve("news.example", 443)


def test_html_and_rss():
    html = b'<html lang="ro"><head><title>Test</title></head><body><article><p>Un articol de test cu un corp suficient de lung pentru extragere.</p></article></body></html>'
    a = extract("https://news.example/a", html, DOMAINS)
    b = extract("https://news.example/a", html.replace(b"extragere", b"corectare"), DOMAINS)
    assert (
        a["published_at"] is None and a["language"] == "ro" and a["text_sha256"] != b["text_sha256"]
    )
    rss = b'<rss version="2.0"><channel><item><link>https://news.example/a</link></item><item><link>http://localhost/</link></item></channel></rss>'
    assert list(links(rss, "https://news.example/rss", DOMAINS)) == ["https://news.example/a"]


def test_site_discovery_verifies_feed_before_queueing(monkeypatch):
    from apps.hermes.backend import discovery

    page = b'<title>Gazeta</title><link rel="alternate" type="application/atom+xml" href="/flux">'
    feed = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><link href="/noutate"/></entry></feed>'
    def fetch(url, domains):
        assert url == "https://news.example/flux" and domains == DOMAINS
        return url, feed, None
    monkeypatch.setattr(discovery, "fetch", fetch)
    assert discovery.discover("https://news.example/", page, DOMAINS) == (
        "Gazeta", "https://news.example/flux", ["https://news.example/noutate"]
    )


def test_discovery_limits_model_to_observed_local_links(monkeypatch):
    from apps.hermes.backend import discovery

    page = b"""<nav><a href="/about">About</a></nav><h2><a href="/news">New report</a></h2>
        <a href="/news#comments">Comments</a><a href="https://elsewhere.example/x">External</a>"""
    def select(items):
        assert items == [("https://news.example/news", "New report")]
        return [items[0][0]]
    monkeypatch.setattr(discovery, "select_articles", select)
    assert discovery.discover("https://news.example/", page, DOMAINS)[2] == ["https://news.example/news"]


@pytest.mark.parametrize("reply", ['{"news_headlines":[-1]}', '{"news_headlines":[2]}', '{"news_headlines":[true]}', '{"url":"https://other.example"}'])
def test_model_cannot_invent_targets(monkeypatch, reply):
    import httpx
    from apps.hermes.backend import discovery

    def post(self, url, json):
        return httpx.Response(200, request=httpx.Request("POST", url), json={"message": {"content": reply}})
    monkeypatch.setattr(httpx.Client, "post", post)
    with pytest.raises(discovery.DiscoveryError, match="collection_model_invalid"):
        discovery.select_articles([("https://news.example/story", "Story")])


def test_public_dual_stack_in_ipv4_lab(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *args, **kwargs: [
        (10, 1, 6, "", ("2001:4860:4802:32::15", 443, 0, 0)),
        (2, 1, 6, "", ("216.239.32.21", 443)),
    ])
    assert resolve("go.dev", 443) == "216.239.32.21"
