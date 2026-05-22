import pytest

from src.api.auth import AuthError, AuthManager
from src.api.webhooks import WebhookManager


def test_disabled_user_cannot_create_webhook():
    auth = AuthManager()
    auth.register_api_key(
        "disabled-token",
        "user-disabled",
        scopes={"webhooks:write"},
        workspace_roles={"acme": "admin"},
        disabled=True,
    )
    manager = WebhookManager(auth)

    with pytest.raises(AuthError) as exc:
        manager.create_webhook("Bearer disabled-token", workspace_id="acme", target_url="https://example.test/hook")

    assert exc.value.status_code == 403
    assert exc.value.reason == "disabled principal"
    assert manager.count() == 0


def test_webhook_management_denies_stale_anonymous_and_insufficient_principals():
    now = 1000.0
    auth = AuthManager(now=lambda: now)
    auth.register_api_key(
        "revoked",
        "user-revoked",
        scopes={"webhooks:write"},
        workspace_roles={"acme": "admin"},
        revoked=True,
    )
    auth.register_api_key(
        "expired",
        "user-expired",
        scopes={"webhooks:write"},
        workspace_roles={"acme": "admin"},
        expires_at=now,
    )
    auth.register_api_key(
        "unscoped",
        "user-unscoped",
        scopes={"agents:read"},
        workspace_roles={"acme": "admin"},
    )
    auth.register_api_key(
        "viewer",
        "user-viewer",
        scopes={"webhooks:write"},
        workspace_roles={"acme": "viewer"},
    )
    manager = WebhookManager(auth)

    cases = [
        ("", 401, "missing bearer token"),
        ("Bearer revoked", 401, "revoked bearer token"),
        ("Bearer expired", 401, "expired bearer token"),
        ("Bearer unscoped", 403, "insufficient token scope"),
        ("Bearer viewer", 403, "insufficient workspace role"),
    ]

    for auth_header, status_code, reason in cases:
        with pytest.raises(AuthError) as exc:
            manager.create_webhook(auth_header, workspace_id="acme", target_url="https://example.test/hook")
        assert exc.value.status_code == status_code
        assert exc.value.reason == reason

    assert manager.count() == 0


def test_authorized_admin_can_create_webhook():
    auth = AuthManager()
    auth.register_api_key(
        "admin-token",
        "user-admin",
        scopes={"webhooks:write"},
        workspace_roles={"acme": "admin"},
    )
    manager = WebhookManager(auth)

    webhook = manager.create_webhook(
        "Bearer admin-token",
        workspace_id="acme",
        target_url="https://example.test/hook",
    )

    assert webhook["workspace_id"] == "acme"
    assert webhook["target_url"] == "https://example.test/hook"
    assert webhook["created_by"] == "user-admin"
    assert manager.count() == 1
