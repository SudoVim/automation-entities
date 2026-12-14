from unittest.mock import MagicMock, patch

from .common import WebBrowserTestCase


class TestClose(WebBrowserTestCase):
    def test_close(self) -> None:
        self.web_browser.close()

        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< close",
                        }
                    ],
                }
            ]
        )

        self.driver.close.assert_called_once_with()
        self.assertFalse(self.web_browser.is_started)

    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_close_without_driver(self, create_webdriver: MagicMock) -> None:
        self.web_browser._driver = None

        self.web_browser.close()

        create_webdriver.assert_not_called()
        self.driver.close.assert_not_called()
        self.assertFalse(self.web_browser.is_started)
        self.assertIsNone(self.web_browser._driver)
        self.assert_subcontexts([])
