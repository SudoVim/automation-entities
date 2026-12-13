from unittest.mock import MagicMock, call, patch

from .common import WebBrowserTestCase


class TestMoveToWithOffset(WebBrowserTestCase):
    @patch("automation_entities.web_browser.web_browser.ActionChains")
    def test_minimal(self, ActionChains: MagicMock) -> None:
        self.web_browser.move_to_with_offset(self.element, x=10, y=20)

        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< move_to_with_offset <common /> x=10 y=20",
                        }
                    ],
                }
            ]
        )

        self.assertEqual(call(self.driver), ActionChains.mock_calls[0])
        self.assertEqual(
            call(self.mock_element, 10, 20),
            ActionChains.return_value.move_to_element_with_offset.mock_calls[0],
        )
        self.assertEqual(
            call(),
            ActionChains.return_value.move_to_element_with_offset.return_value.perform.mock_calls[
                0
            ],
        )
