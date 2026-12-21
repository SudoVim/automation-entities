import json
import queue
import subprocess
import time
import unittest
import warnings
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock, call, patch

import websocket

from .. import driver


class TestCreateWebdriver(unittest.TestCase):
    @patch("automation_entities.web_browser.driver.create_chrome_webdriver")
    def test_chrome(self, create_chrome_webdriver: MagicMock) -> None:
        create_chrome_webdriver.return_value = "chrome-driver"

        ret = driver.create_webdriver(
            "chrome",
            headless=True,
            user_data_dir="/data",
            user_agent="ua",
        )
        self.assertEqual("chrome-driver", ret)
        create_chrome_webdriver.assert_called_once_with(
            headless=True,
            user_data_dir="/data",
            user_agent="ua",
        )

    @patch("automation_entities.web_browser.driver.create_chrome_webdriver")
    def test_undetected_chrome(self, create_chrome_webdriver: MagicMock) -> None:
        create_chrome_webdriver.return_value = "uc-driver"

        ret = driver.create_webdriver(
            "undetected-chrome",
            headless=False,
            user_data_dir=None,
            user_agent=None,
        )
        self.assertEqual("uc-driver", ret)
        create_chrome_webdriver.assert_called_once_with(
            headless=False,
            user_data_dir=None,
            user_agent=None,
            use_undetected=True,
        )


class TestCreateChromeWebdriver(unittest.TestCase):
    @patch("automation_entities.web_browser.driver.webdriver")
    def test_default_options(self, webdriver: MagicMock) -> None:
        options = webdriver.ChromeOptions.return_value
        chrome = webdriver.Chrome.return_value

        ret = driver.create_chrome_webdriver()
        self.assertEqual(chrome, ret)

        webdriver.ChromeOptions.assert_called_once_with()
        self.assertEqual(
            [
                call("--disble-dev-shm-usage"),
                call("--no-sandbox"),
            ],
            options.add_argument.mock_calls,
        )
        webdriver.Chrome.assert_called_once_with(options=options)

    @patch("automation_entities.web_browser.driver.webdriver")
    def test_optional_args(self, webdriver: MagicMock) -> None:
        options = webdriver.ChromeOptions.return_value

        driver.create_chrome_webdriver(
            headless=True,
            user_data_dir="/user/data",
            user_agent="custom-agent",
        )

        self.assertEqual(
            [
                call("--disble-dev-shm-usage"),
                call("--no-sandbox"),
                call("--user-data-dir=/user/data"),
                call("--user-agent=custom-agent"),
                call("--headless"),
            ],
            options.add_argument.mock_calls,
        )

    @patch("automation_entities.web_browser.driver.patch_undetected")
    @patch("automation_entities.web_browser.driver.uc")
    @patch("automation_entities.web_browser.driver.webdriver")
    def test_use_undetected(
        self,
        webdriver: MagicMock,
        uc: MagicMock,
        patch_undetected: MagicMock,
    ) -> None:
        options = webdriver.ChromeOptions.return_value
        patch_undetected.return_value = ("/path/to/chromedriver", 159)
        uc.Chrome.return_value = "uc-chrome"

        ret = driver.create_chrome_webdriver(use_undetected=True)
        self.assertEqual("uc-chrome", ret)

        patch_undetected.assert_called_once_with()
        uc.Chrome.assert_called_once_with(
            options=options,
            driver_executable_path="/path/to/chromedriver",
            version_main=159,
        )
        webdriver.Chrome.assert_not_called()


