"""Tests for the Twilio SMS and WhatsApp adapter."""
import json
import os
from unittest.mock import patch

from app.tools.executor import ToolApproval, ToolExecutor
from app.tools.implementations.messaging import execute_messaging, register_messaging_implementation
from app.tools.registry import ToolDefinition, ToolRegistry


def credentials():
    return {
        "AUTO_ENGINE_TWILIO_ACCOUNT_SID": "AC" + "a" * 32,
        "AUTO_ENGINE_TWILIO_AUTH_TOKEN": "test-auth-token",
        "AUTO_ENGINE_TWILIO_FROM": "+14155550100",
        "AUTO_ENGINE_TWILIO_WHATSAPP_FROM": "+14155550101",
    }


def test_prepare_is_local_and_receive_is_explicitly_unsupported():
    prepared = execute_messaging(operation="prepare", channel="sms", message="Hello")
    assert prepared["success"] is True
    assert prepared["status"] == "prepared"
    assert prepared["provider_contacted"] is False

    received = execute_messaging(operation="receive", channel="sms")
    assert received["success"] is False
    assert received["status"] == "unsupported"
    assert received["provider_contacted"] is False


def test_missing_credentials_never_contact_provider():
    with patch.dict(os.environ, {"AUTO_ENGINE_TWILIO_ACCOUNT_SID": "", "AUTO_ENGINE_TWILIO_AUTH_TOKEN": ""}):
        result = execute_messaging(operation="send", channel="sms",
                                   recipient="+447700900123", message="Hello")
    assert result["status"] == "provider_unconfigured"
    assert result["provider_contacted"] is False
    assert "test-auth-token" not in json.dumps(result)


def test_sms_send_uses_fixed_twilio_endpoint_and_basic_auth():
    with patch.dict(os.environ, credentials()):
        with patch("app.tools.implementations.messaging.http_api", return_value={
            "success": True, "status_code": 201,
            "body": json.dumps({"sid": "SM" + "b" * 32, "status": "queued"}),
        }) as mocked:
            result = execute_messaging(operation="send", channel="sms",
                                       recipient="+447700900123", message="Hello")
    assert result["success"] is True
    assert result["status"] == "accepted"
    args, kwargs = mocked.call_args
    assert args[0].startswith("https://api.twilio.com/2010-04-01/Accounts/")
    assert kwargs["method"] == "POST"
    assert kwargs["headers"]["Authorization"].startswith("Basic ")
    assert b"To=%2B447700900123" in kwargs["body"]


def test_whatsapp_sender_and_recipient_are_namespaced():
    with patch.dict(os.environ, credentials()):
        with patch("app.tools.implementations.messaging.http_api", return_value={
            "success": True, "status_code": 201,
            "body": json.dumps({"sid": "SM" + "c" * 32, "status": "queued"}),
        }) as mocked:
            result = execute_messaging(operation="send", channel="whatsapp",
                                       recipient="+447700900123", message="Hello")
    assert result["success"] is True
    fields = mocked.call_args.kwargs["body"].decode()
    assert "To=whatsapp%3A%2B447700900123" in fields
    assert "From=whatsapp%3A%2B14155550101" in fields


def test_invalid_input_never_contacts_provider():
    with patch("app.tools.implementations.messaging.http_api") as mocked:
        result = execute_messaging(operation="send", channel="sms",
                                   recipient="not-a-number", message="Hello")
    assert result["status"] == "invalid_input"
    mocked.assert_not_called()


def test_connection_verification_requires_active_account():
    with patch.dict(os.environ, credentials()):
        with patch("app.tools.implementations.messaging.http_api", return_value={
            "success": True, "status_code": 200,
            "body": json.dumps({"sid": "AC" + "a" * 32, "status": "active"}),
        }) as mocked:
            result = execute_messaging(operation="test_connection")
    assert result["success"] is True
    assert result["status"] == "verified"
    assert mocked.call_args.args[0].startswith("https://api.twilio.com/")


def test_provider_errors_are_not_success_and_secrets_are_not_returned():
    with patch.dict(os.environ, credentials()):
        with patch("app.tools.implementations.messaging.http_api", return_value={
            "success": False, "status_code": 401, "error": "Unauthorized",
        }):
            result = execute_messaging(operation="test_connection")
    assert result["success"] is False
    assert result["status"] == "provider_rejected"
    assert "test-auth-token" not in json.dumps(result)


def test_tool_requires_approval_and_readiness_after_connection_check():
    registry = ToolRegistry()
    tool = registry.register(ToolDefinition(
        name="messaging", description="Messaging", category="communication",
        capabilities=["messaging"], protected=True, requires_approval=True,
        metadata={"execution_status": "simulated", "production_ready": "false"},
    ))
    executor = ToolExecutor(registry=registry)
    with patch.dict(os.environ, credentials()):
        register_messaging_implementation(executor)
        denied = executor.execute("messaging", operation="test_connection")
        assert denied.success is False
        assert denied.requires_approval is True
        assert tool.metadata["production_ready"] == "false"
        with patch("app.tools.implementations.messaging.http_api") as send_mock:
            denied_send = executor.execute(
                "messaging", operation="send", channel="sms",
                recipient="+447700900123", message="Must be approved",
            )
        assert denied_send.success is False
        assert denied_send.requires_approval is True
        send_mock.assert_not_called()

        approval = ToolApproval(
            tool_name="messaging", status="approved",
            approved_by="integration-admin",
            reason="Verify Twilio account",
        )
        with patch("app.tools.implementations.messaging.http_api", return_value={
            "success": True, "status_code": 200,
            "body": json.dumps({"sid": "AC" + "a" * 32, "status": "active"}),
        }):
            verified = executor.execute("messaging", approval=approval,
                                         operation="test_connection")
    assert verified.success is True
    assert tool.metadata["execution_status"] == "provider_verified"
    assert tool.metadata["production_ready"] == "true"
