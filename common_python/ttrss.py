"""Tiny Tiny RSS JSON API authentication and request transport."""

import re
from collections.abc import Iterator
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

    @staticmethod
    def _checked_id(value: Any, label: str) -> int:
        if type(value) is int:
            return value
        if isinstance(value, str) and re.fullmatch(r"[+-]?[0-9]+", value):
            try:
                return int(value)
            except ValueError as exc:
                raise TTRSSError(f"Invalid {label} ID") from exc
        raise TTRSSError(f"Invalid {label} ID")

    @staticmethod
    def _checked_page(content: Any, label: str) -> list[dict[str, Any]]:
        if not isinstance(content, list):
            raise TTRSSError(f"Invalid {label} list")
        for row in content:
            if not isinstance(row, dict) or "id" not in row:
                raise TTRSSError(f"Invalid {label} row")
            TTRSSClient._checked_id(row["id"], label)
        return content

    def get_feeds_page(
        self, category_id: int, *, limit: int = 50, offset: int = 0, **params: Any
    ) -> list[dict[str, Any]]:
        """Fetch one feed page for any TT-RSS category or special category."""
        content = self.call(
            "getFeeds", cat_id=category_id, limit=limit, offset=offset, **params
        )
        return self._checked_page(content, "feed")

    def iter_feeds(
        self, category_id: int, *, limit: int = 50, offset: int = 0, **params: Any
    ) -> Iterator[dict[str, Any]]:
        """Iterate distinct feeds, detecting servers that stop advancing pages."""
        if type(limit) is not int or limit < 1:
            raise ValueError("limit must be a positive integer")
        if type(offset) is not int or offset < 0:
            raise ValueError("offset must be a nonnegative integer")
        seen: set[int] = set()
        stagnant_pages = 0
        while True:
            page = self.get_feeds_page(
                category_id, limit=limit, offset=offset, **params
            )
            before = len(seen)
            for feed in page:
                feed_id = int(feed["id"])
                if feed_id not in seen:
                    seen.add(feed_id)
                    yield feed
            if len(page) < limit:
                return
            stagnant_pages = stagnant_pages + 1 if len(seen) == before else 0
            if stagnant_pages >= 3:
                raise TTRSSError("Feed pagination is not making progress")
            offset += len(page)

    def get_headlines_page(
        self, feed_id: int, *, limit: int = 50, skip: int = 0, **params: Any
    ) -> list[dict[str, Any]]:
        """Fetch one headline page; callers choose ordering and view options."""
        content = self.call(
            "getHeadlines", feed_id=feed_id, limit=limit, skip=skip, **params
        )
        return self._checked_page(content, "headline")

    def get_article(self, article_id: int) -> dict[str, Any]:
        """Fetch the article content returned by TT-RSS, not its publisher."""
        content = self.call("getArticle", article_id=article_id)
        if isinstance(content, list):
            if not content:
                raise TTRSSError("Article is no longer available")
            content = content[0]
        if isinstance(content, dict) and "id" in content:
            self._checked_id(content["id"], "article")
            return content
        raise TTRSSError("Invalid article response")

    def mark_read(self, article_id: int) -> None:
        """Set an article's unread flag to false in TT-RSS."""
        result = self.call(
            "updateArticle", article_ids=str(article_id), field=2, mode=0
        )
        if not isinstance(result, dict) or result.get("status") != "OK":
            raise TTRSSError("Invalid mark-read response")
