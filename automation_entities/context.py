"""
The :mod:`automation_entities.context` module is primarily concerned with the
:class:`Context` class. It contains the basic configuration and logging logic
that will be expanded upon in the higher up :class:`entities.Entity` class.
"""

import collections.abc
import copy
import enum
import io
import json
import os
import traceback
import typing
import warnings


class LogLevel(enum.Enum):
    """
    Severity of a message or a span.

    Pass a member, or its value (``"info"``), to :meth:`Context.log` and
    :meth:`Context.subcontext`.
    """

    #: deeper detail that is not always needed
    DEBUG = "debug"

    #: a step in the routine, such as setup or run
    PROCEDURE = "procedure"

    #: what the routine is doing
    INFO = "info"

    #: the routine skipped work
    SKIP = "skip"

    #: a check passed
    SUCCESS = "success"

    #: something unexpected, which may not be recoverable
    ERROR = "error"

    #: a check failed and is likely recoverable
    FAIL = "fail"

    #: unrecoverable, and a person has to look
    CATASTROPHIC = "catastrophic"


class ContextListener:
    """
    One event per log call on a :class:`Context`.

    Override the hooks this listener cares about. The others do nothing.
    The context still prints the indented trail. A listener that prints its
    own copy prints from :meth:`log_message` only. That hook does not include
    the indent; follow depth with :meth:`enter_span` and :meth:`exit_span`.
    Printing :meth:`enter_span` as well records the header twice. A listener
    that raises is reported and skipped, so it does not drop the rest of the
    trail or the other listeners.

    Binary artifacts are offered only when :attr:`supports_binary` is
    true. A page screenshot is one of those. Other listeners are not
    asked to open them.

    .. autoattribute:: supports_binary

    .. automethod:: log_message
    .. automethod:: enter_span
    .. automethod:: exit_span
    .. automethod:: open_file
    .. automethod:: log_result
    """

    #: When false, a binary :meth:`Context.log_file` mode skips this
    #: listener. Set this true and return a binary file from
    #: :meth:`open_file` to store ``bytes``, such as a PNG screenshot.
    supports_binary: bool = False

    def log_message(self, level: "LogLevel", message: str) -> None:
        """
        a message at *level*, including a span header

        ``request`` prints through :meth:`Context.subcontext` without
        entering the block, so the header has to be delivered when it is
        printed. A listener that prints the trail prints this hook and
        does not also print :meth:`enter_span`. The text has no indent.
        The indent is the span depth from :meth:`enter_span` and
        :meth:`exit_span`.
        """

    def enter_span(self, level: "LogLevel", message: str) -> None:
        """
        a span opened with *message* at *level*

        The same header was already delivered to :meth:`log_message`.
        This hook is the depth change, so a listener can build a tree
        without printing the line again.
        """

    def exit_span(self, depth: int) -> None:
        """
        the matching span closed

        *depth* is the indent to restore, counting from 0 outside every
        span. A listener that keeps its own stack pops back to this depth.
        That can drop more than one frame when an outer block ends.
        """

    def open_file(
        self, description: str, extension: str, mode: str
    ) -> typing.Optional[typing.Union[typing.IO[str], typing.IO[bytes]]]:
        """
        return a file the caller will write, or ``None`` to skip the artifact

        *mode* is how the caller writes. ``"w"`` is text. ``"wb"`` is
        binary, and the caller writes ``bytes``. Binary modes are not
        delivered unless :attr:`supports_binary` is true. Return a file
        opened for that mode, or ``None`` when this listener does not
        store it. A text file returned for a binary mode is closed and
        skipped.

        The caller closes the file.
        """
        return None

    def log_result(self, result: typing.Any) -> None:
        """
        a structured result

        The indented trail does not print *result*.
        """


