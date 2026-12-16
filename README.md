# Automation Entities

automation-entities is a package designed to color automated routines for
maximum debugability. The purpose is to provide the tools to wrap different
entities (web browser, REST API, and similar) such that, when they're
interacted with, it leaves a log trail that describes each interaction in
enough detail that the user can go in after the fact and figure out what went
wrong - if anything.

## Releases

Notes for each version are on the
[GitHub Releases](https://github.com/SudoVim/automation-entities/releases)
page. The release job builds those notes from merged pull requests and
prepends the default-behavior section marked in
[`docs/default-behavior.md`](docs/default-behavior.md).

## Install

Requires Python 3.10+. From a checkout of this repository:

```bash
uv sync --dev
```

That installs the package and development tools (pytest, Sphinx, basedpyright,
black, isort).

## Quickstart

### Context

```python
from automation_entities.context import Context

ctx = Context()
ctx.log("message")
with ctx.subcontext("sub context"):
    ctx.log("subcontext message")
```

### Entity

```python
from automation_entities.context import Context
from automation_entities.entities import Entity

ctx = Context()
entity = Entity(ctx, "MyEntity")
with entity.interaction():
    entity.request("do work")
    with entity.result() as result:
        result.log("done")
```

### WebBrowser

```python
from automation_entities.context import Context
from automation_entities.web_browser import WebBrowser

ctx = Context()
browser = WebBrowser(ctx, "https://example.com", headless=True)
browser.get("https://example.com/login")
element = browser.get_element("//input[@name='username']")
element.send_keys("user")
browser.quit()
```

### RestEntity

```python
from automation_entities.context import Context
from automation_entities.rest import RestEntity

ctx = Context()
api = RestEntity(ctx, "https://api.example.com")
req = api.new_request("GET", "/v1/items").prepare()
resp = api.assert_send_request(req)
```

## Development commands

```bash
make test          # pytest with coverage
make docs          # build Sphinx HTML into docs/build/
make format-check  # isort + black --check
make pyright       # basedpyright
make check         # pyright + format-check + test + docs
```

## Example usage

[`examples.rst`](examples.rst) is the hub. Each routine lives under
[`examples/`](examples/), and [`examples/try_timeout.rst`](examples/try_timeout.rst)
is the long form for waits. Hosts, account names, and credentials in those
examples are placeholders.

Caller rules:

- `ignore_exceptions` replaces `(TryAgain,)`. Include `TryAgain` in any
  tuple you pass when the body still raises it. `None` or `()` selects
  `(TryAgain,)`, because the default is applied with `or`.
- Pass `retry_action` the callable: `retry_action=browser.refresh`. That
  runs after the sleep and before the next attempt. `retry_action=browser.refresh()`
  calls `refresh` once immediately and passes `None`.
- Catch `TimedOut` when the deadline is the outcome you mean. `TimedOut`
  subclasses `AssertionError`, so `except AssertionError` and
  `ignore_exceptions=(AssertionError,)` also swallow a timeout.
- `timeout=0`, `step=0`, and `step_exp=0` select the defaults (60 seconds,
  1 second, and a backoff exponent of 2), because each value is applied
  with `or`.
- Shut a browser down with `quit()`. `close()` only closes the current
  window. `quit()` stops the driver and reaps its process.

## Documentation

Sphinx sources live next to the modules (sibling `*.rst` files) with a root
`index.rst`. Example usage starts at `examples.rst` and continues in
`examples/`. Build with `make docs`,
then open `docs/build/index.html`.
Pull requests from this repository publish a preview at
`https://docs.sudovim.net/automation-entities/pr/<number>/`.
That preview is removed after 30 days.
`master` publishes the
[latest documentation](https://docs.sudovim.net/automation-entities/latest/).
A release tag `v<version>` publishes
`https://docs.sudovim.net/automation-entities/<version>/`
(for example [1.0.6](https://docs.sudovim.net/automation-entities/1.0.6/)).
Cutting a release follows [`docs/release-process.md`](docs/release-process.md).
Agent-oriented contribution notes are in [`AGENTS.md`](AGENTS.md).
