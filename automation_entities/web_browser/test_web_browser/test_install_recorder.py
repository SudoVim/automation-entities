from unittest.mock import MagicMock, patch

from selenium.common.exceptions import NoSuchElementException, TimeoutException

from automation_entities.web_browser.driver import reduced_chrome_user_agent

from ...utils import TimedOut
from ..web_browser import _DRAIN_RECORDER_SCRIPT, _INSTALL_RECORDER_SCRIPT
from .common import WebBrowserTestCase
from .test_driver import _prepare_client_hints

_INSTALLED = {
    "installed": True,
    "mutations": False,
    "url": "https://example.com/app",
}


class TestInstallRecorder(WebBrowserTestCase):
    def test_installs_wrappers_and_logs_the_page(self) -> None:
        self.driver.execute_script.return_value = _INSTALLED

        installed = self.web_browser.install_recorder()

        self.assertTrue(installed)
        self.assertTrue(self.web_browser._recorder_requested)
        self.assertFalse(self.web_browser._recorder_mutations)
        self.driver.execute_script.assert_called_once_with(
            _INSTALL_RECORDER_SCRIPT, False
        )
        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< install_recorder mutations=False",
                            "subcontexts": [
                                {
                                    "message": ">>>",
                                    "log_messages": [
                                        "installed=True mutations=False "
                                        "url=https://example.com/app",
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ]
        )

    def test_second_call_keeps_mutations_on(self) -> None:
        self.driver.execute_script.side_effect = [
            _INSTALLED,
            {
                "installed": False,
                "mutations": True,
                "url": "https://example.com/app",
            },
            {
                "installed": False,
                "mutations": True,
                "url": "https://example.com/app",
            },
        ]

        self.assertTrue(self.web_browser.install_recorder(mutations=True))
        self.assertFalse(self.web_browser.install_recorder())
        self.assertFalse(self.web_browser.install_recorder(mutations=False))

        self.assertEqual(
            [
                (_INSTALL_RECORDER_SCRIPT, True),
                (_INSTALL_RECORDER_SCRIPT, True),
                (_INSTALL_RECORDER_SCRIPT, True),
            ],
            [item.args for item in self.driver.execute_script.call_args_list],
        )
        self.assertTrue(self.web_browser._recorder_mutations)

    def test_bad_payload_raises(self) -> None:
        self.driver.execute_script.return_value = None

        with self.assertRaisesRegex(AssertionError, "page recorder did not install"):
            self.web_browser.install_recorder()

        self.assertTrue(self.web_browser._recorder_requested)

    def test_script_wraps_history_and_keeps_the_buffer(self) -> None:
        script = _INSTALL_RECORDER_SCRIPT
        self.assertLess(
            script.index("if (window.__automationEntitiesRecorder)"),
            script.index("events: []"),
        )
        self.assertIn("history.pushState", script)
        self.assertIn("history.replaceState", script)
        self.assertIn('addEventListener("popstate"', script)
        self.assertIn('addEventListener("hashchange"', script)
        self.assertIn("MutationObserver", script)
        self.assertIn("performance.timeOrigin", script)
        self.assertIn("performance.now()", script)
        self.assertIn("rec.events.slice()", _DRAIN_RECORDER_SCRIPT)
        self.assertIn("rec.events.length = 0", _DRAIN_RECORDER_SCRIPT)
        self.assertNotIn("rec.events = []", script)


class TestRecorderAfterNavigation(WebBrowserTestCase):
    @patch("automation_entities.web_browser.web_browser.try_timeout")
    def test_get_reinstalls_after_navigation(self, try_timeout: MagicMock) -> None:
        self.web_browser._recorder_requested = True
        self.driver.title = "Next"
        order: list[str] = []

        def track(*_args: object, **_kwargs: object) -> None:
            order.append("timeout")
            if order.count("timeout") == 1:
                return None
            raise TimedOut("h1")

        def script(*_args: object, **_kwargs: object) -> dict[str, object]:
            order.append("script")
            return {
                "installed": True,
                "mutations": False,
                "url": "https://example.com/next",
            }

        try_timeout.side_effect = track
        self.driver.execute_script.side_effect = script

        self.web_browser.get("https://example.com/next")

        self.assertEqual(["timeout", "script", "timeout"], order)
        self.driver.execute_script.assert_called_once_with(
            _INSTALL_RECORDER_SCRIPT, False
        )
        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< GET https://example.com/next",
                            "subcontexts": [
                                {
                                    "message": "WebBrowser https://example.com:",
                                    "subcontexts": [
                                        {
                                            "message": (
                                                "<<< install_recorder mutations=False"
                                            ),
                                            "subcontexts": [
                                                {
                                                    "message": ">>>",
                                                    "log_messages": [
                                                        "installed=True "
                                                        "mutations=False "
                                                        "url=https://example.com/next",
                                                    ],
                                                }
                                            ],
                                        },
                                        {
                                            "message": ">>>",
                                            "log_messages": ["Title: Next"],
                                        },
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ]
        )
        self.assert_try_timeout_partial(
            try_timeout.mock_calls[0],
            self.driver.get,
            args=("https://example.com/next",),
            timeout_kwargs={"ignore_exceptions": (TimeoutException,)},
        )
        self.assert_try_timeout_partial(
            try_timeout.mock_calls[1],
            self.driver.find_element,
            args=("xpath", "//h1"),
            timeout_kwargs={
                "ignore_exceptions": (NoSuchElementException,),
                "timeout": 2,
            },
        )

    @patch("automation_entities.web_browser.web_browser.try_timeout")
    def test_get_without_a_recorder_does_not_inject(
        self, try_timeout: MagicMock
    ) -> None:
        try_timeout.side_effect = [None, TimedOut("h1")]

        self.web_browser.get("https://example.com/next")

        self.driver.execute_script.assert_not_called()

    @patch("automation_entities.web_browser.web_browser.try_timeout")
    def test_refresh_reinstalls_before_page_info(self, try_timeout: MagicMock) -> None:
        self.web_browser._recorder_requested = True
        self.web_browser._recorder_mutations = True
        self.driver.title = "Same"
        self.driver.execute_script.return_value = {
            "installed": True,
            "mutations": True,
            "url": "https://example.com/app",
        }
        try_timeout.side_effect = TimedOut("h1")

        self.web_browser.refresh()

        self.driver.refresh.assert_called_once_with()
        self.driver.execute_script.assert_called_once_with(
            _INSTALL_RECORDER_SCRIPT, True
        )
        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< refresh",
                            "subcontexts": [
                                {
                                    "message": "WebBrowser https://example.com:",
                                    "subcontexts": [
                                        {
                                            "message": (
                                                "<<< install_recorder mutations=True"
                                            ),
                                            "subcontexts": [
                                                {
                                                    "message": ">>>",
                                                    "log_messages": [
                                                        "installed=True "
                                                        "mutations=True "
                                                        "url=https://example.com/app",
                                                    ],
                                                }
                                            ],
                                        },
                                        {
                                            "message": ">>>",
                                            "log_messages": ["Title: Same"],
                                        },
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ]
        )

    @patch("automation_entities.web_browser.web_browser.start_page_user_agent_override")
    @patch("automation_entities.web_browser.web_browser.headless_user_agent")
    @patch("automation_entities.web_browser.web_browser.create_webdriver")
    def test_relaunch_installs_after_baseurl(
        self,
        mock_create_webdriver: MagicMock,
        mock_headless_user_agent: MagicMock,
        mock_start_page_user_agent_override: MagicMock,
    ) -> None:
        self.web_browser._driver = None
        self.web_browser._recorder_requested = True
        self.web_browser._recorder_mutations = True
        mock_create_webdriver.return_value = self.driver
        mock_headless_user_agent.return_value = reduced_chrome_user_agent(131, "Linux")
        _prepare_client_hints(self.driver)
        self.driver.execute_script.return_value = {
            "installed": True,
            "mutations": True,
            "url": "https://example.com/",
        }

        self.web_browser.driver

        mock_start_page_user_agent_override.assert_called_once()
        names = [item[0] for item in self.driver.mock_calls]
        baseurl_at = len(names) - 1 - names[::-1].index("get")
        script_at = names.index("execute_script")
        self.assertLess(baseurl_at, script_at)
        self.driver.execute_script.assert_called_once_with(
            _INSTALL_RECORDER_SCRIPT, True
        )
        self.assertEqual(
            ["chrome://version/", "https://example.com"],
            [item.args[0] for item in self.driver.get.call_args_list],
        )
