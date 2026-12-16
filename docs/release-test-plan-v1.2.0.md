# Release test plan for 1.2.0

Run this from a console before any release action. The last release is `v1.1.0` (git tag, GitHub Release, and the version those artifacts published). Behavior since that tag is a minor bump, so this release is **1.2.0**.

This pull request already sets `1.2.0` in `pyproject.toml`, `.bumpversion.cfg`, and `uv.lock`, the same three files `Bump version: 1.0.6 → 1.1.0` (`3216cf8`) changed. It does not create the tag, the GitHub Release, or a PyPI upload.

Do not dispatch `.github/workflows/publish.yml` for this release. That job runs `bump2version` before it tags, so `version=minor` would publish `1.3.0` and `version=patch` would publish `1.2.1`.

## Setup

```bash
git fetch origin cursor/release-1-2-0-f378
git checkout cursor/release-1-2-0-f378
uv sync --locked
make test
```

`make test` is the suite (`uv run py.test --cov=automation_entities --cov-report=term-missing .`). It mocks the browser and the network. Expect every test to pass.

`make check` is the same gate as `.github/workflows/python.yml`: format, pyright, that suite, and the docs build.

Run the section below with `uv run python -u` from the repo root. Stdout is the block under the script. Stderr is three tracebacks, each ending in `RuntimeError: listener failed`, from the listener that raises on `ready`, on the `setup Download` header, and on `inside`.

## Context fork, log target, and listeners (#94, #95, #93)

```python
from pathlib import Path

from automation_entities.context import Config, Context, ContextListener, LogLevel
from automation_entities.entities import Entity

print("=== fork fill filepath load ===")
parent = Context(config_defaults={"shared": "parent", "nested": {"a": 1}, "empty": None})
parent_path = Path("/tmp/ae-parent-1.2.0.json")
parent_path.write_text("{}\n")
parent.config.filepath = str(parent_path)
child = parent.fork()
print("fork_filepath", child.config.filepath)
print("nested_is", child.config["nested"] is parent.config["nested"])
child.config["child_only"] = "yes"
try:
    child.config.persist()
    print("persist", "wrote")
except AssertionError as exc:
    print("persist", exc)
print("parent_file", repr(parent_path.read_text()))
print("parent_shared", parent.config["shared"])

child.config.fill_missing(
    {
        "shared": "from-child",
        "only_child": "a",
        "nested": {"a": 9, "c": 3},
        "empty": "filled",
        "items": [1],
    }
)
print("after_fill", dict(child.config))
incoming = {"fresh": {"x": 1}}
child.config.fill_missing(incoming)
incoming["fresh"]["x"] = 2
print("fresh", child.config["fresh"])

child_path = Path("/tmp/ae-child-1.2.0.json")
child_path.write_text('{"from_file": "yes", "shared": "file"}\n')
before = child_path.read_text()
child.set_config_file(str(child_path))
print("file_unchanged", child_path.read_text() == before)
print("loaded", child.config["shared"], child.config["from_file"], child.config["only_child"])

plain = Config(defaults={"key": "val"})
plain_path = Path("/tmp/ae-load-1.2.0.json")
plain_path.write_text('{"key": "file", "extra": 1}\n')
plain_before = plain_path.read_text()
plain.filepath = str(plain_path)
plain.load(persist=False)
print("load_no_persist", dict(plain), plain_path.read_text() == plain_before)

print("=== subclass ===")


class Marked(Context):
    def __init__(self) -> None:
        super().__init__()
        self.marker = "marked"
        self.notes: list[str] = []

    def log(self, message: str) -> None:
        self.notes.append(message)
        super().log(message)


marked = Marked()
marked.config.filepath = "/tmp/ae-marked.json"
forked = marked.fork()
print(type(forked).__name__, forked.marker, forked.config.filepath)
forked.log("from child")
print(marked.notes)

print("=== log_target bind ===")
root = Context(config_defaults={"shared": "parent"})
left = root.fork()
right = root.fork()
print("self", root.log_target is root)
print("forks", left.log_target is right.log_target is root)
print("grandchild", left.fork().log_target is root)
entity = Entity(left, "browser")
print("entity", entity.context is root)
print("config", entity.context.config is root.config)
left.config["only"] = "child"
print("shared", entity.context.config["shared"])
print("only_on_entity", "only" in entity.context.config)
entity.context = left
print("assigned_is_fork", entity.context is left)
print("assigned_only", entity.context.config["only"])
print("request_on_root", entity.request("go").context is root)

print("=== listeners ===")


class Memory(ContextListener):
    def __init__(self) -> None:
        self.events: list[object] = []

    def log_message(self, level: LogLevel, message: str) -> None:
        self.events.append(("message", level.value, message))

    def enter_span(self, level: LogLevel, message: str) -> None:
        self.events.append(("enter", level.value, message))

    def exit_span(self, depth: int) -> None:
        self.events.append(("exit", depth))


class Boom(ContextListener):
    def log_message(self, level: LogLevel, message: str) -> None:
        raise RuntimeError("listener failed")


trail = Context()
heard = Memory()
trail.add_listener(Boom())
trail.add_listener(heard)
trail.log("ready", level="info")
with trail.subcontext("setup Download", level="procedure"):
    trail.log("inside", level="debug")
print("EVENTS", heard.events)
print("depth", trail.log_position)


class Legacy(Context):
    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []

    def log(self, message: str) -> None:
        self.seen.append(message)
        super().log(message)


legacy = Legacy()
legacy.add_listener(heard)
legacy.log("plain")
legacy_child = legacy.fork()
legacy_child.log("from child")
print("SEEN", legacy.seen)
print(
    "LEGACY_MESSAGES",
    [
        event
        for event in heard.events
        if event[0] == "message" and event[2] in ("plain", "from child")
    ],
)
```

