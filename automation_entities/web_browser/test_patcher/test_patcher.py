import unittest
from distutils.version import LooseVersion
from unittest.mock import MagicMock, patch

from ..patcher import Patcher


def _make_patcher() -> Patcher:
    with patch.object(Patcher, "__init__", lambda self: None):
        patcher = Patcher()
    patcher._custom_exe_path = None
    return patcher


class TestFindPatchChromedriver(unittest.TestCase):
    def setUp(self) -> None:
        self.patcher = _make_patcher()
        self.patcher.executable_path = (
            "/home/user/.local/share/undetected_chromedriver/chromedriver"
        )

    def test_already_installed(self) -> None:
        self.patcher.load_versions_from_chrome = MagicMock()
        self.patcher.is_chromedriver_installed = MagicMock(return_value=True)

        self.assertEqual(
            self.patcher.executable_path,
            self.patcher.find_patch_chromedriver(),
        )
        self.patcher.load_versions_from_chrome.assert_called_once_with()
        self.patcher.is_chromedriver_installed.assert_called_once_with()

    def test_copy_and_patch(self) -> None:
        self.patcher.load_versions_from_chrome = MagicMock()
        self.patcher.is_chromedriver_installed = MagicMock(return_value=False)
        self.patcher.find_chromedriver_executable = MagicMock(
            return_value="/usr/bin/chromedriver"
        )
        self.patcher.get_version_from_executable = MagicMock(
            return_value=LooseVersion("120.0.6099.109")
        )
        self.patcher.copy_patch_chromedriver = MagicMock(
            return_value=self.patcher.executable_path
        )
        self.patcher.download_chromedriver = MagicMock()

        self.assertEqual(
            self.patcher.executable_path,
            self.patcher.find_patch_chromedriver(),
        )
        self.patcher.copy_patch_chromedriver.assert_called_once_with(
            "/usr/bin/chromedriver"
        )
        self.patcher.get_version_from_executable.assert_not_called()
        self.patcher.download_chromedriver.assert_not_called()

    def test_download_when_no_local(self) -> None:
        self.patcher.load_versions_from_chrome = MagicMock()
        self.patcher.is_chromedriver_installed = MagicMock(return_value=False)
        self.patcher.find_chromedriver_executable = MagicMock(return_value=None)
        self.patcher.download_chromedriver = MagicMock(
            return_value=self.patcher.executable_path
        )

        self.assertEqual(
            self.patcher.executable_path,
            self.patcher.find_patch_chromedriver(),
        )
        self.patcher.download_chromedriver.assert_called_once_with()

    def test_download_when_copy_fails(self) -> None:
        self.patcher.load_versions_from_chrome = MagicMock()
        self.patcher.is_chromedriver_installed = MagicMock(return_value=False)
        self.patcher.find_chromedriver_executable = MagicMock(
            return_value="/usr/bin/chromedriver"
        )
        self.patcher.get_version_from_executable = MagicMock(
            return_value=LooseVersion("119.0.6045.105")
        )
        self.patcher.copy_patch_chromedriver = MagicMock(return_value=None)
        self.patcher.download_chromedriver = MagicMock(
            return_value=self.patcher.executable_path
        )

        self.assertEqual(
            self.patcher.executable_path,
            self.patcher.find_patch_chromedriver(),
        )
        self.patcher.get_version_from_executable.assert_not_called()
        self.patcher.download_chromedriver.assert_called_once_with()

    def test_download_failure_names_browser_and_path_driver(self) -> None:
        self.patcher.version_full = LooseVersion("120.0.6099.109")
        self.patcher.load_versions_from_chrome = MagicMock()
        self.patcher.is_chromedriver_installed = MagicMock(return_value=False)
        self.patcher.find_chromedriver_executable = MagicMock(
            return_value="/usr/bin/chromedriver"
        )
        self.patcher.get_version_from_executable = MagicMock(
            return_value=LooseVersion("119.0.6045.105")
        )
        self.patcher.copy_patch_chromedriver = MagicMock(return_value=None)
        download_error = OSError("no linux-arm64 chromedriver")
        self.patcher.download_chromedriver = MagicMock(side_effect=download_error)

        with self.assertRaises(RuntimeError) as caught:
            self.patcher.find_patch_chromedriver()

        self.assertEqual(
            "no chromedriver matching browser build 120.0.6099.109: "
            "PATH chromedriver /usr/bin/chromedriver (119.0.6045.105); "
            "download failed: no linux-arm64 chromedriver",
            str(caught.exception),
        )
        self.assertIs(download_error, caught.exception.__cause__)
        self.patcher.get_version_from_executable.assert_called_once_with(
            "/usr/bin/chromedriver"
        )
        self.patcher.download_chromedriver.assert_called_once_with()

    def test_download_failure_formats_tuple_versions(self) -> None:
        self.patcher.version_full = (120, 0, 6099, 109)
        self.patcher.load_versions_from_chrome = MagicMock()
        self.patcher.is_chromedriver_installed = MagicMock(return_value=False)
        self.patcher.find_chromedriver_executable = MagicMock(
            return_value="/usr/bin/chromedriver"
        )
        self.patcher.get_version_from_executable = MagicMock(
            return_value=(119, 0, 6045, 105)
        )
        self.patcher.copy_patch_chromedriver = MagicMock(return_value=None)
        download_error = OSError("no linux-arm64 chromedriver")
        self.patcher.download_chromedriver = MagicMock(side_effect=download_error)

        with self.assertRaises(RuntimeError) as caught:
            self.patcher.find_patch_chromedriver()

        self.assertEqual(
            "no chromedriver matching browser build 120.0.6099.109: "
            "PATH chromedriver /usr/bin/chromedriver (119.0.6045.105); "
            "download failed: no linux-arm64 chromedriver",
            str(caught.exception),
        )
        self.assertIs(download_error, caught.exception.__cause__)

    def test_patch_failure_propagates(self) -> None:
        self.patcher.load_versions_from_chrome = MagicMock()
        self.patcher.is_chromedriver_installed = MagicMock(return_value=False)
        self.patcher.find_chromedriver_executable = MagicMock(return_value=None)
        patch_error = AssertionError("Failed to patch chromedriver")
        self.patcher.download_chromedriver = MagicMock(side_effect=patch_error)

        with self.assertRaises(AssertionError) as caught:
            self.patcher.find_patch_chromedriver()

        self.assertIs(patch_error, caught.exception)

    def test_download_failure_when_path_driver_missing(self) -> None:
        self.patcher.version_full = LooseVersion("120.0.6099.109")
        self.patcher.load_versions_from_chrome = MagicMock()
        self.patcher.is_chromedriver_installed = MagicMock(return_value=False)
        self.patcher.find_chromedriver_executable = MagicMock(return_value=None)
        self.patcher.get_version_from_executable = MagicMock()
        download_error = OSError("network unreachable")
        self.patcher.download_chromedriver = MagicMock(side_effect=download_error)

        with self.assertRaises(RuntimeError) as caught:
            self.patcher.find_patch_chromedriver()

        self.assertEqual(
            "no chromedriver matching browser build 120.0.6099.109: "
            "PATH chromedriver None (None); "
            "download failed: network unreachable",
            str(caught.exception),
        )
        self.assertIs(download_error, caught.exception.__cause__)
        self.patcher.get_version_from_executable.assert_not_called()
        self.patcher.download_chromedriver.assert_called_once_with()


