==================
A logged assertion
==================

Lookups that should show up in the trail use
:meth:`~automation_entities.entities.Entity.interaction`,
:meth:`~automation_entities.entities.Entity.request`, and
:meth:`~automation_entities.entities.Entity.result`. A dict asserter does this
for each key. Nested dicts come back as another asserter on the same context,
so a chain of lookups stays indented in the log.

.. code-block:: python

    import pprint
    from typing import Any

    from automation_entities.context import Context
    from automation_entities.entities import Entity


    class DictAsserter(Entity):
        def __init__(self, context: Context, value: dict[Any, Any]):
            self.value = value
            super().__init__(context, pprint.pformat(value))

        def get_value(self, key: Any) -> Any:
            # interaction / request / result indent this lookup in the log.
            with self.interaction():
                _ = self.request(f"get_value {key}")
                if key not in self.value:
                    raise AssertionError(f"{self.value} does not contain key {key}")
                found = self.value[key]
                with self.result() as result:
                    result.log(f"Val: {pprint.pformat(found)}")
                # A nested dict stays on the same context, so the next lookup
                # stays indented under this one.
                if isinstance(found, dict):
                    return DictAsserter(self.context, found)
                return found

        def __getitem__(self, key: Any) -> Any:
            return self.get_value(key)

A task exposes that as ``assert_dict``:

.. code-block:: python

    # Each subscript is a logged get_value. "order" returns another asserter.
    payload = task.assert_dict({"order": {"id": 17, "status": "open"}})
    status = payload["order"]["status"]

