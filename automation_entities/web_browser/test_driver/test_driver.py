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


class TestPatchUndetected(unittest.TestCase):
    @patch("automation_entities.web_browser.driver.Patcher")
    def test_patch_undetected(self, Patcher: MagicMock) -> None:
        patcher = Patcher.return_value
        patcher.find_patch_chromedriver.return_value = "/patched/chromedriver"
        patcher.version_main = 159

        self.assertEqual(("/patched/chromedriver", 159), driver.patch_undetected())
        Patcher.assert_called_once_with()
        patcher.find_patch_chromedriver.assert_called_once_with()
