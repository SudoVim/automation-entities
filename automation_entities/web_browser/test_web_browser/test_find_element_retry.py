from unittest.mock import MagicMock, patch

from ...utils import TryAgain
from ..web_browser import Element
from .common import WebBrowserTestCase


class TestFindElementRetry(WebBrowserTestCase):
    @patch("automation_entities.web_browser.web_browser.try_timeout")
    def test(self, try_timeout: MagicMock) -> None:
        element = Element(self.context, self.create_element_mock())
        try_timeout.return_value = element
        fcn = MagicMock(name="match_fcn")

        cmp_element = self.web_browser.find_element_retry("//div", fcn, timeout=5)
        self.assertEqual(element, cmp_element)

        self.assert_subcontexts(
            [
                {
                    "message": f"WebBrowser.find_element_retry('//div', {repr(fcn)}, timeout=5):",
                    "log_messages": ["Return: <element />"],
                }
            ]
        )

        self.assertEqual(1, len(try_timeout.mock_calls))
        self.assertEqual({"timeout": 5}, try_timeout.mock_calls[0].kwargs)
        self.assertTrue(callable(try_timeout.mock_calls[0].args[0]))

    @patch("automation_entities.web_browser.web_browser.try_timeout")
    def test_find_callback(self, try_timeout: MagicMock) -> None:
        matching = Element(self.context, self.create_element_mock())
        other = Element(self.context, self.create_element_mock())
        try_timeout.side_effect = lambda fcn, **kwds: fcn()

        with patch.object(
            self.web_browser, "get_elements", return_value=[other, matching]
        ):
            result = self.web_browser.find_element_retry(
                "//div", lambda e: e is matching
            )

        self.assertEqual(matching, result)

    @patch("automation_entities.web_browser.web_browser.try_timeout")
    def test_find_callback_raises_try_again(self, try_timeout: MagicMock) -> None:
        try_timeout.side_effect = lambda fcn, **kwds: fcn()

        with patch.object(self.web_browser, "get_elements", return_value=[]):
            with self.assertRaises(TryAgain):
                self.web_browser.find_element_retry("//div", lambda e: True)