class TestReducedChromeUserAgent(unittest.TestCase):
    def test_linux(self) -> None:
        self.assertEqual(
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36",
            driver.reduced_chrome_user_agent(156, "Linux"),
        )

    def test_mac(self) -> None:
        self.assertEqual(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.0.0 "
            "Safari/537.36",
            driver.reduced_chrome_user_agent(156, "Darwin"),
        )

    def test_windows(self) -> None:
        self.assertEqual(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36",
            driver.reduced_chrome_user_agent(156, "Windows"),
        )

    def test_unknown_system(self) -> None:
        with self.assertRaisesRegex(
            driver.UserAgentLookupError, "no reduced Chrome user agent for FreeBSD"
        ):
            driver.reduced_chrome_user_agent(156, "FreeBSD")

    @patch("automation_entities.web_browser.driver.platform.system")
    def test_defaults_to_this_machine(self, system: MagicMock) -> None:
        system.return_value = "Linux"

        self.assertEqual(
            driver.reduced_chrome_user_agent(156, "Linux"),
            driver.reduced_chrome_user_agent(156),
        )
        system.assert_called_once_with()


class _ChromeVersion(tuple[int, ...]):
    """Chrome version readable as ``version[0]`` or ``version.version[0]``."""

    @property
    def version(self) -> tuple[int, ...]:
        return tuple(self)


class TestChromeMajorVersion(unittest.TestCase):
    def setUp(self) -> None:
        # Clear the process cache so each test runs its own lookup.
        driver.chrome_major_version.cache_clear()

    @patch("automation_entities.web_browser.driver.Patcher.get_version_from_executable")
    @patch("automation_entities.web_browser.driver.uc.find_chrome_executable")
    def test_major_from_chrome_version(
        self, find_chrome_executable: MagicMock, get_version: MagicMock
    ) -> None:
        find_chrome_executable.return_value = "/usr/bin/google-chrome"
        get_version.return_value = (156, 0, 7680, 50)

        self.assertEqual(156, driver.chrome_major_version())
        find_chrome_executable.assert_called_once_with()
        get_version.assert_called_once_with("/usr/bin/google-chrome")

    @patch("automation_entities.web_browser.driver.Patcher.get_version_from_executable")
    @patch("automation_entities.web_browser.driver.uc.find_chrome_executable")
    def test_cached_for_the_process(
        self, find_chrome_executable: MagicMock, get_version: MagicMock
    ) -> None:
        find_chrome_executable.return_value = "/usr/bin/google-chrome"
        get_version.return_value = _ChromeVersion((156, 0, 7680, 50))

        self.assertEqual(156, driver.chrome_major_version())

        get_version.return_value = _ChromeVersion((99, 0, 0, 0))
        self.assertEqual(156, driver.chrome_major_version())
        find_chrome_executable.assert_called_once_with()
        get_version.assert_called_once_with("/usr/bin/google-chrome")

    @patch("automation_entities.web_browser.driver.uc.find_chrome_executable")
    def test_missing_chrome(self, find_chrome_executable: MagicMock) -> None:
        find_chrome_executable.return_value = None

        with self.assertRaisesRegex(
            driver.UserAgentLookupError, "could not find a chrome executable"
        ):
            driver.chrome_major_version()

    @patch("automation_entities.web_browser.driver.Patcher.get_version_from_executable")
    @patch("automation_entities.web_browser.driver.uc.find_chrome_executable")
    def test_version_lookup_failure(
        self, find_chrome_executable: MagicMock, get_version: MagicMock
    ) -> None:
        find_chrome_executable.return_value = "/usr/bin/google-chrome"
        failures = (
            subprocess.CalledProcessError(1, ["/usr/bin/google-chrome", "--version"]),
            OSError("not executable"),
            AssertionError("no chrome version in b''"),
        )

        for failure in failures:
            get_version.side_effect = failure
            with self.subTest(failure=type(failure).__name__):
                with self.assertRaises(driver.UserAgentLookupError) as caught:
                    driver.chrome_major_version()
                self.assertIs(failure, caught.exception.__cause__)


