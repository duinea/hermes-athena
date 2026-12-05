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
