"""Telegram Bot API transport; errors never include the bot-token URL."""

import json
import math
import time
from contextlib import closing, suppress
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError

from .http import HttpRequestError, request_json


class TelegramError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        code: int | None = None,
        description: str = "",
        retry_after: int = 0,
    ):
        super().__init__(message)
        self.code = code
        self.description = description
        self.retry_after = retry_after

    @property
    def invalid_button_url(self) -> bool:
        text = self.description.casefold()
        return self.code == 400 and any(
            phrase in text
            for phrase in (
                "button_url_invalid",
                "can't parse url",
                "wrong http url",
                "invalid url",
            )
        )


def _retry_after_header(value: Any) -> int:
    if not isinstance(value, str):
        return 0
    value = value.strip()
    if value.isascii() and value.isdigit():
        # A huge value still means "do not retry soon" without integer overflow.
        digits = value.lstrip("0") or "0"
        return min(int(digits), 2_147_483_647) if len(digits) <= 10 else 2_147_483_647
    try:
        when = parsedate_to_datetime(value)
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        delay = math.ceil((when - datetime.now(timezone.utc)).total_seconds())
        return min(max(delay, 0), 2_147_483_647)
    except (TypeError, ValueError, OverflowError):
        return 0


class Telegram:
    """Small synchronous Bot API client with conservative rate-limit handling."""

    def __init__(self, token: str):
        self._url = f"https://api.telegram.org/bot{token}/"
        self._rate_limit_until = 0.0
        self._last_send = 0.0

    @staticmethod
    def _error(
        response: Any,
        method: str,
        *,
        http_code: int | None = None,
        header_retry_after: int = 0,
    ) -> TelegramError:
        if not isinstance(response, dict):
            if http_code is None:
                return TelegramError(f"Telegram {method} returned an invalid response")
            return TelegramError(
                f"Telegram {method} transport failed (HTTP {http_code})",
                code=http_code,
                retry_after=header_retry_after,
            )
        raw_code = response.get("error_code")
        # The HTTP status determines whether a request was definitively
        # rejected; never downgrade an HTTP 429 or 500 using a JSON body.
        code = (
            http_code
            if http_code is not None
            else raw_code
            if type(raw_code) is int
            else None
        )
        description = response.get("description")
        parameters = response.get("parameters")
        retry_after = (
            parameters.get("retry_after", 0) if isinstance(parameters, dict) else 0
        )
        if type(retry_after) is not int or retry_after <= 0:
            retry_after = 0
        retry_after = max(retry_after, header_retry_after)
        return TelegramError(
            f"Telegram {method} failed (API code {code})",
            code=code,
            description=description if isinstance(description, str) else "",
            retry_after=min(retry_after, 2_147_483_647),
        )

    def call(self, method: str, **payload: Any) -> Any:
        for attempt in range(3):
            remaining = self._rate_limit_until - time.monotonic()
            if remaining > 60:
                raise TelegramError(
                    "Telegram rate limit is still active",
                    code=429,
                    retry_after=int(remaining) + 1,
                )
            if remaining > 0:
                time.sleep(remaining)
            http_code = None
            header_retry_after = 0
            try:
                response = request_json(
                    self._url + method, method="POST", payload=payload, timeout=40
                )
            except HttpRequestError as exc:
                response = None
                cause = exc.__cause__
                if not isinstance(cause, HTTPError):
                    raise TelegramError(f"Telegram {method} transport failed") from None
                http_code = cause.code if type(cause.code) is int else None
                if cause.headers is not None:
                    header_retry_after = _retry_after_header(
                        cause.headers.get("Retry-After")
                    )
                # Close error bodies and never expose token-bearing HTTP errors,
                # including truncated bodies and decode failures.
                with (
                    suppress(ValueError, OSError, HTTPException, RecursionError),
                    closing(cause),
                ):
                    response = json.loads(cause.read().decode("utf-8"))
            if http_code is None and isinstance(response, dict) and response.get("ok"):
                return response.get("result")
            error = self._error(
                response,
                method,
                http_code=http_code,
                header_retry_after=header_retry_after,
            )
            if error.code == 429 and error.retry_after:
                self._rate_limit_until = time.monotonic() + error.retry_after
                if attempt < 2:
                    continue
            raise error from None
        raise TelegramError(f"Telegram {method} failed")

    def send(
        self,
        chat_id: int,
        text: str,
        keyboard: list[list[dict]] | None = None,
        *,
        entities: list[dict] | None = None,
    ) -> Any:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": True,
        }
        if keyboard:
            payload["reply_markup"] = {"inline_keyboard": keyboard}
        if entities:
            payload["entities"] = entities
        return self._send_message("sendMessage", payload)

    def send_photo(
        self,
        chat_id: int,
        photo: str,
        *,
        caption: str | None = None,
        keyboard: list[list[dict]] | None = None,
        entities: list[dict] | None = None,
    ) -> Any:
        """Send a photo by file ID or URL, optionally with a caption and keyboard."""
        payload: dict[str, Any] = {"chat_id": chat_id, "photo": photo}
        if caption is not None:
            payload["caption"] = caption
        if keyboard:
            payload["reply_markup"] = {"inline_keyboard": keyboard}
        if entities:
            payload["caption_entities"] = entities
        return self._send_message("sendPhoto", payload)

    def _send_message(self, method: str, payload: dict[str, Any]) -> Any:
        # Telegram recommends no more than one message per second in one chat.
        delay = self._last_send + 1.0 - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        result = self.call(method, **payload)
        self._last_send = time.monotonic()
        return result

    def answer(self, callback_id: str, text: str = "") -> None:
        self.call("answerCallbackQuery", callback_query_id=callback_id, text=text)
