from unittest.mock import MagicMock, patch

from automation_entities.web_browser.driver import reduced_chrome_user_agent

from .common import WebBrowserTestCase
from .test_driver import _prepare_client_hints

_CHROME_UA = reduced_chrome_user_agent(131, "Linux")


class TestIsStarted(WebBrowserTestCase):
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_true_when_driver_is_held(self, create_webdriver: MagicMock) -> None:
        self.assertTrue(self.web_browser.is_started)

        create_webdriver.assert_not_called()
        self.assert_subcontexts([])

    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_false_before_launch_does_not_start(
        self, create_webdriver: MagicMock
    ) -> None:
        self.web_browser._driver = None

        self.assertFalse(self.web_browser.is_started)

        create_webdriver.assert_not_called()
        self.driver.get.assert_not_called()
        self.assert_subcontexts([])

    @patch("automation_entities.web_browser.web_browser.start_page_user_agent_override")
    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_true_after_driver_launches(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
        mock_start_page_user_agent_override: MagicMock,
    ) -> None:
        self.web_browser._driver = None
        mock_create_webdriver.return_value = self.driver
        mock_headless_user_agent.return_value = _CHROME_UA
        _prepare_client_hints(self.driver)

        self.assertFalse(self.web_browser.is_started)
        self.web_browser.driver

        self.assertTrue(self.web_browser.is_started)
        mock_create_webdriver.assert_called_once_with(
            "chrome",
            headless=True,
            user_data_dir=None,
            user_agent=None,
        )

        self.assertTrue(self.web_browser.is_started)
        mock_create_webdriver.assert_called_once()
        mock_start_page_user_agent_override.assert_called_once()

    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_false_after_close_without_stopping_or_relaunching(
        self, create_webdriver: MagicMock
    ) -> None:
        self.web_browser.close()

        self.assertFalse(self.web_browser.is_started)
        self.driver.close.assert_called_once_with()
        self.driver.quit.assert_not_called()
        create_webdriver.assert_not_called()

    @patch("automation_entities.web_browser.web_browser.os.waitpid")
    def test_false_after_quit(self, waitpid: MagicMock) -> None:
        self.driver.service = MagicMock()
        self.driver.service.process.pid = 12345

        self.web_browser.quit()

        self.assertFalse(self.web_browser.is_started)
        self.driver.quit.assert_called_once_with()
        waitpid.assert_called_once_with(12345, __import__("os").WNOHANG)
