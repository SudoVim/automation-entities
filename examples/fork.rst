.. _fork-a-context:

=====================
Fork a context config
=====================

A child task logs on the same trail as its parent and holds its own
defaults. :meth:`Context.fork` shares the span stack and deep-copies
:class:`~automation_entities.context.Config`.
:meth:`~automation_entities.context.Config.fill_missing` then adds keys
the copy does not already have. A value the parent or a file already set
stays, including a scalar inside a nested mapping.

:func:`~automation_entities.context.patch_dict` is the other precedence.
The merged-configuration example uses it so a subclass and the file win.
A fork does not.

``set_config_file`` on the fork reads and does not write. The copy already
contains the parent's keys, and writing on load would publish those keys
into the child's file. The copy's file path starts unset, so
:meth:`~automation_entities.context.Config.persist` raises until
``set_config_file`` chooses a file. That keeps the parent's file as it was.

``fork`` returns the same class it was called on. A subclass keeps its
attributes, and logging still runs on the span owner.

:attr:`Context.log_target` is the context that owns the span stack. A
context created directly is its own log target. Each fork reports that
same object, so two tasks that each hold a fork still compare as one
trail. :meth:`Entity.bind` stores the log target. ``bind`` reads
``log_target``, so the object has to be a :class:`Context` or another
object with that attribute. An entity opened on the parent, or
constructed with a fork of the parent, keeps logging on that trail, and
``entity.context.config`` is the log target's config, not the fork's
copy. The child task reads ``fork.config`` for its own defaults.

Assigning ``entity.context`` directly skips :meth:`Entity.bind`. Logging
still follows ``context.log_target``, but ``entity.context.config`` is
then the object that was assigned, including a fork's config. Call
``bind`` to store the log target.

.. code-block:: python

    child = parent.fork()
    child.config.fill_missing({"only_child": "a", "shared": "from-child"})
    # "shared" is already on the parent, so it stays the parent's value.
    child.set_config_file("child.json")
    child.config.persist()

    parent.log_target is parent
    left = parent.fork()
    right = parent.fork()
    left.log_target is right.log_target is parent

    from automation_entities.entities import Entity

    entity = Entity(left, "browser")
    entity.context is parent
    entity.context.config is parent.config
