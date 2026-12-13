========================
A paginated public index
========================

A records crawler subclasses the browser, walks a table, and follows a
``Next`` control until it is disabled. Rows become ``(url, date)`` pairs for
whatever stores them. ``limit_pages`` caps a dry run.

.. code-block:: python

    import datetime
    from collections.abc import Iterator

    from automation_entities.context import Context
    from automation_entities.web_browser import WebBrowser


    class RecordsIndex(WebBrowser):
        def __init__(self, context: Context) -> None:
            super().__init__(
                context,
                "https://records.example/releases",
                browser="undetected-chrome",
            )

        def iterate_rows(
            self, limit_pages: int | None = None
        ) -> Iterator[tuple[str, datetime.date]]:
            # limit_pages is None for a full crawl and an int for a dry run.
            page = 0
            while limit_pages is None or page < limit_pages:
                page += 1
                table = self.get_element_retry("//table")
                for row in table.get_elements("./tbody/tr"):
                    href = row.get_element("./td[1]/a").get_attribute("href")
                    text = row.get_element("./td[2]").element.text
                    released = datetime.datetime.strptime(text, "%m/%d/%Y").date()
                    if href:
                        yield href, released

                pagination = self.get_element_retry("//ul[@class='pagination']")
                nxt = pagination.get_element(".//li/a[.='Next']")
                classes = nxt.get_attribute("class") or ""
                # The control stays in the DOM when there is no next page.
                if "disabled" in classes:
                    break
                nxt.click()

