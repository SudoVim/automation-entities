.. _try-timeout-patterns:

===========
try_timeout
===========

The :ref:`storefront client <example-storefront>` retries until the chosen
store's label sticks, and :ref:`search results <example-search>` retry while
the product grid is still rendering. Those two waits are the specific case of
the routines listed on :ref:`examples`. The rest of this page is every other
shape callers use.

:func:`~automation_entities.utils.try_timeout` polls a zero-argument callable
until it returns or the deadline passes.

Reach for :meth:`~automation_entities.web_browser.WebBrowser.get_element_retry`,
:meth:`~automation_entities.web_browser.WebBrowser.find_element_retry`, or
:meth:`~automation_entities.web_browser.WebBrowser.wait_page` when the wait is
"this node exists", "this node matches a predicate", or "the URL is this
path". Those helpers already call :func:`~automation_entities.utils.try_timeout`.
Call it yourself when the condition is something else: text, a spinner, a
route, a remote object that shows up later, or a click that is not ready.
Examples below assume ``TryAgain``, ``TimedOut``, and ``try_timeout`` are
imported from :mod:`automation_entities.utils`.

.. contents::
   :local:
   :depth: 1

Contract
--------

* ``fcn`` takes no arguments. Close over what you need, or bind a method with
  :func:`functools.partial`. The return value of ``fcn`` is the return value
  of :func:`~automation_entities.utils.try_timeout`.
* The first call runs immediately. There is no sleep before it.
* :class:`~automation_entities.utils.TryAgain` means "not yet". It is retried.
  Any other exception propagates on the first failure unless it is listed in
  ``ignore_exceptions``.
* ``ignore_exceptions`` **replaces** ``(TryAgain,)``. It does not add to it.
  A function that still raises :class:`~automation_entities.utils.TryAgain`
  must list that class in the tuple, or the exception escapes at once.
  ``None`` and an empty tuple both fall back to ``(TryAgain,)`` because the
  default is applied with ``or``.
* The deadline raises :class:`~automation_entities.utils.TimedOut`, which is
  an :class:`AssertionError`. ``except AssertionError`` and
  ``ignore_exceptions=(AssertionError,)`` both catch a timeout. Catch
  :class:`~automation_entities.utils.TimedOut` when you mean the deadline.
* Defaults are 60 seconds, a 1 second first gap, and a backoff exponent of 2
  (1s, 2s, 4s, …). The sleep is shortened so it does not run past the
  deadline, then ``fcn`` runs once more. ``timeout=0``, ``step=0``, and
  ``step_exp=0`` are treated as "use the default" because each value is
  applied with ``or``.
* ``step_exp=1`` keeps the gap constant. Use it when a page is only on screen
  for a moment and a growing gap would skip it.
* ``retry_action`` is a zero-argument callable. It runs **after** the sleep
  and **before** the next attempt. It does not run before the first attempt.
  Pass the callable (``retry_action=browser.refresh``). Writing
  ``retry_action=browser.refresh()`` refreshes once, now, and then passes
  ``None``.
* If ``retry_action`` raises, that exception propagates. It is not retried.
* Do not sleep inside ``fcn``. The helper already waits between attempts.
* Each attempt that goes through
  :meth:`~automation_entities.web_browser.WebBrowser.get_element` is logged.
  An optional probe that should stay quiet can call the Selenium driver
  directly and catch :class:`~automation_entities.utils.TimedOut`.

Signal "not yet" with TryAgain
-------------------------------

Use this when success is a condition on data you already know how to read:
a header, a URL segment, a spinner that is still present, a row that has
not appeared. Leave every unexpected exception alone so a real failure
stops the poll.

.. code-block:: python

    from automation_entities.utils import TryAgain, try_timeout


    def wait_header(browser, expected: str, timeout: float | None = None) -> None:
        # TryAgain means "not yet". Any other exception fails the wait immediately.
        def ready() -> None:
            browser.page_info_result()
            if browser.header != expected:
                raise TryAgain

        try_timeout(ready, timeout=timeout)


    def wait_until_loaded(browser) -> None:
        def ready() -> None:
            if browser.header:
                return
            raise TryAgain

        # Re-read the page title between attempts. Pass the method, do not call it.
        try_timeout(ready, retry_action=browser.page_info_result)

The same shape waits for a path to show up in the current URL, and for a
label to disappear from a menu:

