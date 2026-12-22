# Release test plan for 1.4.0

Run this from a console on a machine that has Chrome or Chromium. The last release is `v1.3.0` (git tag, GitHub Release, and `version` in `pyproject.toml` / `.bumpversion.cfg`). Behavior since that tag ships as a minor bump, so the next release is **1.4.0**.

This plan does not change the version. `pyproject.toml` stays `1.3.0` until `.github/workflows/publish.yml` is dispatched with `minor`. That workflow runs `bump2version`, updates `uv.lock`, tags `v1.4.0`, and publishes. Dispatch it only after these checks pass and this plan is approved. Until then, `importlib.metadata.version("automation-entities")` reads `1.3.0`. This plan does not check that string.

The marked block in [default-behavior.md](default-behavior.md) names v1.4.0. `publish.yml` prepends that block to the generated GitHub Release notes.

## Setup

Run this on the test-plan branch, which is `master` plus this plan.

```bash
uv sync --locked
make check
```

`make check` is the same gate as `.github/workflows/python.yml`: format, pyright, the test suite, and the docs build. `make test` is the suite inside that gate. Most of the suite mocks the browser and the network. `test_new_tab_user_agent.py` launches Chrome against `127.0.0.1`.

Run the sections below with `uv run python -u` from the repo root. Quit each browser before starting the next one. Each section launches headless Chrome against a local server.

## New tab first request (#113)

A headless `WebBrowser` with no `user_agent` pauses a new tab until the reduced agent and that browser's client hints are set. The first request of a `target="_blank"` tab uses that reduced agent and the full version list. The page also fetches `/probe` from script, and that request is checked the same way.

```python
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from automation_entities.context import Context
from automation_entities.web_browser import WebBrowser

PAGE = b"""<!doctype html>
<a id="open" href="/tab" target="_blank">open</a>
<script>
fetch("/probe?path=" + encodeURIComponent(location.pathname));
</script>
"""

HINTS = """
const done = arguments[arguments.length - 1];
const hints = navigator.userAgentData;
if (!hints || !hints.getHighEntropyValues) {
    done(null);
    return;
}
hints.getHighEntropyValues(["fullVersionList"]).then(
    done,
    (err) => done({error: String(err)})
);
"""

requests = []
lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        with lock:
            requests.append({
                "path": self.path,
                "ua": self.headers.get("User-Agent", ""),
                "full": self.headers.get("sec-ch-ua-full-version-list", ""),
            })
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Accept-CH", "Sec-CH-UA-Full-Version-List")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, fmt, *args):
        return


def wait_for(path):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with lock:
            found = [item for item in requests if item["path"] == path]
        if found:
            return found[0]
        time.sleep(0.05)
    raise AssertionError(f"no request for {path}; saw {requests}")


def versions_are_dotted(hints):
    if not isinstance(hints, dict):
        return False
    versions = [entry["version"] for entry in hints.get("fullVersionList") or []]
    return bool(versions) and all("." in version for version in versions)


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
browser = WebBrowser(Context(), f"http://127.0.0.1:{server.server_port}/")
try:
    print("=== new tab ===")
    main = browser.driver.current_window_handle
    main_probe = wait_for("/probe?path=%2F")
    print("main_headless", "HeadlessChrome" in main_probe["ua"])
    print("main_chrome", "Chrome/" in main_probe["ua"])
    print("main_full", bool(main_probe["full"]))
    browser.get_element("//a").click()
    tab = wait_for("/tab")
    probe = wait_for("/probe?path=%2Ftab")
    print("tab_ua", tab["ua"])
    print("tab_headless", "HeadlessChrome" in tab["ua"])
    print("tab_chrome", "Chrome/" in tab["ua"])
    print("tab_full", bool(tab["full"]))
    print("tab_full_headless", "HeadlessChrome" in tab["full"])
    print("probe_headless", "HeadlessChrome" in probe["ua"])
    print("probe_full", bool(probe["full"]))
    print("full_matches_main", main_probe["full"] == tab["full"] == probe["full"])
    with lock:
        seen = list(requests)
    print("any_headless", any("HeadlessChrome" in item["ua"] for item in seen))
    new_tab = next(
        handle for handle in browser.driver.window_handles if handle != main
    )
    browser.driver.switch_to.window(new_tab)
    js_ua = browser.driver.execute_script("return navigator.userAgent;")
    hints = browser.driver.execute_async_script(HINTS)
    print("js_matches_stored", browser.user_agent == js_ua)
    print("js_headless", "HeadlessChrome" in js_ua)
    print("js_dotted", versions_are_dotted(hints))
    print("stored_ua", browser.user_agent)
finally:
    browser.quit()
    server.shutdown()
    server.server_close()
print("after_quit", browser.is_started)
```

Stdout includes the interaction trail and these lines:

```text
=== new tab ===
main_headless False
main_chrome True
main_full True
tab_ua Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/<major>.0.0.0 Safari/537.36
tab_headless False
tab_chrome True
tab_full True
tab_full_headless False
probe_headless False
probe_full True
full_matches_main True
any_headless False
js_matches_stored True
js_headless False
js_dotted True
stored_ua Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/<major>.0.0.0 Safari/537.36
after_quit False
```