class TestUserAgentMetadata(unittest.TestCase):
    def test_copies_client_hints(self) -> None:
        hints = {
            "architecture": "x86",
            "bitness": "64",
            "brands": [{"brand": "Chromium", "version": "157"}],
            "formFactors": ["Desktop"],
            "fullVersionList": [{"brand": "Chromium", "version": "157.0.8103.50"}],
            "mobile": False,
            "model": "",
            "platform": "Linux",
            "platformVersion": "",
            "uaFullVersion": "157.0.8103.50",
            "wow64": False,
        }

        metadata = driver.user_agent_metadata(hints)

        self.assertEqual(
            {
                "brands": [{"brand": "Chromium", "version": "157"}],
                "fullVersionList": [{"brand": "Chromium", "version": "157.0.8103.50"}],
                "platform": "Linux",
                "platformVersion": "",
                "architecture": "x86",
                "model": "",
                "mobile": False,
                "bitness": "64",
                "wow64": False,
                "formFactors": ["Desktop"],
            },
            metadata,
        )
        self.assertNotIn("uaFullVersion", metadata)
        self.assertNotIn("fullVersion", metadata)

    def test_omits_absent_optional_hints(self) -> None:
        metadata = driver.user_agent_metadata(
            {
                "brands": [],
                "fullVersionList": [],
                "platform": "Windows",
                "platformVersion": "10.0.0",
                "architecture": "x86",
                "model": "",
                "mobile": False,
                "bitness": None,
            }
        )

        self.assertNotIn("bitness", metadata)
        self.assertNotIn("wow64", metadata)
        self.assertNotIn("formFactors", metadata)

    def test_missing_required_hint(self) -> None:
        with self.assertRaises(AssertionError):
            driver.user_agent_metadata(
                {
                    "brands": [],
                    "platform": "Linux",
                    "platformVersion": "",
                    "architecture": "x86",
                    "model": "",
                    "mobile": False,
                }
            )


class TestHeadlessUserAgent(unittest.TestCase):
    @patch("automation_entities.web_browser.driver.chrome_major_version")
    @patch("automation_entities.web_browser.driver.platform.system")
    def test_uses_installed_major(
        self, system: MagicMock, chrome_major_version: MagicMock
    ) -> None:
        system.return_value = "Linux"
        chrome_major_version.return_value = 156

        self.assertEqual(
            driver.reduced_chrome_user_agent(156, "Linux"),
            driver.headless_user_agent(),
        )
        chrome_major_version.assert_called_once_with()


class TestPatchUndetected(unittest.TestCase):
    @patch("automation_entities.web_browser.driver.Patcher")
    def test_patch_undetected(self, Patcher: MagicMock) -> None:
        patcher = Patcher.return_value
        patcher.find_patch_chromedriver.return_value = "/patched/chromedriver"
        patcher.version_main = 159

        self.assertEqual(("/patched/chromedriver", 159), driver.patch_undetected())
        Patcher.assert_called_once_with()
        patcher.find_patch_chromedriver.assert_called_once_with()


_OVERRIDE_UA = "Mozilla/5.0 Chrome/157.0.0.0"
_OVERRIDE_METADATA = {
    "brands": [{"brand": "Chromium", "version": "157"}],
    "fullVersionList": [{"brand": "Chromium", "version": "157.0.8103.50"}],
    "platform": "Linux",
    "platformVersion": "",
    "architecture": "x86",
    "model": "",
    "mobile": False,
}


