"""Tests for provenance-aware capability documentation retrieval."""

import unittest
from hashlib import sha256
from email.message import Message
from unittest.mock import patch

from app.upgrade.research_provider import (
    SafeHttpsFetchAdapter,
    CapabilityResearchProvider,
    ResearchSearchHit,
    RetrievedPage,
    _SearchResultParser,
    _PageTextParser,
)


class SearchAdapter:
    def __init__(self, hits):
        self.hits = hits

    def search(self, query, *, limit=8):
        return self.hits[:limit]


class FetchAdapter:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def fetch(self, url, *, max_bytes=500_000):
        self.calls.append(url)
        return self.pages.get(url)


class CapabilityResearchProviderTests(unittest.TestCase):
    def provider(self, hits, pages, domains=None):
        return CapabilityResearchProvider(
            SearchAdapter(hits),
            FetchAdapter(pages),
            trusted_documentation_domains=domains or ["docs.example.com"],
        )

    def test_fetch_uses_the_exact_public_ip_that_was_validated(self):
        url = "https://docs.example.com/api"
        resolved = [(2, 1, 6, "", ("93.184.216.34", 443))]

        class FakeResponse:
            status = 200

            def __init__(self):
                self.headers = Message()
                self.headers["Content-Type"] = "text/plain; charset=utf-8"
                self.headers["X-Page-Title"] = "Pinned docs"

            def getheader(self, name):
                return self.headers.get(name)

            def read(self, limit):
                return b"validated content"

        class FakeConnection:
            calls = []

            def __init__(self, host, *, port, pinned_ip, timeout, context):
                self.calls.append((host, port, pinned_ip))
            def request(self, method, path, *, headers):
                self.request_data = (method, path, headers)
            def getresponse(self):
                return FakeResponse()
            def close(self):
                pass

        adapter = SafeHttpsFetchAdapter(connection_factory=FakeConnection)
        with patch("app.upgrade.research_provider.socket.getaddrinfo", return_value=resolved):
            page = adapter.fetch(url)

        self.assertIsNotNone(page)
        self.assertEqual(FakeConnection.calls, [("docs.example.com", 443, "93.184.216.34")])
        self.assertEqual(page.content, "validated content")

    def test_fetch_rejects_private_dns_answers_before_connecting(self):
        class NeverConnect:
            def __init__(self, *args, **kwargs):
                raise AssertionError("Connection must not be attempted.")

        adapter = SafeHttpsFetchAdapter(connection_factory=NeverConnect)
        private_answer = [(2, 1, 6, "", ("127.0.0.1", 443))]
        with patch(
            "app.upgrade.research_provider.socket.getaddrinfo",
            return_value=private_answer,
        ):
            self.assertIsNone(adapter.fetch("https://docs.example.com/private"))

    def test_fetches_official_content_and_hashes_exact_text(self):
        url = "https://docs.example.com/api/auth"
        page = RetrievedPage(url, "Authentication", "OAuth scopes and token flow.")
        provider = self.provider([ResearchSearchHit(url, "Auth", "untrusted snippet")], {url: page})

        result = provider.research("official API authentication")

        self.assertEqual(len(result.sources), 1)
        source = result.sources[0]
        self.assertTrue(source.official)
        self.assertEqual(source.host, "docs.example.com")
        self.assertEqual(
            source.content_sha256,
            sha256(page.content.encode("utf-8")).hexdigest(),
        )
        self.assertNotEqual(source.content, "untrusted snippet")
        self.assertEqual(result.verified_external_domains, ["docs.example.com"])

    def test_research_many_searches_each_question_and_deduplicates_sources(self):
        class QuestionSearch:
            def __init__(self):
                self.queries = []

            def search(self, query, *, limit=8):
                self.queries.append(query)
                return [
                    ResearchSearchHit(
                        url=f"https://docs.example.com/{len(self.queries)}",
                        title=f"Question {len(self.queries)}",
                    )
                ][:limit]

        search = QuestionSearch()
        pages = {
            f"https://docs.example.com/{index}": RetrievedPage(
                f"https://docs.example.com/{index}",
                f"Question {index}",
                f"Verified documentation for question {index}.",
            )
            for index in range(1, 4)
        }
        provider = CapabilityResearchProvider(
            search,
            FetchAdapter(pages),
            trusted_documentation_domains=["docs.example.com"],
            max_sources=3,
        )

        result = provider.research_many([
            "API authentication",
            "Required permissions",
            "API rate limits",
        ])

        self.assertEqual(
            search.queries,
            ["API authentication", "Required permissions", "API rate limits"],
        )
        self.assertEqual(len(result.sources), 3)
        self.assertEqual(result.questions_answered, search.queries)
        self.assertEqual(result.unresolved_questions, [])

    def test_search_snippet_without_fetch_is_not_evidence(self):
        url = "https://docs.example.com/api"
        provider = self.provider([ResearchSearchHit(url, "API", "snippet only")], {})

        result = provider.research("API support")

        self.assertEqual(result.sources, [])
        self.assertTrue(result.unresolved_questions)

    def test_subdomain_is_not_trusted_by_parent_domain_entry(self):
        search = SearchAdapter([
            ResearchSearchHit(
                url="https://attacker.example.com/docs",
                title="Untrusted subdomain",
            )
        ])
        fetch = FetchAdapter({
            "https://attacker.example.com/docs": RetrievedPage(
                url="https://attacker.example.com/docs",
                title="Untrusted subdomain",
                content="This must not be treated as official evidence.",
            )
        })
        provider = CapabilityResearchProvider(
            search,
            fetch,
            trusted_documentation_domains=["example.com"],
        )

        result = provider.research("example API")

        self.assertEqual(result.sources, [])
        self.assertEqual(
            result.unresolved_questions,
            ["No fetchable documentation from configured trusted domains was found."],
        )

    def test_untrusted_domain_is_not_evidence(self):
        url = "https://random-blog.example/article"
        page = RetrievedPage(url, "Blog", "Claims an API exists.")
        provider = self.provider([ResearchSearchHit(url)], {url: page})

        result = provider.research("API")

        self.assertEqual(result.sources, [])
        self.assertEqual(result.verified_external_domains, [])

    def test_non_https_and_ip_literal_urls_are_rejected(self):
        hits = [
            ResearchSearchHit("http://docs.example.com/insecure"),
            ResearchSearchHit("https://127.0.0.1/private"),
        ]
        provider = self.provider(hits, {})

        result = provider.research("documentation")

        self.assertEqual(result.sources, [])

    def test_redirect_to_different_host_is_rejected(self):
        start = "https://docs.example.com/api"
        page = RetrievedPage("https://attacker.example/api", "API", "forged content")
        provider = self.provider([ResearchSearchHit(start)], {start: page})

        result = provider.research("API")

        self.assertEqual(result.sources, [])

    def test_invalid_wildcard_trust_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            self.provider([], {}, domains=["*.example.com"])

    def test_empty_query_is_rejected(self):
        provider = self.provider([], {})
        with self.assertRaises(ValueError):
            provider.research("  ")

    def test_search_parser_extracts_real_destination_not_search_redirect(self):
        parser = _SearchResultParser()
        parser.feed(
            '<a class="result__a" href="//duckduckgo.com/l/?uddg='
            'https%3A%2F%2Fdocs.example.com%2Foauth">OAuth docs</a>'
        )
        self.assertEqual(
            parser.results[0].url,
            "https://docs.example.com/oauth",
        )

    def test_page_parser_excludes_script_and_style_content(self):
        parser = _PageTextParser()
        parser.feed(
            '<html><style>hidden style</style><body>Visible docs'
            '<script>secret script</script></body></html>'
        )
        text = " ".join(parser.parts)
        self.assertIn("Visible docs", text)
        self.assertNotIn("hidden style", text)
        self.assertNotIn("secret script", text)


if __name__ == "__main__":
    unittest.main()
