import unittest
from unittest.mock import MagicMock, patch

from ..context import Context, Subcontext


class _RecordingSubcontext(Subcontext):
    """Distinct subclass so the test can see which span class was used."""


class TestFork(unittest.TestCase):
    def test_config_is_a_deep_copy(self) -> None:
        parent = Context(
            config_defaults={"nested": {"a": 1}, "shared": "parent"},
        )
        child = parent.fork()

        self.assertIsNot(parent.config, child.config)
        self.assertIsNot(parent.config["nested"], child.config["nested"])
        self.assertEqual({"a": 1}, child.config["nested"])
        self.assertEqual("parent", child.config["shared"])

        child.config["nested"]["b"] = 2
        child.config["shared"] = "child"
        child.config["only"] = "c"

        self.assertEqual({"a": 1}, parent.config["nested"])
        self.assertEqual("parent", parent.config["shared"])
        self.assertNotIn("only", parent.config)

    def test_fill_missing_does_not_overwrite_parent_or_copied_values(self) -> None:
        parent = Context(config_defaults={"shared": "parent", "nested": {"a": 1}})
        child = parent.fork()
        child.config.fill_missing(
            {"shared": "from-child", "only_child": "a", "nested": {"a": 9, "c": 3}}
        )

        self.assertEqual("parent", child.config["shared"])
        self.assertEqual("a", child.config["only_child"])
        self.assertEqual({"a": 1, "c": 3}, child.config["nested"])
        self.assertEqual("parent", parent.config["shared"])
        self.assertEqual({"a": 1}, parent.config["nested"])
        self.assertNotIn("only_child", parent.config)
        self.assertIsNot(parent.config["nested"], child.config["nested"])

    def test_span_stack_is_shared(self) -> None:
        parent = Context()
        child = parent.fork()

        with parent.subcontext("outer"):
            self.assertEqual(1, parent.log_position)
            self.assertEqual(1, child.log_position)
            with child.subcontext("inner"):
                self.assertEqual(2, parent.log_position)
                self.assertEqual(2, child.log_position)

        self.assertEqual(0, parent.log_position)
        self.assertEqual(0, child.log_position)

    @patch("builtins.print")
    def test_child_log_uses_parent_indent(self, mock_print: MagicMock) -> None:
        parent = Context()
        child = parent.fork()

        with parent.subcontext("outer"):
            child.log("from child")

        mock_print.assert_any_call("outer")
        mock_print.assert_any_call("    from child")

    def test_log_target_is_the_shared_span_owner(self) -> None:
        parent = Context()
        left = parent.fork()
        right = parent.fork()
        grandchild = left.fork()

        self.assertIs(parent, parent.log_target)
        self.assertIs(parent, left.log_target)
        self.assertIs(parent, right.log_target)
        self.assertIs(parent, grandchild.log_target)

    def test_fork_of_fork_shares_the_same_stack(self) -> None:
        parent = Context()
        left = parent.fork()
        right = left.fork()

        with right.subcontext("inner"):
            self.assertEqual(1, parent.log_position)
            self.assertEqual(1, left.log_position)
            self.assertEqual(1, right.log_position)

    def test_subcontext_uses_the_owner_class(self) -> None:
        parent = Context(subcontext_class=_RecordingSubcontext)
        child = parent.fork()
        span = child.subcontext("header")

        self.assertIsInstance(span, _RecordingSubcontext)
        self.assertIs(parent, span.context)

    def test_writing_a_key_leaves_the_parent_file_alone(self) -> None:
        parent = Context(config_defaults={"shared": "parent"})
        parent.config.filepath = "parent.json"
        child = parent.fork()

        with patch("builtins.open") as mock_open:
            child.config["shared"] = "child"
            child.config["only"] = "a"
            self.assertIsNone(child.config.filepath)
            with self.assertRaisesRegex(
                AssertionError, "filepath must be set before calling persist"
            ):
                child.config.persist()
            mock_open.assert_not_called()

        self.assertEqual("parent", parent.config["shared"])
        self.assertNotIn("only", parent.config)
        self.assertEqual("parent.json", parent.config.filepath)

    def test_subclass_fork_keeps_the_class(self) -> None:
        class Marked(Context):
            def __init__(self) -> None:
                super().__init__(config_defaults={"shared": "parent"})
                self.marker = "marked"
                self.notes: list[str] = []

            def log(self, message: str) -> None:
                self.notes.append(message)
                super().log(message)

        parent = Marked()
        parent.config.filepath = "parent.json"
        child = parent.fork()

        self.assertIsInstance(child, Marked)
        self.assertEqual("marked", child.marker)
        self.assertIsNone(child.config.filepath)
        self.assertIsNot(parent.config, child.config)
        self.assertEqual("parent", child.config["shared"])

        child.log("from child")
        self.assertEqual(["from child"], parent.notes)

    @patch("builtins.open")
    @patch("os.path")
    @patch("json.dump")
    @patch("json.load")
    def test_set_config_file_reads_without_writing(
        self,
        mock_json_load: MagicMock,
        mock_json_dump: MagicMock,
        mock_path: MagicMock,
        mock_open: MagicMock,
    ) -> None:
        mock_path.isfile.return_value = True
        mock_fobj = MagicMock()
        mock_open.return_value = mock_fobj
        mock_fobj.__enter__.return_value = mock_fobj
        mock_json_load.return_value = {"from_file": "file", "shared": "file"}

        parent = Context(config_defaults={"shared": "parent", "nested": {"a": 1}})
        child = parent.fork()
        child.set_config_file("child.json")

        mock_open.assert_called_once_with("child.json")
        mock_json_dump.assert_not_called()
        self.assertEqual("child.json", child.config.filepath)
        self.assertEqual("file", child.config["shared"])
        self.assertEqual("file", child.config["from_file"])
        self.assertEqual("parent", parent.config["shared"])
        self.assertIsNone(parent.config.filepath)

        child.config.persist()
        mock_open.assert_any_call("child.json", "w")
        mock_json_dump.assert_called_once_with(
            {"shared": "file", "nested": {"a": 1}, "from_file": "file"},
            mock_fobj,
            sort_keys=True,
            indent=4,
        )

    @patch("builtins.open")
    @patch("os.path")
    @patch("json.dump")
    def test_owner_set_config_file_still_writes(
        self, mock_json_dump: MagicMock, mock_path: MagicMock, mock_open: MagicMock
    ) -> None:
        mock_path.isfile.return_value = False
        mock_fobj = MagicMock()
        mock_open.return_value = mock_fobj
        mock_fobj.__enter__.return_value = mock_fobj

        parent = Context(config_defaults={"shared": "parent"})
        parent.set_config_file("parent.json")

        mock_open.assert_called_once_with("parent.json", "w")
        mock_json_dump.assert_called_once()