.. code-block:: python

    def wait_for_dashboard(browser) -> None:
        # Same shape for a URL. Parts are scheme, empty, host, then the path.
        def ready() -> None:
            parts = browser.check_page().split("/")
            # ['https:', '', host, 'app', 'projects', org]
            if len(parts) != 6 or parts[3:] != ["app", "projects", "acme"]:
                raise TryAgain

        try_timeout(ready, timeout=300)


    def wait_until_removed(browser, label: str) -> None:
        # Refresh inside the attempt: the menu is read from the new page.
        def gone() -> None:
            browser.refresh()
            browser.open_menu()
            for option in browser.menu_options():
                if option.element.text == label:
                    raise TryAgain

        try_timeout(gone, timeout=300)

A loading indicator means the page is not ready even if other nodes exist.
Missing content raises :class:`~automation_entities.utils.TryAgain` too.
Catching the lookup error and converting it keeps a stale node from aborting
the wait.

.. code-block:: python

    from selenium.common.exceptions import (
        NoSuchElementException,
        StaleElementReferenceException,
    )

    from automation_entities.utils import TryAgain, try_timeout


    def wait_review_ready(browser, review_id: str, timeout: float | None = None) -> None:
        # A spinner that is present, or a summary that is missing, is "not yet".
        # A stale node is caught and treated the same way. Other errors propagate.
        def ready() -> None:
            for xpath in ("//div[.='Loading...']", "//div[@class='spinner']"):
                try:
                    browser.get_element(xpath)
                except (NoSuchElementException, StaleElementReferenceException):
                    continue
                raise TryAgain

            if browser.is_page_equal(f"/reviews/{review_id}"):
                return
            try:
                browser.read_summary()
            except (AssertionError, NoSuchElementException):
                raise TryAgain

        try_timeout(ready, timeout=timeout)

Wait until a node disappears the same way. A fixed ``step`` avoids a tight
loop while a submit spinner is up. Listing
:class:`~automation_entities.utils.TryAgain` is required here because
``ignore_exceptions`` replaces the default:

.. code-block:: python

    def wait_until_settled(browser) -> None:
        # step=5 waits five seconds between attempts.
        # TryAgain is listed because ignore_exceptions replaces the default.
        def settled() -> None:
            if browser.get_elements("//div[contains(@class, 'spinner')]"):
                raise TryAgain

        try_timeout(
            settled,
            step=5,
            ignore_exceptions=(TryAgain, StaleElementReferenceException),
        )

Poll for a value and return it
-------------------------------

Return from ``fcn`` as soon as the value exists. Raise
:class:`~automation_entities.utils.TryAgain` while it does not. Refresh
between attempts when the page will not update on its own.

.. code-block:: python

    def find_comment(page, body: str):
        # Return the match. Raise TryAgain while it is absent.
        # refresh runs after the sleep, not before the first attempt.
        def match():
            for comment in page.comments():
                if comment.body == body:
                    return comment
            raise TryAgain

        return try_timeout(match, retry_action=page.refresh)


    def current_org_slug(browser) -> str:
        # ValueError here means the URL is not on an app page yet, so retry.
        def slug() -> str:
            parts = browser.check_page().split("/")
            try:
                marker = parts.index("app")
            except ValueError:
                raise TryAgain
            if marker >= len(parts) - 1:
                raise TryAgain
            return parts[marker + 1]

        return try_timeout(slug)

Bind a method with partial
--------------------------

Use :func:`functools.partial` when the attempt is one existing method plus
arguments. This is what
:meth:`~automation_entities.web_browser.WebBrowser.get_element_retry` and
:meth:`~automation_entities.web_browser.WebBrowser.get` do.

.. code-block:: python

    import functools

    from selenium.common.exceptions import NoSuchElementException, TimeoutException

    from automation_entities.utils import TimedOut, try_timeout

    # Navigation can raise TimeoutException while the browser is still working.
    try_timeout(
        functools.partial(driver.get, url),
        ignore_exceptions=(TimeoutException,),
    )

    # A tab that is not in the DOM yet. Every attempt is logged, because
    # get_element records an interaction.
    tab = try_timeout(
        functools.partial(browser.get_element, "//li[contains(., 'Timeline')]"),
        ignore_exceptions=(NoSuchElementException,),
        timeout=60,
    )
    tab.click()

    # Optional header. A miss is not a failure, and the driver call is not
    # logged as an interaction.
    try:
        heading = try_timeout(
            functools.partial(driver.find_element, "xpath", "//h1"),
            ignore_exceptions=(NoSuchElementException,),
            timeout=2,
        )
    except TimedOut:
        heading = None

A predicate over several matches
--------------------------------

:meth:`~automation_entities.web_browser.WebBrowser.find_element_retry` is this
pattern. Query the candidates, return the one that matches, and raise
:class:`~automation_entities.utils.TryAgain` when none do. Do not pass
``ignore_exceptions`` unless a stale node should also retry; the default
already retries :class:`~automation_entities.utils.TryAgain`.

