from .common import ElementTestCase


class TestGetText(ElementTestCase):
    def test_get_text(self) -> None:
        self.mock_element.text = "Hello world"

        text = self.element.get_text()
        self.assertEqual("Hello world", text)

        self.assert_subcontexts(
            [
                {
                    "message": "<common />:",
                    "subcontexts": [
                        {
                            "message": "<<< text",
                            "subcontexts": [
                                {
                                    "message": ">>>",
                                    "log_messages": ["Hello world"],
                                }
                            ],
                        }
                    ],
                }
            ]
        )
