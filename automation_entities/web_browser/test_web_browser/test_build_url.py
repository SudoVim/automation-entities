from .common import WebBrowserTestCase


class TestBuildUrl(WebBrowserTestCase):
    def test_relative_path(self) -> None:
        self.assertEqual(
            "https://example.com/path/to/page",
            self.web_browser.build_url("/path/to/page"),
        )

    def test_relative_without_leading_slash(self) -> None:
        self.assertEqual(
            "https://example.com/path",
            self.web_browser.build_url("path"),
        )

    def test_absolute_url(self) -> None:
        self.assertEqual(
            "https://other.example.com/page",
            self.web_browser.build_url("https://other.example.com/page"),
        )

    def test_scheme_relative(self) -> None:
        # urlparse treats //host as netloc with empty scheme
        self.assertEqual(
            "//cdn.example.com/asset.js",
            self.web_browser.build_url("//cdn.example.com/asset.js"),
        )
