.. _automation_entities-web_browser-driver:

======
driver
======

.. automodule:: automation_entities.web_browser.driver

Types
=====

.. autodata:: Browser
    :annotation: = Literal["chrome", "undetected-chrome"]

Exceptions
==========

.. autoexception:: UserAgentLookupError

Functions
=========

.. autofunction:: create_webdriver
.. autofunction:: create_chrome_webdriver
.. autofunction:: patch_undetected
.. autofunction:: headless_user_agent
.. autofunction:: user_agent_metadata
.. autofunction:: reduced_chrome_user_agent
.. autofunction:: chrome_major_version

Patcher
=======

The :class:`~automation_entities.web_browser.patcher.Patcher` subclasses the
undetected-chromedriver patcher to find or download a chromedriver that matches
the installed Chrome/Chromium, then patch it before
:func:`patch_undetected` constructs an undetected driver.

.. automodule:: automation_entities.web_browser.patcher

.. autoclass:: Patcher
    :members: find_patch_chromedriver, load_versions_from_chrome,
              is_chromedriver_installed, download_chromedriver,
              patch_chromedriver, copy_patch_chromedriver,
              get_version_from_executable, find_chromedriver_executable
