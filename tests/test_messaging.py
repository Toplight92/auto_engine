import pytest

from app.tools.implementations.messaging import execute_messaging


def test_messaging_send_is_simulated():
    result = execute_messaging(
        operation="send",
        channel="telegram",
        recipient="test-user",
        message="Hello",
    )

    assert result["success"] is True
    assert result["status"] == "simulated"
    assert result["provider_contacted"] is False


def test_messaging_receive_is_supported():
    result = execute_messaging(
        operation="receive",
        channel="telegram",
    )

    assert result["success"] is True
    assert result["operation"] == "receive"


def test_messaging_prepare_requires_message():
    result = execute_messaging(
        operation="prepare",
        channel="telegram",
    )

    assert result["success"] is False
    assert result["status"] == "failed"


def test_messaging_send_requires_recipient():
    result = execute_messaging(
        operation="send",
        channel="telegram",
        message="Hello",
    )

    assert result["success"] is False
    assert result["status"] == "failed"


def test_messaging_rejects_unknown_operation():
    with pytest.raises(ValueError):
        execute_messaging(operation="delete")