.. code-block:: python

    from selenium.common.exceptions import StaleElementReferenceException

    def find_empty_field(browser, placeholder: str | None = None):
        # TryAgain when none match. StaleElementReferenceException is listed
        # because a redraw can throw it, and the tuple replaces the default.
        def find():
            for element in browser.get_elements("//textarea[.='']"):
                if placeholder is None:
                    return element
                if element.get_attribute("placeholder") == placeholder:
                    return element
            raise TryAgain

        return try_timeout(
            find,
            ignore_exceptions=(TryAgain, StaleElementReferenceException),
            timeout=10,
        )

Retry a click that is not ready
-------------------------------

Click inside ``fcn`` so a not-yet-visible or intercepted click is tried
again. Keep the ignored exception as narrow as the failure you have seen.
:class:`selenium.common.exceptions.WebDriverException` is the wide net for a
click a modal still covers. Prefer the narrower exception when you know it.

.. code-block:: python

    from selenium.common.exceptions import (
        ElementNotInteractableException,
        WebDriverException,
    )


    def open_tab(browser) -> None:
        # Retry the click itself. Ignore only the "not interactable yet" error.
        def click() -> None:
            browser.get_element("//a[.='Code']").click()

        try_timeout(click, ignore_exceptions=(ElementNotInteractableException,))


    def click_connect(browser) -> None:
        # WebDriverException is the wide net for a click a modal still covers.
        def click() -> None:
            browser.get_element("//button[.='Connect']").click()

        try_timeout(click, ignore_exceptions=(WebDriverException,))

.. _try-timeout-assertion:

Retry until an assertion holds
------------------------------

A storefront client checks that the selected store's label stuck.
``ignore_exceptions=(AssertionError,)`` is intentional: the body raises
:class:`AssertionError`, not :class:`~automation_entities.utils.TryAgain`.
The same shape retries a push that fails its own assertion, and a status
cell that is still wrong. Add ``NoSuchElementException`` when the cell may
not be in the DOM yet. Refresh from ``retry_action`` rather than at the
start of ``fcn`` when you only want the refresh after a failed attempt.

.. code-block:: python

    import functools

    from selenium.common.exceptions import NoSuchElementException

    def wait_for_store(browser, name: str) -> None:
        # The body raises AssertionError, not TryAgain, so that is what is ignored.
        def selected() -> None:
            label = browser.store_button().element.text
            if not label.startswith(name):
                raise AssertionError(f"store is {label!r}")

        try_timeout(selected, ignore_exceptions=(AssertionError,), timeout=5)


    # partial binds the method. The push's own assertion is the retry signal.
    try_timeout(
        functools.partial(repo.push, remote_name, branch),
        ignore_exceptions=(AssertionError,),
    )


    def wait_for_status(browser, address: str, status: str) -> None:
        # get_element raises NoSuchElementException when the cell is not there yet.
        # refresh runs only after a failed attempt.
        def check() -> None:
            cell = browser.get_element(f"//div[.='{address}']/../div[5]")
            if cell.element.text != status:
                raise AssertionError(cell.element.text)

        try_timeout(
            check,
            ignore_exceptions=(AssertionError, NoSuchElementException),
            retry_action=browser.refresh,
        )

.. _try-timeout-stale:

Stale nodes while collecting
----------------------------

A result grid can throw
:class:`~selenium.common.exceptions.StaleElementReferenceException` while it
is still rendering. Retry that exception only. This replaces
:class:`~automation_entities.utils.TryAgain`, so ``collect`` must not use
:class:`~automation_entities.utils.TryAgain` unless it is added to the tuple.

.. code-block:: python

    from selenium.common.exceptions import StaleElementReferenceException

    def cards(browser) -> list:
        # Retry only a stale node. TryAgain is not in the tuple, so it would escape.
        def collect() -> list:
            return [card.text for card in browser.get_elements("//div[@class='card']")]

        return try_timeout(
            collect,
            ignore_exceptions=(StaleElementReferenceException,),
        )

Inner deadline, outer retry
---------------------------

A short wait that hits its deadline should often become one failed attempt
of a longer wait. Catch :class:`~automation_entities.utils.TimedOut` and
raise :class:`~automation_entities.utils.TryAgain`. Put the refresh in
``retry_action`` so it happens between attempts, not before the first one.

.. code-block:: python

    from selenium.common.exceptions import NoSuchElementException

    def open_reviews(browser, timeout: float | None = None) -> None:
        # A missing link or a short wait_page deadline becomes one TryAgain.
        def once() -> None:
            try:
                browser.get_element("//div[.='Reviews']").click()
            except NoSuchElementException:
                raise TryAgain
            try:
                browser.wait_page("/app/reviews", timeout=5)
            except TimedOut:
                raise TryAgain

        try_timeout(once, timeout=timeout)


    def wait_for_project(browser, name: str):
        # Refresh is inside the attempt, so the first try reloads too.
        def once():
            browser.refresh()
            try:
                return browser.open_project(name)
            except TimedOut:
                raise TryAgain

        return try_timeout(once, timeout=300)