`<major>` is the installed Chrome major. The platform token is this OS's frozen token. On Linux that token is `X11; Linux x86_64`. `tab_ua` and `stored_ua` are the same string. `after_quit` is `False`.

## Close a tab and switch back (#112)

Reading `WebBrowser.driver` after the current tab is closed returns the driver. `current_window_handle` still raises `NoSuchWindowException` until `switch_to.window` selects a remaining tab. The remaining page keeps the reduced agent and the full version list.

```python
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from selenium.common.exceptions import NoSuchWindowException

from automation_entities.context import Context
from automation_entities.web_browser import WebBrowser

PAGE = b"""<!doctype html>
<a id="open" href="/tab" target="_blank">open</a>
<script>
fetch("/probe?path=" + encodeURIComponent(location.pathname));
</script>
"""

HINTS = """
const done = arguments[arguments.length - 1];
const hints = navigator.userAgentData;
if (!hints || !hints.getHighEntropyValues) {
    done(null);
    return;
}
hints.getHighEntropyValues(["fullVersionList"]).then(
    done,
    (err) => done({error: String(err)})
);
"""

requests = []
lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        with lock:
            requests.append({
                "path": self.path,
                "ua": self.headers.get("User-Agent", ""),
                "full": self.headers.get("sec-ch-ua-full-version-list", ""),
            })
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Accept-CH", "Sec-CH-UA-Full-Version-List")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, fmt, *args):
        return


def wait_for(path):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with lock:
            found = [item for item in requests if item["path"] == path]
        if found:
            return found[0]
        time.sleep(0.05)
    raise AssertionError(f"no request for {path}; saw {requests}")


def versions_are_dotted(hints):
    if not isinstance(hints, dict):
        return False
    versions = [entry["version"] for entry in hints.get("fullVersionList") or []]
    return bool(versions) and all("." in version for version in versions)


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
browser = WebBrowser(Context(), f"http://127.0.0.1:{server.server_port}/")
try:
    print("=== close tab ===")
    main = browser.driver.current_window_handle
    wait_for("/probe?path=%2F")
    browser.get_element("//a").click()
    wait_for("/tab")
    tab = next(
        handle for handle in browser.driver.window_handles if handle != main
    )
    browser.driver.switch_to.window(tab)
    browser.driver.close()
    try:
        browser.driver.current_window_handle
        print("closed_handle_raised", False)
    except NoSuchWindowException:
        print("closed_handle_raised", True)
    print("driver_readable", browser.driver is not None)
    browser.driver.switch_to.window(main)
    print("switched_back", browser.driver.current_window_handle == main)
    js_ua = browser.driver.execute_script("return navigator.userAgent;")
    hints = browser.driver.execute_async_script(HINTS)
    print("remaining_matches_stored", browser.user_agent == js_ua)
    print("remaining_headless", "HeadlessChrome" in js_ua)
    print("remaining_dotted", versions_are_dotted(hints))
finally:
    browser.quit()
    server.shutdown()
    server.server_close()
print("after_quit", browser.is_started)
```

Stdout includes the interaction trail and these lines:

```text
=== close tab ===
closed_handle_raised True
driver_readable True
switched_back True
remaining_matches_stored True
remaining_headless False
remaining_dotted True
after_quit False
```

## Override left off (#113)

`override_headless_user_agent=False` still leaves Chrome's own headless agent in place, including on a new tab's first request.

```python
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from automation_entities.context import Context
from automation_entities.web_browser import WebBrowser

PAGE = b"""<!doctype html>
<a id="open" href="/tab" target="_blank">open</a>
<script>
fetch("/probe?path=" + encodeURIComponent(location.pathname));
</script>
"""

requests = []
lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        with lock:
            requests.append({
                "path": self.path,
                "ua": self.headers.get("User-Agent", ""),
            })
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, fmt, *args):
        return


def wait_for(path):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with lock:
            found = [item for item in requests if item["path"] == path]
        if found:
            return found[0]
        time.sleep(0.05)
    raise AssertionError(f"no request for {path}; saw {requests}")


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
browser = WebBrowser(
    Context(),
    f"http://127.0.0.1:{server.server_port}/",
    override_headless_user_agent=False,
)
try:
    print("=== opt out ===")
    print("stored", browser.user_agent)
    browser.driver.current_window_handle
    main = wait_for("/probe?path=%2F")
    print("main_headless", "HeadlessChrome" in main["ua"])
    browser.get_element("//a").click()
    tab = wait_for("/tab")
    print("tab_headless", "HeadlessChrome" in tab["ua"])
    print("tab_ua", tab["ua"])
finally:
    browser.quit()
    server.shutdown()
    server.server_close()
print("after_quit", browser.is_started)
```

Stdout includes the interaction trail and these lines:

```text
=== opt out ===
stored None
main_headless True
tab_headless True
tab_ua Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/<major>.0.0.0 Safari/537.36
after_quit False
```

`<major>` is the installed Chrome major. The platform token follows the same rule as the reduced-agent section.
