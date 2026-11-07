"""Regression tests for the local Qwen LLM implementation."""

import json
import unittest
from unittest.mock import MagicMock, patch

from app.tools.implementations.llm import (
    LLM_ENDPOINT,
    execute_llm,
)


class LlmImplementationTests(unittest.TestCase):
    def test_empty_messages_are_rejected(self):
        with self.assertRaises(ValueError):
            execute_llm([])

    def test_invalid_max_tokens_are_rejected(self):
        with self.assertRaises(ValueError):
            execute_llm(
                [{"role": "user", "content": "test"}],
                max_tokens=0,
            )

    def test_invalid_timeout_is_rejected(self):
        with self.assertRaises(ValueError):
            execute_llm(
                [{"role": "user", "content": "test"}],
                timeout=0,
            )

    def test_successful_response_is_parsed(self):
        response = MagicMock()
        response.read.return_value = json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "hello",
                            "reasoning_content": "",
                        },
                        "finish_reason": "stop",
                    }
                ],
                "model": "Qwen3-test",
                "usage": {
                    "completion_tokens": 1,
                },
            }
        ).encode("utf-8")
        response.__enter__.return_value = response
        response.__exit__.return_value = False

        with patch(
            "app.tools.implementations.llm.urlopen",
            return_value=response,
        ) as mocked_urlopen:
            result = execute_llm(
                [{"role": "user", "content": "Say hello"}],
                max_tokens=32,
                temperature=0,
                enable_thinking=False,
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["content"], "hello")
        self.assertEqual(result["reasoning_content"], "")
        self.assertEqual(result["finish_reason"], "stop")

        request = mocked_urlopen.call_args.args[0]
        self.assertEqual(request.full_url, LLM_ENDPOINT)
        self.assertEqual(request.method, "POST")

        payload = json.loads(
            request.data.decode("utf-8")
        )
        self.assertEqual(
            payload["chat_template_kwargs"]["enable_thinking"],
            False,
        )

    def test_thinking_setting_is_sent(self):
        response = MagicMock()
        response.read.return_value = json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "content": "result",
                            "reasoning_content": "reasoning",
                        },
                        "finish_reason": "stop",
                    }
                ]
            }
        ).encode("utf-8")
        response.__enter__.return_value = response
        response.__exit__.return_value = False

        with patch(
            "app.tools.implementations.llm.urlopen",
            return_value=response,
        ) as mocked_urlopen:
            execute_llm(
                [{"role": "user", "content": "Think"}],
                enable_thinking=True,
            )

        request = mocked_urlopen.call_args.args[0]
        payload = json.loads(
            request.data.decode("utf-8")
        )

        self.assertTrue(
            payload["chat_template_kwargs"]["enable_thinking"]
        )

    def test_invalid_json_response_fails_safely(self):
        response = MagicMock()
        response.read.return_value = b"not-json"
        response.__enter__.return_value = response
        response.__exit__.return_value = False

        with patch(
            "app.tools.implementations.llm.urlopen",
            return_value=response,
        ):
            result = execute_llm(
                [{"role": "user", "content": "test"}],
            )

        self.assertFalse(result["success"])
        self.assertIn(
            "Invalid JSON returned by local LLM",
            result["error"],
        )

    def test_missing_choices_fails_safely(self):
        response = MagicMock()
        response.read.return_value = b'{"model": "test"}'
        response.__enter__.return_value = response
        response.__exit__.return_value = False

        with patch(
            "app.tools.implementations.llm.urlopen",
            return_value=response,
        ):
            result = execute_llm(
                [{"role": "user", "content": "test"}],
            )

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "Local LLM response did not contain choices.",
        )


if __name__ == "__main__":
    unittest.main()
