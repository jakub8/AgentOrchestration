"""Central authentication and authorization checks for API clients."""

import inspect
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, Optional, Set

from starlette.requests import Request


@dataclass(frozen=True)
class Principal:
    token: str
    user_id: str
    scopes: frozenset
    workspace_roles: Dict[str, str]


class AuthError(Exception):
    def __init__(self, status_code: int, reason: str):
        super().__init__(reason)
        self.status_code = status_code
        self.reason = reason


class AuthManager:
    def __init__(self, now: Callable[[], float] = time.time):
        self._now = now
        self._api_keys: Dict[str, Dict[str, Any]] = {}

    def register_api_key(
        self,
        token: str,
        user_id: str,
        scopes: Optional[Iterable[str]] = None,
        workspace_roles: Optional[Dict[str, str]] = None,
        *,
        disabled: bool = False,
        revoked: bool = False,
        expires_at: Optional[float] = None,
    ) -> None:
        if not token:
            raise ValueError("token is required")
        self._api_keys[token] = {
            "user_id": user_id,
            "scopes": set(scopes or ()),
            "workspace_roles": dict(workspace_roles or {}),
            "disabled": disabled,
            "revoked": revoked,
            "expires_at": expires_at,
        }

    def revoke_api_key(self, token: str) -> None:
        if token in self._api_keys:
            self._api_keys[token]["revoked"] = True

    def disable_user(self, user_id: str) -> None:
        for record in self._api_keys.values():
            if record["user_id"] == user_id:
                record["disabled"] = True

    def authenticate_request(
        self,
        request: Request,
        *,
        required_scopes: Iterable[str] = (),
        workspace_id: Optional[str] = None,
        allowed_roles: Iterable[str] = (),
    ) -> Principal:
        auth_header = request.headers.get("Authorization", "")
        return self.authenticate_authorization_header(
            auth_header,
            required_scopes=required_scopes,
            workspace_id=workspace_id,
            allowed_roles=allowed_roles,
        )

    def authenticate_authorization_header(
        self,
        auth_header: str,
        *,
        required_scopes: Iterable[str] = (),
        workspace_id: Optional[str] = None,
        allowed_roles: Iterable[str] = (),
    ) -> Principal:
        if not auth_header.startswith("Bearer "):
            raise AuthError(401, "missing bearer token")
        return self.authenticate_token(
            auth_header.removeprefix("Bearer ").strip(),
            required_scopes=required_scopes,
            workspace_id=workspace_id,
            allowed_roles=allowed_roles,
        )

    def authenticate_token(
        self,
        token: str,
        *,
        required_scopes: Iterable[str] = (),
        workspace_id: Optional[str] = None,
        allowed_roles: Iterable[str] = (),
    ) -> Principal:
        record = self._api_keys.get(token)
        if not record:
            raise AuthError(401, "invalid bearer token")
        if record["revoked"]:
            raise AuthError(401, "revoked bearer token")
        if record["disabled"]:
            raise AuthError(403, "disabled principal")
        if record["expires_at"] is not None and record["expires_at"] <= self._now():
            raise AuthError(401, "expired bearer token")

        scopes: Set[str] = set(record["scopes"])
        missing_scopes = set(required_scopes) - scopes
        if missing_scopes:
            raise AuthError(403, "insufficient token scope")

        workspace_roles = dict(record["workspace_roles"])
        if workspace_id is not None:
            role = workspace_roles.get(workspace_id)
            if role is None:
                raise AuthError(403, "missing workspace role")
            allowed = set(allowed_roles)
            if allowed and role not in allowed:
                raise AuthError(403, "insufficient workspace role")

        return Principal(
            token=token,
            user_id=record["user_id"],
            scopes=frozenset(scopes),
            workspace_roles=workspace_roles,
        )


async def maybe_await(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


auth_manager = AuthManager()
