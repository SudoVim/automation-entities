from ..web_browser import _DRAIN_RECORDER_SCRIPT, _INSTALL_RECORDER_SCRIPT
from .common import WebBrowserTestCase

_ROUTES = [
    {
        "type": "pushState",
        "url": "https://example.com/checkout",
        "time": 1700000000000.5,
    },
    {
        "type": "mutation",
        "url": "https://example.com/checkout",
        "time": 1700000000100.0,
        "added": 2,
        "removed": 0,
        "attributes": 1,
    },
]


class TestRecordedEvents(WebBrowserTestCase):
    def test_not_installed_raises(self) -> None:
        with self.assertRaisesRegex(AssertionError, "page recorder is not installed"):
            self.web_browser.recorded_events()

        self.driver.execute_script.assert_not_called()
        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< recorded_events",
                        }
                    ],
                }
            ]
        )

    def test_returns_events_with_the_page_timestamps(self) -> None:
        self.web_browser._recorder_requested = True
        self.driver.execute_script.return_value = _ROUTES

        events = self.web_browser.recorded_events()

        self.assertEqual(_ROUTES, events)
        self.driver.execute_script.assert_called_once_with(_DRAIN_RECORDER_SCRIPT)
        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< recorded_events",
                            "subcontexts": [
                                {
                                    "message": ">>>",
                                    "log_messages": [
                                        "2 events",
                                        "pushState https://example.com/checkout "
                                        "time=1700000000000.5",
                                        "mutation https://example.com/checkout "
                                        "time=1700000000100.0 added=2 removed=0 "
                                        "attributes=1",
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ]
        )

    def test_empty_buffer_is_not_a_reinstall(self) -> None:
        self.web_browser._recorder_requested = True
        self.driver.execute_script.return_value = []

        self.assertEqual([], self.web_browser.recorded_events())
        self.driver.execute_script.assert_called_once_with(_DRAIN_RECORDER_SCRIPT)

    def test_missing_recorder_reinstalls_and_returns_the_new_buffer(self) -> None:
        self.web_browser._recorder_requested = True
        self.web_browser._recorder_mutations = True
        installed = {
            "type": "install",
            "url": "https://example.com/next",
            "time": 1700000001000.25,
        }
        self.driver.execute_script.side_effect = [
            None,
            {
                "installed": True,
                "mutations": True,
                "url": "https://example.com/next",
            },
            [installed],
        ]

        events = self.web_browser.recorded_events()

        self.assertEqual([installed], events)
        self.assertEqual(
            [
                (_DRAIN_RECORDER_SCRIPT,),
                (_INSTALL_RECORDER_SCRIPT, True),
                (_DRAIN_RECORDER_SCRIPT,),
            ],
            [item.args for item in self.driver.execute_script.call_args_list],
        )
        self.assert_subcontexts(
            [
                {
                    "message": "WebBrowser https://example.com:",
                    "subcontexts": [
                        {
                            "message": "<<< recorded_events",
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
                                                        "url=https://example.com/next",
                                                    ],
                                                }
                                            ],
                                        },
                                        {
                                            "message": ">>>",
                                            "log_messages": [
                                                "reinstalled after navigation",
                                                "1 events",
                                                "install https://example.com/next "
                                                "time=1700000001000.25",
                                            ],
                                        },
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ]
        )

    def test_reinstall_that_does_not_stick_raises(self) -> None:
        self.web_browser._recorder_requested = True
        self.driver.execute_script.side_effect = [
            None,
            {"installed": True, "mutations": False, "url": "https://example.com/"},
            None,
        ]

        with self.assertRaisesRegex(AssertionError, "page recorder did not install"):
            self.web_browser.recorded_events()

    def test_unexpected_payload_raises(self) -> None:
        self.web_browser._recorder_requested = True
        self.driver.execute_script.return_value = {"events": []}

        with self.assertRaisesRegex(
            AssertionError, "page recorder returned an unexpected event list"
        ):
            self.web_browser.recorded_events()

    def test_unexpected_event_raises(self) -> None:
        self.web_browser._recorder_requested = True
        self.driver.execute_script.return_value = ["pushState"]

        with self.assertRaisesRegex(
            AssertionError, "page recorder returned an unexpected event"
        ):
            self.web_browser.recorded_events()
