# AGENTS.md — automation-entities

Guidance for coding agents working in this repository.

## Package purpose

`automation-entities` wraps automation targets (browser, REST API, custom
entities) so every interaction is logged through a shared `Context`. Prefer
extending `Entity` / `WebBrowser` / `RestEntity` over calling selenium or
`requests` directly when you need a debug trail.

## Layout

| Path | Role |
|------|------|
| `automation_entities/context.py` | Logging context, config, `background` singleton |
| `automation_entities/entities.py` | `Entity`, `SubInteraction`, `@describe` |
| `automation_entities/utils.py` | `try_timeout`, `SecretString` |
| `automation_entities/rest.py` | `RestEntity` |
| `automation_entities/web_browser/web_browser.py` | `WebBrowser`, `Element` |
| `automation_entities/web_browser/driver.py` | `create_webdriver`, Chrome / undetected helpers |
| `automation_entities/web_browser/patcher.py` | Chromedriver find/patch for undetected Chrome |
| `automation_entities/test_*` | Co-located unit tests (same pattern under `web_browser/`) |
| `*.rst` next to modules | Sphinx docs; root `index.rst` + `docs/conf.py` |
| `examples.rst` | Hub for example usage; pages live in `examples/` |
| `docs/ci-cd.md` | CI/CD notes shared with automation-traverse |
| `docs/release-process.md` | Operator sequence for cutting a release |
| `docs/default-behavior.md` | Default-behavior callouts prepended to GitHub Releases |

## Domain model

1. **Context** — indented log trail (`log` / `subcontext`).
2. **Entity** — named actor; `interaction` → `request` / `result` nested under context.
3. **WebBrowser / Element / RestEntity** — entity subclasses that wrap selenium or `requests` and assert interaction logs in tests via `assert_subcontexts`.

## Commands

```bash
uv sync --dev
make test
make docs
make pyright
make format          # isort (black profile) + black
make format-check
make check           # pyright + format-check + test + docs
```

## Testing patterns

- Use `unittest.TestCase` discovered by pytest; place tests in co-located
  `test_*` packages (`test_rest`, `web_browser/test_driver`, etc.).
- Inherit helpers as appropriate: `ContextTestCase`, `UtilsTestCase`,
  `ElementTestCase`, `WebBrowserTestCase`.
- Mock selenium / network with `unittest.mock` (`@patch`, `MagicMock`,
  `create_autospec`). Never hit a real browser or HTTP endpoint in unit tests.
- Prefer `create_autospec(WebDriver)` / `create_autospec(WebElement)` for drivers
  and elements.
- Assert logged interactions with `assert_subcontexts([...])` when the code
  under test uses `interaction` / `request` / `result`.
- A headless `WebBrowser` with no `user_agent` calls `headless_user_agent()`
  before `create_webdriver` when `override_headless_user_agent` is true (the
  default). It does not pass that string as `user_agent`. After launch it
  reads client hints from a throwaway `chrome://version/` tab
  (`execute_async_script`), applies them with
  `Emulation.setUserAgentOverride` on the current page, and calls
  `start_page_user_agent_override` so a new page is paused until that
  override is set. Patch `headless_user_agent` and
  `start_page_user_agent_override` so unit tests do not run
  `chrome --version` or open a devtools socket, and give the driver mock a
  hints dict. An explicit `user_agent`, `headless=False`, or
  `override_headless_user_agent=False` skips this. A `UserAgentLookupError`
  is logged, `user_agent` stays unset, and the override stays off. Switching
  tabs does not apply the override again; the watcher covers a new page
  before its first request. Reading `driver` after `driver.close()` must
  not raise `NoSuchWindowException`. The unit regression closes a tab,
  switches back through `browser.driver.switch_to.window`, and checks that
  reading `driver` does not apply the override again.
  `create_autospec(WebDriver)` stores `current_window_handle` as a child
  mock, so assigning it cannot raise on read. That regression uses a proxy
  whose property raises `NoSuchWindowException` once the current handle is
  cleared.