class _ListenerFile:
    """Write one artifact through every listener file that accepted it.

    No listener storing the artifact is still a successful write: the caller
    can log the file either way, and the write is discarded. Text mode
    writes ``str``. Binary mode writes ``bytes``.
    """

    def __init__(self, files: typing.List[typing.Any]) -> None:
        self._files = files

    def write(self, data: typing.Union[str, bytes]) -> int:
        if not self._files:
            return len(data)

        written: typing.List[int] = []
        kept: typing.List[typing.Any] = []
        for handle in self._files:
            try:
                written.append(handle.write(data))
            except TypeError:
                _close_rejected_handle(handle)
                continue
            kept.append(handle)
        self._files = kept
        if not written:
            return len(data)
        return min(written)

    def writelines(self, lines: typing.Iterable[typing.Union[str, bytes]]) -> None:
        for line in lines:
            self.write(line)

    def flush(self) -> None:
        for handle in self._files:
            flush = getattr(handle, "flush", None)
            if flush is not None:
                flush()

    def close(self) -> None:
        # One handle failing must not leave the others open.
        first: typing.Optional[BaseException] = None
        for handle in self._files:
            try:
                handle.close()
            except Exception as exc:
                if first is None:
                    first = exc
        if first is not None:
            raise first

    def __enter__(self) -> "_ListenerFile":
        return self

    def __exit__(self, *args: typing.Any) -> None:
        self.close()


def _handle_matches_mode(handle: typing.Any, mode: str) -> bool:
    """True when *handle* can accept writes for *mode*.

    A :class:`io.TextIOBase` does not accept a binary mode. A
    :class:`io.RawIOBase` or :class:`io.BufferedIOBase` does not accept
    a text mode. Otherwise a string ``mode`` attribute is compared.
    A handle with neither of those shapes is accepted.
    """
    binary = "b" in mode
    if binary and isinstance(handle, io.TextIOBase):
        return False
    if not binary and isinstance(handle, (io.RawIOBase, io.BufferedIOBase)):
        return False
    file_mode = getattr(handle, "mode", None)
    if isinstance(file_mode, str):
        return ("b" in file_mode) == binary
    return True


def _close_rejected_handle(handle: typing.Any) -> None:
    try:
        handle.close()
    except Exception:
        traceback.print_exc()
    warnings.warn(
        "closed a listener file that rejected the log_file write",
        stacklevel=3,
    )


def _coerce_level(level: typing.Union["LogLevel", str]) -> "LogLevel":
    if isinstance(level, LogLevel):
        return level

    try:
        return LogLevel(level)
    except ValueError:
        raise ValueError(f"unknown log level {level!r}") from None


class Subcontext:
    """
    object denoting a position lower down the context stack; this object
    shouldn't be created directly but should be used by calling
    :meth:`Context.subcontext`

    .. autoattribute:: context
    .. autoattribute:: log_position
    """

    #: the parent context
    context: "Context"

    #: the log position to save for the parent context
    log_position: typing.Optional[int]

    already_entered: bool

    #: span header, set by :meth:`Context.subcontext`
    header: typing.Optional[str]

    #: severity of this span
    level: LogLevel

    def __init__(self, context: "Context"):
        self.context = context
        self.log_position = None
        self.already_entered = False
        self.header = None
        self.level = LogLevel.INFO

    def log(
        self,
        msg: str,
        level: typing.Optional[typing.Union[LogLevel, str]] = None,
    ) -> None:
        """
        Log given *msg* as a result of an interaction with this subcontext.

        *level* defaults to ``info``. It is delivered through
        :meth:`Context.log` with one positional argument, so a subclass
        that still accepts only the message does not raise.
        """
        assert (
            self.log_position is not None
        ), "log must only be called in conjunction with __enter__"
        resolved = LogLevel.INFO if level is None else _coerce_level(level)
        self.context._pending_level = resolved
        try:
            self.context.log(msg)
        finally:
            self.context.__dict__.pop("_pending_level", None)

    def __enter__(self) -> "Subcontext":
        assert not self.already_entered, "a subcontext may only be entered once"

        saved = self.context.log_position
        self.log_position = saved
        self.already_entered = True
        self.context.log_position = saved + 1
        try:
            # A hand-built subcontext has no header. Only a span opened by
            # Context.subcontext notifies listeners, and it notifies once.
            if self.header is not None:
                self.context._notify_enter(self.level, self.header)
        except BaseException:
            # __exit__ does not run when __enter__ raises, so put the indent
            # back before the error leaves.
            self.context.log_position = saved
            self.log_position = None
            self.already_entered = False
            raise
        return self

    def __exit__(self, *args, **kwds) -> None:
        assert (
            self.log_position is not None
        ), "__exit__ must only be called in conjunction with __enter__"

        self.context.log_position = self.log_position
        restored = self.context.log_position
        self.log_position = None
        if self.header is not None:
            # restored is the indent to pop back to, not this span's severity.
            self.context._notify_exit(restored)


