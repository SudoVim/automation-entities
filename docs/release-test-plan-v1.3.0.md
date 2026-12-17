# Release test plan for 1.3.0

Run this from a console on a machine that has Chrome or Chromium. The last release is `v1.2.0` (git tag, GitHub Release, and `version` in `pyproject.toml` / `.bumpversion.cfg`). Behavior since that tag ships as a minor bump, so the next release is **1.3.0**.

This plan does not change the version. `pyproject.toml` stays `1.2.0` until `.github/workflows/publish.yml` is dispatched with `minor`. That workflow runs `bump2version`, updates `uv.lock`, tags `v1.3.0`, and publishes. Dispatch it only after these checks pass and this plan is approved. Until then, `importlib.metadata.version("automation-entities")` reads `1.2.0`. This plan does not check that string.

The marked block in [default-behavior.md](default-behavior.md) names v1.3.0. `publish.yml` prepends that block to the generated GitHub Release notes.

## Setup

```bash
git checkout master
git pull origin master
uv sync --locked
make test
```

`make test` is the suite (`uv run py.test --cov=automation_entities --cov-report=term-missing .`). It mocks the browser and the network. Expect every test to pass.

`make check` is the same gate as `.github/workflows/python.yml`: format, pyright, that suite, and the docs build.

Run the sections below with `uv run python -u` from the repo root. Quit each browser before starting the next one. The log-file section and the "recorder not installed" section do not launch Chrome. The last section does.

## log_file text and binary (#104)

`Context.log_file` still defaults to text mode `"w"`. A binary mode is offered only to a listener with `supports_binary` set true. A text file returned for that mode is closed and skipped. A `write` that raises `TypeError` closes that file, warns, and drops it. With no accepting listener, the write is discarded and `log_file` still returns.

```python
import io
import warnings

from automation_entities.context import Context, ContextListener


class Text(ContextListener):
    def __init__(self):
        self.calls = 0
        self.handle = io.StringIO()

    def open_file(self, description, extension, mode):
        self.calls += 1
        self.handle = io.StringIO()
        return self.handle


class Binary(ContextListener):
    supports_binary = True

    def __init__(self):
        self.opened = []
        self.handle = io.BytesIO()

    def open_file(self, description, extension, mode):
        self.opened.append((description, extension, mode))
        if "b" not in mode:
            return None
        self.handle = io.BytesIO()
        return self.handle


class TextForBinary(ContextListener):
    supports_binary = True

    def __init__(self):
        self.handle = io.StringIO()

    def open_file(self, description, extension, mode):
        return self.handle


class Bad:
    def __init__(self):
        self.closed = False

    def write(self, data):
        raise TypeError("rejected")

    def close(self):
        self.closed = True


class OpensBad(ContextListener):
    supports_binary = True

    def __init__(self):
        self.handle = Bad()

    def open_file(self, description, extension, mode):
        return self.handle


print("=== log_file ===")

ctx = Context()
text = Text()
binary = Binary()
ctx.add_listener(text)
ctx.add_listener(binary)
with ctx.log_file("note", "txt") as handle:
    print("text_written", handle.write("hello"))
    print("text_stored", text.handle.getvalue())
print("text_calls", text.calls)
print("binary_saw_text", binary.opened)

text2 = Text()
binary2 = Binary()
ctx2 = Context()
ctx2.add_listener(text2)
ctx2.add_listener(binary2)
with ctx2.log_file("shot", "png", "wb") as handle:
    print("bin_written", handle.write(b"\x89PNG"))
    print("bin_stored", binary2.handle.getvalue())
print("text_calls_on_binary", text2.calls)
print("binary_opened", binary2.opened)

wrong = TextForBinary()
good = Binary()
ctx3 = Context()
ctx3.add_listener(wrong)
ctx3.add_listener(good)
with ctx3.log_file("shot", "png", "wb") as handle:
    print("wrong_kind_written", handle.write(b"\x89PNG"))
    print("good_stored", good.handle.getvalue())
print("wrong_kind_closed", wrong.handle.closed)

bad = OpensBad()
good2 = Binary()
ctx4 = Context()
ctx4.add_listener(bad)
ctx4.add_listener(good2)
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    with ctx4.log_file("shot", "png", "wb") as handle:
        print("type_error_written", handle.write(b"\x89PNG"))
        print("type_error_stored", good2.handle.getvalue())
print("bad_closed", bad.handle.closed)
print(
    "warned",
    any("rejected the log_file write" in str(item.message) for item in caught),
)

ctx5 = Context()
with ctx5.log_file("shot", "png", "wb") as handle:
    print("discarded", handle.write(b"\x89PNG"))
print("supports_binary_default", ContextListener.supports_binary)
```

Stdout:

```text
=== log_file ===
text_written 5
text_stored hello
text_calls 1
binary_saw_text [('note', 'txt', 'w')]
bin_written 4
bin_stored b'\x89PNG'
text_calls_on_binary 0
binary_opened [('shot', 'png', 'wb')]
wrong_kind_written 4
good_stored b'\x89PNG'
wrong_kind_closed True
type_error_written 4
type_error_stored b'\x89PNG'
bad_closed True
warned True
discarded 4
supports_binary_default False
```

What that shows:

- The default mode still writes `str`. A binary listener is asked and may return `None`.
- `"wb"` is not offered to a listener that leaves `supports_binary` false. A listener that sets the flag stores the bytes.
- A text file returned for `"wb"` is closed and skipped. The binary listener still stores the bytes.
- `TypeError` from `write` closes that file and warns. The other listener still stores the bytes.
- With no listener, `write` returns the byte length and discards the payload.
- `ContextListener.supports_binary` defaults to false.

Read each stored value before the `with` block exits. `close` closes the listener file.

## Recorder before install (#104)

`recorded_events` raises when `install_recorder` has not been called. That check does not start Chrome.

```python
from automation_entities.context import Context
from automation_entities.web_browser import WebBrowser

browser = WebBrowser(Context(), "https://example.com", headless=True)
try:
    browser.recorded_events()
    print("raised", False)
except AssertionError as exc:
    print("raised", str(exc))
print("started", browser.is_started)
browser.quit()
print("after_quit", browser.is_started)
```

Stdout ends with:

```text
WebBrowser https://example.com:
    <<< recorded_events
raised page recorder is not installed
started False
after_quit False
```

`is_started` stays false, including after `quit`.

## Page screenshot and route recorder (#104)

This section launches headless Chrome against `https://example.com`. The trail from `open`, `install_recorder`, `recorded_events`, and `screenshot` is printed as well as the lines below.

```python
from pathlib import Path

from automation_entities.context import Context, ContextListener
from automation_entities.web_browser import WebBrowser


class Text(ContextListener):
    def __init__(self):
        self.calls = 0

    def open_file(self, description, extension, mode):
        self.calls += 1
        raise AssertionError(f"text listener was asked for {mode}")


class Store:
    def __init__(self):
        self.data = bytearray()
        self.closed = False
        self.mode = "wb"

    def write(self, data):
        self.data.extend(data)
        return len(data)

    def close(self):
        self.closed = True


class Binary(ContextListener):
    supports_binary = True

    def __init__(self):
        self.opened = []
        self.handle = Store()

    def open_file(self, description, extension, mode):
        self.opened.append((description, extension, mode))
        return self.handle


context = Context()
text = Text()
binary = Binary()
context.add_listener(text)
context.add_listener(binary)
path = Path("/tmp/ae-page-1.3.0.png")
browser = WebBrowser(context, "https://example.com", headless=True)
try:
    browser.get("https://example.com")
    print("=== recorder ===")
    print("started", browser.is_started)
    print("installed", browser.install_recorder())
    print("already", browser.install_recorder())
    first = browser.recorded_events()
    print("first_types", [event["type"] for event in first])
    print("first_url", first[0]["url"])
    browser.driver.execute_script(
        "history.pushState({step: 1}, '', location.pathname + '#checkout')"
    )
    second = browser.recorded_events()
    print("second_types", [event["type"] for event in second])
    push = [event for event in second if event["type"] == "pushState"]
    print("push_count", len(push))
    print("push_hash", push[0]["url"].endswith("#checkout"))
    print("push_time_is_number", isinstance(push[0]["time"], (int, float)))
    print("=== screenshot ===")
    png = browser.screenshot(str(path), name="checkout")
    print("png_magic", png[:8] == b"\x89PNG\r\n\x1a\n")
    print("png_len", len(png))
    print("file_matches", path.read_bytes() == png)
    print("listener_matches", bytes(binary.handle.data) == png)
    print("listener_closed", binary.handle.closed)
    print("opened", binary.opened)
    print("text_calls", text.calls)
finally:
    browser.quit()
```

Open the page before `install_recorder`. The first call then returns true. A call made before the browser has started returns false: opening `baseurl` installs the recorder, and the call finds the wrappers already present.

`screenshot` closes the listener file before it returns. `Store` keeps the bytes after `close`.

Expect:

- `started` is `True`. `installed` is `True`. `already` is `False`.
- `first_types` is `['install']`. `first_url` is `https://example.com/`.
- `second_types` is `['pushState']`. `push_count` is `1`. `push_hash` is `True`. `push_time_is_number` is `True`.
- `png_magic` is `True`. `png_len` is greater than 8. `file_matches` is `True`.
- `listener_matches` is `True`. `listener_closed` is `True`. `opened` is `[('checkout', 'png', 'wb')]`. `text_calls` is `0`.

The trail includes `installed=True`, then `installed=False`, an `install` event for `https://example.com/`, a `pushState` event whose URL ends in `#checkout`, and `checkout.png <png_len> bytes`.

Quit the browser when the section ends. `/tmp/ae-page-1.3.0.png` is the PNG from this run.
