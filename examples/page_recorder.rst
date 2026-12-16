.. _example-page-recorder:

======================
Screenshots and routes
======================

:meth:`~automation_entities.web_browser.WebBrowser.screenshot` is a PNG of
the current viewport. The bytes come back to the caller. A path writes that
same PNG, and :meth:`~automation_entities.context.Context.log_file` offers it
to listeners as ``png`` in mode ``wb``. A listener stores that file by setting
:attr:`~automation_entities.context.ContextListener.supports_binary` and
returning a binary file from
:meth:`~automation_entities.context.ContextListener.open_file`. Listeners
left at the default are not asked. A text file returned for ``wb`` is closed
and skipped. With no accepting listener, the artifact is discarded and the
returned bytes are unchanged.
:meth:`~automation_entities.web_browser.Element.screenshot` is one element,
written only to a path.

:meth:`~automation_entities.web_browser.WebBrowser.install_recorder` wraps
``history.pushState`` and ``history.replaceState`` and listens for
``popstate`` and ``hashchange``. The page keeps each event, with its own
clock, until
:meth:`~automation_entities.web_browser.WebBrowser.recorded_events` reads
the list. A route that is gone before the next Selenium poll is still in
that list. ``mutations=True`` also counts DOM mutations.

``screenshot`` is the page on screen at the call. Take it when the route
you care about is still current. A route that has already changed is in
the event list, and the screenshot shows whatever is on screen now.

A full navigation destroys the recorder with the document. That includes
``location.assign``, assigning ``location.href``, a link that loads a new
document, ``get``, and ``refresh``. Events not read before that are gone.
``get`` and ``refresh`` install the recorder again once the new document
has loaded. A launch after ``quit`` does too. Scripts that run during the
load, before that reinstall, are not recorded. Any other full load is
installed again on the next ``recorded_events``. The new buffer starts
with an ``install`` event at the reinstall time, not at the navigation.
``install`` is the URL at install time, not a route change.

.. code-block:: python

    from automation_entities.utils import TryAgain, try_timeout

    browser.install_recorder()
    browser.get("https://shop.example/app")

    def changed():
        events = browser.recorded_events()
        routes = [
            event
            for event in events
            if event["type"]
            in ("pushState", "replaceState", "popstate", "hashchange")
        ]
        if not routes:
            raise TryAgain
        return routes

    # step_exp=1 keeps the gap at 0.25s. The default gap grows and can
    # miss a route that is only on screen for a moment. The recorder
    # still has the event either way. The screenshot does not.
    routes = try_timeout(changed, timeout=30, step=0.25, step_exp=1)
    png = browser.screenshot("checkout.png")