Stdout:

```text
=== fork fill filepath load ===
fork_filepath None
nested_is False
persist filepath must be set before calling persist
parent_file '{}\n'
parent_shared parent
after_fill {'shared': 'parent', 'nested': {'a': 1, 'c': 3}, 'empty': None, 'child_only': 'yes', 'only_child': 'a', 'items': [1]}
fresh {'x': 1}
file_unchanged True
loaded file yes a
load_no_persist {'key': 'file', 'extra': 1} True
=== subclass ===
Marked marked None
from child
['from child']
=== log_target bind ===
self True
forks True
grandchild True
entity True
config True
shared parent
only_on_entity False
assigned_is_fork True
assigned_only child
<<< go
request_on_root True
=== listeners ===
ready
setup Download
    inside
EVENTS [('message', 'info', 'ready'), ('message', 'procedure', 'setup Download'), ('enter', 'procedure', 'setup Download'), ('message', 'debug', 'inside'), ('exit', 0)]
depth 0
plain
from child
SEEN ['plain', 'from child']
LEGACY_MESSAGES [('message', 'info', 'plain'), ('message', 'info', 'from child')]
```

What that shows:

- The fork's nested dict is not the parent's. `fill_missing` keeps `shared` and `empty`, fills `only_child`, `nested.c`, and `items`, and deep-copies `fresh`.
- `persist()` on the fork raises because `filepath` is unset. `/tmp/ae-parent-1.2.0.json` stays `{}`.
- `set_config_file` reads `/tmp/ae-child-1.2.0.json` and does not rewrite it. The file's `shared` wins over the copied value. `load(persist=False)` does the same for a plain `Config`.
- `Marked.fork()` is still a `Marked`. `log` runs the one-argument override once. The copied file path is `None`.
- `log_target` is the root for a fork and a fork of a fork. `Entity` opened on a fork stores that root, so `entity.context.config` is the root's config. Assigning `entity.context` to the fork skips `bind`: the config is then the fork's, and `request` still logs on the root (`<<< go`).
- `Boom` raises on each message. `Memory` still records the message, the span, and `exit` 0. Depth returns to 0. `Legacy.log(self, message)` and a fork of it do not raise, and the listener still receives those lines.
