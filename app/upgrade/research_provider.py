"""Pluggable, provenance-aware retrieval for capability research.

Search and fetch adapters are injected by the host application. This module
never treats model output, a search snippet, or a URL alone as verified
documentation. Only content fetched over HTTPS from an explicitly configured
trusted documentation host is marked as official-source evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from typing import List, Optional, Protocol
from urllib.parse import urlsplit
import ipaddress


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
        return any(host == domain or host.endswith("." + domain)
                   for domain in self.trusted_domains)

    def research(self, query: str) -> CapabilityResearchEvidence:
        """Search, fetch and hash sources; fail closed on unsafe or weak results."""
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Research query cannot be empty.")

        hits = self.search_adapter.search(query.strip(), limit=self.max_sources)
        sources: List[RetrievedResearchSource] = []
        domains = set()

        for hit in hits[: self.max_sources]:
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
            official = self._is_trusted_host(final_host)
            if not official:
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

        questions_answered = []
        if sources:
            questions_answered.append("Official documentation content was retrieved.")
        unresolved = [] if sources else [
            "No fetchable documentation from configured trusted domains was found."
        ]
        return CapabilityResearchEvidence(
            sources=sources,
            questions_answered=questions_answered,
            unresolved_questions=unresolved,
            verified_external_domains=sorted(domains),
        )
