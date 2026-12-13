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

Read the title, price, and link from inside one card. A tile can contain
more than one anchor, and zipping a separate query for every anchor pairs
a title with another card's link. A sale card lists two dollar amounts.
The amount to pay is the last one outside the parentheses.

The xpaths below are a sketch of one page at one time, including the ones
this page shares with the storefront client. Confirm them against the
rendered page. A miss is a selector bug. The context log names the xpath
that failed.

.. code-block:: python

    import re

    from selenium.common.exceptions import (
        NoSuchElementException,
        StaleElementReferenceException,
    )

    from automation_entities.context import Context
    from automation_entities.entities import Entity, describe
    from automation_entities.utils import try_timeout
    from automation_entities.web_browser import Element, WebBrowser

    _PRICE = re.compile(r"\$\d+(?:\.\d+)?")


    def split_price(text: str):
        # "$7.47 each ($0.13 / oz)" and "$7.48 $6.98 each ($0.05 / oz)".
        # The parenthetical unit price is not the amount to pay.
        cleaned = " ".join(text.split())
        amounts = [
            match
            for match in _PRICE.finditer(cleaned)
            if cleaned.rfind("(", 0, match.start())
            <= cleaned.rfind(")", 0, match.start())
        ]
        if not amounts:
            return cleaned, None
        last = amounts[-1]
        unit = cleaned[last.end() :].strip() or None
        return last.group(0), unit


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
            # One card, then the fields inside it. A page-wide zip of anchors
            # pairs each title with a different card's link.
            for card in client.get_elements("//div[@data-qe-id='productCard']"):
                title = card.get_element(".//div[@data-qe-id='productTitle']")
                price = card.get_element(".//div[@data-qe-id='productPrice']")
                anchor = title.get_element("ancestor::a[1]")
                amount, unit = split_price(price.element.text)
                yield (
                    card,
                    {
                        "title": title.element.text,
                        "price": amount,
                        "unit": unit,
                        "href": anchor.get_attribute("href"),
                    },
                )

