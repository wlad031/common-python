import unittest
from unittest.mock import patch

from common_python.ttrss import TTRSSClient, TTRSSError


class TTRSSClientTest(unittest.TestCase):
    def test_login_and_operation(self):
        replies = [
            {"status": 0, "content": {"session_id": "session"}},
            {"status": 0, "content": {"value": 4}},
        ]
        with patch("common_python.ttrss.request_json", side_effect=replies) as request:
            client = TTRSSClient("https://rss.example/", "user", "secret")
            self.assertEqual(client.call("getSomething", item=42), {"value": 4})
        self.assertEqual(request.call_args_list[0].args, ("https://rss.example/api/",))
        self.assertEqual(
            request.call_args_list[0].kwargs["payload"],
            {
                "op": "login",
                "user": "user",
                "password": "secret",
            },
        )
        self.assertEqual(
            request.call_args_list[1].kwargs["payload"],
            {
                "op": "getSomething",
                "sid": "session",
                "item": 42,
            },
        )

    def test_expired_session_is_renewed_once(self):
        replies = [
            {"status": 0, "content": {"session_id": "old"}},
            {"status": 1, "content": {"error": "NOT_LOGGED_IN"}},
            {"status": 0, "content": {"session_id": "new"}},
            {"status": 0, "content": [1, 2]},
        ]
        with patch("common_python.ttrss.request_json", side_effect=replies) as request:
            client = TTRSSClient("https://rss.example", "user", "secret")
            self.assertEqual(client.call("getItems"), [1, 2])
        self.assertEqual(request.call_count, 4)
        self.assertEqual(request.call_args_list[-1].kwargs["payload"]["sid"], "new")

    def test_call_does_not_allow_overriding_session_or_operation(self):
        client = TTRSSClient("https://rss.example", "user", "secret")
        with patch("common_python.ttrss.request_json") as request:
            for params in ({"sid": "stale"}, {"op": "other"}):
                with self.subTest(params=params), self.assertRaises(ValueError):
                    client.call("getItems", **params)
        request.assert_not_called()

    def test_second_expiry_clears_session_for_next_call(self):
        login = {"status": 0, "content": {"session_id": "expired"}}
        expired = {"status": 1, "content": {"error": "NOT_LOGGED_IN"}}
        replies = [
            login,
            expired,
            login,
            expired,
            {"status": 0, "content": {"session_id": "fresh"}},
            {"status": 0, "content": "ok"},
        ]
        client = TTRSSClient("https://rss.example", "user", "secret")
        with patch("common_python.ttrss.request_json", side_effect=replies) as request:
            with self.assertRaises(TTRSSError):
                client.call("getItems")
            self.assertIsNone(client.sid)
            self.assertEqual(client.call("getItems"), "ok")
        self.assertEqual(request.call_args_list[-1].kwargs["payload"]["sid"], "fresh")

    def test_repeated_expiry_and_invalid_envelopes_fail(self):
        login = {"status": 0, "content": {"session_id": "session"}}
        expired = {"status": 1, "content": {"error": "NOT_LOGGED_IN"}}
        for responses in (
            [login, expired, login, expired],
            [login, None],
            [{"status": 0, "content": {}}],
            [{"status": 1, "content": {"error": "BAD_LOGIN"}}],
        ):
            with (
                self.subTest(responses=responses),
                patch("common_python.ttrss.request_json", side_effect=responses),
                self.assertRaises(TTRSSError),
            ):
                TTRSSClient("https://rss.example", "user", "secret").call("getItems")


if __name__ == "__main__":
    unittest.main()
