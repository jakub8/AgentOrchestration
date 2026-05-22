import asyncio

import pytest

from src.api.auth import AuthError, AuthManager
from src.api.task_monitor import TaskMonitor


def test_task_monitor_long_poll_revalidates_revoked_api_key_before_returning():
    auth = AuthManager()
    auth.register_api_key(
        "live-token",
        "user-1",
        scopes={"task_monitor:read"},
        workspace_roles={"acme": "viewer"},
    )
    monitor = TaskMonitor(auth)

    def revoke_during_wait():
        auth.revoke_api_key("live-token")

    with pytest.raises(AuthError) as exc:
        asyncio.run(
            monitor.long_poll(
                "Bearer live-token",
                workspace_id="acme",
                on_wait_started=revoke_during_wait,
            )
        )

    assert exc.value.status_code == 401
    assert exc.value.reason == "revoked bearer token"


def test_task_monitor_rejects_anonymous_revoked_disabled_expired_and_unscoped_tokens():
    now = 1000.0
    auth = AuthManager(now=lambda: now)
    auth.register_api_key(
        "revoked",
        "user-revoked",
        scopes={"task_monitor:read"},
        workspace_roles={"acme": "viewer"},
        revoked=True,
    )
    auth.register_api_key(
        "disabled",
        "user-disabled",
        scopes={"task_monitor:read"},
        workspace_roles={"acme": "viewer"},
        disabled=True,
    )
    auth.register_api_key(
        "expired",
        "user-expired",
        scopes={"task_monitor:read"},
        workspace_roles={"acme": "viewer"},
        expires_at=now,
    )
    auth.register_api_key(
        "unscoped",
        "user-unscoped",
        scopes={"agents:read"},
        workspace_roles={"acme": "viewer"},
    )
    monitor = TaskMonitor(auth)

    cases = [
        ("", 401, "missing bearer token"),
        ("Bearer revoked", 401, "revoked bearer token"),
        ("Bearer disabled", 403, "disabled principal"),
        ("Bearer expired", 401, "expired bearer token"),
        ("Bearer unscoped", 403, "insufficient token scope"),
    ]

    for auth_header, status_code, reason in cases:
        with pytest.raises(AuthError) as exc:
            asyncio.run(monitor.long_poll(auth_header, workspace_id="acme"))
        assert exc.value.status_code == status_code
        assert exc.value.reason == reason


def test_task_monitor_allows_authorized_workspace_role():
    auth = AuthManager()
    auth.register_api_key(
        "authorized",
        "user-2",
        scopes={"task_monitor:read"},
        workspace_roles={"acme": "admin"},
    )
    monitor = TaskMonitor(auth)

    result = asyncio.run(monitor.long_poll("Bearer authorized", workspace_id="acme"))

    assert result == {
        "events": [],
        "workspace_id": "acme",
        "principal_id": "user-2",
    }
