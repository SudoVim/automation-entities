from unittest.mock import MagicMock, call, patch

from automation_entities.web_browser.driver import (
    UserAgentLookupError,
    reduced_chrome_user_agent,
)

from ..web_browser import WebBrowser
from .common import WebBrowserTestCase

_CHROME_UA = reduced_chrome_user_agent(131, "Linux")


class TestDriver(WebBrowserTestCase):
    def test_driver_exists(self) -> None:
        self.web_browser.driver

        self.assert_subcontexts([])

    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_driver_none(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
    ) -> None:
        self.web_browser._driver = None
        mock_create_webdriver.return_value = self.driver
        mock_headless_user_agent.return_value = _CHROME_UA

        self.web_browser.driver

        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< open https://example.com",
                        }
                    ],
                }
            ]
        )

        mock_headless_user_agent.assert_called_once_with()
        self.assertTrue(self.web_browser.override_headless_user_agent)
        self.assertEqual(_CHROME_UA, self.web_browser.user_agent)
        mock_create_webdriver.assert_called_once_with(
            "chrome",
            headless=True,
            user_data_dir=None,
            user_agent=_CHROME_UA,
        )
        self.driver.execute_cdp_cmd.assert_not_called()

        self.driver.set_page_load_timeout.assert_called_once_with(30)
        self.driver.set_window_size.assert_called_once_with(1600, 900)
        self.driver.get.assert_called_once_with("https://example.com")

    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_driver_none_optional_args(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
    ) -> None:
        self.web_browser._driver = None
        self.web_browser.headless = False
        self.web_browser.user_data_dir = "/user/data/dir"
        self.web_browser.user_agent = "user-agent"
        mock_create_webdriver.return_value = self.driver

        self.web_browser.driver

        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< open https://example.com",
                        }
                    ],
                }
            ]
        )

        mock_create_webdriver.assert_called_once_with(
            "chrome",
            headless=False,
            user_data_dir="/user/data/dir",
            user_agent="user-agent",
        )
        mock_headless_user_agent.assert_not_called()

    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_headed_without_user_agent_skips_reduced_agent(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
    ) -> None:
        self.web_browser._driver = None
        self.web_browser.headless = False
        mock_create_webdriver.return_value = self.driver

        self.web_browser.driver

        mock_create_webdriver.assert_called_once_with(
            "chrome", headless=False, user_data_dir=None, user_agent=None
        )
        mock_headless_user_agent.assert_not_called()
        self.assertIsNone(self.web_browser.user_agent)

    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_user_agent_lookup_failure_launches_without_override(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
    ) -> None:
        self.web_browser._driver = None
        mock_create_webdriver.return_value = self.driver
        mock_headless_user_agent.side_effect = UserAgentLookupError(
            "no reduced Chrome user agent for FreeBSD"
        )

        self.web_browser.driver

        self.assertIsNone(self.web_browser.user_agent)
        mock_headless_user_agent.assert_called_once_with()
        mock_create_webdriver.assert_called_once_with(
            "chrome",
            headless=True,
            user_data_dir=None,
            user_agent=None,
        )
        self.driver.set_page_load_timeout.assert_called_once_with(30)
        self.driver.set_window_size.assert_called_once_with(1600, 900)
        self.driver.get.assert_called_once_with("https://example.com")
        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< open https://example.com",
                            "subcontexts": [
                                {
                                    "message": ">>>",
                                    "log_messages": [
                                        "headless user agent not determined: "
                                        "no reduced Chrome user agent for FreeBSD",
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ]
        )

    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_override_headless_user_agent_false_keeps_chrome_agent(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
    ) -> None:
        browser = WebBrowser(
            self.context,
            self.baseurl,
            override_headless_user_agent=False,
        )
        mock_create_webdriver.return_value = self.driver

        browser.driver

        mock_create_webdriver.assert_called_once_with(
            "chrome",
            headless=True,
            user_data_dir=None,
            user_agent=None,
        )
        mock_headless_user_agent.assert_not_called()
        self.assertIsNone(browser.user_agent)
        self.assertFalse(browser.override_headless_user_agent)

    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_explicit_user_agent_skips_reduced_agent(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
    ) -> None:
        self.web_browser._driver = None
        self.web_browser.user_agent = _CHROME_UA
        mock_create_webdriver.return_value = self.driver

        self.web_browser.driver

        mock_create_webdriver.assert_called_once_with(
            "chrome",
            headless=True,
            user_data_dir=None,
            user_agent=_CHROME_UA,
        )
        mock_headless_user_agent.assert_not_called()

    @patch("automation_entities.web_browser.web_browser.os.waitpid")
    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_headless_user_agent_reused_after_quit(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
        waitpid: MagicMock,
    ) -> None:
        self.web_browser._driver = None
        self.driver.service = MagicMock()
        self.driver.service.process.pid = 222
        second = MagicMock()
        mock_create_webdriver.side_effect = [self.driver, second]
        mock_headless_user_agent.return_value = _CHROME_UA

        self.web_browser.driver
        self.web_browser.quit()
        self.web_browser.driver

        mock_headless_user_agent.assert_called_once_with()
        self.assertEqual(_CHROME_UA, self.web_browser.user_agent)
        self.assertIs(second, self.web_browser._driver)
        mock_create_webdriver.assert_has_calls(
            [
                call(
                    "chrome",
                    headless=True,
                    user_data_dir=None,
                    user_agent=_CHROME_UA,
                ),
                call(
                    "chrome",
                    headless=True,
                    user_data_dir=None,
                    user_agent=_CHROME_UA,
                ),
            ]
        )
        waitpid.assert_called_once_with(222, __import__("os").WNOHANG)
