======================================
Scripts and the ``background`` context
======================================

Short scripts log through the module-level
:data:`~automation_entities.context.background` context instead of constructing
a :class:`~automation_entities.context.Context`. A grocery runner and a
one-off browser both do this: build the client, do the work, and quit the
browser on the way out. :meth:`~automation_entities.web_browser.WebBrowser.quit`
stops the driver and reaps its process. :meth:`~automation_entities.web_browser.WebBrowser.close`
only closes the current window.

.. code-block:: python

    from automation_entities.context import background
    from automation_entities.web_browser import WebBrowser

    browser = WebBrowser(background, "https://shop.example", headless=False)
    try:
        browser.get("https://shop.example/search")
        browser.page_info_result()
    finally:
        browser.quit()

