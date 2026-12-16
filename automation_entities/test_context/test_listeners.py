import io
import unittest
from unittest.mock import MagicMock, patch

from ..context import Context, ContextListener, LogLevel, Subcontext
from ..entities import Entity, describe
from ..rest import RestEntity


class Recording(ContextListener):
    def __init__(self) -> None:
        self.messages: list[tuple[LogLevel, str]] = []
        self.enters: list[tuple[LogLevel, str]] = []
        self.exits: list[int] = []
        self.results: list[object] = []
        self.files: list[tuple[str, str, str, io.StringIO]] = []

    def log_message(self, level: LogLevel, message: str) -> None:
        self.messages.append((level, message))

    def enter_span(self, level: LogLevel, message: str) -> None:
        self.enters.append((level, message))

    def exit_span(self, depth: int) -> None:
        self.exits.append(depth)

    def open_file(self, description: str, extension: str, mode: str) -> io.StringIO:
        handle = io.StringIO()
        self.files.append((description, extension, mode, handle))
        return handle

    def log_result(self, result: object) -> None:
        self.results.append(result)


class _Described(Entity):
    @describe
    def read(self) -> str:
        return "value"


class TestListeners(unittest.TestCase):
    def setUp(self) -> None:
        self.context = Context()
        self.heard = Recording()
        self.context.add_listener(self.heard)

    def test_log_notifies_once_and_still_prints(self) -> None:
        with patch("builtins.print") as mock_print:
            self.context.log("ready", level="info")
            self.context.log("bad", level=LogLevel.ERROR)

        mock_print.assert_any_call("ready")
        mock_print.assert_any_call("bad")
        self.assertEqual(
            [(LogLevel.INFO, "ready"), (LogLevel.ERROR, "bad")],
            self.heard.messages,
        )

    def test_unknown_level(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown log level 'nope'"):
            self.context.log("ready", level="nope")

        self.assertEqual([], self.heard.messages)

    def test_span_header_is_a_message_and_enter_restores_depth(self) -> None:
        with patch("builtins.print"):
            with self.context.subcontext("setup Download", level="procedure"):
                self.context.log("inside")
                with self.context.subcontext("inner"):
                    pass

        self.assertEqual(
            [
                (LogLevel.PROCEDURE, "setup Download"),
                (LogLevel.INFO, "inside"),
                (LogLevel.INFO, "inner"),
            ],
            self.heard.messages,
        )
        self.assertEqual(
            [
                (LogLevel.PROCEDURE, "setup Download"),
                (LogLevel.INFO, "inner"),
            ],
            self.heard.enters,
        )
        self.assertEqual([1, 0], self.heard.exits)

    def test_duplicate_registration_is_ignored(self) -> None:
        self.context.add_listener(self.heard)
        self.context.log("once")
        self.assertEqual([(LogLevel.INFO, "once")], self.heard.messages)

    def test_fork_shares_the_listener_list(self) -> None:
        child = self.context.fork()
        other = Recording()
        child.add_listener(other)

        child.log("from-child", level="debug")
        self.context.log_result({"status": "saved"})
        with child.log_file("shot", "txt") as handle:
            written = handle.write("pixels")
            # close() on the way out closes the listener files.
            heard_text = self.heard.files[0][3].getvalue()
            other_text = other.files[0][3].getvalue()

        self.assertEqual(6, written)
        self.assertEqual([(LogLevel.DEBUG, "from-child")], self.heard.messages)
        self.assertEqual([(LogLevel.DEBUG, "from-child")], other.messages)
        self.assertEqual([{"status": "saved"}], self.heard.results)
        self.assertEqual([{"status": "saved"}], other.results)
        self.assertEqual("pixels", heard_text)
        self.assertEqual("pixels", other_text)
        self.assertEqual(("shot", "txt", "w"), self.heard.files[0][:3])

    def test_skipped_file_is_still_writable(self) -> None:
        class Discard(ContextListener):
            def open_file(self, description: str, extension: str, mode: str) -> None:
                return None

        self.context.add_listener(Discard())
        handle = self.context.log_file("shot", "txt")
        self.assertEqual(4, handle.write("data"))
        self.assertEqual("data", self.heard.files[0][3].getvalue())
        handle.close()

    def test_entity_emits_span_and_message(self) -> None:
        entity = Entity(self.context.fork(), "Browser")
        with entity.result("ok") as result:
            result.log("done")

        self.assertEqual([(LogLevel.INFO, ">>> ok")], self.heard.enters)
        self.assertEqual(
            [(LogLevel.INFO, ">>> ok"), (LogLevel.INFO, "done")],
            self.heard.messages,
        )
        self.assertEqual([0], self.heard.exits)
        self.assertIs(self.context, entity.context)

    def test_describe_header_is_only_a_span(self) -> None:
        _Described(self.context, "box").read()
        self.assertEqual([(LogLevel.INFO, "_Described.read():")], self.heard.enters)
        self.assertEqual(
            [
                (LogLevel.INFO, "_Described.read():"),
                (LogLevel.INFO, "Return: 'value'"),
            ],
            self.heard.messages,
        )

    @patch("automation_entities.rest.requests.Session")
    def test_rest_body_is_a_message(self, Session: MagicMock) -> None:
        prepared = MagicMock()
        prepared.method = "POST"
        prepared.url = "https://api.example.com/v1/items"
        response = MagicMock()
        response.content = b'{"ok": true}'
        Session.return_value.send.return_value = response

        rest = RestEntity(self.context, "https://api.example.com/")
        self.assertIs(response, rest.send_request(prepared))

        self.assertIn((LogLevel.INFO, "https://api.example.com/:"), self.heard.enters)
        self.assertIn((LogLevel.INFO, ">>>"), self.heard.enters)
        self.assertNotIn(
            (LogLevel.INFO, "<<< POST https://api.example.com/v1/items"),
            self.heard.enters,
        )
        self.assertIn(
            (LogLevel.INFO, "<<< POST https://api.example.com/v1/items"),
            self.heard.messages,
        )
        self.assertIn((LogLevel.INFO, '{"ok": true}'), self.heard.messages)

    def test_span_log_can_set_a_level(self) -> None:
        with self.context.subcontext("block") as span:
            span.log("deep", level="debug")

        self.assertIn((LogLevel.DEBUG, "deep"), self.heard.messages)

    def test_one_listener_failing_does_not_skip_the_next(self) -> None:
        class Boom(ContextListener):
            def log_message(self, level: LogLevel, message: str) -> None:
                raise RuntimeError("listener failed")

            def enter_span(self, level: LogLevel, message: str) -> None:
                raise RuntimeError("enter failed")

        self.context.add_listener(Boom())
        other = Recording()
        self.context.add_listener(other)

        with self.context.subcontext("block"):
            self.context.log("inside")

        self.assertEqual(0, self.context.log_position)
        self.assertIn((LogLevel.INFO, "inside"), other.messages)
        self.assertIn((LogLevel.INFO, "block"), other.enters)
        self.assertEqual([0], other.exits)

    def test_enter_failure_restores_the_indent(self) -> None:
        with patch.object(
            self.context, "_notify_enter", side_effect=RuntimeError("boom")
        ):
            with self.assertRaisesRegex(RuntimeError, "boom"):
                with self.context.subcontext("block"):
                    pass

        self.assertEqual(0, self.context.log_position)

    def test_legacy_log_override_accepts_one_argument(self) -> None:
        class Legacy(Context):
            def __init__(self) -> None:
                super().__init__()
                self.seen: list[str] = []

            def log(self, message: str) -> None:
                self.seen.append(message)
                super().log(message)

            def subcontext(self, message: str) -> Subcontext:
                return super().subcontext(message)

        legacy = Legacy()
        legacy.add_listener(self.heard)
        with legacy.subcontext("block"):
            legacy.log("inside")
        child = legacy.fork()
        child.log("from child")

        self.assertEqual(["block", "inside", "from child"], legacy.seen)
        self.assertIn((LogLevel.INFO, "inside"), self.heard.messages)
        self.assertIn((LogLevel.INFO, "from child"), self.heard.messages)

    def test_equal_listeners_are_both_kept(self) -> None:
        class Same(ContextListener):
            def __init__(self) -> None:
                self.count = 0

            def __eq__(self, other: object) -> bool:
                return isinstance(other, Same)

            def log_message(self, level: LogLevel, message: str) -> None:
                self.count += 1

        first = Same()
        second = Same()
        self.context.add_listener(first)
        self.context.add_listener(second)
        self.context.log("once")

        self.assertEqual(1, first.count)
        self.assertEqual(1, second.count)

    def test_close_continues_after_one_handle_fails(self) -> None:
        class Bad(io.StringIO):
            def close(self) -> None:
                super().close()
                raise RuntimeError("close failed")

        class OpensBad(ContextListener):
            def open_file(self, description: str, extension: str, mode: str) -> Bad:
                return Bad()

        other = Recording()
        self.context.add_listener(OpensBad())
        self.context.add_listener(other)
        handle = self.context.log_file("shot", "txt")
        handle.write("pixels")
        with self.assertRaisesRegex(RuntimeError, "close failed"):
            handle.close()

        self.assertTrue(other.files[0][3].closed)

    def test_binary_log_file_writes_bytes(self) -> None:
        class Binary(ContextListener):
            def __init__(self) -> None:
                self.handle = io.BytesIO()
                self.opened: list[tuple[str, str, str]] = []

            def open_file(
                self, description: str, extension: str, mode: str
            ) -> io.BytesIO | None:
                self.opened.append((description, extension, mode))
                if "b" not in mode:
                    return None
                return self.handle

        class TextOnly(ContextListener):
            def open_file(self, description: str, extension: str, mode: str) -> None:
                return None

        context = Context()
        binary = Binary()
        context.add_listener(TextOnly())
        context.add_listener(binary)

        with context.log_file("shot", "png", "wb") as handle:
            written = handle.write(b"\x89PNG")
            # close() on the way out closes the listener file.
            stored = binary.handle.getvalue()

        self.assertEqual(4, written)
        self.assertEqual(b"\x89PNG", stored)
        self.assertEqual([("shot", "png", "wb")], binary.opened)

    def test_binary_log_file_without_a_listener_discards_bytes(self) -> None:
        context = Context()
        with context.log_file("shot", "png", "wb") as handle:
            self.assertEqual(4, handle.write(b"\x89PNG"))
