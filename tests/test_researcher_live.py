"""Tests for live research orchestration and fail-closed defaults."""

import os
import unittest
from unittest.mock import patch

from app.upgrade.research_provider import (
    CapabilityResearchEvidence,
    RetrievedResearchSource,
)
from app.upgrade.researcher import CapabilityResearcher, CapabilityResearchRequest


class StaticResearchProvider:
    def __init__(self, evidence):
        self.evidence = evidence
        self.queries = []

    def research(self, query):
        self.queries.append(query)
        return self.evidence


class CapabilityResearcherLiveTests(unittest.TestCase):
    def test_provider_retrieval_is_attached_to_request_and_result(self):
        source = RetrievedResearchSource(
            url="https://docs.example.com/api",
            final_url="https://docs.example.com/api",
            title="Official API",
            content="Authentication uses OAuth scopes.",
            content_sha256="a" * 64,
            official=True,
            host="docs.example.com",
        )
        evidence = CapabilityResearchEvidence(
            sources=[source],
            questions_answered=["Official docs retrieved."],
            verified_external_domains=["api.example.com"],
        )
        provider = StaticResearchProvider(evidence)
        researcher = CapabilityResearcher(provider=provider)
        request = CapabilityResearchRequest(
            capability="calendar_sync",
            required_functions=["list_events", "create_event"],
            constraints=["read before write"],
            project_context="Workspace requires user-scoped access.",
        )

        result = researcher.research(request)

        self.assertTrue(result.complete)
        self.assertIs(result.evidence, evidence)
        self.assertIs(request.research_evidence, evidence)
        self.assertEqual(len(provider.queries), 1)
        self.assertIn("list_events", provider.queries[0])
        self.assertIn("read before write", provider.queries[0])
        self.assertIn("Workspace requires user-scoped access.", provider.queries[0])
        self.assertIn("What authentication does calendar_sync require?", provider.queries[0])
        self.assertIn("What permissions are required?", provider.queries[0])
        self.assertIn("What security and privacy risks exist?", provider.queries[0])
        self.assertIn("What are the reliability, cost, and maintenance considerations?", provider.queries[0])

    def test_live_provider_receives_separate_targeted_research_questions(self):
        source = RetrievedResearchSource(
            url="https://docs.example.com/api",
            final_url="https://docs.example.com/api",
            title="Official API",
            content="Authentication and permission documentation.",
            content_sha256="b" * 64,
            official=True,
            host="docs.example.com",
        )
        evidence = CapabilityResearchEvidence(
            sources=[source],
            questions_answered=["Official docs retrieved."],
            verified_external_domains=["api.example.com"],
        )

        class MultiQueryProvider(StaticResearchProvider):
            def research_many(self, queries):
                self.queries.extend(queries)
                return self.evidence

        provider = MultiQueryProvider(evidence)
        result = CapabilityResearcher(provider=provider).research(
            CapabilityResearchRequest(
                capability="calendar_sync",
                required_functions=["list_events"],
                constraints=["read before write"],
                project_context="Use the user's selected workspace.",
            )
        )

        self.assertTrue(result.complete)
        self.assertEqual(len(provider.queries), 7)
        self.assertTrue(all("calendar_sync" in query for query in provider.queries))
        self.assertTrue(all("list_events" in query for query in provider.queries))
        self.assertTrue(all("read before write" in query for query in provider.queries))
        self.assertTrue(all("Use the user's selected workspace." in query for query in provider.queries))
        self.assertIn("What authentication does calendar_sync require?", provider.queries[2])
        self.assertIn("What security and privacy risks exist?", provider.queries[4])

    def test_partial_live_research_does_not_claim_complete(self):
        evidence = CapabilityResearchEvidence(
            sources=[
                RetrievedResearchSource(
                    url="https://docs.example.com/api",
                    final_url="https://docs.example.com/api",
                    title="Official API",
                    content="Some official documentation.",
                    content_sha256="c" * 64,
                    official=True,
                    host="docs.example.com",
                )
            ],
            unresolved_questions=["What permissions are required?"],
        )
        provider = StaticResearchProvider(evidence)

        result = CapabilityResearcher(provider=provider).research(
            CapabilityResearchRequest(capability="calendar_sync")
        )

        self.assertFalse(result.complete)
        self.assertTrue(any("1 question(s) unresolved" in item for item in result.warnings))

    def test_missing_provider_does_not_claim_research_completed(self):
        with patch.dict(os.environ, {"AUTO_ENGINE_RESEARCH_TRUSTED_DOMAINS": ""}):
            researcher = CapabilityResearcher()
            result = researcher.research(
                CapabilityResearchRequest(capability="unknown_platform_action")
            )

        self.assertFalse(result.complete)
        self.assertIsNone(result.evidence)
        self.assertTrue(any("No live documentation" in item for item in result.warnings))
        self.assertTrue(result.discoveries)


if __name__ == "__main__":
    unittest.main()
