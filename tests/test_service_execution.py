import unittest
from tempfile import TemporaryDirectory

from app.core.models import Project
from app.core.orchestrator import Orchestrator
from app.core.service_execution import (
    ClientDeliveryChannel,
    ClientDeliveryPreferences,
    ServiceExecutionEvidence,
)
from app.core.state import EngineState
from app.memory.project_memory import ProjectMemory


class ServiceExecutionEvidenceTests(unittest.TestCase):
    def test_delivery_preferences_allow_multiple_client_selected_channels(self):
        preferences = ClientDeliveryPreferences(channels=[
            ClientDeliveryChannel(channel="custodian"),
            ClientDeliveryChannel(
                channel="email",
                destination="client@example.com",
            ),
            ClientDeliveryChannel(
                channel="platform",
                platform="Figma",
                destination="client-workspace/team/project",
            ),
        ])
        record = preferences.to_record()
        self.assertEqual(
            [item["channel"] for item in record["channels"]],
            ["custodian", "email", "platform"],
        )

    def test_delivery_preferences_require_destination_for_email(self):
        preferences = ClientDeliveryPreferences(channels=[
            ClientDeliveryChannel(channel="email"),
        ])
        with self.assertRaisesRegex(ValueError, "destination is required"):
            preferences.validate()

    def test_external_platform_execution_requires_authorization_approval_and_verification(self):
        evidence = ServiceExecutionEvidence(
            route="external_platform",
            provider="Figma",
            provider_operation="create_file",
            provider_capability="ui_ux_design",
            provider_account_owner="client",
            provider_connection_id="figma-client-1",
            provider_adapter_id="figma-adapter-v1",
            authorization_reference="client-auth-42",
            execution_reference="figma-file-123",
            verification_reference="review-approval-17",
        )
        with self.assertRaisesRegex(ValueError, "approval evidence is required"):
            evidence.validate()

    def test_existing_system_execution_requires_backup_and_rollback(self):
        evidence = ServiceExecutionEvidence(
            route="existing_system",
            provider="Client CRM",
            authorization_reference="scope-auth-1",
            approval_reference="change-approval-1",
            client_acceptance_reference="client-accepted-1",
            execution_reference="change-set-1",
            verification_reference="test-run-1",
        )
        with self.assertRaisesRegex(ValueError, "backup and rollback"):
            evidence.validate()

    def test_verified_external_execution_completes_specialist_project(self):
        with TemporaryDirectory() as temp_dir:
            state = EngineState()
            memory = ProjectMemory(base_dir=temp_dir)
            orchestrator = Orchestrator(
                state=state,
                project_memory=memory,
            )
            project = Project(
                project_id="AE-TEST-EXECUTION",
                current_stage="delivery",
                status="awaiting_service_execution",
                agent_outputs={
                    "classification": {"categories": ["interior_design"]},
                },
            )
            project.agent_outputs["provider_execution_results"] = [{
                "status": "executed",
                "provider": "Coohom",
                "operation": "create_design",
                "capability": "interior_design",
                "account_owner": "client",
                "connection_id": "coohom-client-1",
                "adapter_id": "coohom-adapter-v1",
                "execution_reference": "coohom-project-778",
            }]
            memory.save_project(project)

            orchestrator.set_client_delivery_preferences(
                project.project_id,
                ClientDeliveryPreferences(channels=[
                    ClientDeliveryChannel(channel="custodian"),
                    ClientDeliveryChannel(
                        channel="email",
                        destination="client@example.com",
                    ),
                ]),
            )
            evidence = ServiceExecutionEvidence(
                route="external_platform",
                provider="Coohom",
                provider_operation="create_design",
                provider_capability="interior_design",
                provider_account_owner="client",
                provider_connection_id="coohom-client-1",
                provider_adapter_id="coohom-adapter-v1",
                authorization_reference="workspace-access-approval",
                approval_reference="client-design-approval",
                client_acceptance_reference="client-approved-final-design",
                execution_reference="coohom-project-778",
                verification_reference="client-review-approved-778",
            )
            record = orchestrator.record_service_execution(
                project.project_id,
                evidence,
                evidence_verifier=lambda _: True,
            )
            saved = memory.load_project_object(project.project_id)
            self.assertEqual(record["status"], "verified_execution_recorded")
            self.assertEqual(saved.status, "interior_handoff_completed")
            self.assertEqual(
                saved.agent_outputs["service_execution"]["provider"],
                "Coohom",
            )

    def test_existing_system_repair_completes_without_handover_package(self):
        with TemporaryDirectory() as temp_dir:
            memory = ProjectMemory(base_dir=temp_dir)
            orchestrator = Orchestrator(
                state=EngineState(),
                project_memory=memory,
            )
            project = Project(
                project_id="AE-TEST-EXISTING-SYSTEM",
                current_stage="delivery",
                status="ready_for_final_review",
                agent_outputs={},
            )
            memory.save_project(project)
            orchestrator.set_client_delivery_preferences(
                project.project_id,
                ClientDeliveryPreferences(channels=[
                    ClientDeliveryChannel(channel="custodian"),
                ]),
            )
            evidence = ServiceExecutionEvidence(
                route="existing_system",
                provider="Client CRM",
                authorization_reference="scoped-admin-access-approval",
                approval_reference="approved-change-42",
                client_acceptance_reference="client-accepted-change-42",
                execution_reference="change-set-42",
                verification_reference="integration-tests-42",
                backup_reference="backup-snapshot-42",
                rollback_reference="rollback-plan-42",
            )
            record = orchestrator.record_service_execution(
                project.project_id,
                evidence,
                evidence_verifier=lambda _: True,
            )
            saved = memory.load_project_object(project.project_id)
            self.assertEqual(record["status"], "verified_execution_recorded")
            self.assertEqual(saved.status, "service_completed")
            self.assertNotIn("client_handover_package", saved.agent_outputs)

    def test_external_service_completion_requires_matching_provider_execution(self):
        for execution_record in (None, {
            "status": "executed",
            "provider": "OtherProvider",
            "operation": "create_file",
            "capability": "ui_ux_design",
            "account_owner": "client",
            "connection_id": "figma-client-1",
            "adapter_id": "figma-adapter-v1",
            "execution_reference": "figma-file-200",
        }):
            with self.subTest(execution_record=execution_record):
                with TemporaryDirectory() as temp_dir:
                    memory = ProjectMemory(base_dir=temp_dir)
                    orchestrator = Orchestrator(
                        state=EngineState(),
                        project_memory=memory,
                    )
                    outputs = {
                        "classification": {"categories": ["ui_ux_design"]},
                    }
                    if execution_record is not None:
                        outputs["provider_execution_results"] = [execution_record]
                    project = Project(
                        project_id="AE-TEST-PROVIDER-LINK",
                        current_stage="delivery",
                        status="awaiting_service_execution",
                        agent_outputs=outputs,
                    )
                    memory.save_project(project)
                    orchestrator.set_client_delivery_preferences(
                        project.project_id,
                        ClientDeliveryPreferences(channels=[
                            ClientDeliveryChannel(channel="custodian"),
                        ]),
                    )
                    evidence = ServiceExecutionEvidence(
                        route="external_platform",
                        provider="Figma",
                        provider_operation="create_file",
                        provider_capability="ui_ux_design",
                        provider_account_owner="client",
                        provider_connection_id="figma-client-1",
                        provider_adapter_id="figma-adapter-v1",
                        authorization_reference="workspace-access",
                        approval_reference="client-approval",
                        client_acceptance_reference="client-accepted",
                        execution_reference="figma-file-200",
                        verification_reference="review-200",
                    )
                    with self.assertRaisesRegex(
                        PermissionError, "matching successful provider execution record"
                    ):
                        orchestrator.record_service_execution(
                            project.project_id,
                            evidence,
                            evidence_verifier=lambda _: True,
                        )
                    saved = memory.load_project_object(project.project_id)
                    self.assertEqual(saved.status, "awaiting_service_execution")

    def test_external_execution_rejects_unverified_evidence(self):
        with TemporaryDirectory() as temp_dir:
            memory = ProjectMemory(base_dir=temp_dir)
            orchestrator = Orchestrator(
                state=EngineState(),
                project_memory=memory,
            )
            project = Project(
                project_id="AE-TEST-UNVERIFIED",
                current_stage="delivery",
                status="awaiting_service_execution",
                agent_outputs={
                    "classification": {"categories": ["ui_ux_design"]},
                    "client_delivery_preferences": {
                        "channels": [{"channel": "custodian"}],
                    },
                },
            )
            memory.save_project(project)
            evidence = ServiceExecutionEvidence(
                route="external_platform",
                provider="Figma",
                provider_operation="create_file",
                provider_capability="ui_ux_design",
                provider_account_owner="client",
                provider_connection_id="figma-client-1",
                provider_adapter_id="figma-adapter-v1",
                authorization_reference="workspace-access",
                approval_reference="client-approval",
                client_acceptance_reference="client-accepted",
                execution_reference="figma-file-100",
                verification_reference="review-100",
            )
            with self.assertRaisesRegex(PermissionError, "not verified"):
                orchestrator.record_service_execution(
                    project.project_id,
                    evidence,
                    evidence_verifier=lambda _: False,
                )
            saved = memory.load_project_object(project.project_id)
            self.assertEqual(saved.status, "awaiting_service_execution")

    def test_external_execution_cannot_complete_without_delivery_preferences(self):
        with TemporaryDirectory() as temp_dir:
            state = EngineState()
            memory = ProjectMemory(base_dir=temp_dir)
            orchestrator = Orchestrator(state=state, project_memory=memory)
            project = Project(
                project_id="AE-TEST-NO-DELIVERY",
                current_stage="delivery",
                status="awaiting_service_execution",
                agent_outputs={
                    "classification": {"categories": ["ui_ux_design"]},
                },
            )
            memory.save_project(project)
            evidence = ServiceExecutionEvidence(
                route="external_platform",
                provider="Figma",
                provider_operation="create_file",
                provider_capability="ui_ux_design",
                provider_account_owner="client",
                provider_connection_id="figma-client-1",
                provider_adapter_id="figma-adapter-v1",
                authorization_reference="workspace-access",
                approval_reference="client-approval",
                client_acceptance_reference="client-accepted-999",
                execution_reference="figma-file-999",
                verification_reference="review-999",
            )
            with self.assertRaisesRegex(RuntimeError, "delivery preferences"):
                orchestrator.record_service_execution(
                    project.project_id,
                    evidence,
                    evidence_verifier=lambda _: True,
                )
            saved = memory.load_project_object(project.project_id)
            self.assertEqual(saved.status, "awaiting_service_execution")


if __name__ == "__main__":
    unittest.main()
