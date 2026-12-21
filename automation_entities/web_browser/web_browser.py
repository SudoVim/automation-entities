"""
the web browser itself
"""

import functools
import os
import urllib.parse
from typing import (
    Any,
    Callable,
    Dict,
    Iterator,
    List,
    NamedTuple,
    Optional,
    Sequence,
    Set,
    Tuple,
)

import requests
from selenium.common.exceptions import (
    NoSuchElementException,
    NoSuchWindowException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement

from ..context import Context
from ..entities import Entity, SubInteraction, describe
from ..utils import SecretString, TimedOut, Timeout, TryAgain, try_timeout
from .driver import (
    Browser,
    UserAgentLookupError,
    create_webdriver,
    headless_user_agent,
    user_agent_metadata,
)

# navigator.userAgentData is missing on the initial data:, document.
# chrome://version exposes it, including the full version list.
_CHROME_VERSION_URL = "chrome://version/"

# mobile and brands are low-entropy; requesting them keeps the CDP
# metadata complete when a browser omits unsolicited fields.
_USER_AGENT_CLIENT_HINTS: Tuple[str, ...] = (
    "architecture",
    "bitness",
    "brands",
    "formFactors",
    "fullVersionList",
    "mobile",
    "model",
    "platform",
    "platformVersion",
    "wow64",
)

_USER_AGENT_DATA_SCRIPT = """
const fields = arguments[0];
const done = arguments[arguments.length - 1];
const hints = navigator.userAgentData;
if (!hints || !hints.getHighEntropyValues) {
    done(null);
    return;
}
hints.getHighEntropyValues(fields).then(done, (err) => done({error: String(err)}));
"""

# Installed in the page so pushState between Selenium polls is recorded.
# A new document does not have it. install_recorder runs it again.
_INSTALL_RECORDER_SCRIPT = """
const wantMutations = Boolean(arguments[0]);

function stamp() {
    if (
        typeof performance !== "undefined" &&
        typeof performance.timeOrigin === "number" &&
        typeof performance.now === "function"
    ) {
        return performance.timeOrigin + performance.now();
    }
    return Date.now();
}

function installWrappers() {
    // Already installed: keep the buffer and the wrappers.
    if (window.__automationEntitiesRecorder) {
        return false;
    }
    const rec = {
        events: [],
        mutations: false,
        observer: null,
    };
    function record(type) {
        rec.events.push({
            type: type,
            url: String(location.href),
            time: stamp(),
        });
    }
    const pushState = history.pushState;
    const replaceState = history.replaceState;
    history.pushState = function() {
        const result = pushState.apply(this, arguments);
        record("pushState");
        return result;
    };
    history.replaceState = function() {
        const result = replaceState.apply(this, arguments);
        record("replaceState");
        return result;
    };
    window.addEventListener("popstate", function() {
        record("popstate");
    });
    window.addEventListener("hashchange", function() {
        record("hashchange");
    });
    window.__automationEntitiesRecorder = rec;
    record("install");
    return true;
}

const installed = installWrappers();
const rec = window.__automationEntitiesRecorder;
if (
    wantMutations &&
    rec &&
    !rec.mutations &&
    typeof MutationObserver === "function"
) {
    const root = document.documentElement || document;
    const observer = new MutationObserver(function(mutations) {
        let added = 0;
        let removed = 0;
        let attributes = 0;
        for (let i = 0; i < mutations.length; i++) {
            const mutation = mutations[i];
            added += mutation.addedNodes.length;
            removed += mutation.removedNodes.length;
            if (mutation.type === "attributes") {
                attributes += 1;
            }
        }
        rec.events.push({
            type: "mutation",
            url: String(location.href),
            time: stamp(),
            added: added,
            removed: removed,
            attributes: attributes,
        });
    });
    observer.observe(root, {
        childList: true,
        subtree: true,
        attributes: true,
    });
    rec.observer = observer;
    rec.mutations = true;
}
return {
    installed: installed,
    mutations: Boolean(rec && rec.mutations),
    url: String(location.href),
};
"""

_DRAIN_RECORDER_SCRIPT = """
const rec = window.__automationEntitiesRecorder;
if (!rec) {
    return null;
}
const events = rec.events.slice();
rec.events.length = 0;
return events;
"""


def _screenshot_description(path: Optional[str], name: Optional[str]) -> str:
    if name:
        return name
    if path:
        stem = os.path.splitext(os.path.basename(path))[0]
        if stem:
            return stem
    return "screenshot"


def _format_recorded_event(event: Dict[str, Any]) -> str:
    text = f"{event.get('type')} {event.get('url')} time={event.get('time')}"
    if event.get("type") == "mutation":
        text += (
            f" added={event.get('added')} removed={event.get('removed')}"
            f" attributes={event.get('attributes')}"
        )
    return text


class WebBrowser(Entity):
    """
    :class:`Entity` representing a web browser logged into a web page. This can
    be used as a building block to create an :class:`Entity` representing a
    web client.

    :param Context context: the context to give this entity
    :param str baseurl: the base url of the web page
    :param Browser browser: the browser to use
    :param Optional[str] user_data_dir: (optional) where to store user data
    :param Optional[str] user_agent: Chrome user agent. When this is
        omitted, ``headless`` is true, and
        ``override_headless_user_agent`` is true, the first launch stores
        the reduced agent a headed Chrome of the installed major would
        send (``Chrome/<major>.0.0.0`` and this OS's frozen platform
        token) and applies it with ``Emulation.setUserAgentOverride``,
        including that browser's client hints so the full version list
        stays populated. ``--user-agent`` is not used for that default;
        it blanks those hints. If the reduced agent cannot be determined,
        the error is logged, ``user_agent`` stays unset, and Chrome's own
        agent is left in place. Pass a string to send it unchanged as
        ``--user-agent``. A headed browser keeps Chrome's own agent. The
        override is per tab, so it is applied again when the driver
        switches to a tab or window. A page that loads a new tab before
        that switch can still send ``HeadlessChrome`` on those requests.
        Reading ``driver`` after the current tab has been closed still
        returns the driver. The override runs for the window
        ``switch_to.window`` or ``new_window`` selects next. The
        ``driver`` property records the assumptions behind that.
    :param bool headless: whether to start the browser in headless mode
    :param Optional[Sequence[str]] page_hosts: extra hosts that count as
        this site when the browser follows a redirect of ``baseurl``
    :param bool override_headless_user_agent: when true (the default), a
        headless browser with no ``user_agent`` receives the reduced
        headed agent described above. Set this to false to leave Chrome's
        own headless agent in place.

    .. automethod:: debug_info
    .. autoproperty:: is_started
    .. autoproperty:: driver
    .. automethod:: close
    .. automethod:: quit
    .. automethod:: refresh

    .. automethod:: get
    .. automethod:: is_page_equal
    .. automethod:: check_page
    .. automethod:: wait_page
    .. automethod:: wait_any_of_pages
    .. automethod:: wait_not_page
    .. automethod:: wait_none_of_pages

    .. automethod:: screenshot
    .. automethod:: install_recorder
    .. automethod:: recorded_events

    .. automethod:: get_elements
    .. automethod:: get_element
    .. automethod:: get_element_retry
    .. automethod:: find_element_retry

    .. automethod:: move_to
    .. automethod:: move_to_with_offset
    .. automethod:: scroll
    .. automethod:: click

    .. automethod:: build_url
    .. automethod:: raw_request
    .. automethod:: download_file

    .. automethod:: get_alert_text
    .. automethod:: accept_alert
    .. automethod:: dismiss_alert
    """

    baseurl: str
    browser: Browser
    user_data_dir: Optional[str]
    user_agent: Optional[str]
    headless: bool
    page_hosts: Tuple[str, ...]
    override_headless_user_agent: bool

    _driver: Optional[WebDriver]
    _override_user_agent_with_cdp: bool
    _user_agent_metadata: Optional[Dict[str, Any]]
    _user_agent_handles: Set[str]
    _recorder_requested: bool
    _recorder_mutations: bool

    class WebBrowserDebugInfo(NamedTuple):
        url: str
        title: str
        name: str
        window: dict

    def __init__(
        self,
        context: Context,
        baseurl: str,
        browser: Browser = "chrome",
        user_data_dir: Optional[str] = None,
        user_agent: Optional[str] = None,
        headless: bool = True,
        page_hosts: Optional[Sequence[str]] = None,
        override_headless_user_agent: bool = True,
    ):
        self.baseurl = baseurl
        self.browser = browser
        self.user_data_dir = user_data_dir
        self.user_agent = user_agent
        self.headless = headless
        self.page_hosts = tuple(page_hosts or ())
        self.override_headless_user_agent = override_headless_user_agent

        self._driver = None
        self._override_user_agent_with_cdp = False
        self._user_agent_metadata = None
        self._user_agent_handles = set()
        self._recorder_requested = False
        self._recorder_mutations = False

        super().__init__(context, f"WebBrowser {self.baseurl}")

    def debug_info(self) -> WebBrowserDebugInfo:
        """
        Gather and return debug information about the client.
        """
        return self.WebBrowserDebugInfo(
            url=self.driver.current_url,
            title=self.driver.title,
            name=self.driver.name,
            window=self.driver.get_window_rect(),
        )

    @property
    def is_started(self) -> bool:
        """
        True when this browser holds a driver that can be used.

        Never starts a driver. False before the first launch, and false
        again after ``close`` or ``quit``. ``close`` clears the held
        driver and leaves the driver process running. ``quit`` stops that
        process.
        """
        return self._driver is not None

    @property
    def driver(self) -> WebDriver:
        """
        selenium driver object with which to interface with web client

        The first access starts the browser and opens ``baseurl``. A
        headless browser with no ``user_agent`` receives the reduced
        headed agent after that browser starts when
        ``override_headless_user_agent`` is true; see the ``user_agent``
        parameter. A later access applies that override again when the
        current tab or window does not have it yet. If that lookup
        fails, the error is logged and Chrome's own agent is left in
        place.
        ``is_started`` reports whether a driver is already held, and
        reading it does not start one.

        Closing the current tab through the selenium driver's ``close``
        leaves no current window. ``current_window_handle`` then raises
        ``NoSuchWindowException`` until ``switch_to.window`` selects
        another one. This property still returns the driver, so
        ``driver.switch_to.window(handle)`` can run. The per-tab
        override is skipped when that handle read raises
        ``NoSuchWindowException``. The ``switch_to.window`` and
        ``new_window`` hooks apply the override to the window they land
        on.

        Assumptions of this property and of that override:

        - After a launch, the property asserts that the held driver is
          not ``None``. An open window is not part of that assertion.
        - ``Emulation.setUserAgentOverride`` applies to one window. A
          handle in the remembered set already has the override. A
          handle absent from the set receives the command on the next
          apply, including when ``switch_to.window`` lands there after
          the previous window was closed.
        - The set records targets that have received the command. It
          stays as it was when a window closes. A closed handle
          remaining in the set covers only that handle. Window handles
          are not reused for a later window on the same driver.
        - ``NoSuchWindowException`` from ``current_window_handle`` means
          there is no current window. The override catches that
          exception on the handle read, skips CDP, and returns. The
          read's other exceptions propagate, including a dead session.
          With a live window, a missing agent string or missing
          client-hint metadata raises ``AssertionError``.
        - ``WebBrowser.close`` closes the current window and drops the
          held driver. The selenium ``close`` leaves the driver started.
        """
        if not self.is_started:
            self._launch_driver()
        elif self._override_user_agent_with_cdp:
            self._apply_user_agent_override()

        driver = self._driver
        assert driver is not None
        return driver

    def _launch_driver(self) -> None:
        with self.interaction():
            self.request(f"open {self.baseurl}")

            if (
                self.headless
                and self.user_agent is None
                and self.override_headless_user_agent
            ):
                try:
                    self.user_agent = headless_user_agent()
                except UserAgentLookupError as exc:
                    with self.result() as result:
                        result.log(f"headless user agent not determined: {exc}")
                # A lookup that leaves user_agent unset must not enable CDP.
                if self.user_agent is not None:
                    self._override_user_agent_with_cdp = True

            driver = self._create_driver()
            try:
                driver.set_page_load_timeout(30)

                # FIXME: This should probably be configurable.
                driver.set_window_size(1600, 900)

                if self._override_user_agent_with_cdp:
                    self._user_agent_handles = set()
                    self._user_agent_metadata = self._collect_user_agent_metadata(
                        driver
                    )
                    self._install_user_agent_hooks(driver)
                    self._apply_user_agent_override(driver)
            except Exception:
                self._release_failed_driver(driver)
                raise

            self._driver = driver
            driver.get(self.baseurl)
            # A relaunch is a new document. Reinstall after baseurl loads.
            self._restore_recorder()

    def _create_driver(self) -> WebDriver:
        # --user-agent blanks full-version client hints. The reduced agent
        # is applied with CDP after launch instead.
        return create_webdriver(
            self.browser,
            headless=self.headless,
            user_data_dir=self.user_data_dir,
            user_agent=(
                None if self._override_user_agent_with_cdp else self.user_agent
            ),
        )

    def _collect_user_agent_metadata(self, driver: WebDriver) -> Dict[str, Any]:
        """
        Read client hints from a throwaway ``chrome://version/`` tab.

        The initial ``data:,`` document does not expose
        ``navigator.userAgentData``. Closing the throwaway tab leaves the
        original window's history untouched, so the first request to
        ``baseurl`` is still the one that carries the reduced agent.
        """
        main = driver.current_window_handle
        driver.switch_to.new_window("tab")
        try:
            driver.get(_CHROME_VERSION_URL)
            raw = driver.execute_async_script(
                _USER_AGENT_DATA_SCRIPT,
                list(_USER_AGENT_CLIENT_HINTS),
            )
        finally:
            try:
                driver.close()
            finally:
                driver.switch_to.window(main)

        if not isinstance(raw, dict) or "brands" not in raw:
            raise AssertionError("could not read headless Chrome client hints")

        return user_agent_metadata(raw)

    def _install_user_agent_hooks(self, driver: WebDriver) -> None:
        """
        Re-apply the override when focus moves to another tab or window.

        ``Emulation.setUserAgentOverride`` is per target. A new tab or
        window keeps headless Chrome's own agent until the command runs
        there. ``new_window`` switches with ``_w3c_window`` rather than
        ``window``, so both methods are wrapped. Each wrapper switches
        first, then applies the override to the window that is current
        afterward. That still runs when the previous window was already
        closed. Reading ``driver`` to reach ``switch_to`` skips the
        override when ``current_window_handle`` raises
        ``NoSuchWindowException``.
        """
        switch_to = driver.switch_to
        original_window = switch_to.window
        original_new_window = switch_to.new_window

        def window(window_name: str) -> None:
            original_window(window_name)
            self._apply_user_agent_override()

        def new_window(type_hint: Optional[str] = None) -> None:
            original_new_window(type_hint)
            self._apply_user_agent_override()

        switch_to.window = window  # type: ignore[method-assign]
        switch_to.new_window = new_window  # type: ignore[method-assign]

    def _apply_user_agent_override(self, driver: Optional[WebDriver] = None) -> None:
        """
        Apply the reduced agent to the current window, once per handle.

        ``current_window_handle`` raises ``NoSuchWindowException`` when
        the current window has been closed. There is no target to
        override then. Callers read ``driver`` in order to select a
        window that is still open, so that exception is caught on this
        read and CDP is skipped. Handles already overridden stay
        recorded. This does not clear them. Any other exception from
        the read propagates. See the ``driver`` property for the full
        assumptions.
        """
        if driver is None:
            driver = self._driver
        if driver is None or not self._override_user_agent_with_cdp:
            return

        try:
            handle = driver.current_window_handle
        except NoSuchWindowException:
            return

        if handle in self._user_agent_handles:
            return

        metadata = self._user_agent_metadata
        user_agent = self.user_agent
        if metadata is None or user_agent is None:
            raise AssertionError("headless user agent override is missing metadata")

        driver.execute_cdp_cmd(
            "Emulation.setUserAgentOverride",
            {"userAgent": user_agent, "userAgentMetadata": metadata},
        )
        self._user_agent_handles.add(handle)

    def _release_failed_driver(self, driver: WebDriver) -> None:
        """
        Quit a driver that never became the held one.

        A failed client-hint read happens before ``baseurl`` is opened.
        Leaving that driver stored would make every later ``driver``
        access fail with missing override metadata. ``is_started`` stays
        false so the next access can launch again.
        """
        pid = driver.service.process.pid
        driver.quit()

        try:
            _ = os.waitpid(pid, os.WNOHANG)

        except ChildProcessError:
            pass

    def _shutdown_driver(self) -> None:
        """
        Stop the current driver and reap its process.

        Does not log. ``quit`` logs, then calls this.
        """
        if not self.is_started:
            return

        driver = self._driver
        assert driver is not None

        pid = driver.service.process.pid
        driver.quit()
        self._driver = None

        try:
            _ = os.waitpid(pid, os.WNOHANG)

        except ChildProcessError:
            pass

    def close(self) -> None:
        """
        Close the current window. The driver process keeps running.

        Use ``quit`` to stop the driver and reap its process. Does nothing
        when the driver was never started. Reading ``driver`` would start
        one. Clears the held driver, so ``is_started`` is false afterward.
        """
        if not self.is_started:
            return

        with self.interaction():
            self.request("close")
            self.driver.close()
            self._driver = None

    def quit(self) -> None:
        """
        Stop the driver and reap its process.

        ``close`` only closes the current window. Does nothing when the
        driver was never started, so a ``finally`` block can call ``quit``
        after a failed launch. Reading ``driver`` would start one.
        ``is_started`` is false afterward.
        """
        if not self.is_started:
            return

        with self.interaction():
            self.request("quit")
            self._shutdown_driver()

    def refresh(self) -> None:
        """
        Refresh the current page.

        When a page recorder is installed, it is installed again once the
        new document has loaded. Events not read before the refresh are
        gone. See
        :meth:`~automation_entities.web_browser.WebBrowser.install_recorder`.
        """
        with self.interaction():
            self.request("refresh")
            self.driver.refresh()
            self._restore_recorder()
            self.page_info_result()

    def page_info_result(self) -> None:
        """
        Log page info.
        """
        with self.result() as result:
            result.log(f"Title: {self.driver.title}")

            try:
                h1 = try_timeout(
                    functools.partial(self.driver.find_element, "xpath", "//h1"),
                    ignore_exceptions=(NoSuchElementException,),
                    timeout=2,
                )

            except TimedOut:
                h1 = None

            if h1:
                header = h1.text
                result.log(f"Header: {header}")

    def get(self, url: str) -> None:
        """
        Navigate to the given *url*.

        When a page recorder is installed, it is installed again once the
        new document has loaded, before the page-info read. Events not
        read before this navigation are gone. See
        :meth:`~automation_entities.web_browser.WebBrowser.install_recorder`.
        """
        with self.interaction():
            self.request(f"GET {url}")
            try_timeout(
                functools.partial(self.driver.get, url),
                ignore_exceptions=(TimeoutException,),
            )
            self._restore_recorder()
            self.page_info_result()

    def compare_page(
        self, result: SubInteraction, page: str, baseurl: Optional[str] = None
    ) -> bool:
        """
        Compare that the current page matches the given *page* and, optionally,
        *baseurl*.

        Hosts in ``page_hosts`` also match when the comparison origin is this
        browser's base URL. A redirect from ``shop.example`` to
        ``www.shop.example`` then counts as the same page. An explicit
        *baseurl* for a different host is compared on its own.
        """
        origin = baseurl or self.baseurl
        compare_url = urllib.parse.urlparse(origin + page)
        current_url = self.driver.current_url
        is_page = urllib.parse.urlparse(current_url)
        result.log(f"URL: {current_url}")
        if compare_url.scheme != is_page.scheme:
            return False
        allowed = {compare_url.netloc}
        if urllib.parse.urlparse(self.baseurl).netloc == compare_url.netloc:
            allowed.update(self.page_hosts)
        if is_page.netloc not in allowed:
            return False
        if compare_url.path.rstrip("/") != is_page.path.rstrip("/"):
            return False
        # TODO: I'd like for this function to eventually allow comparisons of
        # other components of the URL, but for now, I'm keeping it simple.
        return True

    def is_page_equal(self, page: str, baseurl: Optional[str] = None) -> bool:
        """
        Check if the current URL patches the given *page*.
        """
        with self.interaction():
            self.request(f"is_page_equal {page} baseurl={baseurl}")
            with self.result() as result:
                return self.compare_page(result, page, baseurl=baseurl)

    def check_page(self) -> str:
        """
        Return the current page URL and ensure that it's logged.
        """
        with self.interaction():
            self.request(f"check_page")
            with self.result() as result:
                result.log(f"URL: {self.driver.current_url}")
                return self.driver.current_url

    def screenshot(
        self, path: Optional[str] = None, *, name: Optional[str] = None
    ) -> bytes:
        """
        Take a PNG of the current page and return the bytes.

        The image is the browser viewport.
        :meth:`~automation_entities.web_browser.Element.screenshot` writes
        one element to a path and does not return the bytes.

        *path*, when given, is a file the caller names. Those bytes are
        written there as well as returned. The parent directory has to
        exist.

        The same bytes are written through
        :meth:`~automation_entities.context.Context.log_file` with
        extension ``png`` and mode ``wb``. *name* is that artifact's
        description. It defaults to the filename stem of *path*, or
        ``screenshot`` when *path* is omitted. Only a listener with
        :attr:`~automation_entities.context.ContextListener.supports_binary`
        set true is asked. It returns a binary file from
        :meth:`~automation_entities.context.ContextListener.open_file`,
        or ``None`` to skip. A text file returned for this mode is
        closed and skipped. With no listener, the write is discarded
        and the returned bytes are unchanged.

        This is the page on screen at the call. A route that has already
        changed is not reconstructed. Pair it with
        :meth:`~automation_entities.web_browser.WebBrowser.recorded_events`
        while that route is still current.
        """
        description = _screenshot_description(path, name)
        label = path or description
        with self.interaction():
            self.request(f"screenshot {label}")
            png = self.driver.get_screenshot_as_png()
            if not isinstance(png, bytes):
                raise AssertionError("page screenshot was not PNG bytes")
            if path:
                with open(path, "wb") as fobj:
                    fobj.write(png)
            with self.context.log_target.log_file(description, "png", "wb") as handle:
                handle.write(png)
            with self.result() as result:
                result.log(f"{description}.png {len(png)} bytes")
            return png

    def install_recorder(self, mutations: bool = False) -> bool:
        """
        Install an in-page recorder on the current document.

        The recorder wraps ``history.pushState`` and
        ``history.replaceState`` and listens for ``popstate`` and
        ``hashchange``. Each event stores the URL after the change and
        the page's own clock, ``performance.timeOrigin +
        performance.now()`` (milliseconds since the Unix epoch).
        ``Date.now()`` is used when ``performance.timeOrigin`` is
        missing. Events that happen between Selenium polls stay in the
        page until
        :meth:`~automation_entities.web_browser.WebBrowser.recorded_events`
        reads them, including a route that is no longer the current URL.

        *mutations* also records DOM mutations under
        ``document.documentElement``: added nodes, removed nodes, and
        attribute changes. The event counts those. It does not include
        the nodes. Once mutations are on for this browser, later
        installs keep them on, including on a new document. A later call
        does not turn them off.

        Installing again on the same document keeps the existing buffer
        and the existing wrappers. Returns true when this call installed
        the wrappers, false when they were already present.

        A full navigation destroys the document and this recorder with
        it. That includes ``location.assign``, assigning
        ``location.href``, a link that loads a new document,
        :meth:`~automation_entities.web_browser.WebBrowser.get`,
        and :meth:`~automation_entities.web_browser.WebBrowser.refresh`.
        Events not yet read are gone. Scripts that run during the load,
        before this method runs again, are not recorded.
        :meth:`~automation_entities.web_browser.WebBrowser.get` and
        :meth:`~automation_entities.web_browser.WebBrowser.refresh`
        install it again as soon as the new document has loaded. A
        launch after ``quit`` does too. Any other full load is installed
        again on the next
        :meth:`~automation_entities.web_browser.WebBrowser.recorded_events`,
        which finds the marker missing. The new buffer starts with an
        ``install`` event whose time is that reinstall, not the
        navigation.

        The recorder does not see a route that was left before it was
        installed. A page that replaces ``history.pushState`` after this
        call drops the wrapper.
        :meth:`~automation_entities.web_browser.WebBrowser.screenshot`
        is the current page only. A route that is already gone is in
        the event list, and a screenshot taken then shows whatever is
        on screen now.
        """
        if mutations:
            self._recorder_mutations = True
        self._recorder_requested = True
        with self.interaction():
            self.request(f"install_recorder mutations={self._recorder_mutations}")
            status = self._install_recorder()
            with self.result() as result:
                result.log(
                    f"installed={bool(status['installed'])} "
                    f"mutations={bool(status['mutations'])} "
                    f"url={status['url']}"
                )
            return bool(status["installed"])

    def recorded_events(self) -> List[Dict[str, Any]]:
        """
        Return events recorded since the last read, then clear them.

        Each event is a dict with ``type``, ``url``, and ``time``.
        ``time`` is the page's clock in milliseconds since the Unix
        epoch, not the time of this call. ``type`` is ``install``,
        ``pushState``, ``replaceState``, ``popstate``, ``hashchange``,
        or ``mutation``. ``install`` is the current URL when the
        recorder was installed or reinstalled, not a route change.
        Mutation events also have ``added``, ``removed``, and
        ``attributes`` counts.

        The list includes events that happened between Selenium polls.
        Call
        :meth:`~automation_entities.web_browser.WebBrowser.screenshot`
        when the route you care about is still the current page. A
        screenshot cannot reconstruct an earlier one.

        Raises ``AssertionError`` when
        :meth:`~automation_entities.web_browser.WebBrowser.install_recorder`
        has not been called. When the document was replaced and the
        recorder is gone, this installs it again and returns the new
        buffer. That
        buffer's ``install`` event is the new document at reinstall
        time. Events from the discarded document that were not read, and
        events in the new document before this call, are not in the
        list. The result log includes ``reinstalled after navigation``.
        """
        with self.interaction():
            self.request("recorded_events")
            if not self._recorder_requested:
                raise AssertionError("page recorder is not installed")

            events = self._drain_recorder()
            reinstalled = False
            if events is None:
                self.install_recorder(self._recorder_mutations)
                events = self._drain_recorder()
                reinstalled = True
                if events is None:
                    raise AssertionError("page recorder did not install")

            with self.result() as result:
                if reinstalled:
                    result.log("reinstalled after navigation")
                result.log(f"{len(events)} events")
                for event in events:
                    result.log(_format_recorded_event(event))
            return events

    def _install_recorder(self) -> Dict[str, Any]:
        raw = self.driver.execute_script(
            _INSTALL_RECORDER_SCRIPT, self._recorder_mutations
        )
        if not isinstance(raw, dict) or "installed" not in raw:
            raise AssertionError("page recorder did not install")
        return {
            "installed": raw["installed"],
            "mutations": raw.get("mutations"),
            "url": raw.get("url"),
        }

    def _drain_recorder(self) -> Optional[List[Dict[str, Any]]]:
        raw = self.driver.execute_script(_DRAIN_RECORDER_SCRIPT)
        if raw is None:
            return None
        if not isinstance(raw, list):
            raise AssertionError("page recorder returned an unexpected event list")
        events: List[Dict[str, Any]] = []
        for item in raw:
            if not isinstance(item, dict):
                raise AssertionError("page recorder returned an unexpected event")
            events.append(dict(item))
        return events

    def _restore_recorder(self) -> None:
        """
        Install the recorder again after a navigation this browser performed.

        No-op until
        :meth:`~automation_entities.web_browser.WebBrowser.install_recorder`.
        The new document does not have the wrappers. Events that were
        not read are already gone.
        """
        if not self._recorder_requested:
            return
        self.install_recorder(self._recorder_mutations)

    def wait_page(
        self,
        page: str,
        timeout: Timeout = None,
        baseurl: Optional[str] = None,
        step: Optional[float] = None,
        step_exp: Optional[float] = None,
    ) -> None:
        """
        Wait until we get to the desired *page*.

        *timeout*, *step*, and *step_exp* are forwarded to
        :func:`~automation_entities.utils.try_timeout`. ``None`` keeps that
        function's defaults (60 seconds, a 1 second first gap, and a backoff
        exponent of 2). ``0`` selects those defaults as well.

        :param str page: path to wait for
        :param timeout: seconds to wait. ``None`` or ``0`` selects 60
        :param baseurl: origin used instead of this browser's base URL
        :param float step: seconds between the first and second checks.
            ``None`` or ``0`` selects 1
        :param float step_exp: backoff exponent for later checks. ``None``
            or ``0`` selects 2. ``1`` keeps the gap constant
        """
        with self.interaction():
            self.request(f"wait_page {page} timeout={timeout} baseurl={baseurl}")

            self._wait_any_of_pages(
                (page,),
                timeout=timeout,
                baseurl=baseurl,
                step=step,
                step_exp=step_exp,
            )

    def wait_any_of_pages(
        self,
        pages: Tuple[str, ...],
        timeout: Timeout = None,
        baseurl: Optional[str] = None,
        step: Optional[float] = None,
        step_exp: Optional[float] = None,
    ) -> None:
        """
        Wait until any of the given *pages* are reached.

        *timeout*, *step*, and *step_exp* are forwarded to
        :func:`~automation_entities.utils.try_timeout`. ``None`` keeps that
        function's defaults (60 seconds, a 1 second first gap, and a backoff
        exponent of 2). ``0`` selects those defaults as well.

        :param pages: paths to wait for
        :param timeout: seconds to wait. ``None`` or ``0`` selects 60
        :param baseurl: origin used instead of this browser's base URL
        :param float step: seconds between the first and second checks.
            ``None`` or ``0`` selects 1
        :param float step_exp: backoff exponent for later checks. ``None``
            or ``0`` selects 2. ``1`` keeps the gap constant
        """
        with self.interaction():
            self.request(
                f"wait_any_of_pages {pages} timeout={timeout} baseurl={baseurl}"
            )

            self._wait_any_of_pages(
                pages,
                timeout=timeout,
                baseurl=baseurl,
                step=step,
                step_exp=step_exp,
            )

    def _wait_any_of_pages(
        self,
        pages: Tuple[str, ...],
        timeout: Timeout = None,
        baseurl: Optional[str] = None,
        step: Optional[float] = None,
        step_exp: Optional[float] = None,
    ) -> None:
        with self.result() as result:
            try_timeout(
                functools.partial(
                    self._wait_any_of_pages_fcn, result, pages, baseurl=baseurl
                ),
                timeout=timeout,
                step=step,
                step_exp=step_exp,
            )

    def _wait_any_of_pages_fcn(
        self,
        result: SubInteraction,
        pages: Tuple[str, ...],
        baseurl: Optional[str] = None,
    ) -> None:
        if not any(self.compare_page(result, p, baseurl=baseurl) for p in pages):
            raise TryAgain

    def wait_not_page(
        self,
        page: str,
        timeout: Timeout = None,
        baseurl: Optional[str] = None,
        step: Optional[float] = None,
        step_exp: Optional[float] = None,
    ) -> None:
        """
        Wait until we are no longer on the given *page*.

        *timeout*, *step*, and *step_exp* are forwarded to
        :func:`~automation_entities.utils.try_timeout`. ``None`` keeps that
        function's defaults (60 seconds, a 1 second first gap, and a backoff
        exponent of 2). ``0`` selects those defaults as well.

        :param str page: path to leave
        :param timeout: seconds to wait. ``None`` or ``0`` selects 60
        :param baseurl: origin used instead of this browser's base URL
        :param float step: seconds between the first and second checks.
            ``None`` or ``0`` selects 1
        :param float step_exp: backoff exponent for later checks. ``None``
            or ``0`` selects 2. ``1`` keeps the gap constant
        """
        with self.interaction():
            self.request(f"wait_not_page {page} timeout={timeout} baseurl={baseurl}")
            self._wait_none_of_pages(
                (page,),
                timeout=timeout,
                baseurl=baseurl,
                step=step,
                step_exp=step_exp,
            )

    def wait_none_of_pages(
        self,
        pages: Tuple[str, ...],
        timeout: Timeout = None,
        baseurl: Optional[str] = None,
        step: Optional[float] = None,
        step_exp: Optional[float] = None,
    ) -> None:
        """
        Wait until we are no longer on any of the given *pages*.

        *timeout*, *step*, and *step_exp* are forwarded to
        :func:`~automation_entities.utils.try_timeout`. ``None`` keeps that
        function's defaults (60 seconds, a 1 second first gap, and a backoff
        exponent of 2). ``0`` selects those defaults as well.

        :param pages: paths to leave
        :param timeout: seconds to wait. ``None`` or ``0`` selects 60
        :param baseurl: origin used instead of this browser's base URL
        :param float step: seconds between the first and second checks.
            ``None`` or ``0`` selects 1
        :param float step_exp: backoff exponent for later checks. ``None``
            or ``0`` selects 2. ``1`` keeps the gap constant
        """
        with self.interaction():
            self.request(
                f"wait_none_of_pages {pages} timeout={timeout} baseurl={baseurl}"
            )
            self._wait_none_of_pages(
                pages,
                timeout=timeout,
                baseurl=baseurl,
                step=step,
                step_exp=step_exp,
            )

    def _wait_none_of_pages(
        self,
        pages: Tuple[str, ...],
        timeout: Timeout = None,
        baseurl: Optional[str] = None,
        step: Optional[float] = None,
        step_exp: Optional[float] = None,
    ) -> None:
        with self.result() as result:
            try_timeout(
                functools.partial(
                    self._wait_none_of_pages_fcn, result, pages, baseurl=baseurl
                ),
                timeout=timeout,
                step=step,
                step_exp=step_exp,
            )

    def _wait_none_of_pages_fcn(
        self,
        result: SubInteraction,
        pages: Tuple[str, ...],
        baseurl: Optional[str] = None,
    ) -> None:
        if any(self.compare_page(result, p, baseurl=baseurl) for p in pages):
            raise TryAgain

    def get_elements(self, xpath: str) -> List["Element"]:
        """
        Get and return all elements matching given *xpath*.
        """
        with self.interaction():
            self.request(f"get_elements {xpath}")
            elements = [
                Element(self.context, e)
                for e in self.driver.find_elements("xpath", xpath)
            ]

            with self.result() as result:
                if len(elements) == 0:
                    result.log("--nothing--")

                else:
                    for element in elements:
                        result.log(f"{element}")

                return elements

    def get_element(self, xpath: str) -> "Element":
        """
        Get and return elements matching given *xpath*.
        """
        with self.interaction():
            self.request(f"get_element {xpath}")
            e = self.driver.find_element("xpath", xpath)

            with self.result() as result:
                element = Element(self.context, e)
                result.log(f"{element}")
                return element

    @describe
    def get_element_retry(self, xpath: str, timeout: Timeout = None) -> "Element":
        """
        Query the element denoted by the given *xpath* until it's discovered or
        the given *timeout* is reached.
        """
        return try_timeout(
            functools.partial(self.get_element, xpath),
            ignore_exceptions=(
                NoSuchElementException,
                StaleElementReferenceException,
            ),
            timeout=timeout,
        )

    @describe
    def find_element_retry(
        self, xpath: str, fcn: Callable[["Element"], bool], timeout: Timeout = None
    ) -> "Element":
        """
        Query the elements denoted by the given *xpath* and run *fcn* against
        each element to find the one desired until the given *timeout* is reached.
        """

        def find():
            elements = self.get_elements(xpath)
            for element in elements:
                if fcn(element):
                    return element

            raise TryAgain

        return try_timeout(find, timeout=timeout)

    def move_to(self, element: "Element") -> None:
        """
        Move to the given *element*.
        """
        with self.interaction():
            self.request(f"move_to {element}")
            ActionChains(self.driver).move_to_element(element.element).perform()

    def move_to_with_offset(self, element: "Element", x: int = 0, y: int = 0) -> None:
        """
        Move to the given *element*.
        """
        with self.interaction():
            self.request(f"move_to_with_offset {element} x={x} y={y}")
            ActionChains(self.driver).move_to_element_with_offset(
                element.element, x, y
            ).perform()

    def scroll(self, x: int = 0, y: int = 0) -> None:
        """
        Scroll by the given amount
        """
        with self.interaction():
            self.request(f"scroll x={x} y={y}")
            ActionChains(self.driver).scroll_by_amount(x, y).perform()

    def click(self) -> None:
        """
        Click wherever the cursor currently is.
        """
        with self.interaction():
            self.request(f"click")
            ActionChains(self.driver).click().perform()

    def build_url(self, path: str) -> str:
        """
        Build URL out of our baseurl using the given *path*.
        """
        parsed = urllib.parse.urlparse(path)
        if parsed.scheme or parsed.netloc:
            return path

        return self.baseurl.rstrip("/") + "/" + path.lstrip("/")

    def raw_request(self, method: str, path: str, **kwds: Any) -> requests.Response:
        """
        Issue a request using the current user session info of the browser. In
        this way, you can call APIs that require an active browser session
        without having to click buttons or scrape rendered HTML.

        ``User-Agent`` is ``navigator.userAgent`` on the current tab. That
        is the reduced headless agent when the CDP override is active,
        including after a switch to a tab or window that just received it.
        """
        with self.interaction():
            self.request(f"request {method} {path}")

            s = requests.session()

            parsed = urllib.parse.urlparse(self.driver.current_url)
            user_agent = self.driver.execute_script("return navigator.userAgent;")
            headers = {
                "User-Agent": user_agent,
                "Origin": f"{parsed.scheme}://{parsed.netloc}",
                "Referer": self.driver.current_url,
            }
            s.headers.update(headers)
            s.headers.update(kwds.get("headers", {}))

            for cookie in self.driver.get_cookies():
                c = {cookie["name"]: cookie["value"]}
                s.cookies.update(c)

            return s.request(method, self.build_url(path), **kwds)

    def download_file(self, src: str, filepath: str) -> None:
        """
        Download the file with the given *src* URL to the given *filepath*.
        This method will use the same User-Agent and cookies as the browser so
        that it seems like the action is being performed by the same user.
        """
        with self.interaction():
            self.request(f"download_file {src} -> {filepath}")

            r = self.raw_request("GET", src, allow_redirects=True)
            with open(filepath, "wb") as fobj:
                fobj.write(r.content)

    def get_alert_text(self) -> str:
        """
        Get the text of the alert popup.
        """
        with self.interaction():
            self.request("alert_text")
            with self.result() as result:
                result.log(self.driver.switch_to.alert.text)
                return self.driver.switch_to.alert.text

    def accept_alert(self) -> None:
        """
        Accept the current alert prompt.
        """
        with self.interaction():
            self.request("accept_alert")
            self.driver.switch_to.alert.accept()

    def dismiss_alert(self) -> None:
        """
        Dismiss the current alert prompt.
        """
        with self.interaction():
            self.request("dismiss_alert")
            self.driver.switch_to.alert.dismiss()


class Element(Entity):
    """
    :class:`Entity` wrapping the
    :class:`selenium.webdriver.remote.webelement.WebElement` component.

    .. autoattribute:: element

    .. automethod:: get_elements
    .. automethod:: iter_elements
    .. automethod:: get_element
    .. automethod:: get_element_retry
    .. automethod:: get_text
    .. automethod:: get_attribute
    .. automethod:: assert_attribute
    .. automethod:: clear
    .. automethod:: send_keys
    .. automethod:: screenshot
    .. automethod:: submit
    .. automethod:: click
    """

    #: selenium element to wrap
    element: WebElement

    def __init__(self, context, element):
        self.element = element

        super().__init__(context, f"{self}")

    def get_elements(self, xpath: str) -> List["Element"]:
        """
        Get and return all elements matching given *xpath*.
        """
        with self.interaction():
            self.request(f"get_elements {xpath}")

            elements = [
                Element(self.context, e)
                for e in self.element.find_elements("xpath", xpath)
            ]

            with self.result() as result:
                if len(elements) == 0:
                    result.log("--nothing--")

                else:
                    for element in elements:
                        result.log(f"{element}")

                return elements

    def iter_elements(self, xpath: str) -> Iterator["Element"]:
        with self.interaction():
            self.request(f"iter_elements {xpath}")
            with self.result() as result:
                for e in self.element.find_elements("xpath", xpath):
                    element = Element(self.context, e)
                    result.log(f"{element}")
                    yield element

    def get_element(self, xpath: str) -> "Element":
        """
        get an elements matching given xpath
        """
        with self.interaction():
            self.request(f"get_element {xpath}")

            e = self.element.find_element("xpath", xpath)

            with self.result() as result:
                element = Element(self.context, e)
                result.log(f"{element}")
                return element

    @describe
    def get_element_retry(self, xpath: str, timeout: Timeout = None) -> "Element":
        """
        continually query the given element until success
        """
        return try_timeout(
            functools.partial(self.get_element, xpath),
            ignore_exceptions=(
                NoSuchElementException,
                StaleElementReferenceException,
            ),
            timeout=timeout,
        )

    def get_text(self) -> str:
        """
        Get the text of this element
        """
        with self.interaction():
            self.request(f"text")
            with self.result() as result:
                text = self.element.text
                result.log(f"{text}")
                return text

    def get_attribute(self, attr: str) -> Optional[str]:
        """
        Return the attribute denoted by the given *attr* string.
        """
        with self.interaction():
            self.request(f"get_attribute {attr}")
            with self.result() as result:
                val = self.element.get_attribute(attr)
                result.log(f"{val}")
                return val

    @describe
    def assert_attribute(self, attr: str, val: str) -> None:
        """
        Assert that the given *attr* is the given *val*.
        """
        if self.get_attribute(attr) != val:
            raise AssertionError(f"Attribute {attr} does not equal expected {val}")

    def clear(self) -> None:
        """
        Clear the text in this element. This should be used for elements that
        take user input.
        """
        with self.interaction():
            self.request(f"clear")
            self.element.clear()

    def send_keys(self, keys: str, hidden: bool = False) -> None:
        """
        Send the given *keys* to the element and optionally hide them from
        logging with the *hidden* keyword argument. This should be used for
        elements that take user input.
        """
        hidden = hidden or isinstance(keys, SecretString)
        keys = keys if not hidden else SecretString(keys)
        print_val = repr(keys)
        with self.interaction():
            self.request(f"send_keys {print_val}")
            self.element.send_keys(keys)

    def screenshot(self, fname: str) -> None:
        """
        Take a screenshot of the given element and save it to *fname*.
        """
        with self.interaction():
            self.request(f"screenshot {fname}")
            self.element.screenshot(fname)

    def submit(self) -> None:
        """
        Submit the given element. This should be used for form elements.
        """
        with self.interaction():
            self.request("submit")
            self.element.submit()

    def click(self) -> None:
        """
        Click the given element.
        """
        with self.interaction():
            self.request("click")
            self.element.click()

    PRINT_ATTRS = ["name", "placeholder", "value"]

    def __str__(self) -> str:
        print_attrs = {}
        for attr in self.PRINT_ATTRS:
            val = self.element.get_attribute(attr)
            if val:
                print_attrs[attr] = val

        def format_attrs():
            if not print_attrs:
                return ""

            return " " + (
                " ".join(f"{k}={repr(v)}" for k, v in sorted(print_attrs.items()))
            )

        text = self.element.text
        if len(text) > 100:
            text = text[:97] + "..."
        if self.element.text:
            return f"<{self.element.tag_name}{format_attrs()}>{text}</{self.element.tag_name}>"

        else:
            return f"<{self.element.tag_name}{format_attrs()} />"

    def __repr__(self) -> str:
        # @describe logs this after the method returns. A redraw between
        # those two reads must not fail the call. str() still raises, so a
        # log read inside try_timeout can retry.
        try:
            return self.__str__()
        except StaleElementReferenceException:
            return "<stale>"