class TestLoadVersionsFromChrome(unittest.TestCase):
    def setUp(self) -> None:
        self.patcher = _make_patcher()

    @patch("automation_entities.web_browser.patcher.uc.find_chrome_executable")
    def test_loads_versions(self, find_chrome_executable: MagicMock) -> None:
        find_chrome_executable.return_value = "/usr/bin/google-chrome"
        self.patcher.get_version_from_executable = MagicMock(
            return_value=(120, 0, 6099, 109)
        )

        self.patcher.load_versions_from_chrome()

        find_chrome_executable.assert_called_once_with()
        self.patcher.get_version_from_executable.assert_called_once_with(
            "/usr/bin/google-chrome"
        )
        self.assertEqual((120, 0, 6099, 109), self.patcher.version_full)
        self.assertEqual(120, self.patcher.version_main)


class TestIsChromedriverInstalled(unittest.TestCase):
    def setUp(self) -> None:
        self.patcher = _make_patcher()
        self.patcher.executable_path = "/patched/chromedriver"
        self.patcher.version_full = (120, 0, 6099, 109)

    @patch("automation_entities.web_browser.patcher.os.access", return_value=True)
    @patch("automation_entities.web_browser.patcher.os.path.exists", return_value=True)
    def test_matching_version_and_patched(
        self, mock_exists: MagicMock, mock_access: MagicMock
    ) -> None:
        self.patcher.get_version_from_executable = MagicMock(
            return_value=(120, 0, 6099, 109)
        )
        self.patcher.is_binary_patched = MagicMock(return_value=True)

        self.assertTrue(self.patcher.is_chromedriver_installed())

    @patch("automation_entities.web_browser.patcher.os.access", return_value=True)
    @patch("automation_entities.web_browser.patcher.os.path.exists", return_value=True)
    def test_version_mismatch(
        self, mock_exists: MagicMock, mock_access: MagicMock
    ) -> None:
        self.patcher.get_version_from_executable = MagicMock(
            return_value=(119, 0, 0, 0)
        )
        self.patcher.is_binary_patched = MagicMock(return_value=True)

        self.assertFalse(self.patcher.is_chromedriver_installed())

    @patch("automation_entities.web_browser.patcher.os.access", return_value=True)
    @patch("automation_entities.web_browser.patcher.os.path.exists", return_value=True)
    def test_patch_difference_still_installed(
        self, mock_exists: MagicMock, mock_access: MagicMock
    ) -> None:
        self.patcher.get_version_from_executable = MagicMock(
            return_value=(120, 0, 6099, 110)
        )
        self.patcher.is_binary_patched = MagicMock(return_value=True)

        self.assertTrue(self.patcher.is_chromedriver_installed())

    @patch("automation_entities.web_browser.patcher.os.access", return_value=True)
    @patch("automation_entities.web_browser.patcher.os.path.exists", return_value=True)
    def test_build_difference_not_installed(
        self, mock_exists: MagicMock, mock_access: MagicMock
    ) -> None:
        self.patcher.get_version_from_executable = MagicMock(
            return_value=(120, 0, 6098, 109)
        )
        self.patcher.is_binary_patched = MagicMock(return_value=True)

        self.assertFalse(self.patcher.is_chromedriver_installed())

    @patch("automation_entities.web_browser.patcher.os.path.exists", return_value=False)
    def test_missing_file(self, mock_exists: MagicMock) -> None:
        self.assertFalse(self.patcher.is_chromedriver_installed())

    @patch("automation_entities.web_browser.patcher.os.access", return_value=True)
    @patch("automation_entities.web_browser.patcher.os.path.exists", return_value=True)
    def test_uc_release_same_build(
        self, mock_exists: MagicMock, mock_access: MagicMock
    ) -> None:
        self.patcher.version_full = LooseVersion("120.0.6099.109")
        self.patcher.get_version_from_executable = MagicMock(
            return_value=(120, 0, 6099, 110)
        )
        self.patcher.is_binary_patched = MagicMock(return_value=True)

        self.assertTrue(self.patcher.is_chromedriver_installed())

    @patch("automation_entities.web_browser.patcher.os.access", return_value=True)
    @patch("automation_entities.web_browser.patcher.os.path.exists", return_value=True)
    def test_uc_release_different_build(
        self, mock_exists: MagicMock, mock_access: MagicMock
    ) -> None:
        self.patcher.version_full = LooseVersion("120.0.6098.109")
        self.patcher.get_version_from_executable = MagicMock(
            return_value=(120, 0, 6099, 109)
        )
        self.patcher.is_binary_patched = MagicMock(return_value=True)

        self.assertFalse(self.patcher.is_chromedriver_installed())

    @patch("automation_entities.web_browser.patcher.os.access", return_value=True)
    @patch("automation_entities.web_browser.patcher.os.path.exists", return_value=True)
    def test_uc_release_trailing_newline(
        self, mock_exists: MagicMock, mock_access: MagicMock
    ) -> None:
        self.patcher.version_full = LooseVersion("120.0.6099.109\n")
        self.patcher.get_version_from_executable = MagicMock(
            return_value=(120, 0, 6099, 109)
        )
        self.patcher.is_binary_patched = MagicMock(return_value=True)

        self.assertTrue(self.patcher.is_chromedriver_installed())


