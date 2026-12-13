====================
Catalog page objects
====================

A media catalog uses one browser and several entities for the pages it can
open. Navigation methods wait until the path matches, and ``get`` dismisses a
consent button when it is present. List pages and item pages are separate
entities so later code can ask for a title or tags without knowing the
markup.

.. code-block:: python

    import os
    from collections.abc import Iterator

    from selenium.common.exceptions import NoSuchElementException

    from automation_entities.context import Context
    from automation_entities.entities import Entity, describe
    from automation_entities.web_browser import Element, WebBrowser


    class CatalogBrowser(WebBrowser):
        def __init__(self, context: Context, headless: bool = True):
            # Reuse one Chrome profile so a later run is already signed in.
            profile = os.path.join("data", "browser", "profile")
            os.makedirs(profile, exist_ok=True)
            super().__init__(
                context,
                "https://catalog.example",
                headless=headless,
                user_data_dir=profile,
            )

        def get(self, url: str) -> None:
            super().get(url)
            try:
                # The consent button is not on every page.
                self.get_element("//button[.='Got it!']").click()
            except NoSuchElementException:
                pass

        @describe
        def open_creator(self, name: str) -> "CreatorPage":
            path = f"/creators/{name}"
            self.get(f"{self.baseurl}{path}")
            # Returns only after the browser URL path matches.
            self.wait_page(path.lower())
            return CreatorPage(self, name)

        @describe
        def open_item(self, url: str) -> "ItemPage":
            self.get(url)
            item_id = url.rstrip("/").rsplit("/", 1)[-1]
            return ItemPage(self, item_id)


    class CreatorPage(Entity):
        def __init__(self, browser: CatalogBrowser, name: str):
            super().__init__(browser.context, f"Creator {name}")
            self.browser = browser

        def items(self) -> Iterator["Listing"]:
            # Hover the feed first; some tiles only render after that.
            feed = self.browser.get_element_retry("//div[@class='tileFeed']", timeout=10)
            self.browser.move_to(feed)
            for anchor in feed.get_elements(".//a[contains(@href,'/items/')]"):
                yield Listing(self.browser, anchor)


    class Listing(Entity):
        def __init__(self, browser: CatalogBrowser, element: Element):
            super().__init__(browser.context, "Listing")
            self.browser = browser
            self.element = element

        @describe
        def thumbnail(self) -> str | None:
            return self.element.get_element(
                ".//img[contains(@class,'thumbnail')]"
            ).get_attribute("src")


    class ItemPage(Entity):
        def __init__(self, browser: CatalogBrowser, item_id: str):
            super().__init__(browser.context, f"Item {item_id}")
            self.browser = browser
            self.item_id = item_id

        @describe
        def title(self) -> str:
            return self.browser.get_element("//h1").element.text

        @describe
        def tags(self) -> list[str]:
            labels = []
            for link in self.browser.get_elements("//a[contains(@class,'tag')]"):
                href = link.get_attribute("href")
                if href:
                    labels.append(href.rstrip("/").rsplit("/", 1)[-1])
            return labels

Callers that only need one item construct the browser from ``background`` and
quit it when the node is finished:

.. code-block:: python

    from automation_entities.context import background

    # One browser for one item. quit reaps the driver even if title() raises.
    browser = CatalogBrowser(background)
    try:
        page = browser.open_item("https://catalog.example/items/abc123")
        title = page.title()
        tags = page.tags()
    finally:
        browser.quit()

