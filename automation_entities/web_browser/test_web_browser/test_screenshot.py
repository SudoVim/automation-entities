from unittest.mock import MagicMock, patch

from .common import WebBrowserTestCase


class TestScreenshot(WebBrowserTestCase):
    def test_returns_bytes_and_logs_the_artifact(self) -> None:
        self.driver.get_screenshot_as_png.return_value = b"\x89PNG"

        png = self.web_browser.screenshot()

        self.assertEqual(b"\x89PNG", png)
        self.context.log_file.assert_called_once_with("screenshot", "png", "wb")
        handle = self.context.log_file.return_value.__enter__.return_value
        handle.write.assert_called_once_with(b"\x89PNG")
        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< screenshot screenshot",
                            "subcontexts": [
                                {
                                    "message": ">>>",
                                    "log_messages": ["screenshot.png 4 bytes"],
                                }
                            ],
                        }
                    ],
                }
            ]
        )

    @patch("builtins.open")
    def test_path_writes_the_same_bytes(self, mock_open: MagicMock) -> None:
        self.driver.get_screenshot_as_png.return_value = b"\x89PNG"

        png = self.web_browser.screenshot("shots/route.png")

        self.assertEqual(b"\x89PNG", png)
        mock_open.assert_called_once_with("shots/route.png", "wb")
        mock_open.return_value.__enter__.return_value.write.assert_called_once_with(
            b"\x89PNG"
        )
        self.context.log_file.assert_called_once_with("route", "png", "wb")
        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< screenshot shots/route.png",
                            "subcontexts": [
                                {
                                    "message": ">>>",
                                    "log_messages": ["route.png 4 bytes"],
                                }
                            ],
                        }
                    ],
                }
            ]
        )

    @patch("builtins.open")
    def test_name_is_the_log_file_description(self, mock_open: MagicMock) -> None:
        self.driver.get_screenshot_as_png.return_value = b"\x89PNG"

        self.web_browser.screenshot("shots/route.png", name="checkout")

        mock_open.assert_called_once_with("shots/route.png", "wb")

        self.context.log_file.assert_called_once_with("checkout", "png", "wb")
        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< screenshot shots/route.png",
                            "subcontexts": [
                                {
                                    "message": ">>>",
                                    "log_messages": ["checkout.png 4 bytes"],
                                }
                            ],
                        }
                    ],
                }
            ]
        )

    def test_non_bytes_raise(self) -> None:
        self.driver.get_screenshot_as_png.return_value = "not-bytes"

        with self.assertRaisesRegex(
            AssertionError, "page screenshot was not PNG bytes"
        ):
            self.web_browser.screenshot()

        self.context.log_file.assert_not_called()