When the inner attempt is itself a :func:`~automation_entities.utils.try_timeout`,
the outer call can treat :class:`~automation_entities.utils.TimedOut` as
retryable and refresh before the next full attempt:

.. code-block:: python

    def wait_loaded(browser) -> None:
        # The inner poll gives up after 20s. The outer call treats that TimedOut
        # as one failed attempt and refreshes before the next one.
        def once() -> None:
            def quiet() -> None:
                if browser.get_elements("//p[contains(., 'Loading')]"):
                    raise TryAgain
                try:
                    browser.assert_project(timeout=5)
                except AssertionError:
                    # TimedOut is an AssertionError, so a short miss is
                    # "not yet" for this inner poll.
                    raise TryAgain

            try_timeout(quiet, timeout=20)

        try_timeout(
            once,
            ignore_exceptions=(TimedOut,),
            timeout=60,
            retry_action=browser.refresh,
        )

A click that depends on a node from another short wait uses the same
conversion. The inner :class:`~automation_entities.utils.TimedOut` becomes
:class:`~automation_entities.utils.TryAgain` for the outer poll:

.. code-block:: python

    def submit(browser, text: str) -> None:
        # find_empty_field has its own deadline. TimedOut here means "try the
        # whole click again", not "give up".
        def once() -> None:
            browser.get_element("//button[contains(., 'Review')]").click()
            try:
                field = find_empty_field(browser)
            except TimedOut:
                raise TryAgain
            field.send_keys(text)

        try_timeout(once, timeout=30)

Slow or rate-limited attempts
-----------------------------

Raise the first gap when another try any sooner will be rejected or cannot
succeed. A login that may answer "too many attempts" waits a minute, and
only retries when that message is actually on the page. A blank session
rebuilds the client and uses a 10 second gap over several minutes.

.. code-block:: python

    def sign_in(browser, username: str, password) -> None:
        # step=60: retry only after a minute, and only for the rate-limit message.
        # Any other failure, including a wrong password, propagates.
        form = browser.get_element("//form")
        form.get_element(".//input[@name='username']").send_keys(username)
        form.get_element(".//input[@name='password']").send_keys(password)

        def once() -> None:
            form.get_element(".//button[@type='submit']").click()
            try:
                browser.wait_not_page("/login", timeout=5)
            except TimedOut:
                if browser.get_elements("//div[.='Too many attempts']"):
                    raise TryAgain
                raise

        try_timeout(once, timeout=120, step=60)


    def open_session(start, timeout: float = 300):
        # A blank page is not a successful login. quit reaps that driver, then
        # TryAgain builds another. step=10 keeps the retries from stacking up.
        def once():
            browser = start()
            browser.login()
            try:
                browser.wait_loaded(timeout=20)
            except TimedOut:
                if not browser.signed_in():
                    browser.quit()
                    raise TryAgain
                raise
            return browser

        return try_timeout(once, step=10, timeout=timeout)

A one-time confirmation code uses the same long gap. On "too many attempts",
clear the field and let the next attempt read a new code. Do not clear the
field when the failure is something else.

Do not back off past a short-lived page
----------------------------------------

A landing URL can be replaced by the next route before the second or third
attempt if the gap doubles. ``step_exp=1`` polls every ``step`` seconds
(1 second by default) until the deadline.

.. code-block:: python

    def wait_for_landing(browser) -> None:
        # step_exp=1 keeps the gap at 1 second. The default of 2 would wait
        # 1s, then 2s, then 4s, and can miss a page that is only briefly visible.
        def ready() -> None:
            parts = browser.check_page().split("/")
            # ['https:', '', host, 'app', 'landing', token]
            if len(parts) != 6 or parts[3:5] != ["app", "landing"]:
                raise TryAgain

        try_timeout(ready, step_exp=1)

What not to retry
-----------------

* A programming error, a 4xx you do not expect, or an assertion that the
  test data is wrong. Those should propagate.
* :class:`~automation_entities.utils.TryAgain` after you have passed an
  ``ignore_exceptions`` tuple that omits it. The exception will not be
  retried.
* ``retry_action=browser.refresh()`` with the parentheses. That calls refresh
  immediately and disables the hook.
* ``timeout=0`` or ``step=0`` as a way to disable waiting. Both mean "use
  the default".
* An ``except AssertionError`` around the call when you only want to handle
  a deadline. Catch :class:`~automation_entities.utils.TimedOut`.

