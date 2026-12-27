"""Tiny Tiny RSS JSON API authentication and request transport."""

from typing import Any

from .http import request_json


class TTRSSError(RuntimeError):
    """The TT-RSS API rejected a request or returned an invalid response."""


class TTRSSClient:
    """Synchronous API client that renews an expired TT-RSS session once."""

    def __init__(self, base_url: str, username: str, password: str):
        self.url = base_url.rstrip("/") + "/api/"
        self.username = username
        self.password = password
        self.sid: str | None = None

    def _login(self) -> None:
        result = request_json(
            self.url,
            method="POST",
            payload={
                "op": "login",
                "user": self.username,
                "password": self.password,
            },
            timeout=30,
        )
        if not isinstance(result, dict) or result.get("status") != 0:
            raise TTRSSError("TT-RSS login failed or returned an invalid response")
        content = result.get("content")
        if not isinstance(content, dict) or not isinstance(
            content.get("session_id"), str
        ):
            raise TTRSSError("TT-RSS login returned an invalid session")
        self.sid = content["session_id"]

    def call(self, operation: str, **params: Any) -> Any:
        """Run an API operation, reauthenticating once on NOT_LOGGED_IN."""
        if "sid" in params or "op" in params:
            raise ValueError("sid and op are managed by the TT-RSS client")
        for attempt in range(2):
            if self.sid is None:
                self._login()
            result = request_json(
                self.url,
                method="POST",
                payload={
                    "op": operation,
                    "sid": self.sid,
                    **params,
                },
                timeout=30,
            )
            if not isinstance(result, dict):
                raise TTRSSError("TT-RSS returned an invalid response envelope")
            if result.get("status") == 0:
                return result.get("content")
            content = result.get("content") or {}
            if isinstance(content, dict) and content.get("error") == "NOT_LOGGED_IN":
                self.sid = None
                if attempt == 0:
                    continue
            raise TTRSSError(f"TT-RSS {operation} failed: {content}")
        raise TTRSSError("TT-RSS session renewal failed")
