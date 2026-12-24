"""HTTP client for Notifer API."""
import json
from datetime import datetime, timezone
from typing import Any, Optional

import requests

from .config import Config


def parse_timestamp(value: str) -> datetime:
    """Parse an ISO timestamp. Without a time zone it is UTC, like in the API."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


class NotiferClient:
    """HTTP client for Notifer API."""

    def __init__(self, config: Optional[Config] = None):
        """Initialize client with configuration."""
        self.config = config or Config.load()
        self.session = requests.Session()
        self._setup_auth()

    def _setup_auth(self):
        """Setup authentication headers."""
        if self.config.api_key:
            self.session.headers["X-API-Key"] = self.config.api_key

    def publish(
        self,
        topic: str,
        message: str,
        title: Optional[str] = None,
        priority: int = 3,
        tags: Optional[list[str]] = None,
        topic_token: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Publish a message to a topic.

        Args:
            topic: Topic name
            message: Message content
            title: Optional message title
            priority: Priority (1-5, default: 3)
            tags: Optional list of tags
            topic_token: Optional topic access token for private topics

        Returns:
            Published message data

        Raises:
            requests.HTTPError: On API error
        """
        url = f"{self.config.server}/{topic}"
        payload = {
            "message": message,
            "priority": priority,
        }
        if title:
            payload["title"] = title
        if tags:
            payload["tags"] = tags

        headers = {}
        if topic_token:
            headers["X-Topic-Token"] = topic_token

        response = self.session.post(url, json=payload, headers=headers)
        response.raise_for_status()
        return response.json()

    def subscribe(self, topic: str, since: Optional[str] = None, topic_token: Optional[str] = None):
        """
        Subscribe to a topic via SSE.

        Args:
            topic: Topic name
            since: Optional ISO timestamp; older messages are skipped
            topic_token: Optional topic access token for private topics

        Yields:
            Messages as they arrive
        """
        url = f"{self.config.server}/{topic}/sse"
        params = {}
        # The API has no time filter for streams, so older messages are skipped here
        since_time = parse_timestamp(since) if since else None
        if topic_token:
            params["token"] = topic_token

        response = self.session.get(url, params=params, stream=True)
        response.raise_for_status()

        response.encoding = "utf-8"

        # The stream also has "ready" and "ping" events, which are not messages
        event = "message"
        for line in response.iter_lines(decode_unicode=True):
            if not line:
                event = "message"
            elif line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = line[5:].strip()
                if event == "error":
                    raise RuntimeError(data or "The server closed the stream")
                if event != "message" or not data:
                    continue
                try:
                    message = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if since_time and parse_timestamp(message["timestamp"]) < since_time:
                    continue
                yield message

    # API Keys
    def list_api_keys(self) -> list[dict[str, Any]]:
        """List all API keys."""
        url = f"{self.config.server}/api/keys"
        response = self.session.get(url)
        response.raise_for_status()
        return response.json()["keys"]

    def create_api_key(
        self,
        name: str,
        description: Optional[str] = None,
        scopes: Optional[list[str]] = None,
        expires_at: Optional[str] = None,
    ) -> dict[str, Any]:
        """Create a new API key."""
        url = f"{self.config.server}/api/keys"
        payload = {"name": name}
        if description:
            payload["description"] = description
        if scopes:
            payload["scopes"] = scopes
        if expires_at:
            payload["expires_at"] = expires_at

        response = self.session.post(url, json=payload)
        response.raise_for_status()
        return response.json()

    def revoke_api_key(self, key_id: str) -> dict[str, Any]:
        """Revoke an API key."""
        url = f"{self.config.server}/api/keys/{key_id}/revoke"
        response = self.session.post(url)
        response.raise_for_status()
        return response.json()

    def delete_api_key(self, key_id: str):
        """Delete an API key."""
        url = f"{self.config.server}/api/keys/{key_id}"
        response = self.session.delete(url)
        response.raise_for_status()

    # Topics
    def list_topics(self, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        """List all topics."""
        url = f"{self.config.server}/api/topics"
        params = {"limit": limit, "offset": offset}
        response = self.session.get(url, params=params)
        response.raise_for_status()
        return response.json()

    def my_topics(self, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        """List user's topics."""
        url = f"{self.config.server}/api/topics/my"
        params = {"limit": limit, "offset": offset}
        response = self.session.get(url, params=params)
        response.raise_for_status()
        return response.json()

    def get_topic(self, name: str) -> dict[str, Any]:
        """Get topic details."""
        url = f"{self.config.server}/api/topics/{name}"
        response = self.session.get(url)
        response.raise_for_status()
        return response.json()

    def create_topic(
        self,
        name: str,
        description: Optional[str] = None,
        is_private: bool = False,
        is_discoverable: bool = True,
    ) -> dict[str, Any]:
        """Create a new topic."""
        url = f"{self.config.server}/api/topics"
        payload = {
            "name": name,
            "access_level": "private" if is_private else "public",
            "is_discoverable": is_discoverable,
        }
        if description:
            payload["description"] = description

        response = self.session.post(url, json=payload)
        response.raise_for_status()
        return response.json()

    def delete_topic(self, topic_id: str):
        """Delete a topic."""
        url = f"{self.config.server}/api/topics/{topic_id}"
        response = self.session.delete(url)
        response.raise_for_status()