class TestCopyPatchChromedriver(unittest.TestCase):
    def setUp(self) -> None:
        self.patcher = _make_patcher()
        self.patcher.executable_path = "/patched/chromedriver"
        self.patcher.version_full = (120, 0, 6099, 109)

    def test_version_mismatch_returns_none(self) -> None:
        self.patcher.get_version_from_executable = MagicMock(
            return_value=(119, 0, 0, 0)
        )

        self.assertIsNone(self.patcher.copy_patch_chromedriver("/usr/bin/chromedriver"))

    @patch("automation_entities.web_browser.patcher.os.chmod")
    @patch("automation_entities.web_browser.patcher.shutil.copyfile")
    @patch("automation_entities.web_browser.patcher.os.makedirs")
    def test_copy_and_patch(
        self,
        mock_makedirs: MagicMock,
        mock_copyfile: MagicMock,
        mock_chmod: MagicMock,
    ) -> None:
        self.patcher.get_version_from_executable = MagicMock(
            return_value=(120, 0, 6099, 109)
        )
        self.patcher.patch_chromedriver = MagicMock(
            return_value=self.patcher.executable_path
        )

        ret = self.patcher.copy_patch_chromedriver("/usr/bin/chromedriver")
        self.assertEqual(self.patcher.executable_path, ret)
        mock_makedirs.assert_called_once()
        mock_copyfile.assert_called_once_with(
            "/usr/bin/chromedriver", self.patcher.executable_path
        )
        mock_chmod.assert_called_once_with(self.patcher.executable_path, 0o755)
        self.patcher.patch_chromedriver.assert_called_once_with()

    @patch("automation_entities.web_browser.patcher.os.chmod")
    @patch("automation_entities.web_browser.patcher.shutil.copyfile")
    @patch("automation_entities.web_browser.patcher.os.makedirs")
    def test_patch_difference_still_copies(
        self,
        mock_makedirs: MagicMock,
        mock_copyfile: MagicMock,
        mock_chmod: MagicMock,
    ) -> None:
        self.patcher.get_version_from_executable = MagicMock(
            return_value=(120, 0, 6099, 110)
        )
        self.patcher.patch_chromedriver = MagicMock(
            return_value=self.patcher.executable_path
        )

        ret = self.patcher.copy_patch_chromedriver("/usr/bin/chromedriver")
        self.assertEqual(self.patcher.executable_path, ret)
        mock_copyfile.assert_called_once_with(
            "/usr/bin/chromedriver", self.patcher.executable_path
        )


