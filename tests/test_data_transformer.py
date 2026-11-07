"""Tests for the safe data transformer implementation."""

import unittest

from app.tools.implementations.data_transformer import (
    execute_data_transformer,
)


class DataTransformerTests(unittest.TestCase):
    """Verify supported deterministic transformations."""

    def test_normalize_trims_keys_and_strings(self):
        result = execute_data_transformer(
            operation="normalize",
            data={" name ": "  Alice  ", "age": 30},
        )

        self.assertTrue(result["success"])
        self.assertEqual(
            result["data"],
            {"name": "Alice", "age": 30},
        )

    def test_validate_reports_missing_required_fields(self):
        result = execute_data_transformer(
            operation="validate",
            data={"name": "Alice"},
            required=["name", "email"],
        )

        self.assertFalse(result["success"])
        self.assertFalse(result["valid"])
        self.assertEqual(result["missing_fields"], ["email"])

    def test_select_keeps_requested_fields(self):
        result = execute_data_transformer(
            operation="select",
            data={"name": "Alice", "email": "a@example.com", "age": 30},
            fields=["email", "age"],
        )

        self.assertEqual(
            result["data"],
            {"email": "a@example.com", "age": 30},
        )

    def test_rename_changes_requested_keys(self):
        result = execute_data_transformer(
            operation="rename",
            data={"email": "a@example.com", "age": 30},
            mapping={"email": "contact_email"},
        )

        self.assertEqual(
            result["data"],
            {"contact_email": "a@example.com", "age": 30},
        )

    def test_map_creates_target_fields(self):
        result = execute_data_transformer(
            operation="map",
            data={"email": "a@example.com", "age": 30},
            mapping={
                "customer_email": "email",
                "customer_age": "age",
            },
        )

        self.assertEqual(
            result["data"],
            {
                "customer_email": "a@example.com",
                "customer_age": 30,
            },
        )

    def test_merge_combines_data(self):
        result = execute_data_transformer(
            operation="merge",
            data={
                "name": "Alice",
                "_merge": {"status": "active"},
            },
        )

        self.assertEqual(
            result["data"],
            {"name": "Alice", "status": "active"},
        )

    def test_unsupported_operation_is_rejected(self):
        with self.assertRaises(ValueError):
            execute_data_transformer(
                operation="execute_python",
                data={"value": 1},
            )

    def test_non_dictionary_input_is_rejected(self):
        with self.assertRaises(ValueError):
            execute_data_transformer(
                operation="normalize",
                data=["not", "a", "dictionary"],
            )


if __name__ == "__main__":
    unittest.main()
