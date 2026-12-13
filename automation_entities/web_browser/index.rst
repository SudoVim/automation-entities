.. _automation_entities-web_browser:

===========
web_browser
===========

.. module:: automation_entities.web_browser

The :ref:`automation_entities-web_browser` module forms the basis of any
:class:`automation_entities.entities.Entity` that needs to interact with a web
page via a browser. It wraps selenium but provides some niceties on top of it
that can be used to better automate interactions. The main class to instantiate
is the :class:`WebBrowser` class.

.. autoclass:: WebBrowser

.. autoclass:: Element

Driver helpers
==============

See :ref:`automation_entities-web_browser-driver` for
:func:`~automation_entities.web_browser.driver.create_webdriver`,
:func:`~automation_entities.web_browser.driver.create_chrome_webdriver`,
:func:`~automation_entities.web_browser.driver.patch_undetected`, and the
:class:`~automation_entities.web_browser.patcher.Patcher` used for undetected
Chrome.

.. toctree::
    :maxdepth: 1

    driver
