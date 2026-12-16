=======================
A context that fans out
=======================

Register a :class:`~automation_entities.context.ContextListener` on the
context. One call notifies each listener of a single event: a message
with a level, a span enter, the matching span exit, a file artifact, or
a structured result. Subclassing
:class:`~automation_entities.context.Context` is not required.
``subcontext_class`` remains available when the span object itself has
to change.

The context still prints the indented trail. A listener that wants its
own copy prints from ``log_message`` only. The span header is that
message. ``enter_span`` is the same header again as a depth change, so
printing both records the line twice. ``request`` prints a header
without entering the block, and that line is only a message.

.. code-block:: python

    from automation_entities.context import Context, ContextListener, LogLevel


    class Memory(ContextListener):
        def __init__(self) -> None:
            self.events: list[tuple[str, object]] = []

        def log_message(self, level: LogLevel, message: str) -> None:
            self.events.append(("message", (level, message)))

        def enter_span(self, level: LogLevel, message: str) -> None:
            # Same text as the log_message just recorded. Kept for the tree.
            self.events.append(("enter", (level, message)))

        def exit_span(self, depth: int) -> None:
            # depth is the indent to restore, not the span's severity.
            self.events.append(("exit", depth))

        def log_result(self, result: object) -> None:
            self.events.append(("result", result))


    context = Context()
    listener = Memory()
    context.add_listener(listener)
    context.log("ready", level="info")
    with context.subcontext("setup Download", level="procedure"):
        context.log_result({"status": "saved"})

Levels are ``debug``, ``procedure``, ``info``, ``skip``, ``success``,
``error``, ``fail``, and ``catastrophic``. A task runner keeps its own
destination classes and registers them. Procedure headers name the phase:

.. code-block:: python

    with task.context.subcontext(f"setup {task}", level="procedure"):
        task.setup()
    with task.context.subcontext(f"run {task}", level="procedure"):
        task.run()