class _FakeDevtools:
    def __init__(
        self,
        fail_override: bool = False,
        attach_error: Optional[str] = None,
        recv_error: Optional[BaseException] = None,
        empty_frame: bool = False,
        settimeout_error: Optional[BaseException] = None,
        attach_to_target_error: Optional[str] = None,
    ) -> None:
        self.fail_override = fail_override
        self.attach_error = attach_error
        self.recv_error = recv_error
        self.empty_frame = empty_frame
        self.settimeout_error = settimeout_error
        self.attach_to_target_error = attach_to_target_error
        self.sent: List[Dict[str, Any]] = []
        self.incoming: queue.Queue = queue.Queue()
        self.closed = False
        self.timeout: Optional[float] = None

    def settimeout(self, timeout: float) -> None:
        if self.settimeout_error is not None:
            raise self.settimeout_error
        self.timeout = timeout

    def send(self, data: str) -> None:
        message = json.loads(data)
        self.sent.append(message)
        if message["method"] == "Emulation.setUserAgentOverride" and self.fail_override:
            raise RuntimeError("override rejected")
        if message["method"] == "Target.attachToTarget":
            if self.attach_to_target_error:
                body: Dict[str, Any] = {
                    "id": message["id"],
                    "error": {"message": self.attach_to_target_error},
                }
            else:
                body = {
                    "id": message["id"],
                    "result": {"sessionId": "sess-from-target"},
                }
            self.incoming.put(json.dumps(body))
            return
        if message["method"] == "Target.setAutoAttach" and message["params"].get(
            "autoAttach"
        ):
            if self.attach_error:
                body = {
                    "id": message["id"],
                    "error": {"message": self.attach_error},
                }
            else:
                body = {"id": message["id"], "result": {}}
            self.incoming.put(json.dumps(body))

    def recv(self) -> str:
        if self.recv_error is not None:
            raise self.recv_error
        if self.empty_frame:
            return ""
        try:
            return self.incoming.get(timeout=0.05)
        except queue.Empty as exc:
            raise websocket.WebSocketTimeoutException("timed out") from exc

    def close(self) -> None:
        self.closed = True

    def push(self, message: Dict[str, Any]) -> None:
        self.incoming.put(json.dumps(message))


