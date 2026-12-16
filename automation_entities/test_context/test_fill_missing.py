import unittest

from ..context import Config


class TestFillMissing(unittest.TestCase):
    def test_copies_missing_key(self) -> None:
        config = Config(defaults={"shared": "parent"})
        config.fill_missing({"shared": "from-child", "only_child": "a"})

        self.assertEqual("parent", config["shared"])
        self.assertEqual("a", config["only_child"])

    def test_keeps_existing_scalar_inside_nested_mapping(self) -> None:
        config = Config(defaults={"nested": {"a": 1, "shared": "parent"}})
        incoming = {"nested": {"a": 9, "shared": "from-child", "added": 3}}
        config.fill_missing(incoming)

        self.assertEqual({"a": 1, "shared": "parent", "added": 3}, config["nested"])
        self.assertIsNot(incoming["nested"], config["nested"])

    def test_keeps_scalar_when_incoming_value_is_a_mapping(self) -> None:
        config = Config(defaults={"key": "scalar"})
        config.fill_missing({"key": {"a": 1}})
        self.assertEqual("scalar", config["key"])

    def test_keeps_mapping_when_incoming_value_is_a_scalar(self) -> None:
        config = Config(defaults={"key": {"a": 1}})
        config.fill_missing({"key": "scalar"})
        self.assertEqual({"a": 1}, config["key"])

    def test_copied_value_is_not_the_caller_object(self) -> None:
        config = Config()
        incoming = {"fresh": {"x": 1}}
        config.fill_missing(incoming)

        incoming["fresh"]["x"] = 2
        self.assertEqual({"x": 1}, config["fresh"])
        self.assertIsNot(incoming["fresh"], config["fresh"])

    def test_keeps_existing_none_and_does_not_merge_lists(self) -> None:
        config = Config(defaults={"empty": None, "items": [1]})
        incoming = {"empty": "filled", "items": [2], "added": [3]}
        config.fill_missing(incoming)

        self.assertIsNone(config["empty"])
        self.assertEqual([1], config["items"])
        self.assertEqual([3], config["added"])
        self.assertIsNot(incoming["added"], config["added"])

    def test_empty_defaults(self) -> None:
        config = Config(defaults={"key": "val"})
        config.fill_missing({})
        self.assertEqual({"key": "val"}, dict(config))