- `test_new_tab_user_agent.py` is the exception to the mock rule. It launches
  Chrome and serves `127.0.0.1`. It skips when Chrome is not installed,
  except on CI, where a missing Chrome fails the test. Other tests stay
  mocked. One case closes the new tab and switches back through
  `browser.driver`, then checks the remaining page still has the reduced
  agent.
- For wait helpers that call `try_timeout`, patch
  `automation_entities.web_browser.web_browser.try_timeout` (or the module under
  test) and use `assert_try_timeout_partial` when the call is a
  `functools.partial`.

## `try_timeout` patterns

Use these shapes when writing a wait. The long form is
[`examples/try_timeout.rst`](examples/try_timeout.rst), linked from the
example-usage hub [`examples.rst`](examples.rst). Prefer
`get_element_retry`, `find_element_retry`, and `wait_page` when the wait is
"node exists", "node matches a predicate", or "URL is this path". Call
`try_timeout` yourself for anything else.

Contract:

- `fcn` takes no arguments. Close over locals, or bind a method with
  `functools.partial`. Its return value is the wait's return value.
- `TryAgain` means "not yet" and is retried. Every other exception
  propagates unless listed in `ignore_exceptions`.
- `ignore_exceptions` **replaces** `(TryAgain,)`. If the body still raises
  `TryAgain`, include it in the tuple or it escapes immediately.
- The deadline raises `TimedOut`, a subclass of `AssertionError`. Catch
  `TimedOut` when you mean the deadline. `except AssertionError` and
  `ignore_exceptions=(AssertionError,)` both swallow timeouts.
- Defaults: 60s timeout, 1s first gap, backoff exponent 2 (1s, 2s, 4s, …).
  `timeout=0`, `step=0`, and `step_exp=0` mean "use the default".
- `retry_action` runs after the sleep and before the next attempt, never
  before the first. Pass the callable (`retry_action=browser.refresh`).
  `retry_action=browser.refresh()` refreshes once now and passes `None`.
- Do not sleep inside `fcn`. If `retry_action` raises, that exception
  propagates.
- Attempts that go through `get_element` are logged. An optional probe that
  should stay quiet can call the Selenium driver and catch `TimedOut`.

Raise `TryAgain` until a condition holds, and return the value from `fcn`
when the poll should produce one. Refresh only between failed attempts:

```python
def ready():
    browser.page_info_result()
    if browser.header != expected:
        raise TryAgain

try_timeout(ready, timeout=timeout)

def match():
    for comment in page.comments():
        if comment.body == body:
            return comment
    raise TryAgain

return try_timeout(match, retry_action=page.refresh)
```

A spinner still on the page is "not yet". Include `TryAgain` in
`ignore_exceptions` whenever that argument is set and the body raises it.
Convert a missing node into `TryAgain` instead of failing the wait:

```python
def settled():
    if browser.get_elements("//div[contains(@class, 'spinner')]"):
        raise TryAgain

try_timeout(
    settled,
    step=5,
    ignore_exceptions=(TryAgain, StaleElementReferenceException),
)
```

`functools.partial` is for one method plus its arguments. This is what
`get_element_retry` and `WebBrowser.get` do. Catch `TimedOut` when the node
is optional:

```python
try_timeout(
    functools.partial(driver.get, url),
    ignore_exceptions=(TimeoutException,),
)

try:
    heading = try_timeout(
        functools.partial(driver.find_element, "xpath", "//h1"),
        ignore_exceptions=(NoSuchElementException,),
        timeout=2,
    )
except TimedOut:
    heading = None
```

Search a set of matches by raising `TryAgain` when none fit. That is
`find_element_retry`. Add `StaleElementReferenceException` only when a
redraw throws it:

```python
def find():
    for element in browser.get_elements("//textarea[.='']"):
        if element.get_attribute("placeholder") == placeholder:
            return element
    raise TryAgain

return try_timeout(
    find,
    ignore_exceptions=(TryAgain, StaleElementReferenceException),
    timeout=10,
)
```

Retry the click itself when the control is not interactable yet, or when a
modal intercepts it. Keep the ignored exception as narrow as the failure:

