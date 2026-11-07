import hashlib
import hmac

from app.tools.implementations.webhook import execute_webhook


def test_webhook_accepts_valid_payload():
    result = execute_webhook(
        payload={"event": "created", "id": 123},
        event_type="created",
    )

    assert result["success"] is True
    assert result["status"] == "accepted"
    assert result["payload"]["id"] == 123


def test_webhook_rejects_non_dict_payload():
    result = execute_webhook(payload=["invalid"])

    assert result["success"] is False
    assert result["status"] == "failed"


def test_webhook_validates_token():
    result = execute_webhook(
        payload={"event": "created"},
        headers={"X-Webhook-Token": "secret-token"},
        expected_token="secret-token",
    )

    assert result["success"] is True


def test_webhook_rejects_invalid_token():
    result = execute_webhook(
        payload={"event": "created"},
        headers={"X-Webhook-Token": "wrong-token"},
        expected_token="secret-token",
    )

    assert result["success"] is False
    assert result["status"] == "rejected"


def test_webhook_validates_hmac_signature():
    raw_body = b'{"event":"created"}'
    secret = "webhook-secret"

    signature = hmac.new(
        secret.encode(),
        raw_body,
        hashlib.sha256,
    ).hexdigest()

    result = execute_webhook(
        payload={"event": "created"},
        raw_body=raw_body,
        secret=secret,
        headers={"X-Webhook-Signature": f"sha256={signature}"},
    )

    assert result["success"] is True


def test_webhook_rejects_invalid_hmac_signature():
    result = execute_webhook(
        payload={"event": "created"},
        raw_body=b'{"event":"created"}',
        secret="webhook-secret",
        headers={"X-Webhook-Signature": "sha256=invalid"},
    )

    assert result["success"] is False
    assert result["status"] == "rejected"
