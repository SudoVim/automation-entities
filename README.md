# Automation Entities

automation-entities is a package designed to color automated routines for
maximum debugability. The purpose is to provide the tools to wrap different
entities (web browser, REST API, and similar) such that, when they're
interacted with, it leaves a log trail that describes each interaction in
enough detail that the user can go in after the fact and figure out what went
wrong - if anything.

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
browser.close()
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
is the specific case for waits: when to raise `TryAgain`, when
`ignore_exceptions` replaces that default, and how to pass `retry_action`.
Hosts, account names, and credentials in those examples are placeholders.

## Documentation

Sphinx sources live next to the modules (sibling `*.rst` files) with a root
`index.rst`. Example usage starts at `examples.rst` and continues in
`examples/`. Build with `make docs`,
then open `docs/build/index.html`.
Pull requests publish a preview on Netlify, and `master` publishes
https://lively-croissant-4898fa.netlify.app.
Agent-oriented contribution notes are in [`AGENTS.md`](AGENTS.md).
