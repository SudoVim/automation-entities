from ..web_browser import WebBrowser
from .common import WebBrowserTestCase


class TestComparePage(WebBrowserTestCase):
    def test_wrong_scheme(self) -> None:
        self.driver.current_url = "http://example.com/page"

        with self.web_browser.result() as result:
            self.assertFalse(self.web_browser.compare_page(result, "/page"))

        self.assert_subcontexts(
            [
                {
                    "message": ">>>",
                    "log_messages": [
                        "URL: http://example.com/page",
                    ],
                }
            ]
        )

    def test_wrong_netloc(self) -> None:
        self.driver.current_url = "https://subdomain.example.com/page"

        with self.web_browser.result() as result:
            self.assertFalse(self.web_browser.compare_page(result, "/page"))

        self.assert_subcontexts(
            [
                {
                    "message": ">>>",
                    "log_messages": [
                        "URL: https://subdomain.example.com/page",
                    ],
                }
            ]
        )

    def test_wrong_path(self) -> None:
        self.driver.current_url = "https://example.com/wrong"

        with self.web_browser.result() as result:
            self.assertFalse(self.web_browser.compare_page(result, "/page"))

        self.assert_subcontexts(
            [
                {
                    "message": ">>>",
                    "log_messages": [
                        "URL: https://example.com/wrong",
                    ],
                }
            ]
        )

    def test_success(self) -> None:
        self.driver.current_url = "https://example.com/page"

        with self.web_browser.result() as result:
            self.assertTrue(self.web_browser.compare_page(result, "/page"))

        self.assert_subcontexts(
            [
                {
                    "message": ">>>",
                    "log_messages": [
                        "URL: https://example.com/page",
                    ],
                }
            ]
        )

    def test_trim_trailing_current_url(self) -> None:
        self.driver.current_url = "https://example.com/page/"

        with self.web_browser.result() as result:
            self.assertTrue(self.web_browser.compare_page(result, "/page"))

        self.assert_subcontexts(
            [
                {
                    "message": ">>>",
                    "log_messages": [
                        "URL: https://example.com/page/",
                    ],
                }
            ]
        )

    def test_trim_trailing_path(self) -> None:
        self.driver.current_url = "https://example.com/page"

        with self.web_browser.result() as result:
            self.assertTrue(self.web_browser.compare_page(result, "/page/"))

        self.assert_subcontexts(
            [
                {
                    "message": ">>>",
                    "log_messages": [
                        "URL: https://example.com/page",
                    ],
                }
            ]
        )

    def test_success_baseurl(self) -> None:
        self.driver.current_url = "https://subdomain.example.com/page"

        with self.web_browser.result() as result:
            self.assertTrue(
                self.web_browser.compare_page(
                    result, "/page", baseurl="https://subdomain.example.com"
                )
            )

        self.assert_subcontexts(
            [
                {
                    "message": ">>>",
                    "log_messages": [
                        "URL: https://subdomain.example.com/page",
                    ],
                }
            ]
        )

    def test_page_host_alias(self) -> None:
        self.web_browser.page_hosts = ("www.example.com",)
        self.driver.current_url = "https://www.example.com/page"

        with self.web_browser.result() as result:
            self.assertTrue(self.web_browser.compare_page(result, "/page"))

        self.assert_subcontexts(
            [
                {
                    "message": ">>>",
                    "log_messages": [
                        "URL: https://www.example.com/page",
                    ],
                }
            ]
        )

    def test_page_host_alias_keeps_base_host(self) -> None:
        self.web_browser.page_hosts = ("www.example.com",)
        self.driver.current_url = "https://example.com/page"

        with self.web_browser.result() as result:
            self.assertTrue(self.web_browser.compare_page(result, "/page"))

    def test_page_host_alias_still_rejects_other_hosts(self) -> None:
        self.web_browser.page_hosts = ("www.example.com",)
        self.driver.current_url = "https://evil.example.com/page"

        with self.web_browser.result() as result:
            self.assertFalse(self.web_browser.compare_page(result, "/page"))

    def test_page_host_alias_rejects_other_scheme(self) -> None:
        self.web_browser.page_hosts = ("www.example.com",)
        self.driver.current_url = "http://www.example.com/page"

        with self.web_browser.result() as result:
            self.assertFalse(self.web_browser.compare_page(result, "/page"))

    def test_page_host_alias_ignores_other_baseurl(self) -> None:
        self.web_browser.page_hosts = ("www.example.com",)
        self.driver.current_url = "https://www.example.com/page"

        with self.web_browser.result() as result:
            self.assertFalse(
                self.web_browser.compare_page(
                    result, "/page", baseurl="https://other.example.com"
                )
            )

    def test_page_hosts_stored_as_tuple(self) -> None:
        browser = WebBrowser(
            self.context,
            self.baseurl,
            page_hosts=["www.example.com"],
        )
        self.assertEqual(("www.example.com",), browser.page_hosts)
        self.assertIsNone(browser._driver)
