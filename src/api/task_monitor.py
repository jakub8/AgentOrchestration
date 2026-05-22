"""Task monitor long polling with fresh authorization checks."""

import asyncio
from typing import Any, Callable, Dict, Optional

from .auth import AuthManager, maybe_await


class TaskMonitor:
    def __init__(self, auth: AuthManager):
        self._auth = auth

    async def long_poll(
        self,
        auth_header: str,
        *,
        workspace_id: str,
        timeout: float = 0.0,
        on_wait_started: Optional[Callable[[], Any]] = None,
    ) -> Dict[str, Any]:
        principal = self._auth.authenticate_authorization_header(
            auth_header,
            required_scopes=("task_monitor:read",),
            workspace_id=workspace_id,
            allowed_roles=("owner", "admin", "viewer"),
        )

        if on_wait_started is not None:
            await maybe_await(on_wait_started())
        if timeout > 0:
            await asyncio.sleep(min(timeout, 0.1))

        principal = self._auth.authenticate_authorization_header(
            auth_header,
            required_scopes=("task_monitor:read",),
            workspace_id=workspace_id,
            allowed_roles=("owner", "admin", "viewer"),
        )
        return {
            "events": [],
            "workspace_id": workspace_id,
            "principal_id": principal.user_id,
        }
