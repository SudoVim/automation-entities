from unittest.mock import MagicMock, patch

from ..rest import RestEntity
from ..test_context import ContextTestCase


class RestEntityTestCase(ContextTestCase):
    rest: RestEntity

    def setUp(self) -> None:
        super().setUp()
        self.rest = RestEntity(self.context, "https://api.example.com/")


class TestBuildUrl(RestEntityTestCase):
    def test_strips_slashes(self) -> None:
        self.assertEqual(
            "https://api.example.com/v1/items",
            self.rest.build_url("/v1/items"),
        )

    def test_no_leading_slash(self) -> None:
        self.assertEqual(
            "https://api.example.com/v1/items",
            self.rest.build_url("v1/items"),
        )

    def test_base_without_trailing_slash(self) -> None:
        rest = RestEntity(self.context, "https://api.example.com")
        self.assertEqual(
            "https://api.example.com/v1/items",
            rest.build_url("/v1/items"),
        )


class TestNewRequest(RestEntityTestCase):
    def test_creates_request(self) -> None:
        request = self.rest.new_request("GET", "/v1/items", params={"q": "x"})
        self.assertEqual("GET", request.method)
        self.assertEqual("https://api.example.com/v1/items", request.url)
        self.assertEqual({"q": "x"}, request.params)


class TestSendRequest(RestEntityTestCase):
    @patch("automation_entities.rest.requests.Session")
    def test_send_request(self, Session: MagicMock) -> None:
        prepared = MagicMock()
        prepared.method = "POST"
        prepared.url = "https://api.example.com/v1/items"

        resp = MagicMock()
        resp.content = b'{"ok": true}'
        Session.return_value.send.return_value = resp

        cmp_resp = self.rest.send_request(prepared)
        self.assertEqual(resp, cmp_resp)

        Session.return_value.send.assert_called_once_with(prepared)

        self.assert_subcontexts(
            [
                {
                    "message": "https://api.example.com/:",
                    "subcontexts": [
                        {
                            "message": "<<< POST https://api.example.com/v1/items",
                            "subcontexts": [
                                {
                                    "message": ">>>",
                                    "log_messages": ['{"ok": true}'],
                                }
                            ],
                        }
                    ],
                }
            ]
        )


class TestAssertSendRequest(RestEntityTestCase):
    def _prepared(self) -> MagicMock:
        prepared = MagicMock()
        prepared.method = "GET"
        prepared.url = "https://api.example.com/v1/items"
        return prepared

    @patch("automation_entities.rest.requests.Session")
    def test_2xx_ok(self, Session: MagicMock) -> None:
        resp = MagicMock()
        resp.status_code = 200
        resp.content = b"ok"
        resp.text = "ok"
        Session.return_value.send.return_value = resp

        self.assertEqual(resp, self.rest.assert_send_request(self._prepared()))

    @patch("automation_entities.rest.requests.Session")
    def test_201_ok(self, Session: MagicMock) -> None:
        resp = MagicMock()
        resp.status_code = 201
        resp.content = b"created"
        resp.text = "created"
        Session.return_value.send.return_value = resp

        self.assertEqual(resp, self.rest.assert_send_request(self._prepared()))

    @patch("automation_entities.rest.requests.Session")
    def test_1xx_raises(self, Session: MagicMock) -> None:
        resp = MagicMock()
        resp.status_code = 100
        resp.content = b"continue"
        resp.text = "continue"
        Session.return_value.send.return_value = resp

        with self.assertRaisesRegex(AssertionError, r"\[100\] continue"):
            self.rest.assert_send_request(self._prepared())

    @patch("automation_entities.rest.requests.Session")
    def test_4xx_raises(self, Session: MagicMock) -> None:
        resp = MagicMock()
        resp.status_code = 404
        resp.content = b"missing"
        resp.text = "missing"
        Session.return_value.send.return_value = resp

        with self.assertRaisesRegex(AssertionError, r"\[404\] missing"):
            self.rest.assert_send_request(self._prepared())

    @patch("automation_entities.rest.requests.Session")
    def test_5xx_raises(self, Session: MagicMock) -> None:
        resp = MagicMock()
        resp.status_code = 500
        resp.content = b"error"
        resp.text = "error"
        Session.return_value.send.return_value = resp

        with self.assertRaisesRegex(AssertionError, r"\[500\] error"):
            self.rest.assert_send_request(self._prepared())
