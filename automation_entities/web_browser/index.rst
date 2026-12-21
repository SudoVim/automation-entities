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

.. _web-browser-user-agent:

User agent and client hints
===========================

Headless Chrome's own user agent contains ``HeadlessChrome``. Sites that
block headless browsers can reject a request that carries that token. The
default headless :class:`WebBrowser` sends the reduced agent a headed
Chrome of the same major version would send, and it keeps that browser's
full-version client hints.

The reduced agent is ``Chrome/<major>.0.0.0`` plus this operating system's
frozen platform token. :func:`~automation_entities.web_browser.driver.headless_user_agent`
builds it from ``chrome --version``. The client hints are not invented.
They are read from ``navigator.userAgentData`` on a throwaway
``chrome://version/`` tab before any override is applied. That read has to
happen first: ``--user-agent`` and a user-agent override both replace the
hints the running browser would report, and a later read would see an
empty ``fullVersionList``.

``Emulation.setUserAgentOverride`` applies to one target. The current page
receives it before ``baseurl`` is opened, so that navigation uses the
reduced agent and the hints that were just read. The command does not
follow a page into a tab the page opens. By the time the driver switches
to that tab, the tab has already sent its first request. In 1.0.6 the
launch flag ``--user-agent`` covered that request, and it also cleared
``Sec-CH-UA-Full-Version-List``.

The default path does not pass ``--user-agent``. After the hints are read,
devtools ``Target.setAutoAttach`` is turned on with
``waitForDebuggerOnStart`` for page targets. Chrome then pauses a new tab
or window before its first request. A watcher on the browser devtools
socket sets the same override on that page and then sends
``Runtime.runIfWaitingForDebugger``, which lets the request go out. The
socket is opened with the origin header suppressed, so Chrome accepts it
without ``--remote-allow-origins``. The watcher is stopped when the
browser is closed or quit. Leaving auto-attach on would pause later pages
with nothing to resume them. If the override command fails, the page is
still resumed. If the watch ends on its own, because the socket errors,
returns an empty frame, or cannot set a read timeout, the watcher closes
the socket and emits a ``RuntimeWarning``. Closing the socket drops that
devtools session, and Chrome drops the auto-attach that belonged to it,
so new pages are not left paused. A page opened after that exit does not
get the reduced agent until the browser is launched again. An attach
event is expected to carry a ``sessionId``. A page that arrives without
one is attached again by its ``targetId``, and if that fails the override
and the resume are sent to that target directly.

These assertions are part of the design:

- The paused targets are CDP type ``page`` (tabs and windows). A
  ``target="_blank"`` link is a page. Workers and frames are not paused.
- The pause holds the new page's first request. The reduced agent and the
  full version list are set before that request is sent.
- High-entropy client-hint headers, including
  ``Sec-CH-UA-Full-Version-List``, are sent when the origin has already
  asked for them with ``Accept-CH``. ``navigator.userAgentData`` exposes
  the full version list without that header. The metadata copied into the
  override is the browser's own hints: brands, the full version list,
  platform, platform version, architecture, model, and mobile.
  ``uaFullVersion`` is not a devtools field; the full version list carries
  the versions.
- An explicit ``user_agent`` is passed through as ``--user-agent`` and
  skips the reduced agent, the hint read, and the watcher. That flag
  blanks the full version list. That is the caller's string, unchanged.
- ``override_headless_user_agent=False`` and a headed browser keep
  Chrome's own agent. Neither starts the watcher.
- When the reduced agent cannot be determined, the error is logged,
  ``user_agent`` stays unset, and Chrome's own agent is left in place.
- When the hint read or the devtools watch fails before ``baseurl`` is
  opened, the driver is discarded and the error propagates. A later use
  can launch again.
- When the watcher dies after launch, the socket is closed and a
  ``RuntimeWarning`` names the reason. Auto-attach ends with that socket.
  The held browser stays open, and pages it opens afterward keep Chrome's
  own agent.
- Reading :attr:`WebBrowser.driver` does not inspect the current window
  and does not apply the user agent override. After the current tab is
  closed, ``current_window_handle`` raises ``NoSuchWindowException``
  until ``switch_to.window`` selects another window. The property still
  returns the driver, so that switch can run. The remaining page keeps
  the override it received when that page was created. After a launch,
  the property asserts that the held driver is not ``None``. An open
  window is not part of that assertion. ``WebBrowser.close`` drops the
  held driver. The selenium ``close`` leaves the driver started.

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
