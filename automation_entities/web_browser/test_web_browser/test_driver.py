from typing import Any, Optional
from unittest.mock import MagicMock, call, patch

from selenium.common.exceptions import InvalidSessionIdException, NoSuchWindowException

from automation_entities.web_browser.driver import (
    UserAgentLookupError,
    reduced_chrome_user_agent,
    user_agent_metadata,
)

from ..web_browser import WebBrowser
from .common import WebBrowserTestCase

_CHROME_UA = reduced_chrome_user_agent(131, "Linux")

_HINTS = {
    "architecture": "x86",
    "bitness": "64",
    "brands": [
        {"brand": "Not-A.Brand", "version": "99"},
        {"brand": "Google Chrome", "version": "131"},
        {"brand": "Chromium", "version": "131"},
    ],
    "formFactors": ["Desktop"],
    "fullVersionList": [
        {"brand": "Not-A.Brand", "version": "99.0.0.0"},
        {"brand": "Google Chrome", "version": "131.0.6778.0"},
        {"brand": "Chromium", "version": "131.0.6778.0"},
    ],
    "mobile": False,
    "model": "",
    "platform": "Linux",
    "platformVersion": "6.8.0",
    "uaFullVersion": "131.0.6778.0",
    "wow64": False,
}

_METADATA = user_agent_metadata(_HINTS)


def _prepare_client_hints(driver: MagicMock, handle: str = "main") -> None:
    driver.current_window_handle = handle
    driver.execute_async_script.return_value = _HINTS


class _CloseableWindowDriver:
    """
    Autospec stand-in whose current window can be closed.

    ``create_autospec(WebDriver)`` stores ``current_window_handle`` as a
    child mock. Assigning that attribute returns the assigned value on
    read, so it cannot raise ``NoSuchWindowException``. This proxy
    delegates every other attribute to that mock. The property raises
    ``NoSuchWindowException`` when ``handle`` is ``None``, and raises
    ``error`` when that is set.
    """

    def __init__(self, inner: MagicMock, handle: str) -> None:
        self._inner = inner
        self.handle: Optional[str] = handle
        self.error: Optional[BaseException] = None

    @property
    def current_window_handle(self) -> str:
        if self.error is not None:
            raise self.error
        if self.handle is None:
            raise NoSuchWindowException("no such window: target window already closed")
        return self.handle

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def _launch_closeable_window(
    browser: WebBrowser,
    inner: MagicMock,
    create_webdriver: MagicMock,
    headless_user_agent: MagicMock,
) -> tuple[_CloseableWindowDriver, list[str]]:
    browser._driver = None
    proxy = _CloseableWindowDriver(inner, "main")
    create_webdriver.return_value = proxy
    headless_user_agent.return_value = _CHROME_UA
    inner.execute_async_script.return_value = _HINTS
    applied: list[str] = []

    def on_cdp(_command: str, _params: dict) -> None:
        if proxy.handle is None:
            raise AssertionError("CDP override ran with no current window")
        applied.append(proxy.handle)

    def on_window(name: str) -> None:
        proxy.handle = name

    def on_new_window(_type_hint: Optional[str] = None) -> None:
        proxy.handle = "tab-2"

    def on_close() -> None:
        proxy.handle = None

    inner.execute_cdp_cmd.side_effect = on_cdp
    inner.switch_to.window.side_effect = on_window
    inner.switch_to.new_window.side_effect = on_new_window
    inner.close.side_effect = on_close
    browser.driver
    return proxy, applied


