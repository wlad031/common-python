import io
import json
import traceback
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.client import IncompleteRead
from unittest.mock import patch
from urllib.error import HTTPError

from common_python.http import HttpRequestError
from common_python.telegram import Telegram, TelegramError


class TelegramTest(unittest.TestCase):
    def test_sends_keyboard_and_entities(self):
        keyboard = [[{"text": "Read", "callback_data": "read:42"}]]
        entities = [{"type": "bold", "offset": 0, "length": 4}]
        with (
            patch(
                "common_python.telegram.request_json",
                return_value={
                    "ok": True,
                    "result": {"message_id": 4},
                },
            ) as request,
            patch("common_python.telegram.time.monotonic", return_value=100),
        ):
            result = Telegram("secret").send(123, "text", keyboard, entities=entities)
        self.assertEqual(result, {"message_id": 4})
        payload = request.call_args.kwargs["payload"]
        self.assertEqual(payload["text"], "text")
        self.assertEqual(payload["entities"], entities)
        self.assertEqual(payload["reply_markup"], {"inline_keyboard": keyboard})
        self.assertNotIn("parse_mode", payload)

    def test_photo_and_text_share_send_throttling(self):
        clock = [100.0]

        def sleep(seconds):
            clock[0] += seconds

        with (
            patch(
                "common_python.telegram.time.monotonic", side_effect=lambda: clock[0]
            ),
            patch("common_python.telegram.time.sleep", side_effect=sleep) as waited,
            patch(
                "common_python.telegram.request_json",
                return_value={"ok": True, "result": 1},
            ) as request,
        ):
            client = Telegram("secret")
            client.send(123, "text")
            client.send_photo(123, "https://example.test/photo.jpg")
        waited.assert_called_once_with(1.0)
        self.assertTrue(request.call_args.args[0].endswith("/sendPhoto"))
        self.assertEqual(request.call_args.kwargs["payload"], {
            "chat_id": 123, "photo": "https://example.test/photo.jpg"})

    def test_photo_caption_keyboard_and_entities(self):
        keyboard = [[{"text": "Read", "callback_data": "read:42"}]]
        entities = [{"type": "bold", "offset": 0, "length": 4}]
        with (
            patch("common_python.telegram.time.monotonic", return_value=100),
            patch(
                "common_python.telegram.request_json", return_value={"ok": True}
            ) as request,
        ):
            Telegram("secret").send_photo(
                123, "https://example.test/a.jpg", caption="text",
                keyboard=keyboard, entities=entities,
            )
        self.assertEqual(request.call_args.kwargs["payload"], {
            "chat_id": 123,
            "photo": "https://example.test/a.jpg",
            "caption": "text",
            "reply_markup": {"inline_keyboard": keyboard},
            "caption_entities": entities,
        })

    def test_retries_rate_limit_and_waits_for_retry_after(self):
        clock = [100.0]

        def sleep(seconds):
            clock[0] += seconds

        responses = [
            {"ok": False, "error_code": 429, "parameters": {"retry_after": 2}},
            {"ok": True, "result": True},
        ]
        with (
            patch(
                "common_python.telegram.time.monotonic", side_effect=lambda: clock[0]
            ),
            patch("common_python.telegram.time.sleep", side_effect=sleep) as waited,
            patch(
                "common_python.telegram.request_json", side_effect=responses
            ) as request,
        ):
            self.assertTrue(Telegram("secret").call("sendMessage", text="x"))
        self.assertEqual(request.call_count, 2)
        waited.assert_called_once_with(2.0)

    def test_http_failure_preserves_status_without_exposing_token(self):
        payload = json.dumps(
            {"ok": False, "error_code": 400, "description": "BUTTON_URL_INVALID"}
        ).encode()
        cause = HTTPError(
            "https://api.telegram.org/botsuper-secret/sendMessage",
            400,
            "invalid",
            {},
            io.BytesIO(payload),
        )

        def fail(*args, **kwargs):
            raise HttpRequestError("super-secret") from cause

        with (
            patch("common_python.telegram.request_json", side_effect=fail),
            self.assertRaises(TelegramError) as caught,
        ):
            Telegram("super-secret").call("sendMessage", text="x")
        self.assertEqual(caught.exception.code, 400)
        self.assertTrue(caught.exception.invalid_button_url)
        self.assertNotIn("super-secret", str(caught.exception))

    def test_truncated_error_body_closes_and_redacts_traceback(self):
        class Truncated(io.BytesIO):
            def read(self, *args, **kwargs):
                raise IncompleteRead(b"partial response")

        body = Truncated(b"")
        cause = HTTPError(
            "https://api.telegram.org/botsuper-secret/sendMessage",
            400,
            "invalid",
            {},
            body,
        )

        def fail(*args, **kwargs):
            raise HttpRequestError("super-secret") from cause

        with (
            patch("common_python.telegram.request_json", side_effect=fail),
            self.assertRaises(TelegramError) as caught,
        ):
            Telegram("super-secret").call("sendMessage", text="x")
        formatted = "".join(traceback.format_exception(caught.exception))
        self.assertNotIn("super-secret", formatted)
        self.assertEqual(caught.exception.code, 400)
        self.assertTrue(body.closed)

    def test_deep_json_error_body_does_not_expose_token(self):
        cause = HTTPError(
            "https://api.telegram.org/botsuper-secret/sendMessage",
            400,
            "invalid",
            {},
            io.BytesIO(b"[" * 4000 + b"]" * 4000),
        )

        def fail(*args, **kwargs):
            raise HttpRequestError("super-secret") from cause

        with (
            patch("common_python.telegram.request_json", side_effect=fail),
            self.assertRaises(TelegramError) as caught,
        ):
            Telegram("super-secret").call("sendMessage", text="x")
        self.assertNotIn(
            "super-secret", "".join(traceback.format_exception(caught.exception))
        )
        self.assertEqual(caught.exception.code, 400)

    def test_truncated_success_response_is_normalized_and_redacted(self):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                raise IncompleteRead(b"partial response")

        with (
            patch("common_python.http.urllib.request.urlopen", return_value=Response()),
            self.assertRaises(TelegramError) as caught,
        ):
            Telegram("super-secret").call("getUpdates")
        self.assertNotIn(
            "super-secret", "".join(traceback.format_exception(caught.exception))
        )

    def test_malformed_error_code_cannot_echo_token(self):
        response = {"ok": False, "error_code": "super-secret"}
        with (
            patch("common_python.telegram.request_json", return_value=response),
            self.assertRaises(TelegramError) as caught,
        ):
            Telegram("super-secret").call("getUpdates")
        self.assertNotIn("super-secret", str(caught.exception))
        self.assertIsNone(caught.exception.code)

    def test_http_status_is_used_when_json_omits_error_code(self):
        cause = HTTPError(
            "https://api.telegram.org/bottoken/sendMessage",
            400,
            "invalid",
            {},
            io.BytesIO(b'{"ok":false}'),
        )

        def fail(*args, **kwargs):
            raise HttpRequestError("token") from cause

        with (
            patch("common_python.telegram.request_json", side_effect=fail),
            self.assertRaises(TelegramError) as caught,
        ):
            Telegram("token").call("sendMessage", text="x")
        self.assertEqual(caught.exception.code, 400)

    def test_http_429_retry_after_header_is_respected(self):
        clock = [100.0]
        count = [0]

        def request(*args, **kwargs):
            count[0] += 1
            if count[0] == 1:
                cause = HTTPError(
                    "https://api.telegram.org/bottoken/sendMessage",
                    429,
                    "limited",
                    {"Retry-After": "2"},
                    io.BytesIO(b"{}"),
                )
                raise HttpRequestError("token") from cause
            return {"ok": True, "result": True}

        def sleep(seconds):
            clock[0] += seconds

        with (
            patch("common_python.telegram.request_json", side_effect=request),
            patch(
                "common_python.telegram.time.monotonic", side_effect=lambda: clock[0]
            ),
            patch("common_python.telegram.time.sleep", side_effect=sleep) as waited,
        ):
            self.assertTrue(Telegram("token").call("sendMessage", text="x"))
        self.assertEqual(count[0], 2)
        waited.assert_called_once_with(2.0)

    def test_http_429_takes_priority_and_honors_longer_header(self):
        clock = [100.0]
        count = [0]

        def request(*args, **kwargs):
            count[0] += 1
            if count[0] == 1:
                body = b'{"ok":false,"error_code":400,"parameters":{"retry_after":1}}'
                cause = HTTPError(
                    "https://api.telegram.org/bottoken/sendMessage",
                    429,
                    "limited",
                    {"Retry-After": "00000000003"},
                    io.BytesIO(body),
                )
                raise HttpRequestError("token") from cause
            return {"ok": True, "result": True}

        def sleep(seconds):
            clock[0] += seconds

        with (
            patch("common_python.telegram.request_json", side_effect=request),
            patch(
                "common_python.telegram.time.monotonic", side_effect=lambda: clock[0]
            ),
            patch("common_python.telegram.time.sleep", side_effect=sleep) as waited,
        ):
            self.assertTrue(Telegram("token").call("sendMessage", text="x"))
        waited.assert_called_once_with(3.0)

    def test_http_date_retry_after_is_parsed(self):
        from common_python.telegram import _retry_after_header

        header = format_datetime(
            datetime.now(timezone.utc) + timedelta(seconds=30), usegmt=True
        )
        self.assertGreaterEqual(_retry_after_header(header), 28)
        self.assertLessEqual(_retry_after_header(header), 30)

    def test_non_json_transport_error_does_not_expose_token(self):
        with (
            patch(
                "common_python.telegram.request_json",
                side_effect=HttpRequestError("super-secret"),
            ),
            self.assertRaises(TelegramError) as caught,
        ):
            Telegram("super-secret").call("getUpdates")
        self.assertNotIn("super-secret", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
