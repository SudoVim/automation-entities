.. _automation_entities-rest:

====
rest
====

.. module:: automation_entities.rest

The :class:`RestEntity` class wraps REST API calls so each request and response
is logged through a :class:`~automation_entities.context.Context`.

Classes
=======

.. autoclass:: RestEntity
    :members: build_url, new_request, send_request, assert_send_request
