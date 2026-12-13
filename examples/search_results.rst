.. _example-search:

==========================
Search results as entities
==========================

The same grocery client does not keep scraping inside the browser class.
A store, a search, and a product card are each an
:class:`~automation_entities.entities.Entity` that shares the browser's
context. :func:`~automation_entities.utils.try_timeout` absorbs a stale
element while the result grid is still rendering. That form of the wait is
:ref:`stale nodes while collecting <try-timeout-stale>`.

.. code-block:: python

    from selenium.common.exceptions import (
        NoSuchElementException,
        StaleElementReferenceException,
    )

    from automation_entities.context import Context
    from automation_entities.entities import Entity, describe
    from automation_entities.utils import try_timeout
    from automation_entities.web_browser import Element, WebBrowser


    class Store(Entity):
        def __init__(self, context: Context, client: WebBrowser, name: str):
            super().__init__(context, f"Store {name!r}")
            self.client = client
            self.name = name

        @describe
        def search(self, query: str) -> "SearchResult":
            field = self.client.get_element_retry("//input[@id='search-input']")
            try:
                # Absent when the field is already empty.
                self.client.get_element("//button[@aria-label='Reset']").click()
            except NoSuchElementException:
                pass
            field.send_keys(query)
            self.client.get_element("//button[@aria-label='search']").click()
            # The next entity shares this context, so the log stays one trail.
            return SearchResult(self.context, self.client, query)


    class SearchResult(Entity):
        def __init__(self, context: Context, client: WebBrowser, query: str):
            super().__init__(context, f"Query {query!r}")
            self.client = client
            self.query = query

        @describe
        def wait_loaded(self) -> None:
            _ = self.client.get_element_retry("//div[@id='product-grid']")

        @describe
        def cards(self) -> list["ProductCard"]:
            def collect():
                return [
                    ProductCard(self.context, element, **fields)
                    for element, fields in ProductCard.read_all(self.client)
                ]

            # The grid throws this while it is still rendering.
            # The tuple replaces (TryAgain,), so collect must not raise TryAgain.
            return try_timeout(
                collect,
                ignore_exceptions=(StaleElementReferenceException,),
            )


    class ProductCard(Entity):
        def __init__(self, context, element, title, price, unit, href):
            super().__init__(context, f"Card {title}")
            self.element = element
            self.title = title
            self.price = price
            self.unit = unit
            self.href = href

        @staticmethod
        def read_all(client: WebBrowser):
            # Query cards, titles, prices, and links separately, then zip them
            # so each card stays paired with its own fields.
            prefix = "//div[@data-qe-id='productCard']"
            cards = client.get_elements(prefix)
            titles = client.get_elements(f"{prefix}//div[@data-qe-id='productTitle']")
            prices = client.get_elements(
                f"{prefix}//div[@data-qe-id='productPrice']/span[1]"
            )
            anchors = client.get_elements(f"{prefix}//a")
            for card, title, price, anchor in zip(cards, titles, prices, anchors):
                amount, unit = price.element.text.split(None, 1)
                yield (
                    card,
                    {
                        "title": title.element.text,
                        "price": amount,
                        "unit": unit,
                        "href": anchor.get_attribute("href"),
                    },
                )

