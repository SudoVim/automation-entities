from unittest.mock import MagicMock, patch

from .common import WebBrowserTestCase


class TestQuit(WebBrowserTestCase):
    def setUp(self) -> None:
        super().setUp()
        # create_autospec(WebDriver) does not expose .service; attach manually.
        self.driver.service = MagicMock()
        self.driver.service.process.pid = 12345

    @patch("automation_entities.web_browser.web_browser.os.waitpid")
    def test_quit(self, waitpid: MagicMock) -> None:
        self.web_browser.quit()

        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< quit",
                        }
                    ],
                }
            ]
        )

        self.driver.quit.assert_called_once_with()
        self.assertFalse(self.web_browser.is_started)
        self.assertIsNone(self.web_browser._driver)
        waitpid.assert_called_once_with(12345, __import__("os").WNOHANG)

    @patch("automation_entities.web_browser.web_browser.os.waitpid")
    def test_quit_child_process_error(self, waitpid: MagicMock) -> None:
        waitpid.side_effect = ChildProcessError()

        self.web_browser.quit()

        self.driver.quit.assert_called_once_with()
        self.assertFalse(self.web_browser.is_started)
        self.assertIsNone(self.web_browser._driver)

    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_quit_without_driver(self, create_webdriver: MagicMock) -> None:
        self.web_browser._driver = None

        self.web_browser.quit()

        create_webdriver.assert_not_called()
        self.driver.quit.assert_not_called()
        self.assertFalse(self.web_browser.is_started)
        self.assertIsNone(self.web_browser._driver)
        self.assert_subcontexts([])
