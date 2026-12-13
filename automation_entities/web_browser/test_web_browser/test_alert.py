from .common import WebBrowserTestCase


class TestGetAlertText(WebBrowserTestCase):
    def test_get_alert_text(self) -> None:
        self.driver.switch_to.alert.text = "Are you sure?"

        text = self.web_browser.get_alert_text()
        self.assertEqual("Are you sure?", text)

        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< alert_text",
                            "subcontexts": [
                                {
                                    "message": ">>>",
                                    "log_messages": ["Are you sure?"],
                                }
                            ],
                        }
                    ],
                }
            ]
        )


class TestAcceptAlert(WebBrowserTestCase):
    def test_accept_alert(self) -> None:
        self.web_browser.accept_alert()

        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< accept_alert",
                        }
                    ],
                }
            ]
        )
        self.driver.switch_to.alert.accept.assert_called_once_with()


class TestDismissAlert(WebBrowserTestCase):
    def test_dismiss_alert(self) -> None:
        self.web_browser.dismiss_alert()

        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< dismiss_alert",
                        }
                    ],
                }
            ]
        )
        self.driver.switch_to.alert.dismiss.assert_called_once_with()
