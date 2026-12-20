"""Pluggable, provenance-aware retrieval for capability research.

Search and fetch adapters are injected by the host application. This module
never treats model output, a search snippet, or a URL alone as verified
documentation. Only content fetched over HTTPS from an explicitly configured
trusted documentation host is marked as official-source evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any, Callable, List, Optional, Protocol
from urllib.parse import urlsplit, urlencode, urljoin, parse_qs
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from html.parser import HTMLParser
import http.client
import ipaddress
import socket
import ssl


@dataclass(frozen=True)
class ResearchSearchHit:
    """Untrusted search result; snippets are discovery hints only."""

    url: str
    title: str = ""
    snippet: str = ""


@dataclass(frozen=True)
class RetrievedResearchSource:
    """Bounded fetched content with reproducible provenance metadata."""

    url: str
    final_url: str
    title: str
    content: str
    content_sha256: str
    official: bool
    host: str


@dataclass(frozen=True)
class CapabilityResearchEvidence:
    """Evidence collected from retrieved documentation, not an approval."""

    sources: List[RetrievedResearchSource] = field(default_factory=list)
    questions_answered: List[str] = field(default_factory=list)
    unresolved_questions: List[str] = field(default_factory=list)
    verified_external_domains: List[str] = field(default_factory=list)


class CapabilitySearchAdapter(Protocol):
    def search(self, query: str, *, limit: int = 8) -> List[ResearchSearchHit]:
        """Return candidate URLs. Results are untrusted until fetched."""


@dataclass(frozen=True)
class RetrievedPage:
    """Fetched page text and the final URL after redirects."""

    url: str
    title: str
    content: str


class CapabilityFetchAdapter(Protocol):
    def fetch(self, url: str, *, max_bytes: int = 500_000) -> Optional[RetrievedPage]:
        """Fetch a URL and return final URL plus page text.

        Implementations MUST enforce HTTPS, block private/loopback/link-local
        destinations, re-check every redirect, set timeouts, and cap response
        bytes. The host application owns this network boundary.
        """


class CapabilityResearchProvider:
    """Retrieve official documentation through injected search/fetch adapters.

    trusted_documentation_domains is an explicit host allowlist supplied by
    trusted application configuration. Wildcards are not accepted.
    """

    def __init__(
        self,
        search_adapter: CapabilitySearchAdapter,
        fetch_adapter: CapabilityFetchAdapter,
        *,
        trusted_documentation_domains: List[str],
        max_sources: int = 8,
        max_content_chars: int = 100_000,
    ) -> None:
        if not callable(getattr(search_adapter, "search", None)):
            raise TypeError("Search adapter must provide search().")
        if not callable(getattr(fetch_adapter, "fetch", None)):
            raise TypeError("Fetch adapter must provide fetch().")
        self.search_adapter = search_adapter
        self.fetch_adapter = fetch_adapter
        self.trusted_domains = {
            self._normalize_host(item) for item in trusted_documentation_domains
        }
        if not self.trusted_domains:
            raise ValueError("At least one trusted documentation domain is required.")
        if any("*" in item for item in self.trusted_domains):
            raise ValueError("Wildcard trusted domains are not permitted.")
        self.max_sources = max(1, min(int(max_sources), 20))
        self.max_content_chars = max(1_000, min(int(max_content_chars), 200_000))

    @staticmethod
    def _normalize_host(value: str) -> str:
        host = value.strip().lower().rstrip(".")
        if not host or "/" in host or ":" in host or "*" in host:
            raise ValueError("Trusted documentation entries must be exact hostnames.")
        return host.encode("idna").decode("ascii")

    @classmethod
    def _https_host(cls, url: str) -> Optional[str]:
        try:
            parsed = urlsplit(url)
            if parsed.scheme.lower() != "https" or not parsed.hostname:
                return None
            if parsed.username or parsed.password:
                return None
            host = parsed.hostname.lower().rstrip(".").encode("idna").decode("ascii")
            try:
                ipaddress.ip_address(host)
                return None
            except ValueError:
                return host
        except (TypeError, ValueError, UnicodeError):
            return None

    def _is_trusted_host(self, host: str) -> bool:
        # Trust only the exact host configured by the operator. A trusted
        # parent domain must not silently authorize every subdomain.
        return host in self.trusted_domains

    def research(self, query: str) -> CapabilityResearchEvidence:
        """Search, fetch and hash sources for one research question."""
        return self.research_many([query])

    def research_many(self, queries: List[str]) -> CapabilityResearchEvidence:
        """Research separate questions while deduplicating and bounding sources."""
        normalized_queries = [
            item.strip() for item in queries
            if isinstance(item, str) and item.strip()
        ]
        if not normalized_queries:
            raise ValueError("At least one research query is required.")

        per_query_limit = max(
            1,
            min(self.max_sources, self.max_sources // len(normalized_queries)),
        )
        unique_hits: Dict[str, ResearchSearchHit] = {}
        hit_queries: Dict[str, set] = {}
        for query in normalized_queries:
            hits = self.search_adapter.search(query, limit=per_query_limit)
            for hit in hits[:per_query_limit]:
                if not isinstance(hit.url, str) or not hit.url.strip():
                    continue
                unique_hits.setdefault(hit.url, hit)
                hit_queries.setdefault(hit.url, set()).add(query)

        sources: List[RetrievedResearchSource] = []
        domains = set()
        answered_queries = set()

        for hit in list(unique_hits.values())[: self.max_sources]:
            initial_host = self._https_host(hit.url)
            if not initial_host:
                continue

            # Search snippets never become evidence; fetch the actual page.
            fetched = self.fetch_adapter.fetch(
                hit.url,
                max_bytes=self.max_content_chars * 4,
            )
            if fetched is None:
                continue

            final_host = self._https_host(fetched.url)
            if not final_host or final_host != initial_host:
                continue
            if not self._is_trusted_host(final_host):
                continue
            content = fetched.content.strip()
            if not content:
                continue
            content = content[: self.max_content_chars]
            digest = sha256(content.encode("utf-8")).hexdigest()
            sources.append(
                RetrievedResearchSource(
                    url=hit.url,
                    final_url=fetched.url,
                    title=(fetched.title or hit.title).strip()[:500],
                    content=content,
                    content_sha256=digest,
                    official=True,
                    host=final_host,
                )
            )
            domains.add(final_host)
            answered_queries.update(hit_queries.get(hit.url, set()))

        questions_answered = [
            query for query in normalized_queries
            if query in answered_queries
        ]
        unresolved = [
            query for query in normalized_queries
            if query not in answered_queries
        ]
        return CapabilityResearchEvidence(
            sources=sources,
            questions_answered=questions_answered,
            unresolved_questions=unresolved,
            verified_external_domains=sorted(domains),
        )


class _SearchResultParser(HTMLParser):
    """Extract DuckDuckGo result links without trusting result snippets."""
    def __init__(self) -> None:
        super().__init__()
        self.results: List[ResearchSearchHit] = []
        self._active = False
        self._href = ""
        self._text: List[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        attributes = dict(attrs)
        if tag == "a" and "result__a" in attributes.get("class", "").split():
            self._active = True
            self._href = attributes.get("href", "")
            parsed_href = urlsplit(self._href)
            redirect_target = parse_qs(parsed_href.query).get("uddg", [])
            if redirect_target:
                self._href = redirect_target[0]
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._active and data.strip():
            self._text.append(data.strip())

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._active:
            title = " ".join(self._text).strip()
            if self._href and title:
                self.results.append(ResearchSearchHit(url=self._href, title=title[:500]))
            self._active = False
            self._href = ""
            self._text = []


class _PageTextParser(HTMLParser):
    """Extract readable page text while dropping script/style contents."""
    def __init__(self) -> None:
        super().__init__()
        self.parts: List[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag.lower() in {"script", "style", "noscript", "svg"}:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript", "svg"} and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip_depth and data.strip():
            self.parts.append(data.strip())


class _RejectRedirects(HTTPRedirectHandler):
    """Force each redirect destination through SSRF validation."""
    def redirect_request(self, req: Request, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        raise HTTPError(req.full_url, code, "Redirect requires validation.", headers, None)


class DuckDuckGoSearchAdapter:
    """Search the public web for candidate documentation URLs."""
    ENDPOINT = "https://html.duckduckgo.com/html/"

    def search(self, query: str, *, limit: int = 8) -> List[ResearchSearchHit]:
        request = Request(
            self.ENDPOINT + "?" + urlencode({"q": query}),
            headers={"User-Agent": "AutoEngineResearch/1.0"},
        )
        with build_opener(_RejectRedirects()).open(request, timeout=12) as response:
            body = response.read(1_000_001)
        if len(body) > 1_000_000:
            raise ValueError("Search response exceeded the configured size limit.")
        parser = _SearchResultParser()
        parser.feed(body.decode("utf-8", errors="replace"))
        return parser.results[: max(1, min(int(limit), 20))]


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS connection that pins the TCP peer to an already-validated IP."""

    def __init__(self, host: str, *, pinned_ip: str, **kwargs: Any) -> None:
        self._pinned_ip = pinned_ip
        super().__init__(host, **kwargs)

    def connect(self) -> None:
        # Connect to the exact address that was checked, while retaining the
        # original hostname for the HTTP Host header and TLS certificate/SNI.
        sock = socket.create_connection(
            (self._pinned_ip, self.port),
            self.timeout,
            self.source_address,
        )
        if self._tunnel_host:
            self.sock = sock
            self._tunnel()
        self.sock = self._context.wrap_socket(
            sock if not self._tunnel_host else self.sock,
            server_hostname=self.host,
        )


