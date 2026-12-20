import unittest

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package
from app.core.client_task_contract import compile_client_task_contract


class ClientRuntimeWorkflowRunnerTests(unittest.TestCase):
    def make_runner(self, steps):
        contract = compile_client_task_contract(
            project_id="workflow-runner-project",
            project_code="AE-2026-000321",
            workflow={"steps": steps},
            approved=True,
        )
        manifest = build_client_runtime_manifest(
            project_id="workflow-runner-project",
            project_code="AE-2026-000321",
            client_name="Workflow Runner Client",
        )
        package = build_client_runtime_package(manifest, task_contract=contract)
        task_namespace = {"__name__": "generated_client_tasks"}
        exec(compile(package["files"]["tasks.py"], "tasks.py", "exec"), task_namespace)
        runner_source = package["files"]["workflow_runner.py"].replace(
            "from tasks import handle", ""
        )
        runner_namespace = {"handle": task_namespace["handle"]}
        exec(compile(runner_source, "workflow_runner.py", "exec"), runner_namespace)
        enabled_contract = dict(contract, execution_enabled=True)
        return runner_namespace, enabled_contract

    def test_executes_declared_steps_in_dependency_order(self):
        runner, contract = self.make_runner(
            [
                {
                    "step_id": "count-orders",
                    "runtime_task": "count_records",
                    "depends_on": [],
                },
                {
                    "step_id": "render-summary",
                    "runtime_task": "render_template",
                    "depends_on": ["count-orders"],
                },
            ]
        )
        result = runner["execute_workflow"](
            contract,
            {
                "count-orders": {"records": [1, 2, 3]},
                "render-summary": {
                    "template": "Total {count}",
                    "values": {"count": 3},
                },
            },
        )
        self.assertEqual(result["workflow_status"], "completed")
        self.assertEqual(result["step_results"]["count-orders"], {"count": 3})
        self.assertEqual(result["step_results"]["render-summary"], {"text": "Total 3"})

    def test_human_approval_is_required_for_marked_steps(self):
        runner, contract = self.make_runner(
            [
                {
                    "step_id": "review-summary",
                    "runtime_task": "render_template",
                    "depends_on": [],
                    "requires_human_approval": True,
                }
            ]
        )
        payloads = {
            "review-summary": {"template": "Approved", "values": {}}
        }
        with self.assertRaises(PermissionError):
            runner["execute_workflow"](contract, payloads)
        result = runner["execute_workflow"](
            contract,
            payloads,
            {
                "review-summary": {
                    "approved_by": "Client Reviewer",
                    "approval_reference": "approval-321",
                }
            },
        )
        self.assertEqual(result["workflow_status"], "completed")

    def test_execution_disabled_contract_is_rejected(self):
        runner, contract = self.make_runner(
            [
                {
                    "step_id": "count-orders",
                    "runtime_task": "count_records",
                    "depends_on": [],
                }
            ]
        )
        contract["execution_enabled"] = False
        with self.assertRaises(PermissionError):
            runner["execute_workflow"](
                contract,
                {"count-orders": {"records": []}},
            )

    def test_requires_exact_payloads_for_every_declared_step(self):
        runner, contract = self.make_runner(
            [
                {
                    "step_id": "count-orders",
                    "runtime_task": "count_records",
                    "depends_on": [],
                }
            ]
        )
        with self.assertRaises(ValueError):
            runner["execute_workflow"](contract, {})
        with self.assertRaises(ValueError):
            runner["execute_workflow"](
                contract,
                {
                    "count-orders": {"records": []},
                    "extra-step": {},
                },
            )

    def test_schema_mismatch_is_rejected_before_handler_execution(self):
        runner, contract = self.make_runner(
            [
                {
                    "step_id": "count-orders",
                    "runtime_task": "count_records",
                    "depends_on": [],
                }
            ]
        )
        with self.assertRaises(ValueError):
            runner["execute_workflow"](
                contract,
                {"count-orders": {"records": "not-a-list"}},
            )

    def test_failed_step_stops_the_workflow_and_identifies_the_step(self):
        runner, contract = self.make_runner(
            [
                {
                    "step_id": "render-first",
                    "runtime_task": "render_template",
                    "depends_on": [],
                    "on_error": "Stop and escalate.",
                },
                {
                    "step_id": "count-second",
                    "runtime_task": "count_records",
                    "depends_on": ["render-first"],
                },
            ]
        )
        with self.assertRaises(runner["WorkflowExecutionError"]) as caught:
            runner["execute_workflow"](
                contract,
                {
                    "render-first": {
                        "template": "Missing {value}",
                        "values": {},
                    },
                    "count-second": {"records": [1]},
                },
            )
        self.assertEqual(caught.exception.step_id, "render-first")

    def test_invalid_dependency_order_is_rejected(self):
        runner, contract = self.make_runner(
            [
                {
                    "step_id": "count-orders",
                    "runtime_task": "count_records",
                    "depends_on": [],
                }
            ]
        )
        contract["task_definitions"][0]["depends_on"] = ["unknown"]
        with self.assertRaises(ValueError):
            runner["execute_workflow"](
                contract,
                {"count-orders": {"records": []}},
            )


if __name__ == "__main__":
    unittest.main()
