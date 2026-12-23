import unittest

from app.core.provider_connections import (
    ProviderAdapterProfile,
    ProviderConnection,
    ProviderConnectionRegistry,
)


class ProviderConnectionRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = ProviderConnectionRegistry(credential_resolver=lambda secret_ref: {"token": "test-secret"})
        self.registry.register_adapter(
            ProviderAdapterProfile(
                provider="figma",
                adapter_id="figma_api_v1",
                implementation_ref="app.integrations.figma.FigmaAdapter",
                capabilities=["ui_ux_design"],
                operations=["create_design", "update_design"],
                execution_methods=["api"],
                required_scopes=["file_content:write", "file_content:read"],
                production_ready=True,
            ),
            executor=lambda connection, credentials, operation, arguments: {
                "success": True,
                "provider": connection.provider,
                "operation": operation,
                "execution_reference": "provider-job-123",
            },
        )

    def _connection(self, *, owner="engine_owner", scopes=None, connection_id="figma-owner"):
        return ProviderConnection(
            connection_id=connection_id,
            provider="figma",
            owner=owner,
            account_ref="account-reference",
            workspace_ref="workspace-reference",
            auth_method="oauth2",
            execution_method="api",
            granted_scopes=scopes or ["file_content:read", "file_content:write"],
            secret_ref="secret-manager://figma/token-reference",
        )

    def test_owner_connection_is_selected_when_owner_is_explicit(self):
        self.registry.register_connection(self._connection())
        result = self.registry.resolve(
            provider="figma", capability="ui_ux_design", operation="create_design",
            account_owner="engine_owner", purpose="Create the approved client design",
        )
        self.assertEqual(result.status, "ready")
        self.assertEqual(result.account_owner, "engine_owner")
        self.assertEqual(result.connection_id, "figma-owner")
        self.assertEqual(result.execution_method, "api")

    def test_client_connection_is_selected_without_falling_back_to_owner(self):
        self.registry.register_connection(self._connection(owner="client", connection_id="figma-client"))
        result = self.registry.resolve(
            provider="figma", capability="ui_ux_design", operation="create_design",
            account_owner="client", requested_by="client", purpose="Use the client's workspace",
        )
        self.assertEqual(result.status, "ready")
        self.assertEqual(result.account_owner, "client")
        self.assertEqual(result.connection_id, "figma-client")

    def test_missing_account_requests_authorization_from_selected_owner(self):
        result = self.registry.resolve(
            provider="figma", capability="ui_ux_design", operation="create_design",
            account_owner="client", requested_by="client", purpose="Create client workspace design",
        )
        self.assertEqual(result.status, "authorization_required")
        self.assertEqual(result.authorization_request.account_owner, "client")
        self.assertEqual(result.authorization_request.requested_by, "client")
        self.assertEqual(result.authorization_request.missing_scopes, ["file_content:read", "file_content:write"])

    def test_missing_scope_requests_only_missing_permission(self):
        self.registry.register_connection(
            self._connection(scopes=["file_content:read"])
        )
        result = self.registry.resolve(
            provider="figma", capability="ui_ux_design", operation="update_design",
            account_owner="engine_owner", purpose="Update design",
        )
        self.assertEqual(result.status, "authorization_required")
        self.assertEqual(result.authorization_request.missing_scopes, ["file_content:write"])

    def test_unknown_provider_is_not_claimed_as_connected(self):
        result = self.registry.resolve(
            provider="coohom", capability="interior_design", operation="render",
            account_owner="engine_owner", purpose="Render interior design",
        )
        self.assertEqual(result.status, "provider_unavailable")
        self.assertIn("No real provider adapter", result.reason)

    def test_unsupported_operation_is_rejected(self):
        result = self.registry.resolve(
            provider="figma", capability="ui_ux_design", operation="delete_entire_workspace",
            account_owner="engine_owner", purpose="Not an implemented operation",
        )
        self.assertEqual(result.status, "provider_unavailable")

    def test_connection_method_must_be_supported_by_adapter(self):
        with self.assertRaises(ValueError):
            self.registry.register_connection(
                ProviderConnection(
                    connection_id="browser-connection", provider="figma",
                    owner="engine_owner", account_ref="account-reference",
                    auth_method="oauth2", execution_method="browser",
                    granted_scopes=[], secret_ref="secret-manager://figma/token",
                )
            )

    def test_raw_credentials_are_not_part_of_connection_record(self):
        connection = self._connection()
        record = connection.__dict__
        self.assertNotIn("access_token", record)
        self.assertNotIn("password", record)
        self.assertEqual(record["secret_ref"], "secret-manager://figma/token-reference")
        self.assertNotIn("secret-manager://", str(
            self.registry.resolve(
                provider="figma", capability="ui_ux_design", operation="create_design",
                account_owner="engine_owner", purpose="Test no secret leakage",
            ).to_record()
        ))

    def test_duplicate_adapter_and_connection_are_rejected(self):
        with self.assertRaises(ValueError):
            self.registry.register_adapter(
                ProviderAdapterProfile(
                    provider="figma", adapter_id="duplicate",
                    implementation_ref="app.integrations.figma.Other",
                    capabilities=["ui_ux_design"], operations=["create_design"],
                    execution_methods=["api"],
                )
            )
        self.registry.register_connection(self._connection())
        with self.assertRaises(ValueError):
            self.registry.register_connection(self._connection())

    def test_adapter_execution_uses_the_resolved_account_and_returns_minimal_evidence(self):
        self.registry.register_connection(self._connection(owner="client", connection_id="figma-client"))
        resolution = self.registry.resolve(
            provider="figma", capability="ui_ux_design", operation="create_design",
            account_owner="client", requested_by="client", purpose="Create approved design",
        )
        result = self.registry.execute(
            resolution,
            arguments={"design_name": "Approved portal"},
        )
        self.assertEqual(result["status"], "executed")
        self.assertEqual(result["account_owner"], "client")
        self.assertEqual(result["connection_id"], "figma-client")
        self.assertEqual(result["execution_reference"], "provider-job-123")
        self.assertNotIn("secret_ref", str(result))
        self.assertNotIn("test-secret", str(result))

    def test_execution_is_blocked_when_secure_credential_resolution_is_missing(self):
        registry = ProviderConnectionRegistry()
        called = []
        registry.register_adapter(
            ProviderAdapterProfile(
                provider="figma", adapter_id="figma_api_v1",
                implementation_ref="app.integrations.figma.FigmaAdapter",
                capabilities=["ui_ux_design"], operations=["create_design"],
                execution_methods=["api"], production_ready=True,
            ),
            executor=lambda connection, credentials, operation, arguments: called.append(True),
        )
        connection = self._connection()
        registry.register_connection(connection)
        resolution = registry.resolve(
            provider="figma", capability="ui_ux_design", operation="create_design",
            account_owner="engine_owner", purpose="Create approved design",
        )
        with self.assertRaisesRegex(RuntimeError, "credential resolution is not configured"):
            registry.execute(resolution)
        self.assertEqual(called, [])

    def test_credential_resolver_receives_only_the_selected_connection_secret_reference(self):
        resolved_refs = []
        registry = ProviderConnectionRegistry(
            credential_resolver=lambda secret_ref: (
                resolved_refs.append(secret_ref) or {"token": "transient-test-secret"}
            )
        )
        registry.register_adapter(
            ProviderAdapterProfile(
                provider="figma", adapter_id="figma_api_v1",
                implementation_ref="app.integrations.figma.FigmaAdapter",
                capabilities=["ui_ux_design"], operations=["create_design"],
                execution_methods=["api"], production_ready=True,
            ),
            executor=lambda connection, credentials, operation, arguments: {
                "success": True, "provider": connection.provider,
                "operation": operation, "execution_reference": "job-secure-1",
                "test_secret_seen": credentials.get("token"),
            },
        )
        registry.register_connection(self._connection(owner="client", connection_id="figma-client"))
        resolution = registry.resolve(
            provider="figma", capability="ui_ux_design", operation="create_design",
            account_owner="client", purpose="Create approved design",
        )
        result = registry.execute(resolution)
        self.assertEqual(resolved_refs, ["secret-manager://figma/token-reference"])
        self.assertEqual(result["connection_id"], "figma-client")
        self.assertNotIn("transient-test-secret", str(result))

    def test_profile_without_callable_implementation_is_not_executable(self):
        registry = ProviderConnectionRegistry(credential_resolver=lambda secret_ref: {"token": "test-secret"})
        registry.register_adapter(ProviderAdapterProfile(
            provider="figma", adapter_id="figma_api_v1",
            implementation_ref="app.integrations.figma.FigmaAdapter",
            capabilities=["ui_ux_design"], operations=["create_design"],
            execution_methods=["api"], production_ready=True,
        ))
        result = registry.resolve(
            provider="figma", capability="ui_ux_design", operation="create_design",
            account_owner="engine_owner", purpose="Create approved design",
        )
        self.assertEqual(result.status, "provider_unavailable")
        self.assertIn("no callable execution implementation", result.reason)

    def test_execution_rejects_adapter_result_for_a_different_provider_or_operation(self):
        registry = ProviderConnectionRegistry()
        registry.register_adapter(
            ProviderAdapterProfile(
                provider="figma", adapter_id="figma_api_v1",
                implementation_ref="app.integrations.figma.FigmaAdapter",
                capabilities=["ui_ux_design"], operations=["create_design"],
                execution_methods=["api"], production_ready=True,
            ),
            executor=lambda connection, operation, arguments: {
                "success": True, "provider": "other", "operation": operation,
                "execution_reference": "job-123",
            },
        )
        registry.register_connection(self._connection())
        resolution = registry.resolve(
            provider="figma", capability="ui_ux_design", operation="create_design",
            account_owner="engine_owner", purpose="Create approved design",
        )
        with self.assertRaisesRegex(ValueError, "does not match the resolved provider"):
            registry.execute(resolution)


if __name__ == "__main__":
    unittest.main()
