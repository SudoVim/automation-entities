import subprocess
import unittest
from unittest.mock import MagicMock, call, patch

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
        get_version.return_value.version = (156, 0, 7680, 50)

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