class TestPageUserAgentOverride(unittest.TestCase):
    def _wait_for(self, socket: _FakeDevtools, method: str) -> None:
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if any(item["method"] == method for item in socket.sent):
                return
            time.sleep(0.01)
        self.fail(f"no {method} in {[item['method'] for item in socket.sent]}")

    def test_new_page_is_paused_until_the_override_is_set(self) -> None:
        socket = _FakeDevtools()
        override = driver.PageUserAgentOverride(
            socket, _OVERRIDE_UA, _OVERRIDE_METADATA
        )
        override.start()
        try:
            socket.push(
                {
                    "method": "Target.attachedToTarget",
                    "params": {
                        "sessionId": "sess-1",
                        "waitingForDebugger": True,
                        "targetInfo": {"type": "page", "url": ""},
                    },
                }
            )
            self._wait_for(socket, "Runtime.runIfWaitingForDebugger")
        finally:
            override.stop()

        attach = socket.sent[0]
        self.assertEqual("Target.setAutoAttach", attach["method"])
        self.assertTrue(attach["params"]["waitForDebuggerOnStart"])
        self.assertTrue(attach["params"]["flatten"])
        self.assertIn(
            {"type": "page", "exclude": False},
            attach["params"]["filter"],
        )

        methods = [item["method"] for item in socket.sent]
        override_at = methods.index("Emulation.setUserAgentOverride")
        resume_at = methods.index("Runtime.runIfWaitingForDebugger")
        self.assertLess(override_at, resume_at)
        command = socket.sent[override_at]
        self.assertEqual("sess-1", command["sessionId"])
        self.assertEqual(_OVERRIDE_UA, command["params"]["userAgent"])
        self.assertEqual(_OVERRIDE_METADATA, command["params"]["userAgentMetadata"])
        self.assertEqual("sess-1", socket.sent[resume_at]["sessionId"])

        disabled = [
            item
            for item in socket.sent
            if item["method"] == "Target.setAutoAttach"
            and not item["params"].get("autoAttach")
        ]
        self.assertEqual(1, len(disabled))
        self.assertTrue(socket.closed)

    def test_page_is_resumed_when_the_override_command_fails(self) -> None:
        socket = _FakeDevtools(fail_override=True)
        override = driver.PageUserAgentOverride(
            socket, _OVERRIDE_UA, _OVERRIDE_METADATA
        )
        override.start()
        try:
            socket.push(
                {
                    "method": "Target.attachedToTarget",
                    "params": {"sessionId": "sess-2", "waitingForDebugger": True},
                }
            )
            self._wait_for(socket, "Runtime.runIfWaitingForDebugger")
        finally:
            override.stop()

        methods = [item["method"] for item in socket.sent]
        self.assertLess(
            methods.index("Emulation.setUserAgentOverride"),
            methods.index("Runtime.runIfWaitingForDebugger"),
        )
        resume = next(
            item
            for item in socket.sent
            if item["method"] == "Runtime.runIfWaitingForDebugger"
        )
        self.assertEqual("sess-2", resume["sessionId"])

    def test_devtools_rejection_stops_the_watcher(self) -> None:
        socket = _FakeDevtools(attach_error="Filter is not supported")
        override = driver.PageUserAgentOverride(
            socket, _OVERRIDE_UA, _OVERRIDE_METADATA
        )

        with self.assertRaisesRegex(AssertionError, "Filter is not supported"):
            override.start()

        self.assertTrue(socket.closed)
        override.stop()
        self.assertTrue(socket.closed)

    def test_unexpected_listen_exit_closes_the_socket(self) -> None:
        cases = (
            ("recv error", {"recv_error": ConnectionError("dropped")}),
            ("empty frame", {"empty_frame": True}),
            ("settimeout failure", {"settimeout_error": RuntimeError("no timeout")}),
        )
        for label, kwargs in cases:
            with self.subTest(label):
                socket = _FakeDevtools(**kwargs)
                override = driver.PageUserAgentOverride(
                    socket, _OVERRIDE_UA, _OVERRIDE_METADATA
                )
                with self.assertWarnsRegex(
                    RuntimeWarning, "headless user agent watcher stopped unexpectedly"
                ):
                    override._listen()
                self.assertTrue(socket.closed)
                self.assertFalse(override._stopped)

    def test_missing_session_id_attaches_by_target_id(self) -> None:
        socket = _FakeDevtools()
        override = driver.PageUserAgentOverride(
            socket, _OVERRIDE_UA, _OVERRIDE_METADATA
        )
        override.start()
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", RuntimeWarning)
                socket.push(
                    {
                        "method": "Target.attachedToTarget",
                        "params": {
                            "waitingForDebugger": True,
                            "targetInfo": {"targetId": "target-9", "type": "page"},
                        },
                    }
                )
                self._wait_for(socket, "Runtime.runIfWaitingForDebugger")
        finally:
            override.stop()

        methods = [item["method"] for item in socket.sent]
        self.assertLess(
            methods.index("Target.attachToTarget"),
            methods.index("Emulation.setUserAgentOverride"),
        )
        command = next(
            item
            for item in socket.sent
            if item["method"] == "Emulation.setUserAgentOverride"
        )
        self.assertEqual("sess-from-target", command["sessionId"])
        self.assertTrue(
            any("without a session id" in str(item.message) for item in caught)
        )

    def test_missing_session_id_resumes_when_attach_fails(self) -> None:
        socket = _FakeDevtools(attach_to_target_error="cannot attach")
        override = driver.PageUserAgentOverride(
            socket, _OVERRIDE_UA, _OVERRIDE_METADATA
        )
        override.start()
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                socket.push(
                    {
                        "method": "Target.attachedToTarget",
                        "params": {
                            "waitingForDebugger": True,
                            "targetInfo": {"targetId": "target-4", "type": "page"},
                        },
                    }
                )
                self._wait_for(socket, "Target.sendMessageToTarget")
        finally:
            override.stop()

        delivered = [
            json.loads(item["params"]["message"])["method"]
            for item in socket.sent
            if item["method"] == "Target.sendMessageToTarget"
        ]
        self.assertEqual(
            ["Emulation.setUserAgentOverride", "Runtime.runIfWaitingForDebugger"],
            delivered,
        )
        self.assertEqual(
            "target-4",
            next(
                item["params"]["targetId"]
                for item in socket.sent
                if item["method"] == "Target.sendMessageToTarget"
            ),
        )
