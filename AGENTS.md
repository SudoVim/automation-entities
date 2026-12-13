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
- For wait helpers that call `try_timeout`, patch
  `automation_entities.web_browser.web_browser.try_timeout` (or the module under
  test) and use `assert_try_timeout_partial` when the call is a
  `functools.partial`.

## Docs conventions

- Keep a sibling `*.rst` beside each public module; register new modules in the
  nearest `toctree` (`automation_entities/index.rst` or
  `web_browser/index.rst`).
- Prefer autodoc (`autoclass` / `autofunction` / `automethod` lists in
  docstrings) over hand-duplicating APIs.
- After doc edits, run `make docs` and fix Sphinx warnings you introduce.
- Human overview: `README.md`. Agent overview: this file.

## Docs hosting

`.github/workflows/docs.yml` publishes the Sphinx HTML to Netlify. A pull request gets a preview at `pr-<number>--lively-croissant-4898fa.netlify.app`. That address stays up. Netlify keeps the latest deploy for the preview and deletes older deploys after 30 days. A push to `master` publishes https://lively-croissant-4898fa.netlify.app. The site sends `X-Robots-Tag: noindex`. The site id and auth token are GitHub secrets `NETLIFY_SITE_ID` and `NETLIFY_AUTH_TOKEN`.

## Notes

- Selenium is always mocked in unit tests; driver creation tests patch
  `webdriver` / `undetected_chromedriver`.
- Chromedriver patching in `patcher.py` is intentional for undetected Chrome;
  tests should mock FS / subprocess / parent `uc.Patcher` rather than patching
  a real binary.
- Do not bump the package version unless the task requires a release.
