.. _example-storefront:

===================
A storefront client
===================

A grocery client subclasses :class:`~automation_entities.web_browser.WebBrowser`,
pins the storefront URL, and starts undetected Chrome so the site will load.
:func:`~automation_entities.entities.describe` records each public method.
:meth:`~automation_entities.web_browser.WebBrowser.find_element_retry` waits
until a control has text, and :func:`~automation_entities.utils.try_timeout`
retries the check that the chosen store stuck. That assertion wait is
:ref:`retried until an assertion holds <try-timeout-assertion>`.

.. code-block:: python

    from automation_entities.context import Context
    from automation_entities.entities import describe
    from automation_entities.utils import try_timeout
    from automation_entities.web_browser import Element, WebBrowser


    class StoreClient(WebBrowser):
        URL = "https://shop.example"

        def __init__(self, context: Context, **kwargs):
            super().__init__(
                context,
                self.URL,
                browser="undetected-chrome",
                user_data_dir="data/browser/profile",
                **kwargs,
            )

        @describe
        def pick_store(self, postal_code: str, name: str) -> "Store":
            button = self.store_button()
            if button.element.text.startswith(name):
                return Store(self.context, self, name)

            button.click()
            self.get_element_retry("//input[@id='address-input']").send_keys(
                postal_code
            )
            self.get_element_retry("//button[.='Search']").click()
            _ = self.get_element_retry("//ol/li[1]//button")

            for header in self.get_elements("//ol/li//h3"):
                if header.element.text.startswith(name):
                    header.get_element("../div//button").click()
                    break
            else:
                raise AssertionError(f"store {postal_code} {name} not found")

            def selected():
                current = self.store_button()
                if not current.element.text.startswith(name):
                    raise AssertionError(f"store is {current.element.text!r}")

            try_timeout(selected, ignore_exceptions=(AssertionError,), timeout=5)
            return Store(self.context, self, name)

        @describe
        def store_button(self) -> Element:
            return self.find_element_retry(
                "//button[@aria-label='Store change']",
                lambda element: bool(element.element.text),
            )

The same script passes ``background`` in and keeps the profile on disk:

.. code-block:: python

    from automation_entities.context import background

    browser = StoreClient(background, headless=False)
    try:
        store = browser.pick_store("00000", "Main Street")
    finally:
        browser.close()