class SafeHttpsFetchAdapter:
    """Fetch public HTTPS pages with DNS pinning, SSRF and redirect controls."""

    def __init__(
        self,
        *,
        connection_factory: Optional[Callable[..., Any]] = None,
    ) -> None:
        self.connection_factory = connection_factory or _PinnedHTTPSConnection

    @staticmethod
    def _resolve_public_ip(host: str, port: int) -> str:
        """Resolve once, reject unsafe answers, and return the pinned peer IP."""
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError("IP-literal research destinations are not allowed.")

        try:
            answers = socket.getaddrinfo(
                host,
                port,
                type=socket.SOCK_STREAM,
            )
        except socket.gaierror as exc:
            raise ValueError("Research destination could not be resolved.") from exc

        addresses = []
        for answer in answers:
            address = ipaddress.ip_address(answer[4][0])
            if (
                address.is_loopback
                or address.is_private
                or address.is_link_local
                or address.is_multicast
                or address.is_reserved
                or address.is_unspecified
            ):
                raise ValueError("Research destination resolves to a blocked network address.")
            if str(address) not in addresses:
                addresses.append(str(address))

        if not addresses:
            raise ValueError("Research destination could not be resolved.")
        return addresses[0]

    def fetch(self, url: str, *, max_bytes: int = 500_000) -> Optional[RetrievedPage]:
        current_url = url
        for _ in range(6):
            try:
                parsed = urlsplit(current_url)
                if (
                    parsed.scheme.lower() != "https"
                    or not parsed.hostname
                    or parsed.username
                    or parsed.password
                ):
                    return None
                host = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
                port = parsed.port or 443
                if port != 443:
                    return None
                pinned_ip = self._resolve_public_ip(host, port)
                connection = self.connection_factory(
                    host,
                    port=port,
                    pinned_ip=pinned_ip,
                    timeout=12,
                    context=ssl.create_default_context(),
                )
                path = parsed.path or "/"
                if parsed.query:
                    path += "?" + parsed.query
                connection.request(
                    "GET",
                    path,
                    headers={"Host": host, "User-Agent": "AutoEngineResearch/1.0"},
                )
                response = connection.getresponse()
                if response.status in {301, 302, 303, 307, 308}:
                    location = response.getheader("Location")
                    response.read(4096)
                    connection.close()
                    if not location:
                        return None
                    current_url = urljoin(current_url, location)
                    continue

                content_type = (response.getheader("Content-Type") or "").lower()
                if not any(kind in content_type for kind in (
                    "text/html", "text/plain", "application/json", "application/xhtml"
                )):
                    connection.close()
                    return None
                raw = response.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    connection.close()
                    return None
                charset = "utf-8"
                for part in content_type.split(";")[1:]:
                    key, _, value = part.strip().partition("=")
                    if key.lower() == "charset" and value.strip():
                        charset = value.strip().strip('"').strip("'")
                decoded = raw.decode(charset, errors="replace")
                title = response.getheader("X-Page-Title") or ""
                connection.close()
                if "html" in content_type or "xhtml" in content_type:
                    parser = _PageTextParser()
                    parser.feed(decoded)
                    content = " ".join(parser.parts)
                else:
                    content = decoded
                return RetrievedPage(
                    url=current_url,
                    title=title,
                    content=content,
                )
            except (OSError, TimeoutError, ValueError, UnicodeError):
                try:
                    connection.close()
                except (UnboundLocalError, AttributeError, OSError):
                    pass
                return None
        return None


def build_default_research_provider() -> Optional[CapabilityResearchProvider]:
    """Build live research only when an explicit trusted-domain allowlist exists."""
    import os

    configured = os.getenv("AUTO_ENGINE_RESEARCH_TRUSTED_DOMAINS", "")
    domains = [item.strip() for item in configured.split(",") if item.strip()]
    if not domains:
        return None
    return CapabilityResearchProvider(
        DuckDuckGoSearchAdapter(),
        SafeHttpsFetchAdapter(),
        trusted_documentation_domains=domains,
    )
