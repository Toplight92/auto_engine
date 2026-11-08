"""Tests for provenance-aware capability documentation retrieval."""

import unittest
from hashlib import sha256

from app.upgrade.research_provider import (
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

    def test_search_snippet_without_fetch_is_not_evidence(self):
        url = "https://docs.example.com/api"
        provider = self.provider([ResearchSearchHit(url, "API", "snippet only")], {})

        result = provider.research("API support")

        self.assertEqual(result.sources, [])
        self.assertTrue(result.unresolved_questions)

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