class Context:
    """
    The Context is an object that provides a common entrypoint into which
    all information surrounding the current automated routine is sent.

    :param dict config_defaults: default configuration values to give to
        the :attr:`config` object

    .. autoattribute:: CONTEXT_DEPTH

    .. autoattribute:: log_position
    .. autoattribute:: config
    .. autoattribute:: log_target

    .. automethod:: add_listener
    .. automethod:: log
    .. automethod:: subcontext
    .. automethod:: log_file
    .. automethod:: log_result
    .. automethod:: set_config_file
    .. automethod:: fork
    """

    #: the number of spaces to use when logging from this context
    CONTEXT_DEPTH: int = 4

    subcontext_class: typing.Type["Subcontext"]

    #: the configuration represented by this context
    config: "Config"

    # Context that owns the span stack. A fork points this at that owner
    # so a nested block on either object indents the same trail.
    _span_owner: "Context"

    _log_position: int

    _listeners: typing.List[ContextListener]

    def __init__(
        self,
        config_defaults: typing.Optional[dict] = None,
        subcontext_class: typing.Optional[typing.Type["Subcontext"]] = None,
    ) -> None:
        self._span_owner = self
        self._log_position = 0
        self._listeners = []
        self.subcontext_class = subcontext_class or Subcontext
        self.config = Config(defaults=config_defaults)

    @property
    def log_position(self) -> int:
        """
        Current indent depth of the shared span stack.

        A fork reads and writes the span owner's depth, so a block opened
        on the fork indents the same trail as the context it was forked from.
        """
        return self._span_owner._log_position

    @log_position.setter
    def log_position(self, value: int) -> None:
        self._span_owner._log_position = value

    @property
    def log_target(self) -> "Context":
        """
        Context that owns the listeners and the span stack this object logs on.

        A context created directly is its own log target. A :meth:`fork`
        reports the context it shares that stack with, including a fork of
        a fork. Callers compare log targets to decide that two forks are
        one trail.
        """
        return self._span_owner

    def add_listener(self, listener: ContextListener) -> None:
        """
        Register *listener* on this trail.

        A listener already registered is left where it is. A fork and its
        log target share one list, so registering on both must not deliver
        each event twice.
        """
        listeners = self.log_target._listeners
        # Identity, not equality. A listener that defines __eq__ must not
        # hide a different instance that compares equal.
        if any(existing is listener for existing in listeners):
            return
        listeners.append(listener)

    def log(
        self,
        message: str,
        level: typing.Optional[typing.Union[LogLevel, str]] = None,
    ) -> None:
        """
        Log *message* at *level*.

        The indented line is printed as before. *level* is for listeners;
        it is not added to the printed line. The default level is
        ``info``.

        A fork logs on its :attr:`log_target`.
        """
        resolved = self._resolve_level(level)
        if self._span_owner is not self:
            # Base writer, not owner.log. A subclass fork already ran its
            # override; owner.log would run that override again.
            Context._log_owned(self._span_owner, message, resolved)
            return

        self._log_owned(message, resolved)

    def _resolve_level(
        self, level: typing.Optional[typing.Union[LogLevel, str]]
    ) -> LogLevel:
        # _pending_level lets a one-argument super().log(message) keep the
        # level. A second positional argument would break that override.
        pending = self.__dict__.pop("_pending_level", None)
        if level is not None:
            return _coerce_level(level)
        if isinstance(pending, LogLevel):
            return pending
        return LogLevel.INFO

    def _log_owned(self, message: str, level: LogLevel) -> None:
        self._write_line(message)
        self._notify_listeners(lambda listener: listener.log_message(level, message))

    def _notify_listeners(
        self, notify: typing.Callable[[ContextListener], None]
    ) -> None:
        # A listener must not skip the others or replace the caller's exception.
        for listener in list(self.log_target._listeners):
            try:
                notify(listener)
            except Exception:
                traceback.print_exc()

    def _write_line(self, message: str) -> None:
        spaces = " " * (self.log_position * self.CONTEXT_DEPTH)
        print(f"{spaces}{message}")

    def _notify_enter(self, level: LogLevel, message: str) -> None:
        self._notify_listeners(lambda listener: listener.enter_span(level, message))

    def _notify_exit(self, depth: int) -> None:
        self._notify_listeners(lambda listener: listener.exit_span(depth))

    def subcontext(
        self,
        message: str,
        log_level: typing.Optional[typing.Union[LogLevel, str]] = None,
        *,
        level: typing.Optional[typing.Union[LogLevel, str]] = None,
    ) -> Subcontext:
        """
        Log the given *message* to create a new subcontext. This method
        returns a context manager that will increment the
        :attr:`log_position` on *__enter__* and decrement it back on
        *__exit__*::

            >>> with ctx.subcontext("sub context"):
            ...     ctx.log("subcontext message")
            ...
            sub context
                subcontext message

        The header is printed and delivered to
        :meth:`ContextListener.log_message` immediately, including when the
        caller never enters the block. Entering delivers
        :meth:`ContextListener.enter_span` with the same header, and leaving
        delivers :meth:`ContextListener.exit_span`. *level* defaults to
        ``info``.

        A fork opens the block on the log target, so the depth stays one stack.

        :rtype: Subcontext
        :returns: subcontext object
        """
        # log_level is the positional name a subclass already uses.
        # level= is the keyword in the listener examples. Either one sets it.
        chosen = level if level is not None else log_level
        resolved = self._resolve_level(chosen)
        if self._span_owner is not self:
            # Base opener, not owner.subcontext, for the same reason as log.
            return Context._open_subcontext(self._span_owner, message, resolved)

        return self._open_subcontext(message, resolved)

    def _open_subcontext(self, message: str, level: LogLevel) -> Subcontext:
        # request() prints a header through subcontext and does not enter
        # it. Deliver that line now. enter_span is only the depth change,
        # so a listener that prints log_message records the header once.
        # One argument so a subclass log(self, message) does not raise.
        self._pending_level = level
        try:
            self.log(message)
        finally:
            self.__dict__.pop("_pending_level", None)
        span = self.subcontext_class(self)
        span.header = message
        span.level = level
        return span

    @typing.overload
    def log_file(
        self,
        description: str,
        extension: str,
        mode: typing.Literal["w", "a", "x"] = "w",
    ) -> typing.IO[str]: ...

    @typing.overload
    def log_file(
        self,
        description: str,
        extension: str,
        mode: typing.Literal["wb", "ab", "xb"],
    ) -> typing.IO[bytes]: ...

    @typing.overload
    def log_file(
        self, description: str, extension: str, mode: str
    ) -> typing.IO[typing.Any]: ...

    def log_file(
        self, description: str, extension: str, mode: str = "w"
    ) -> typing.IO[typing.Any]:
        """
        Open a file artifact named by *description* and *extension*.

        *mode* is passed to each listener that accepts it. ``"w"`` (the
        default), ``"a"``, and ``"x"`` are text, and the caller writes
        ``str``. ``"wb"``, ``"ab"``, and ``"xb"`` are binary, and the
        caller writes ``bytes``. Any other *mode* is passed through.

        A listener with :attr:`ContextListener.supports_binary` left
        false is not asked to open a binary mode. Each listener that
        returns a file from :meth:`ContextListener.open_file` receives
        the writes. A listener that returns ``None`` is skipped. A file
        of the wrong kind (text for a binary mode, or binary for a text
        mode) is closed and skipped. A file that raises ``TypeError``
        from ``write`` is closed, warned about, and dropped. The
        returned object can be used when no listener stores the file:
        writes are discarded.

        :returns: file object to write, then close
        """
        if self._span_owner is not self:
            return Context._open_log_file(
                self._span_owner, description, extension, mode
            )

        return self._open_log_file(description, extension, mode)

    def _open_log_file(
        self, description: str, extension: str, mode: str
    ) -> "_ListenerFile":
        files: typing.List[typing.Any] = []
        try:
            binary = "b" in mode
            for listener in list(self._listeners):
                if binary and not getattr(listener, "supports_binary", False):
                    continue
                try:
                    opened = listener.open_file(description, extension, mode)
                except Exception:
                    traceback.print_exc()
                    continue
                if opened is None:
                    continue
                if not _handle_matches_mode(opened, mode):
                    try:
                        opened.close()
                    except Exception:
                        traceback.print_exc()
                    continue
                files.append(opened)
        except BaseException:
            for handle in files:
                try:
                    handle.close()
                except Exception:
                    traceback.print_exc()
            raise
        return _ListenerFile(files)

    def log_result(self, result: typing.Any) -> None:
        """
        Deliver *result* to each listener.

        The indented trail does not print *result*. A fork delivers it on
        the log target.
        """
        if self._span_owner is not self:
            Context._deliver_result(self._span_owner, result)
            return

        self._deliver_result(result)

    def _deliver_result(self, result: typing.Any) -> None:
        self._notify_listeners(lambda listener: listener.log_result(result))

    def set_config_file(self, filepath: str) -> None:
        """
        Set the config file to *filepath* and load it.

        On a :meth:`fork`, the load does not write the file. Call
        :meth:`Config.persist` to write. Any other context still writes
        on load.
        """
        # The fork already holds the parent's keys. Writing on load would
        # publish those keys into the child's file.
        self.config.set_filepath(filepath, persist=self._span_owner is self)

    def fork(self) -> "Context":
        """
        Return a context that logs on this trail and holds its own config.

        The copy shares this context's listeners and span stack:
        :attr:`log_position` and :meth:`subcontext` move the same trail,
        and :meth:`add_listener` registers on that trail. :attr:`log_target`
        is the shared context, so two forks of one parent compare as one
        trail. It is an instance of this context's class, so a subclass
        keeps its own attributes. :attr:`config` is a deep copy, so writing
        a key on the fork leaves this config as it was. Nested mappings on
        the two configs are different objects. The copy's file path starts
        unset, so :meth:`Config.persist` cannot write this context's file.

        :meth:`set_config_file` on the returned context reads and does not
        write. :meth:`Config.persist` is the call that writes, after that
        path is set.

        :rtype: Context
        """
        owner = self._span_owner
        # Keep the subclass and its attributes. __new__(Context) would drop
        # them, and traverse calls those methods on the fork.
        forked = copy.copy(self)
        forked._span_owner = owner
        forked.config = copy.deepcopy(self.config)
        # deepcopy keeps the parent's path. persist() would then overwrite
        # that file with the fork's keys.
        forked.config.filepath = None
        return forked


