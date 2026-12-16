"""
The :mod:`automation_entities.context` module is primarily concerned with the
:class:`Context` class. It contains the basic configuration and logging logic
that will be expanded upon in the higher up :class:`entities.Entity` class.
"""

import collections.abc
import copy
import json
import os
import typing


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

    def __init__(self, context: "Context"):
        self.context = context
        self.log_position = None
        self.already_entered = False

    def log(self, msg: str) -> None:
        """
        Log given *msg* as a result of an interaction with this subcontext.
        """
        assert (
            self.log_position is not None
        ), "log must only be called in conjunction with __enter__"
        self.context.log(msg)

    def __enter__(self) -> "Subcontext":
        assert not self.already_entered, "a subcontext may only be entered once"

        self.log_position = self.context.log_position
        self.already_entered = True
        self.context.log_position += 1
        return self

    def __exit__(self, *args, **kwds) -> None:
        assert (
            self.log_position is not None
        ), "__exit__ must only be called in conjunction with __enter__"

        self.context.log_position = self.log_position
        self.log_position = None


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

    .. automethod:: log
    .. automethod:: subcontext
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

    def __init__(
        self,
        config_defaults: typing.Optional[dict] = None,
        subcontext_class: typing.Optional[typing.Type["Subcontext"]] = None,
    ) -> None:
        self._span_owner = self
        self._log_position = 0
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
        Context that owns the span stack this object logs on.

        A context created directly is its own log target. A :meth:`fork`
        reports the context it shares that stack with, including a fork of
        a fork. Callers compare log targets to decide that two forks are
        one trail.
        """
        return self._span_owner

    def log(self, message: str) -> None:
        """
        log given *message* to the context
        """
        if self._span_owner is not self:
            # The base writer, not owner.log. A subclass fork already ran
            # its override; calling owner.log would run that override again.
            Context._log_owned(self._span_owner, message)
            return

        self._log_owned(message)

    def _log_owned(self, message: str) -> None:
        spaces = " " * (self.log_position * self.CONTEXT_DEPTH)
        print(f"{spaces}{message}")

    def subcontext(self, message: str) -> Subcontext:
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

        A fork opens the block on the span owner, so the depth stays one stack.

        :rtype: Subcontext
        :returns: subcontext object
        """
        if self._span_owner is not self:
            # Base opener, not owner.subcontext, for the same reason as log.
            return Context._open_subcontext(self._span_owner, message)

        return self._open_subcontext(message)

    def _open_subcontext(self, message: str) -> Subcontext:
        self.log(message)
        return self.subcontext_class(self)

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

        The copy shares this context's span stack: :attr:`log_position`
        and :meth:`subcontext` move the same trail. :attr:`log_target` is
        that shared context, so two forks of one parent compare as one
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
