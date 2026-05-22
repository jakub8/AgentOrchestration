"""Webhook management guarded by central integration auth."""

from typing import Dict
from uuid import uuid4

from .auth import AuthManager


class WebhookManager:
    def __init__(self, auth: AuthManager):
        self._auth = auth
        self._webhooks: Dict[str, Dict] = {}

    def create_webhook(self, auth_header: str, *, workspace_id: str, target_url: str) -> Dict:
        principal = self._auth.authenticate_authorization_header(
            auth_header,
            required_scopes=("webhooks:write",),
            workspace_id=workspace_id,
            allowed_roles=("owner", "admin"),
        )
        webhook_id = str(uuid4())
        webhook = {
            "id": webhook_id,
            "workspace_id": workspace_id,
            "target_url": target_url,
            "created_by": principal.user_id,
        }
        self._webhooks[webhook_id] = webhook
        return dict(webhook)

    def count(self) -> int:
        return len(self._webhooks)