def patch_dict(original: dict, patch: dict) -> None:
    """
    Patch given *original* dict with the new *patch*. This function
    recursively iterates over all keys in the patch and applies them to
    existing keys in the original. It does not replace a sub-dict. Rather,
    it recursively replaces its keys.
    """
    for k, v in patch.items():
        if k not in original or not isinstance(v, dict):
            original[k] = v
        elif isinstance(v, dict):
            patch_dict(original[k], v)


def _fill_missing(dest: dict, defaults: dict) -> None:
    """Copy keys from *defaults* that *dest* does not already have.

    Recurse only when both sides are ``dict`` objects. An existing scalar
    stays even if *defaults* has a mapping at that key, and a mapping
    already on *dest* is not replaced by a scalar. Missing values are
    deep-copied: :func:`patch_dict` stores the caller's nested dict, and a
    fill must not alias that object onto the config.
    """
    for key, value in defaults.items():
        if key not in dest:
            dest[key] = copy.deepcopy(value)
            continue

        current = dest[key]
        if isinstance(value, dict) and isinstance(current, dict):
            _fill_missing(current, value)


class Config(collections.abc.MutableMapping):
    """
    The Config object represents the configuration of the current context.
    It's used as a ``dict`` object and can be instantiated with default
    values. If the :meth:`set_filepath` method is called, the :meth:`load`
    and :meth:`persist` methods can be used to load configuration data from
    the filepath and persist it to the filepath, respectively.

    .. attribute:: filepath

        ``str`` filepath containing the configuration

    .. automethod:: patch
    .. automethod:: fill_missing
    .. automethod:: set_filepath
    .. automethod:: persist
    .. automethod:: load
    """

    filepath: typing.Optional[str]
    defaults: typing.Optional[dict]
    _data: dict

    def __init__(self, defaults: typing.Optional[dict] = None):
        self.filepath = None
        self.defaults = defaults
        self._data = {}

        if self.defaults is not None:
            self.patch(self.defaults)

    def patch(self, new_vals: dict) -> None:
        """
        patch given original ``dict`` with new values
        """
        patch_dict(self._data, new_vals)

    def fill_missing(self, defaults: dict) -> None:
        """
        Copy keys from *defaults* that this config does not already have.

        An existing scalar stays, including inside a nested mapping. A
        missing key is copied in. :func:`patch_dict` is the other
        precedence: the incoming value replaces an existing key. That
        remains the merge used for class hierarchies.
        """
        _fill_missing(self._data, defaults)

    def set_filepath(self, filepath: str, persist: bool = True) -> None:
        """
        set persistence filepath to *filepath* and :meth:`load` it

        *persist* is forwarded to :meth:`load`. The default still writes
        the merged config back to the file.
        """
        self.filepath = filepath
        self.load(persist=persist)

    def persist(self) -> None:
        """
        persist new config to the file
        """
        assert self.filepath is not None, "filepath must be set before calling persist"

        with open(self.filepath, "w") as fobj:
            json.dump(
                self._data,
                fobj,
                sort_keys=True,
                indent=4,
            )

    def load(self, persist: bool = True) -> None:
        """
        load config from file

        When *persist* is true, the default, write the merged config back.
        Pass false to read without rewriting the file. :meth:`Context.fork`
        loads a child's file that way; :meth:`persist` is the call that writes.
        """
        assert self.filepath is not None, "filepath must be set before calling load"

        if os.path.isfile(self.filepath):
            with open(self.filepath) as fobj:
                self.patch(json.load(fobj))

        if persist:
            self.persist()

    def __getitem__(self, key: typing.Any) -> typing.Any:
        return self._data.__getitem__(key)

    def __setitem__(self, key: typing.Any, val: typing.Any) -> None:
        self._data.__setitem__(key, val)

    def __delitem__(self, key: typing.Any) -> None:
        self._data.__delitem__(key)

    def __iter__(self) -> typing.Iterator:
        return self._data.__iter__()

    def __len__(self) -> int:
        return self._data.__len__()


background = Context()
