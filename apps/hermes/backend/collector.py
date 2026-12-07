"""Fetch only allowlisted public hosts. Pin the validated IP for each connection."""

import hashlib
import ipaddress
import socket
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from io import BytesIO
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import certifi
import feedparser
import trafilatura
import urllib3
from lxml import html

from packages.runtime.db import tx

AGENT = "HermesResearch/1.0"
BYTE_LIMIT = 4 * 1024 * 1024


def checked(url, domains):
    parts = urlsplit(url)
    host = parts.hostname
    if (
        len(url) > 2048
        or parts.scheme not in ("http", "https")
        or not host
        or parts.username is not None
        or parts.password is not None
        or parts.port not in (None, 80 if parts.scheme == "http" else 443)
        or any(ord(c) < 33 or c == chr(92) for c in url)
        or host not in domains
    ):
        raise ValueError("url_not_allowed")
    return parts


def resolve(host, port):
    ips = {
        ipaddress.ip_address(info[4][0])
        for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    }
    if not ips or any(
        not ip.is_global or ip.is_multicast or getattr(ip, "ipv4_mapped", None) for ip in ips
    ):
        raise ValueError("non_public_address")
    return str(min(ips, key=lambda ip: (ip.version, int(ip))))


def throttle(host, delay):
    # The source administration transaction creates the host row.
    with tx() as cur:
        cur.execute("select host from domain_slots where host=:1 for update wait 8", [host])
        if not cur.fetchone():
            raise ValueError("unregistered_host")
        cur.execute(
            """select greatest(0,(cast(sys_extract_utc(next_fetch) as date)-
            cast(sys_extract_utc(systimestamp) as date))*86400) from domain_slots where host=:1""",
            [host],
        )
        wait = float(cur.fetchone()[0] or 0)
        if wait > 20:
            raise TimeoutError("domain_rate_limit")
        cur.execute(
            """update domain_slots set next_fetch=systimestamp+numtodsinterval(:s,'SECOND')
                    where host=:h""",
            s=wait + max(delay, 2),
            h=host,
        )
    time.sleep(wait)


def request(parts, *, delay=2, limit=BYTE_LIMIT):
    host = parts.hostname
    address = resolve(host, parts.port or (443 if parts.scheme == "https" else 80))
    throttle(host, delay)
    pool = (
        urllib3.HTTPSConnectionPool(
            address,
            port=443,
            server_hostname=host,
            assert_hostname=host,
            cert_reqs="CERT_REQUIRED",
            ca_certs=certifi.where(),
        )
        if parts.scheme == "https"
        else urllib3.HTTPConnectionPool(address, port=80)
    )
    path = urlunsplit(("", "", parts.path or "/", parts.query, ""))
    deadline = time.monotonic() + 20
    try:
        with pool.urlopen(
            "GET",
            path,
            headers={"Host": host, "User-Agent": AGENT, "Accept-Encoding": "identity"},
            redirect=False,
            retries=False,
            preload_content=False,
            timeout=urllib3.Timeout(connect=4, read=5),
        ) as res:
            if res.status != 200:
                return res.status, res.headers.get("Location"), b"", None
            if res.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise ValueError("encoding_not_supported")
            body = bytearray()
            for chunk in res.stream(16384, decode_content=False):
                if time.monotonic() > deadline or len(body) + len(chunk) > limit:
                    raise ValueError("fetch_limit")
                body.extend(chunk)
            modified = None
            if header := res.headers.get("Last-Modified"):
                try:
                    date = parsedate_to_datetime(header)
                    if date.tzinfo:
                        modified = date.astimezone(timezone.utc)
                except (TypeError, ValueError, OverflowError):
                    pass
            return res.status, None, bytes(body), modified
    finally:
        pool.close()


def fetch(url, domains):
    for _ in range(5):
        parts = checked(url, domains)
        rules_url = urlunsplit((parts.scheme, parts.netloc, "/robots.txt", "", ""))
        status, _, data, _ = request(checked(rules_url, domains), limit=256000)
        delay = 2
        if status == 200:
            rules = RobotFileParser()
            rules.parse(data.decode("utf-8", "replace").splitlines())
            if not rules.can_fetch(AGENT, url):
                raise PermissionError("robots_denied")
            rate = rules.request_rate(AGENT)
            delay = max(
                delay,
                rules.crawl_delay(AGENT) or 0,
                rate.seconds / max(rate.requests, 1) if rate else 0,
            )
        elif status not in (404, 410):
            raise PermissionError("robots_unavailable")
        status, location, content, modified = request(parts, delay=delay)
        if status in (301, 302, 303, 307, 308) and location:
            url = urljoin(url, location)
            continue
        if status != 200:
            raise ValueError(f"http_{status}")
        return url, content, modified
    raise ValueError("redirect_limit")


def timestamp(values):
    for value in values:
        try:
            date = datetime.fromisoformat(value)
            if date.tzinfo:
                return date.astimezone(timezone.utc)
        except (ValueError, TypeError):
            pass
    return None


def extract(url, content, domains):
    parsed = trafilatura.bare_extraction(
        content, url=url, fast=True, include_comments=False, with_metadata=True
    )
    if not parsed or not parsed.text:
        raise ValueError("article_without_text")
    tree = html.fromstring(content, parser=html.HTMLParser(no_network=True))
    canonical = url
    for target in tree.xpath('//link[@rel="canonical"]/@href'):
        candidate = urljoin(url, target).split("#", 1)[0]
        if urlsplit(candidate).hostname == urlsplit(url).hostname:
            checked(candidate, domains)
            canonical = candidate
            break
    return dict(
        canonical_url=canonical,
        title=parsed.title or canonical,
        author=parsed.author,
        language=parsed.language or tree.get("lang"),
        text=parsed.text,
        text_sha256=hashlib.sha256(parsed.text.encode()).hexdigest(),
        published_at=timestamp(tree.xpath('//meta[@property="article:published_time"]/@content')),
        modified_at=timestamp(tree.xpath('//meta[@property="article:modified_time"]/@content')),
        parser_version="trafilatura/" + trafilatura.__version__,
    )


def links(content, base, domains):
    parsed = feedparser.parse(BytesIO(content), resolve_relative_uris=False, sanitize_html=False)
    if not parsed.version:
        raise ValueError("invalid_feed")
    for item in parsed.entries[:40]:
        if not item.get("link"):
            continue
        try:
            url = urljoin(base, item.link).split("#", 1)[0]
            checked(url, domains)
        except ValueError:
            continue
        yield url
