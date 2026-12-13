from .common import ElementTestCase


class TestIterElements(ElementTestCase):
    def test_empty(self) -> None:
        elements = list(self.element.iter_elements("//div"))
        self.assertEqual([], elements)

        self.assert_subcontexts(
            [
                {
                    "message": "<common />:",
                    "subcontexts": [
                        {
                            "message": "<<< iter_elements //div",
                            "subcontexts": [
                                {
                                    "message": ">>>",
                                }
                            ],
                        }
                    ],
                }
            ]
        )

        self.mock_element.find_elements.assert_called_once_with("xpath", "//div")

    def test_with_elements(self) -> None:
        e1 = self.create_element_mock()
        e2 = self.create_element_mock()
        self.mock_element.find_elements.return_value = [e1, e2]

        elements = list(self.element.iter_elements("//div"))
        self.assertEqual(2, len(elements))
        self.assertEqual(e1, elements[0].element)
        self.assertEqual(e2, elements[1].element)

        self.assert_subcontexts(
            [
                {
                    "message": "<common />:",
                    "subcontexts": [
                        {
                            "message": "<<< iter_elements //div",
                            "subcontexts": [
                                {
                                    "message": ">>>",
                                    "log_messages": ["<element />", "<element />"],
                                }
                            ],
                        }
                    ],
                }
            ]
        )