```python
def click():
    browser.get_element("//button[.='Connect']").click()

try_timeout(click, ignore_exceptions=(WebDriverException,))
```

`ignore_exceptions=(AssertionError,)` is for a check that raises
`AssertionError` rather than `TryAgain` (a label that has not stuck, a push
that fails its assertion, a status cell with the wrong text). Pair it with
`NoSuchElementException` when the cell may be absent. This replaces
`TryAgain`, so do not raise `TryAgain` from that function.

```python
def selected():
    label = browser.store_button().element.text
    if not label.startswith(name):
        raise AssertionError(f"store is {label!r}")

try_timeout(selected, ignore_exceptions=(AssertionError,), timeout=5)
```

A grid that throws `StaleElementReferenceException` while rendering uses
that class alone. Same replacement rule: do not also raise `TryAgain`
unless it is in the tuple.

```python
return try_timeout(collect, ignore_exceptions=(StaleElementReferenceException,))
```

A short wait that times out is one failed attempt of a longer wait. Catch
`TimedOut` and raise `TryAgain`. Put `refresh` in `retry_action`. An outer
`ignore_exceptions=(TimedOut,)` fits when the inner call is itself a
`try_timeout` and the next attempt should start by reloading:

```python
def once():
    try:
        browser.wait_page("/app/reviews", timeout=5)
    except TimedOut:
        raise TryAgain

try_timeout(once, timeout=timeout, retry_action=browser.refresh)
```

Slow or rate-limited work raises `step` and `timeout` together. Retry a
rejected login only when the page says so; let every other failure escape.
A session that comes up blank calls `quit` and is retried with `step=10` over
several minutes. A landing URL that exists for only a moment uses
`step_exp=1` so the gap does not grow from 1s to 2s to 4s and skip the page.

```python
def once():
    submit.click()
    try:
        browser.wait_not_page("/login", timeout=5)
    except TimedOut:
        if browser.get_elements("//div[.='Too many attempts']"):
            raise TryAgain
        raise

try_timeout(once, timeout=120, step=60)
try_timeout(wait_for_landing, step_exp=1)
```

Do not retry a programming error or an unexpected 4xx. Do not pass
`timeout=0` to mean "no wait".

## Docs conventions

- Keep a sibling `*.rst` beside each public module; register new modules in the
  nearest `toctree` (`automation_entities/index.rst` or
  `web_browser/index.rst`).
- Prefer autodoc (`autoclass` / `autofunction` / `automethod` lists in
  docstrings) over hand-duplicating APIs.
- Do not add an in-page ``.. contents::`` directive. The HTML theme is Furo,
  which already builds a page TOC in the sidebar. A manual contents block
  renders as a red ERROR on the published preview and in local HTML. Rely on
  headings and the sidebar; do not use the Furo escape-hatch class unless a
  human asks for an in-page TOC.
- After doc edits, run `make docs` and fix Sphinx warnings you introduce.
- Human overview: `README.md`. Example usage: `examples.rst`, with each
  routine and the `try_timeout` reference under `examples/`. Agent overview:
  this file.

## CI/CD

