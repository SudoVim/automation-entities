from unittest.mock import MagicMock, call, patch

from .common import WebBrowserTestCase


class TestScroll(WebBrowserTestCase):
    @patch("automation_entities.web_browser.web_browser.ActionChains")
    def test_scroll(self, ActionChains: MagicMock) -> None:
        self.web_browser.scroll(x=5, y=15)

        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< scroll x=5 y=15",
                        }
                    ],
                }
            ]
        )

        self.assertEqual(call(self.driver), ActionChains.mock_calls[0])
        self.assertEqual(
            call(5, 15),
            ActionChains.return_value.scroll_by_amount.mock_calls[0],
        )
        self.assertEqual(
            call(),
            ActionChains.return_value.scroll_by_amount.return_value.perform.mock_calls[
                0
            ],
        )
