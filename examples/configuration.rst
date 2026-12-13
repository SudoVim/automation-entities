====================
Merged configuration
====================

:func:`~automation_entities.context.patch_dict` merges a subclass dict into a
base dict without replacing nested mappings. A task metaclass uses it so
``ARGUMENTS`` and ``CONFIG_DEFAULTS`` accumulate down the class hierarchy.
:class:`~automation_entities.context.Config` then loads a JSON file over those
defaults.

.. code-block:: python

    from automation_entities.context import Config, patch_dict

    # patch_dict merges nested keys. It does not replace a sub-dict wholesale.
    arguments: dict = {}
    defaults: dict = {}
    for base in bases:
        patch_dict(arguments, base.ARGUMENTS)
        patch_dict(defaults, base.CONFIG_DEFAULTS)
    # Subclass keys win over the bases. The JSON file, loaded next, wins over both.
    patch_dict(arguments, attrs.get("ARGUMENTS", {}))
    patch_dict(defaults, attrs.get("CONFIG_DEFAULTS", {}))

    config = Config(defaults)
    config.set_filepath("config.json")


    def get_config(config: Config, key: str):
        # "shop.postal_code" walks shop, then postal_code.
        # A missing or empty segment returns None so the caller can skip the task.
        parent = config
        for part in key.split("."):
            if part not in parent or parent[part] is None:
                return None
            parent = parent[part]
        return parent

``get_config(config, "shop.postal_code")`` walks ``shop`` and then
``postal_code``. A missing or empty segment returns ``None``. Callers treat
that as "this task does not apply" and skip it.

