"""Tests for the safe document processor implementation."""

import unittest

from app.tools.implementations.document_processor import (
    execute_document_processor,
)


class DocumentProcessorTests(unittest.TestCase):
    """Verify supported deterministic document processing."""

    def test_parse_text(self):
        result = execute_document_processor(
            operation="parse",
            format="text",
            content="Hello Auto Engine",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["data"], "Hello Auto Engine")

    def test_parse_json(self):
        result = execute_document_processor(
            operation="parse",
            format="json",
            content='{"name": "Alice", "age": 30}',
        )

        self.assertTrue(result["success"])
        self.assertEqual(
            result["data"],
            {"name": "Alice", "age": 30},
        )

    def test_parse_csv(self):
        result = execute_document_processor(
            operation="parse",
            format="csv",
            content="name,age\nAlice,30\nBob,25\n",
        )

        self.assertTrue(result["success"])
        self.assertEqual(
            result["data"],
            [
                {"name": "Alice", "age": "30"},
                {"name": "Bob", "age": "25"},
            ],
        )

    def test_validate_json(self):
        result = execute_document_processor(
            operation="validate",
            format="json",
            content='{"status": "active"}',
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "valid")

    def test_transform_json(self):
        result = execute_document_processor(
            operation="transform",
            format="json",
            content='{"name": "Alice", "age": 30}',
            transform={
                "rename": {"name": "customer_name"},
                "remove": ["age"],
                "add": {"status": "active"},
            },
        )

        self.assertTrue(result["success"])
        self.assertEqual(
            result["data"],
            {
                "customer_name": "Alice",
                "status": "active",
            },
        )

    def test_invalid_json_is_rejected(self):
        with self.assertRaises(ValueError):
            execute_document_processor(
                operation="parse",
                format="json",
                content='{"name":',
            )

    def test_unsupported_format_is_rejected(self):
        with self.assertRaises(ValueError):
            execute_document_processor(
                operation="parse",
                format="pdf",
                content="document",
            )

    def test_unsupported_operation_is_rejected(self):
        with self.assertRaises(ValueError):
            execute_document_processor(
                operation="execute_python",
                format="text",
                content="unsafe",
            )


if __name__ == "__main__":
    unittest.main()
