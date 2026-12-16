"""
An entity is something that can be interacted with. This abstraction will be
used as a way to log interactions with remote components.
"""

import functools
import time
from typing import Any, Callable, Optional, TypeVar

from selenium.common.exceptions import StaleElementReferenceException

from .context import Context, Subcontext

D = TypeVar("D", bound=Callable)


def describe(fcn: D) -> D:
    """
    Decorator for :class:`Entity` instance methods that will describe the
    method call to the entity's context on entrance and print its return
    value on exit.

    Reading the return value for that log can touch a live DOM node. If
    that read raises ``StaleElementReferenceException``, the log records
    ``<stale>`` and the return value is still returned. The read happens
    after the method has finished, outside any ``try_timeout`` that ignored
    the stale element while the method was running.
    """

    @functools.wraps(fcn)
    def inner(self: "Entity", *args, **kwds) -> Any:
        assert isinstance(self, Entity), "received invalid 'self' value type"

        arg_toks = [repr(a) for a in args] + [f"{k}={repr(v)}" for k, v in kwds.items()]
        arg_str = ", ".join(arg_toks)
        if len(arg_str) > 100:
            arg_str = arg_str[:97] + "..."
        # bind stored the log target. This hop still finds it when
        # entity.context was assigned directly and bind was skipped.
        with self.context.log_target.subcontext(
            f"{fcn.__qualname__}({arg_str}):"
        ) as sctx:
            ret = fcn(self, *args, **kwds)
            try:
                ret_str = repr(ret)
            except StaleElementReferenceException:
                ret_str = "<stale>"
            if len(ret_str) > 100:
                ret_str = ret_str[:97] + "..."
            sctx.log(f"Return: {ret_str}")
            return ret

    return inner


class SubInteraction(object):
    """
    Context manager that surrounds a sub-interaction of an entity. This
    class shouldn't be instantiated on its own but should instead be
    returned by calling :meth:`Entity.request` or :meth:`Entity.result`.

    .. automethod:: log
    """

    context: Context
    entity: "Entity"

    def __init__(
        self,
        context: Context,
        entity: "Entity",
        delimeter: str,
        message: Optional[str] = None,
    ):
        self.context = context
        self.entity = entity

        text = delimeter
        if message:
            text += f" {message}"

        self.subcontext = self.context.subcontext(text)

    def __enter__(self) -> "SubInteraction":
        self.subcontext.__enter__()
        return self

    def __exit__(self, *args, **kwds) -> None:
        self.subcontext.__exit__(*args, **kwds)

    def log(self, msg: str) -> None:
        """
        log given *msg* as a result of an interaction with an entity
        """
        self.subcontext.log(msg)


class Entity(object):
    """
    This class serves as a base for any object who's purpose is to interact
    with an entity for automation purposes. With this class, any interaction
    with the entity can be described in such a way where the automated
    routine can be debugged after the fact without the need to reproduce it.

    :param Context context: context to associate with this entity. Logging
        uses that context's log target, and listeners registered there
        receive each interaction, request, and result.
    :param str name: name of this entity to use in logging

    .. autoattribute:: context
    .. autoattribute:: name

    .. automethod:: bind
    .. automethod:: interaction
    .. automethod:: request
    .. automethod:: result
    .. automethod:: sleep
    """

    #: object representing the relevant context for this entity
    context: Context

    #: name of the entity
    name: str

    def __init__(self, context: Context, name: str):
        self.name = name
        self.bind(context)

    def bind(self, context: Context) -> None:
        """
        Point this entity at *context*'s :attr:`Context.log_target`.

        *context* has to provide :attr:`Context.log_target`. A
        :class:`Context` does. A fork's log target is the root of that
        trail, so an entity opened on a fork stores the root.
        ``entity.context.config`` is that log target's config, not the
        fork's copy.

        Assigning ``entity.context`` directly skips this method. Logging
        still follows ``context.log_target``, but ``entity.context.config``
        is then the object that was assigned.
        """
        self.context = context.log_target

    def interaction(self) -> "Subcontext":
        """
        log an interaction with the entity; can be used as a context manager
        or not
        """
        # Same hop as describe: still the log target if context was replaced.
        return self.context.log_target.subcontext(f"{self.name}:")

    def request(self, msg: Optional[str] = None) -> "SubInteraction":
        """
        log an interaction request; use as a context manager to
        return a :class:`SubInteraction` instance
        """
        # Same hop as describe: still the log target if context was replaced.
        return SubInteraction(self.context.log_target, self, "<<<", message=msg)

    def result(self, msg: Optional[str] = None) -> "SubInteraction":
        """
        log the result of an interaction; use as a context manager to
        return a :class:`SubInteraction` instance
        """
        # Same hop as describe: still the log target if context was replaced.
        return SubInteraction(self.context.log_target, self, ">>>", message=msg)

    def sleep(self, sleep_time: float) -> None:
        """
        Sleep for the given *sleep_time* amount of seconds.
        """
        with self.interaction():
            self.request(f"sleep {sleep_time}")
            time.sleep(sleep_time)
