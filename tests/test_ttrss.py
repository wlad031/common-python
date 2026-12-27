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

    def test_page_methods_forward_requested_api_options(self):
        client = TTRSSClient("https://rss.example", "user", "secret")
        with patch.object(client, "call", return_value=[{"id": 9}]) as call:
            self.assertEqual(
                client.get_feeds_page(-3, limit=7, offset=14, unread_only=True),
                [{"id": 9}],
            )
            call.assert_called_with(
                "getFeeds", cat_id=-3, limit=7, offset=14, unread_only=True
            )
            self.assertEqual(
                client.get_headlines_page(
                    9, limit=7, skip=14, view_mode="unread", order_by="title"
                ),
                [{"id": 9}],
            )
            call.assert_called_with(
                "getHeadlines",
                feed_id=9,
                limit=7,
                skip=14,
                view_mode="unread",
                order_by="title",
            )

    def test_iter_feeds_deduplicates_without_filtering_special_ids(self):
        client = TTRSSClient("https://rss.example", "user", "secret")
        pages = [[{"id": -1}, {"id": "2"}], [{"id": 2}, {"id": 3}], [{"id": 4}]]
        with patch.object(client, "call", side_effect=pages) as call:
            result = list(client.iter_feeds(12, limit=2, offset=3, unread_only=True))
        self.assertEqual([x["id"] for x in result], [-1, "2", 3, 4])
        self.assertEqual([x.kwargs["offset"] for x in call.call_args_list], [3, 5, 7])
        self.assertTrue(all(x.kwargs["unread_only"] for x in call.call_args_list))

    def test_iter_feeds_advances_by_returned_page_size(self):
        client = TTRSSClient("https://rss.example", "user", "secret")
        pages = [[{"id": 1}, {"id": 2}, {"id": 3}], [{"id": 3}]]
        with patch.object(client, "call", side_effect=pages) as call:
            self.assertEqual(len(list(client.iter_feeds(0, limit=2))), 3)
        self.assertEqual([x.kwargs["offset"] for x in call.call_args_list], [0, 3])

    def test_iter_feeds_rejects_stagnant_pages_and_invalid_pagination(self):
        client = TTRSSClient("https://rss.example", "user", "secret")
        with patch.object(client, "call", return_value=[{"id": 1}, {"id": 2}]) as call:
            with self.assertRaisesRegex(TTRSSError, "not making progress"):
                list(client.iter_feeds(0, limit=2))
            self.assertEqual(call.call_count, 4)
        for params in ({"limit": 0}, {"limit": True}, {"offset": -1}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                list(client.iter_feeds(0, **params))

    def test_page_methods_reject_malformed_rows_and_envelopes(self):
        client = TTRSSClient("https://rss.example", "user", "secret")
        for content in (
            None,
            {},
            [None],
            [{}],
            [{"id": float("inf")}],
            [{"id": True}],
            [{"id": 1.5}],
            [{"id": "1.5"}],
        ):
            for method in (client.get_feeds_page, client.get_headlines_page):
                with (
                    self.subTest(content=content, method=method.__name__),
                    patch.object(client, "call", return_value=content),
                    self.assertRaises(TTRSSError),
                ):
                    method(1)

    def test_get_article_accepts_dict_or_list_and_rejects_invalid(self):
        client = TTRSSClient("https://rss.example", "user", "secret")
        article = {"id": 3, "content": "body"}
        for content in (article, [article]):
            with (
                self.subTest(content=content),
                patch.object(client, "call", return_value=content) as call,
            ):
                self.assertEqual(client.get_article(3), article)
                call.assert_called_once_with("getArticle", article_id=3)
        for content in ([], {}, None, [None], {"id": True}, {"id": 1.5}):
            with (
                self.subTest(content=content),
                patch.object(client, "call", return_value=content),
                self.assertRaises(TTRSSError),
            ):
                client.get_article(3)

    def test_mark_read_uses_ttrss_update_and_validates_result(self):
        client = TTRSSClient("https://rss.example", "user", "secret")
        with patch.object(client, "call", return_value={"status": "OK"}) as call:
            self.assertIsNone(client.mark_read(42))
            call.assert_called_once_with(
                "updateArticle", article_ids="42", field=2, mode=0
            )
        for content in (None, {}, {"status": "ERROR"}):
            with (
                self.subTest(content=content),
                patch.object(client, "call", return_value=content),
                self.assertRaises(TTRSSError),
            ):
                client.mark_read(42)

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
