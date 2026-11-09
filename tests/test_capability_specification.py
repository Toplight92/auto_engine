"""Tests for explicit, least-privilege capability specifications."""

import unittest

from app.upgrade.researcher import CapabilityDiscovery, CapabilityResearchRequest
from app.upgrade.evidence_verifier import CapabilityVerificationResult
from app.upgrade.capability_specification import (
    CapabilityDesign,
    CapabilitySpecificationBuilder,
    ContractField,
)


class CapabilitySpecificationTests(unittest.TestCase):
    def verified_evidence(self):
        return CapabilityVerificationResult(
            solution_name="linkedin_official_integration",
            capability="linkedin_profile_analysis",
            provenance_verified=True,
            security_metadata_verified=True,
            integration_method_verified=True,
            provider_identity_verified=True,
            verified=True,
            source="https://learn.microsoft.com/linkedin/",
            notes=["Independently checked source and integration method."],
            verified_external_domains=["api.linkedin.com"],
        )

    def setUp(self):
        self.builder = CapabilitySpecificationBuilder()
        self.request = CapabilityResearchRequest(
            capability="linkedin_profile_analysis",
            required_functions=["read_profile", "summarize_profile"],
        )
        self.discovery = CapabilityDiscovery(
            name="linkedin_official_integration",
            solution_type="external_platform",
            description="Authorized LinkedIn integration candidate.",
            capabilities=["linkedin_profile_analysis"],
            integration_methods=["Official API"],
            security_considerations=["Use least-privilege scopes."],
            requires_external_service=True,
        )
        self.design = CapabilityDesign(
            purpose="Analyze an authorized LinkedIn profile and return improvement recommendations.",
            inputs=[ContractField("profile_id", "string", "Identifier of the authorized profile.")],
            outputs=[ContractField("recommendations", "array", "Actionable profile improvement recommendations.")],
            permissions=["external_read"],
            external_domains=["api.linkedin.com"],
            allowed_endpoints=["https://api.linkedin.com/v2/me"],
            approval_conditions=["User must authorize LinkedIn account read access."],
            acceptance_tests=["Reject requests without account authorization.", "Return a structured recommendation list for a valid profile."],
            rollback_strategy="Disable the integration and revoke its OAuth grant.",
            evidence_sources=["https://learn.microsoft.com/linkedin/"],
        )

    def test_complete_specification_is_ready_for_generation_only(self):
        result = self.builder.build(
            self.request,
            self.discovery,
            self.design,
            verification=self.verified_evidence(),
        )
        self.assertTrue(result.ready_for_generation)
        self.assertTrue(result.requires_human_approval)
        self.assertEqual(result.external_domains, ["api.linkedin.com"])
        self.assertEqual(
            result.required_functions,
            ["read_profile", "summarize_profile"],
        )

    def test_contract_preserves_discovery_and_verification_details(self):
        result = self.builder.build(
            self.request,
            self.discovery,
            self.design,
            verification=self.verified_evidence(),
        )

        self.assertEqual(result.discovery_description, self.discovery.description)
        self.assertEqual(result.solution_type, "external_platform")
        self.assertEqual(result.integration_methods, ["Official API"])
        self.assertEqual(
            result.security_considerations,
            ["Use least-privilege scopes."],
        )
        self.assertTrue(result.requires_external_service)
        self.assertTrue(result.verification_passed)
        self.assertEqual(
            result.verification_notes,
            ["Independently checked source and integration method."],
        )
        self.assertEqual(
            result.verified_external_domains,
            ["api.linkedin.com"],
        )

    def test_verification_for_another_solution_blocks_generation(self):
        wrong_evidence = CapabilityVerificationResult(
            solution_name="different_solution",
            capability="linkedin_profile_analysis",
            provenance_verified=True,
            security_metadata_verified=True,
            integration_method_verified=True,
            provider_identity_verified=True,
            verified=True,
            source="https://learn.microsoft.com/linkedin/",
        )

        result = self.builder.build(
            self.request,
            self.discovery,
            self.design,
            verification=wrong_evidence,
        )

        self.assertFalse(result.verification_passed)
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(
            any("not bound to this solution" in item
                for item in result.validation_errors)
        )

    def test_missing_discovery_security_details_block_generation(self):
        incomplete_discovery = CapabilityDiscovery(
            name="linkedin_official_integration",
            solution_type="external_platform",
            description="Authorized LinkedIn integration candidate.",
            capabilities=["linkedin_profile_analysis"],
            integration_methods=[],
            security_considerations=[],
        )

        result = self.builder.build(
            self.request,
            incomplete_discovery,
            self.design,
            verification=self.verified_evidence(),
        )

        self.assertFalse(result.ready_for_generation)
        self.assertTrue(
            any("integration method" in item for item in result.validation_errors)
        )
        self.assertTrue(
            any("security consideration" in item for item in result.validation_errors)
        )

    def test_external_permissions_require_an_endpoint_allowlist(self):
        design = CapabilityDesign(
            **{
                **self.design.__dict__,
                "allowed_endpoints": [],
            }
        )
        result = self.builder.build(
            self.request,
            self.discovery,
            design,
            verification=self.verified_evidence(),
        )
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(
            any("API endpoint allowlists" in item for item in result.validation_errors)
        )

    def test_endpoint_host_must_match_verified_domain_allowlist(self):
        design = CapabilityDesign(
            **{
                **self.design.__dict__,
                "allowed_endpoints": ["https://attacker.example/v1/profile"],
            }
        )
        result = self.builder.build(
            self.request,
            self.discovery,
            design,
            verification=self.verified_evidence(),
        )
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(
            any("not in the external domain allowlist" in item
                for item in result.validation_errors)
        )

    def test_external_endpoint_wildcards_are_rejected(self):
        design = CapabilityDesign(
            **{
                **self.design.__dict__,
                "allowed_endpoints": ["https://api.linkedin.com/v2/*"],
            }
        )
        result = self.builder.build(
            self.request,
            self.discovery,
            design,
            verification=self.verified_evidence(),
        )
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(
            any("route segments" in item or "endpoint allowlist entry" in item
                for item in result.validation_errors)
        )

    def test_credential_references_must_be_safe_aliases(self):
        design = CapabilityDesign(
            **{
                **self.design.__dict__,
                "credential_refs": ["../private_token"],
            }
        )
        result = self.builder.build(
            self.request,
            self.discovery,
            design,
            verification=self.verified_evidence(),
        )
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(
            any("Invalid credential reference alias" in item
                for item in result.validation_errors)
        )

    def test_source_url_alone_does_not_authorize_generation(self):
        result = self.builder.build(self.request, self.discovery, self.design)
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(
            any("Independent evidence verification must pass" in item
                for item in result.validation_errors)
        )

    def test_missing_design_is_not_filled_with_guesses(self):
        result = self.builder.build(self.request, self.discovery)
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(any("No structured capability design" in item for item in result.validation_errors))
        self.assertEqual(result.inputs, [])
        self.assertEqual(result.outputs, [])

    def test_external_write_requires_side_effect_approval(self):
        design = CapabilityDesign(
            **{
                **self.design.__dict__,
                "permissions": ["external_write"],
                "approval_conditions": ["User must authorize account access."],
            }
        )
        result = self.builder.build(self.request, self.discovery, design)
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(any("side-effect approval" in item for item in result.validation_errors))

    def test_external_permissions_require_domain_allowlist(self):
        design = CapabilityDesign(
            **{
                **self.design.__dict__,
                "external_domains": [],
            }
        )
        result = self.builder.build(self.request, self.discovery, design)
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(any("domain allowlists" in item for item in result.validation_errors))

    def test_wildcard_and_non_https_domains_are_rejected(self):
        design = CapabilityDesign(
            **{
                **self.design.__dict__,
                "external_domains": ["*.linkedin.com", "http://example.com"],
            }
        )
        result = self.builder.build(self.request, self.discovery, design)
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(any("Invalid external domain" in item for item in result.validation_errors))

    def test_non_https_research_source_is_rejected(self):
        design = CapabilityDesign(
            **{
                **self.design.__dict__,
                "evidence_sources": ["http://example.com/docs"],
            }
        )
        result = self.builder.build(self.request, self.discovery, design)
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(any("HTTPS URL" in item for item in result.validation_errors))

    def test_design_cannot_be_reused_for_a_different_solution(self):
        design = CapabilityDesign(
            **{
                **self.design.__dict__,
                "solution_name": "unrelated_provider",
            }
        )
        result = self.builder.build(self.request, self.discovery, design)
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(any("different researched solution" in item for item in result.validation_errors))

    def test_discovery_must_match_requested_capability(self):
        wrong = CapabilityDiscovery(
            name="other_integration",
            solution_type="external_platform",
            description="Wrong capability.",
            capabilities=["other_capability"],
        )
        result = self.builder.build(self.request, wrong, self.design)
        self.assertFalse(result.ready_for_generation)
        self.assertTrue(any("does not explicitly support" in item for item in result.validation_errors))


if __name__ == "__main__":
    unittest.main()
