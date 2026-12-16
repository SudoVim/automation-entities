import unittest
from unittest.mock import MagicMock, patch

from ..context import Context
from ..entities import Entity, describe
from ..test_context import ContextTestCase


class BaseTestCase(ContextTestCase):
    entity: Entity

    def setUp(self) -> None:
        super().setUp()

        self.entity = Entity(self.context, "MyEntity")


class TestInteraction(BaseTestCase):
    def test_interaction(self) -> None:
        self.entity.interaction()

        self.assert_subcontexts(
            [
                {
                    "message": "MyEntity:",
                }
            ]
        )


class TestRequest(BaseTestCase):
    def test_no_message(self) -> None:
        sub_interaction = self.entity.request()
        self.assertEqual(self.context, sub_interaction.context)
        self.assertEqual(self.entity, sub_interaction.entity)

        self.assert_subcontexts(
            [
                {
                    "message": "<<<",
                }
            ]
        )

    def test_with_message(self) -> None:
        sub_interaction = self.entity.request("request message")
        self.assertEqual(self.context, sub_interaction.context)
        self.assertEqual(self.entity, sub_interaction.entity)

        self.assert_subcontexts(
            [
                {
                    "message": "<<< request message",
                }
            ]
        )


class TestResult(BaseTestCase):
    def test_no_message(self) -> None:
        sub_interaction = self.entity.result()
        self.assertEqual(self.context, sub_interaction.context)
        self.assertEqual(self.entity, sub_interaction.entity)

        self.assert_subcontexts(
            [
                {
                    "message": ">>>",
                }
            ]
        )

    def test_with_message(self) -> None:
        sub_interaction = self.entity.result("result message")
        self.assertEqual(self.context, sub_interaction.context)
        self.assertEqual(self.entity, sub_interaction.entity)

        self.assert_subcontexts(
            [
                {
                    "message": ">>> result message",
                }
            ]
        )


class TestBind(unittest.TestCase):
    def test_bind_stores_the_log_target(self) -> None:
        parent = Context(config_defaults={"shared": "parent"})
        child = parent.fork()
        child.config["shared"] = "child"
        child.config["only"] = "a"

        entity = Entity(child, "Browser")

        self.assertIs(parent, entity.context)
        self.assertIs(parent, entity.context.log_target)
        self.assertEqual("parent", entity.context.config["shared"])
        self.assertNotIn("only", entity.context.config)
        self.assertEqual("child", child.config["shared"])

    def test_bind_again_follows_the_new_trail(self) -> None:
        first = Context()
        second = Context()
        entity = Entity(first.fork(), "Browser")
        entity.bind(second.fork())

        self.assertIs(second, entity.context)

    def test_interaction_logs_on_the_log_target(self) -> None:
        parent = Context()
        child = parent.fork()
        entity = Entity(child, "Browser")

        with entity.interaction():
            self.assertEqual(1, parent.log_position)
            self.assertEqual(1, child.log_position)

        self.assertEqual(0, parent.log_position)
        self.assertIs(parent, entity.interaction().context)

    def test_request_result_and_describe_log_on_the_root(self) -> None:
        parent = Context(config_defaults={"shared": "parent"})
        child = parent.fork()
        child.config["only"] = "child"

        class Box(Entity):
            @describe
            def read(self) -> str:
                return "value"

        entity = Box(child, "box")
        request = entity.request("go")
        result = entity.result("ok")

        self.assertIs(parent, request.context)
        self.assertIs(parent, result.context)
        self.assertEqual("parent", entity.context.config["shared"])
        self.assertNotIn("only", entity.context.config)

        with request:
            self.assertEqual(1, parent.log_position)
        with result as logged:
            logged.log("done")
            self.assertEqual(1, parent.log_position)
        self.assertEqual("value", entity.read())
        self.assertEqual(0, parent.log_position)

    def test_assigning_context_skips_bind(self) -> None:
        parent = Context(config_defaults={"shared": "parent"})
        fork = parent.fork()
        fork.config["only"] = "fork"
        entity = Entity(parent, "Browser")
        entity.context = fork

        self.assertIs(fork, entity.context)
        self.assertEqual("fork", entity.context.config["only"])
        self.assertIs(parent, entity.request("go").context)
        self.assertIs(parent, entity.result("ok").context)
        with entity.interaction():
            self.assertEqual(1, parent.log_position)
        self.assertEqual(0, parent.log_position)


class TestSleep(BaseTestCase):
    @patch("time.sleep")
    def test_sleep(self, mock_sleep: MagicMock) -> None:
        self.entity.sleep(5.3)

        self.assert_subcontexts(
            [
                {
                    "message": "MyEntity:",
                    "subcontexts": [
                        {
                            "message": "<<< sleep 5.3",
                        }
                    ],
                }
            ]
        )

        mock_sleep.assert_called_once_with(5.3)
