=======================
A context that fans out
=======================

A task runner subclasses :class:`~automation_entities.context.Context` so one
log call reaches every configured emitter, and subclasses
:class:`~automation_entities.context.Subcontext` so entering and leaving a
block moves every emitter together. The emitter here is only the interface
those overrides call.

.. code-block:: python

    from typing import Any, Protocol

    from automation_entities.context import Context, Subcontext


    class Emitter(Protocol):
        def log_message(self, message: str) -> None: ...
        def push(self) -> None: ...
        def pop(self, level: int) -> None: ...


    class FanoutContext(Context):
        def __init__(self, config_defaults: dict | None = None):
            super().__init__(config_defaults)
            self.emitters: list[Emitter] = []

        def add_emitter(self, emitter: Emitter) -> None:
            self.emitters.append(emitter)

        def log(self, message: str) -> None:
            super().log(message)
            for emitter in self.emitters:
                emitter.log_message(message)

        def subcontext(self, message: str) -> "FanoutSubcontext":
            # Log the header at the current indent, then let __enter__
            # deepen the trail. Emitters see the same header.
            super().log(message)
            for emitter in self.emitters:
                emitter.log_message(message)
            return FanoutSubcontext(self, self)


    class FanoutSubcontext(Subcontext):
        def __init__(self, context: Context, owner: FanoutContext):
            super().__init__(context)
            self.owner = owner

        def __enter__(self) -> "FanoutSubcontext":
            _ = super().__enter__()
            for emitter in self.owner.emitters:
                emitter.push()
            return self

        def __exit__(self, *args: Any) -> None:
            super().__exit__(*args)
            # log_position is back to the outer level after the super call.
            for emitter in self.owner.emitters:
                emitter.pop(self.owner.log_position)

Tasks then log procedure, success, and failure text on that context, and wrap
``setup`` and ``run`` in a subcontext:

.. code-block:: python

    with task.context.subcontext(f"setup {task}"):
        task.setup()
    with task.context.subcontext(f"run {task}"):
        task.run()