class TestPatchChromedriver(unittest.TestCase):
    def setUp(self) -> None:
        self.patcher = _make_patcher()
        self.patcher.executable_path = "/patched/chromedriver"

    def test_success(self) -> None:
        self.patcher.patch = MagicMock(return_value=True)
        self.assertEqual(
            self.patcher.executable_path, self.patcher.patch_chromedriver()
        )

    def test_failure_raises(self) -> None:
        self.patcher.patch = MagicMock(return_value=False)
        with self.assertRaisesRegex(AssertionError, "Failed to patch chromedriver"):
            self.patcher.patch_chromedriver()


class TestDownloadChromedriver(unittest.TestCase):
    def setUp(self) -> None:
        self.patcher = _make_patcher()
        self.patcher.executable_path = "/patched/chromedriver"

    def test_download(self) -> None:
        self.patcher.version_main = 120
        self.patcher.version_full = LooseVersion("120.0.6099.109")
        release = LooseVersion("120.0.6099.110")
        self.patcher.fetch_release_number = MagicMock(return_value=release)

        def fetch_package() -> str:
            self.assertIs(release, self.patcher.version_full)
            self.assertEqual(120, self.patcher.version_main)
            return "pkg.zip"

        self.patcher.fetch_package = MagicMock(side_effect=fetch_package)
        self.patcher.unzip_package = MagicMock(return_value="/tmp/extracted")
        self.patcher.patch_chromedriver = MagicMock(
            return_value=self.patcher.executable_path
        )

        self.assertEqual(
            self.patcher.executable_path, self.patcher.download_chromedriver()
        )
        self.patcher.fetch_release_number.assert_called_once_with()
        self.patcher.fetch_package.assert_called_once_with()
        self.patcher.unzip_package.assert_called_once_with("pkg.zip")
        self.patcher.patch_chromedriver.assert_called_once_with()