_OVERRIDE = call(
    "Emulation.setUserAgentOverride",
    {"userAgent": _CHROME_UA, "userAgentMetadata": _METADATA},
)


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
        _prepare_client_hints(self.driver)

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
            user_agent=None,
        )
        self.assertEqual(
            [call("chrome://version/"), call("https://example.com")],
            self.driver.get.call_args_list,
        )
        script, fields = self.driver.execute_async_script.call_args.args
        self.assertIn("getHighEntropyValues", script)
        self.assertIn("fullVersionList", fields)
        self.assertIn("brands", fields)
        self.driver.execute_cdp_cmd.assert_called_once_with(
            "Emulation.setUserAgentOverride",
            {"userAgent": _CHROME_UA, "userAgentMetadata": _METADATA},
        )
        self.assertNotIn("uaFullVersion", _METADATA)
        self.assertEqual(
            "131.0.6778.0",
            _METADATA["fullVersionList"][1]["version"],
        )

        names = [item[0] for item in self.driver.mock_calls]
        version_at = names.index("get")
        cdp_at = names.index("execute_cdp_cmd")
        baseurl_at = names.index("get", version_at + 1)
        self.assertLess(version_at, cdp_at)
        self.assertLess(cdp_at, baseurl_at)

        self.driver.set_page_load_timeout.assert_called_once_with(30)
        self.driver.set_window_size.assert_called_once_with(1600, 900)
        self.driver.close.assert_called_once_with()

        self.web_browser.driver
        self.driver.execute_cdp_cmd.assert_called_once()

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
        self.driver.execute_cdp_cmd.assert_not_called()
        self.driver.switch_to.new_window.assert_not_called()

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
        self.driver.execute_cdp_cmd.assert_not_called()
        self.driver.switch_to.new_window.assert_not_called()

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
        self.assertFalse(self.web_browser._override_user_agent_with_cdp)
        self.assertTrue(self.web_browser.is_started)
        mock_headless_user_agent.assert_called_once_with()
        mock_create_webdriver.assert_called_once_with(
            "chrome",
            headless=True,
            user_data_dir=None,
            user_agent=None,
        )
        self.driver.execute_cdp_cmd.assert_not_called()
        self.driver.switch_to.new_window.assert_not_called()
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
        self.assertFalse(browser._override_user_agent_with_cdp)
        self.driver.execute_cdp_cmd.assert_not_called()
        self.driver.get.assert_called_once_with("https://example.com")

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
        self.driver.execute_cdp_cmd.assert_not_called()
        self.driver.switch_to.new_window.assert_not_called()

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
        _prepare_client_hints(self.driver)
        _prepare_client_hints(second, "main-2")
        mock_create_webdriver.side_effect = [self.driver, second]
        mock_headless_user_agent.return_value = _CHROME_UA

        self.web_browser.driver
        self.web_browser.quit()
        self.web_browser.driver

        mock_headless_user_agent.assert_called_once_with()
        self.assertEqual(_CHROME_UA, self.web_browser.user_agent)
        self.assertIs(second, self.web_browser._driver)
        launched = call(
            "chrome",
            headless=True,
            user_data_dir=None,
            user_agent=None,
        )
        mock_create_webdriver.assert_has_calls([launched, launched])
        override = call(
            "Emulation.setUserAgentOverride",
            {"userAgent": _CHROME_UA, "userAgentMetadata": _METADATA},
        )
        self.driver.execute_cdp_cmd.assert_called_once_with(*override.args)
        second.execute_cdp_cmd.assert_called_once_with(*override.args)
        waitpid.assert_called_once_with(222, __import__("os").WNOHANG)

    @patch("automation_entities.web_browser.web_browser.os.waitpid")
    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_client_hint_failure_does_not_keep_driver(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
        waitpid: MagicMock,
    ) -> None:
        self.web_browser._driver = None
        self.driver.service = MagicMock()
        self.driver.service.process.pid = 321
        mock_create_webdriver.return_value = self.driver
        mock_headless_user_agent.return_value = _CHROME_UA
        self.driver.current_window_handle = "main"
        self.driver.execute_async_script.return_value = {"error": "missing"}

        with self.assertRaisesRegex(
            AssertionError, "could not read headless Chrome client hints"
        ):
            self.web_browser.driver

        self.assertFalse(self.web_browser.is_started)
        self.assertEqual(
            [call("chrome://version/")],
            self.driver.get.call_args_list,
        )
        self.driver.execute_cdp_cmd.assert_not_called()
        self.driver.quit.assert_called_once_with()
        waitpid.assert_called_once_with(321, __import__("os").WNOHANG)

        self.driver.execute_async_script.return_value = _HINTS
        self.web_browser.driver

        self.assertTrue(self.web_browser.is_started)
        self.assertEqual(_CHROME_UA, self.web_browser.user_agent)
        self.assertIn(call("https://example.com"), self.driver.get.call_args_list)
        self.driver.execute_cdp_cmd.assert_called_once()
        mock_headless_user_agent.assert_called_once_with()

    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_missing_user_agent_skips_cdp_override(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
    ) -> None:
        self.web_browser._driver = None
        mock_create_webdriver.return_value = self.driver
        mock_headless_user_agent.return_value = None

        self.web_browser.driver

        mock_headless_user_agent.assert_called_once_with()
        self.assertIsNone(self.web_browser.user_agent)
        self.assertFalse(self.web_browser._override_user_agent_with_cdp)
        self.assertTrue(self.web_browser.is_started)
        mock_create_webdriver.assert_called_once_with(
            "chrome",
            headless=True,
            user_data_dir=None,
            user_agent=None,
        )
        self.driver.execute_cdp_cmd.assert_not_called()
        self.driver.switch_to.new_window.assert_not_called()
        self.driver.get.assert_called_once_with("https://example.com")

    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_new_window_reapplies_user_agent_override(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
    ) -> None:
        self.web_browser._driver = None
        mock_create_webdriver.return_value = self.driver
        mock_headless_user_agent.return_value = _CHROME_UA
        _prepare_client_hints(self.driver)
        new_window = self.driver.switch_to.new_window
        cdp = self.driver.execute_cdp_cmd

        self.web_browser.driver
        self.assertEqual(1, cdp.call_count)

        def open_tab(type_hint: Optional[str] = None) -> None:
            self.driver.current_window_handle = "tab-2"

        new_window.side_effect = open_tab
        self.driver.switch_to.new_window("window")

        self.assertEqual(2, cdp.call_count)
        self.assertEqual(cdp.call_args_list[0], cdp.call_args_list[1])

        self.driver.switch_to.window("tab-2")
        self.assertEqual(2, cdp.call_count)

        self.driver.current_window_handle = "tab-3"
        self.web_browser.driver
        self.assertEqual(3, cdp.call_count)

    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_closed_tab_switch_back_keeps_user_agent_override(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
    ) -> None:
        proxy, applied = _launch_closeable_window(
            self.web_browser,
            self.driver,
            mock_create_webdriver,
            mock_headless_user_agent,
        )

        self.assertEqual(["main"], applied)
        self.assertEqual({"main"}, self.web_browser._user_agent_handles)

        self.web_browser.driver.switch_to.new_window("tab")
        self.assertEqual("tab-2", proxy.handle)
        self.assertEqual(["main", "tab-2"], applied)
        self.assertEqual({"main", "tab-2"}, self.web_browser._user_agent_handles)

        self.web_browser.driver.close()
        self.assertIsNone(proxy.handle)
        self.assertTrue(self.web_browser.is_started)
        self.assertEqual({"main", "tab-2"}, self.web_browser._user_agent_handles)

        driver = self.web_browser.driver
        self.assertIs(proxy, driver)
        self.assertEqual(["main", "tab-2"], applied)

        self.web_browser.driver.switch_to.window("main")
        self.assertEqual("main", proxy.handle)
        self.assertIn("main", self.web_browser._user_agent_handles)
        self.assertEqual(["main", "tab-2"], applied)
        self.assertEqual(
            [_OVERRIDE, _OVERRIDE], self.driver.execute_cdp_cmd.call_args_list
        )

        self.web_browser.driver.switch_to.window("popup")
        self.assertEqual("popup", proxy.handle)
        self.assertEqual(["main", "tab-2", "popup"], applied)
        self.assertEqual(
            {"main", "tab-2", "popup"}, self.web_browser._user_agent_handles
        )
        self.assertEqual(
            [_OVERRIDE, _OVERRIDE, _OVERRIDE],
            self.driver.execute_cdp_cmd.call_args_list,
        )

    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_driver_read_after_last_window_closed_skips_override(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
    ) -> None:
        proxy, applied = _launch_closeable_window(
            self.web_browser,
            self.driver,
            mock_create_webdriver,
            mock_headless_user_agent,
        )

        self.web_browser.driver.close()
        self.assertIsNone(proxy.handle)

        self.assertIs(proxy, self.web_browser.driver)
        self.assertIs(proxy, self.web_browser.driver)
        self.assertEqual(["main"], applied)
        self.assertEqual({"main"}, self.web_browser._user_agent_handles)
        self.assertTrue(self.web_browser.is_started)
        self.assertEqual([_OVERRIDE], self.driver.execute_cdp_cmd.call_args_list)

    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_user_agent_override_propagates_other_window_errors(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
    ) -> None:
        proxy, applied = _launch_closeable_window(
            self.web_browser,
            self.driver,
            mock_create_webdriver,
            mock_headless_user_agent,
        )
        proxy.error = InvalidSessionIdException("invalid session id")

        with self.assertRaises(InvalidSessionIdException):
            self.web_browser.driver

        self.assertEqual(["main"], applied)
        self.assertEqual([_OVERRIDE], self.driver.execute_cdp_cmd.call_args_list)

    @patch("automation_entities.web_browser.web_browser.requests")
    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_raw_request_reads_overridden_user_agent(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
        requests: MagicMock,
    ) -> None:
        self.web_browser._driver = None
        mock_create_webdriver.return_value = self.driver
        mock_headless_user_agent.return_value = _CHROME_UA
        _prepare_client_hints(self.driver)

        self.web_browser.driver
        self.driver.current_window_handle = "other"
        self.driver.current_url = "https://example.com/page"
        self.driver.execute_script.return_value = _CHROME_UA
        self.driver.get_cookies.return_value = []

        self.web_browser.raw_request("GET", "/api")

        names = [item[0] for item in self.driver.mock_calls]
        cdp_at = max(
            index for index, name in enumerate(names) if name == "execute_cdp_cmd"
        )
        self.assertLess(cdp_at, names.index("execute_script"))
        self.assertEqual(2, self.driver.execute_cdp_cmd.call_count)
        self.driver.execute_script.assert_called_once_with(
            "return navigator.userAgent;"
        )
        requests.session.return_value.headers.update.assert_any_call(
            {
                "User-Agent": _CHROME_UA,
                "Origin": "https://example.com",
                "Referer": "https://example.com/page",
            }
        )
