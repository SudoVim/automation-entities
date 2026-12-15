# Release test plan for 1.1.0

Run this from a console on a machine that has Chrome or Chromium. The last release is `v1.0.6` (git tag, GitHub Release, and `version` in `pyproject.toml` / `.bumpversion.cfg`). Behavior since that tag ships as a minor bump, so the next release is **1.1.0**.

This plan does not change the version. `pyproject.toml` stays `1.0.6` until `.github/workflows/publish.yml` is dispatched with `minor`. That workflow runs `bump2version`, updates `uv.lock`, tags `v1.1.0`, and publishes. Dispatch it only after these checks pass.

## Setup

```bash
git checkout master
git pull origin master
uv sync --locked
make test
```

`make test` is the suite (`uv run py.test --cov=automation_entities --cov-report=term-missing .`). It mocks the browser and the network. Expect every test to pass.

`make check` is the same gate as `.github/workflows/python.yml`: format, pyright, that suite, and the docs build.

The browser sections below use the real Chrome on this machine. Run them with `uv run python` from the repo root. Quit each browser before starting the next one.

## Headless user agent (#84, #87)

Default headless launch stores a reduced headed agent (`Chrome/<major>.0.0.0` and this OS's frozen platform token) and applies it with `Emulation.setUserAgentOverride`, including client hints. It does not pass `--user-agent`.

```python
from automation_entities.context import Context
from automation_entities.web_browser import WebBrowser

browser = WebBrowser(Context(), "https://example.com", headless=True)
try:
    print(browser.is_started)  # False, and no browser starts
    driver = browser.driver
    ua = driver.execute_script("return navigator.userAgent")
    brands = driver.execute_script(
        "return navigator.userAgentData.brands.map(function (b) { return b.brand; })"
    )
    full = driver.execute_async_script(
        """
        const done = arguments[arguments.length - 1];
        navigator.userAgentData.getHighEntropyValues(["fullVersionList"]).then(
            function (hints) {
                done(hints.fullVersionList.map(function (b) { return b.brand + " " + b.version; }));
            },
            function (err) { done(String(err)); }
        );
        """
    )
    print(browser.user_agent)
    print(ua)
    print(brands)
    print(full)
finally:
    browser.quit()
```

Expect:

- `is_started` is `False` before `driver` is read.
- `browser.user_agent` and `navigator.userAgent` are the same string.
- That string contains `Chrome/<major>.0.0.0`, where `<major>` is `chrome_major_version()`. It does not contain `Headless`.
- The platform token is `X11; Linux x86_64`, `Macintosh; Intel Mac OS X 10_15_7`, or `Windows NT 10.0; Win64; x64`.
- No brand in `brands` or `fullVersionList` contains `Headless`.
- `fullVersionList` versions are real dotted builds (not empty). An empty list means `--user-agent` was used and wiped the hints.

The launch also prints:

```text
WebBrowser https://example.com:
    <<< open https://example.com
```

On Linux the agent looks like `Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/<major>.0.0.0 Safari/537.36`. `<major>` is the installed Chrome major. The other three components are `0`.

Opt out and Chrome's own headless agent stays in place:

```python
from automation_entities.context import Context
from automation_entities.web_browser import WebBrowser

browser = WebBrowser(
    Context(),
    "https://example.com",
    headless=True,
    override_headless_user_agent=False,
)
try:
    driver = browser.driver
    print(browser.user_agent)  # None
    print(driver.execute_script("return navigator.userAgent"))
finally:
    browser.quit()
```

Expect `user_agent` to stay `None` and `navigator.userAgent` to contain `HeadlessChrome`.

## `is_started` (#85)

`is_started` is false before launch. Reading it does not start a browser. It is true after `driver` is read, and false again after `close` or `quit`.

```python
import os
import signal

from automation_entities.context import Context
from automation_entities.web_browser import WebBrowser

browser = WebBrowser(Context(), "https://example.com", headless=True)
print("before", browser.is_started)  # False
driver = browser.driver
pid = driver.service.process.pid
print("started", browser.is_started, pid)  # True, and a chromedriver pid
browser.close()
print("closed", browser.is_started)  # False
browser.quit()
print("quit after close", browser.is_started)  # still False; quit() does nothing
os.kill(pid, signal.SIGTERM)
```

`close` only closes the window and drops the held driver. The chromedriver process is still running, which is why the snippet stops `pid`. A later `quit()` on that same object does not reap it.

`quit` stops the process:

```python
from automation_entities.context import Context
from automation_entities.web_browser import WebBrowser

browser = WebBrowser(Context(), "https://example.com", headless=True)
try:
    print(browser.is_started)  # False
    _ = browser.driver
    print(browser.is_started)  # True
finally:
    browser.quit()
    print(browser.is_started)  # False, and chromedriver is gone
```

## Cached Chrome major (#88) and version tuple (#86)

`chrome_major_version` runs `chrome --version` once per process. `Patcher.get_version_from_executable` returns an int tuple, not a `distutils` `LooseVersion`.

```python
import undetected_chromedriver as uc

from automation_entities.web_browser.driver import chrome_major_version
from automation_entities.web_browser.patcher import Patcher

chrome_major_version.cache_clear()
executable = uc.find_chrome_executable()
version = Patcher.get_version_from_executable(executable)
first = chrome_major_version()
second = chrome_major_version()
print(version)
print(first, second, chrome_major_version.cache_info())
```

Expect:

- `version` is a tuple of ints, such as `(131, 0, 6778, 204)`. `version[0]` is the major.
- `first` and `second` are that same major, and `first == version[0]`.
- `cache_info()` is `CacheInfo(hits=1, misses=1, maxsize=None, currsize=1)`.

## Missing chromedriver (#89)

A failed download raises `RuntimeError`. The message names the browser build, the `PATH` driver and its build, and the download error. Both a `LooseVersion` and an int tuple are printed as dotted strings. This does not launch a browser. Python 3.12 prints a `DeprecationWarning` for `distutils`; setuptools still provides it.

```python
from distutils.version import LooseVersion
from unittest.mock import MagicMock

from automation_entities.web_browser.patcher import Patcher


def missing(version_full, path_driver, path_build, error):
    patcher = Patcher.__new__(Patcher)
    patcher._custom_exe_path = None
    patcher.executable_path = "/tmp/no-such-chromedriver"
    patcher.version_full = version_full
    patcher.load_versions_from_chrome = lambda: None
    patcher.is_chromedriver_installed = lambda: False
    patcher.find_chromedriver_executable = lambda: path_driver
    patcher.get_version_from_executable = lambda _path: path_build
    patcher.copy_patch_chromedriver = lambda _path: None
    patcher.download_chromedriver = MagicMock(side_effect=error)
    try:
        patcher.find_patch_chromedriver()
    except Exception as exc:
        print(type(exc).__name__, exc)


missing(
    (120, 0, 6099, 109),
    "/usr/bin/chromedriver",
    (119, 0, 6045, 105),
    OSError("network unreachable"),
)
missing(
    LooseVersion("120.0.6099.109"),
    None,
    None,
    OSError("network unreachable"),
)
missing(None, None, None, AssertionError("Failed to patch chromedriver"))
```

Expect these three lines:

```text
RuntimeError no chromedriver matching browser build 120.0.6099.109: PATH chromedriver /usr/bin/chromedriver (119.0.6045.105); download failed: network unreachable
RuntimeError no chromedriver matching browser build 120.0.6099.109: PATH chromedriver None (None); download failed: network unreachable
AssertionError Failed to patch chromedriver
```

The tuple and the `LooseVersion` both render as `120.0.6099.109`. A failed binary patch stays an `AssertionError`.

## User-agent lookup failure (#90)

`reduced_chrome_user_agent` and `chrome_major_version` raise `UserAgentLookupError`. `WebBrowser` logs that, leaves `user_agent` unset, and still launches. The CDP override stays off, so the page keeps `HeadlessChrome`.

```python
from unittest.mock import patch

from automation_entities.context import Context
from automation_entities.web_browser import WebBrowser
from automation_entities.web_browser.driver import (
    UserAgentLookupError,
    chrome_major_version,
    reduced_chrome_user_agent,
)

try:
    reduced_chrome_user_agent(120, "FreeBSD")
except UserAgentLookupError as exc:
    print(type(exc).__name__, exc)

browser = WebBrowser(Context(), "https://example.com", headless=True)
try:
    with patch(
        "automation_entities.web_browser.driver.uc.find_chrome_executable",
        return_value=None,
    ):
        chrome_major_version.cache_clear()
        driver = browser.driver
    ua = driver.execute_script("return navigator.userAgent")
    print("user_agent", browser.user_agent)
    print("cdp", browser._override_user_agent_with_cdp)
    print(ua)
finally:
    browser.quit()
```

Expect:

```text
UserAgentLookupError no reduced Chrome user agent for FreeBSD
```

Then, while the browser starts, the context log is:

```text
WebBrowser https://example.com:
    <<< open https://example.com
    >>>
        headless user agent not determined: could not find a chrome executable
```

After that:

- `user_agent` is `None`.
- `_override_user_agent_with_cdp` is `False`.
- `navigator.userAgent` contains `HeadlessChrome`.
- `is_started` is `True` (`browser.is_started` after `driver` returns).