[automation-traverse](https://github.com/SudoVim/automation-traverse) is a
sibling with matching CI/CD (GitHub Actions, uv, PyPI, Dependabot, and docs
on `docs.sudovim.net`). How this repo's workflows, release, and publishing
work, including fixes and current differences, is in
[`docs/ci-cd.md`](docs/ci-cd.md). The steps for cutting a release
(test plan, run, merge, dispatch, verify) are in
[`docs/release-process.md`](docs/release-process.md).

When you change CI/CD here, check whether automation-traverse needs the same
change and flag it to Michael. Keep [`docs/ci-cd.md`](docs/ci-cd.md) aligned
with automation-traverse's `docs/ci-cd.md`.

## Docs hosting

`.github/workflows/docs.yml` builds the Sphinx HTML and syncs it to the `PackageDocs` stack in `SudoVim/infra`, served at `https://docs.sudovim.net`.

- `master` publishes `https://docs.sudovim.net/automation-entities/latest/`.
- A tag `v<major>.<minor>.<patch>` publishes `https://docs.sudovim.net/automation-entities/<version>/` and leaves older versions in place.
- The release workflow dispatches those two publishes after it pushes the tag. That push uses `GITHUB_TOKEN`, and GitHub does not start other workflows from that token, so the tag push by itself does not update the site. `workflow_dispatch` input `publish_ref` (`v1.2.3`) selects the version prefix. An empty input publishes `latest`.
- A pull request from this repository publishes `https://docs.sudovim.net/automation-entities/pr/<number>/`. That prefix expires after 30 days and sends `X-Robots-Tag: noindex`. `latest` and release pages do not.
- `master` and release tags assume `arn:aws:iam::557423447832:role/docs-automation-entities`. Pull requests assume `arn:aws:iam::557423447832:role/docs-automation-entities-preview`, which can write only the `pr/` prefix. The bucket name and distribution id come from the `PackageDocs` stack outputs.
- Dependabot and pull requests from forks still build the docs. They skip the publish. The workflow no longer reads `NETLIFY_SITE_ID` or `NETLIFY_AUTH_TOKEN`.
- Do not bump the package version for a docs-host change. The site has to exist before this workflow can publish; a missing role fails the job.

## Notes

- Shut down a `WebBrowser` with `quit()`. `close()` only closes the current
  window. `quit()` stops the driver and reaps its process. Both return
  immediately when no driver was started, so a `finally` block does not
  launch a browser after a failed start.
- Headless Chrome's default user agent contains `HeadlessChrome`. When
  `user_agent` is omitted and `override_headless_user_agent` is true (the
  default), the first `driver` access builds the reduced
  headed string (`Chrome/<major>.0.0.0` and the frozen platform token)
  from `chrome --version` and stores it on `user_agent`. It does not pass
  `--user-agent` (that blanks `Sec-CH-UA-Full-Version-List`). After launch
  it reads `navigator.userAgentData` from a throwaway `chrome://version/`
  tab, before any override, and applies the string with
  `Emulation.setUserAgentOverride` plus that metadata on the current page.
  `Target.setAutoAttach` with `waitForDebuggerOnStart` pauses a new page
  until the same override is set, so a `target="_blank"` tab's first
  request does not send `HeadlessChrome` and still carries the full version
  list. The devtools socket is closed on `close` and `quit`. If the watcher
  thread exits on its own, it closes that socket and warns. Chrome then
  drops auto-attach, so new pages are not left paused, and they do not get
  the reduced agent until the next launch. An attach event without a
  `sessionId` is resumed by `targetId` instead of being ignored. Pass
  `user_agent`, or set `override_headless_user_agent=False`, to skip this
  and keep Chrome's own headless agent. If the lookup fails, the error is
  logged and `user_agent` stays unset, so the override stays off. Headed
  browsers keep Chrome's own agent. `raw_request` reads
  `navigator.userAgent` on the current tab, which already has the override
  when this path is on. `is_started` is true only after a launch that
  opened `baseurl`. The design and its assumptions are in the web browser
  docs under "User agent and client hints".
- Reading `WebBrowser.driver` returns the held driver. It does not read
  `current_window_handle` and it does not apply the user agent override.
  After the selenium driver's `close`, `current_window_handle` raises
  `NoSuchWindowException` until `switch_to.window` selects a remaining
  window. The property still returns the driver, so that switch can run.
  The remaining page keeps the override it received when that page was
  created. After a launch, the property asserts that the held driver is
  not `None`. An open window is outside that assertion. Do not apply the
  override from `driver` access or from `switch_to.window`. A closed
  current window makes `current_window_handle` raise, and the watcher
  already sets the override on a new page. `WebBrowser.close` drops the
  held driver. The selenium `close` leaves the driver started.
- Selenium is mocked in unit tests; driver creation tests patch
  `webdriver` / `undetected_chromedriver`. `test_new_tab_user_agent.py`
  launches Chrome against `127.0.0.1` and is the exception.
- Chromedriver patching in `patcher.py` is intentional for undetected Chrome;
  tests should mock FS / subprocess / parent `uc.Patcher` rather than patching
  a real binary.
- Do not bump the package version unless the task requires a release.
