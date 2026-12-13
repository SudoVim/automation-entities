from unittest.mock import MagicMock, call, patch

from .common import WebBrowserTestCase


class TestRawRequest(WebBrowserTestCase):
    @patch("automation_entities.web_browser.web_browser.requests")
    def test_raw_request(self, requests: MagicMock) -> None:
        self.driver.current_url = "https://example.com/some/path.html"
        self.driver.execute_script.return_value = "browser user agent"
        self.driver.get_cookies.return_value = [
            {
                "name": "cookie-name",
                "value": "cookie-value",
            }
        ]

        s = requests.session.return_value
        expected = MagicMock(name="response")
        s.request.return_value = expected

        resp = self.web_browser.raw_request("POST", "/api/v1", json={"a": 1})
        self.assertEqual(expected, resp)

        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< request POST /api/v1",
                        }
                    ],
                }
            ]
        )

        self.driver.execute_script.assert_called_once_with(
            "return navigator.userAgent;"
        )

        self.assertEqual(call(), requests.session.mock_calls[0])
        self.assertEqual(
            [
                call(
                    {
                        "User-Agent": "browser user agent",
                        "Origin": "https://example.com",
                        "Referer": "https://example.com/some/path.html",
                    }
                ),
                call({}),
            ],
            s.headers.update.mock_calls,
        )
        s.cookies.update.assert_called_once_with(
            {
                "cookie-name": "cookie-value",
            }
        )
        s.request.assert_called_once_with(
            "POST", "https://example.com/api/v1", json={"a": 1}
        )