class TestGetVersionFromExecutable(unittest.TestCase):
    @patch("automation_entities.web_browser.patcher.subprocess.check_output")
    def test_parses_version(self, check_output: MagicMock) -> None:
        check_output.return_value = b"ChromeDriver 120.0.6099.109 (abc)\n"
        version = Patcher.get_version_from_executable("/usr/bin/chromedriver")
        self.assertEqual((120, 0, 6099, 109), version)
        check_output.assert_called_once_with(["/usr/bin/chromedriver", "--version"])

    @patch("automation_entities.web_browser.patcher.subprocess.check_output")
    def test_parses_google_chrome(self, check_output: MagicMock) -> None:
        check_output.return_value = b"Google Chrome 159.0.8154.58\n"
        version = Patcher.get_version_from_executable("/usr/bin/google-chrome")
        self.assertEqual((159, 0, 8154, 58), version)

    @patch("automation_entities.web_browser.patcher.subprocess.check_output")
    def test_missing_version_raises(self, check_output: MagicMock) -> None:
        check_output.return_value = b"Google Chrome\n"
        with self.assertRaisesRegex(AssertionError, "no chrome version"):
            Patcher.get_version_from_executable("/usr/bin/google-chrome")


class TestFindChromedriverExecutable(unittest.TestCase):
    @patch("automation_entities.web_browser.patcher.IS_POSIX", True)
    @patch("automation_entities.web_browser.patcher.os.access", return_value=True)
    @patch("automation_entities.web_browser.patcher.os.path.exists", return_value=True)
    @patch.dict("os.environ", {"PATH": "/usr/bin:/usr/local/bin"}, clear=False)
    def test_finds_executable(
        self, mock_exists: MagicMock, mock_access: MagicMock
    ) -> None:
        path = Patcher.find_chromedriver_executable()
        self.assertIsNotNone(path)
        self.assertTrue(str(path).endswith("chromedriver"))

    @patch("automation_entities.web_browser.patcher.IS_POSIX", True)
    @patch("automation_entities.web_browser.patcher.os.path.exists", return_value=False)
    @patch.dict("os.environ", {"PATH": "/usr/bin"}, clear=False)
    def test_returns_none(self, mock_exists: MagicMock) -> None:
        self.assertIsNone(Patcher.find_chromedriver_executable())
