import pytest

from app.tools.implementations.authentication import execute_authentication


def test_authenticate_correct_token():
    result = execute_authentication(
        operation="authenticate",
        token="secret123",
        expected_token="secret123",
    )

    assert result["success"] is True
    assert result["authenticated"] is True
    assert result["status"] == "authenticated"
    assert result["credentials_returned"] is False
    assert result["provider_contacted"] is False


def test_authenticate_wrong_token():
    result = execute_authentication(
        operation="authenticate",
        token="wrong",
        expected_token="secret123",
    )

    assert result["success"] is False
    assert result["authenticated"] is False
    assert result["status"] == "rejected"


def test_authenticate_missing_token():
    result = execute_authentication(
        operation="authenticate",
        expected_token="secret123",
    )

    assert result["success"] is False
    assert result["authenticated"] is False


def test_authenticate_does_not_return_secrets():
    result = execute_authentication(
        operation="authenticate",
        token="secret123",
        expected_token="secret123",
    )

    assert "token" not in result
    assert "expected_token" not in result


def test_authorize_permission_present():
    result = execute_authentication(
        operation="authorize",
        role="admin",
        permission="deploy",
        permissions=["read", "deploy"],
    )

    assert result["success"] is True
    assert result["authorized"] is True
    assert result["status"] == "authorized"


def test_authorize_permission_missing():
    result = execute_authentication(
        operation="authorize",
        role="user",
        permission="deploy",
        permissions=["read"],
    )

    assert result["success"] is False
    assert result["authorized"] is False
    assert result["status"] == "forbidden"


def test_authorize_invalid_permissions():
    with pytest.raises(ValueError):
        execute_authentication(
            operation="authorize",
            role="user",
            permission="read",
            permissions="read",
        )


def test_unsupported_operation():
    with pytest.raises(ValueError):
        execute_authentication(operation="unknown")
