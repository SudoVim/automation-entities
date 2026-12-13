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
        # The only surface FanoutContext calls. A real emitter prints or writes a file.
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
            # stdout and every emitter see the same line.
            super().log(message)
            for emitter in self.emitters:
                emitter.log_message(message)

        def subcontext(self, message: str) -> "FanoutSubcontext":
            # Log the header at the current indent. __enter__ deepens the trail.
            # Do not call self.log here: that would notify each emitter twice.
            super().log(message)
            for emitter in self.emitters:
                emitter.log_message(message)
            return FanoutSubcontext(self, self)


    class FanoutSubcontext(Subcontext):
        def __init__(self, context: Context, owner: FanoutContext):
            super().__init__(context)
            self.owner = owner

        def __enter__(self) -> "FanoutSubcontext":
            # super increments log_position. Emitters move in with it.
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

    # The header names the phase, so a failure in the trail shows which one it was.
    with task.context.subcontext(f"setup {task}"):
        task.setup()
    with task.context.subcontext(f"run {task}"):
        task.run()

