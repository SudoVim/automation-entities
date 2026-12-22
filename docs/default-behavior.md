# Default behavior

Release notes for each version are on the [GitHub Releases](https://github.com/SudoVim/automation-entities/releases) page. [publish.yml](../.github/workflows/publish.yml) creates that release with `gh release create --generate-notes`. The generated part is the list of merged pull requests.

GitHub's [release.yml](https://docs.github.com/en/repositories/releasing-projects-on-github/automatically-generated-release-notes) groups those pull requests by label. A default that changed is a short piece of prose, so this file holds it. The HTML comments `release-notes:begin` and `release-notes:end` wrap the section the next GitHub Release will show. That section starts with the heading `Default behavior`. The job reads the block before it bumps the version and stops when the block is empty. On the release it passes the block as `--notes-file` together with `--generate-notes`, and GitHub prepends the block to the generated list.

The test-plan pull request edits the marked section so it names the version being cut. When no default changed, the section says so. After the release is published, copy that section under a version heading on this page and replace the marked section with the text for the following release.

This page records the defaults that changed for existing callers. It starts at v1.0.2. Older tags are on the Releases page.

## v1.0.2

`Patcher.find_patch_chromedriver` calls `pdb.set_trace()` before it searches, so an undetected Chrome launch stops in the debugger. Past that breakpoint, a chromedriver already on disk whose version matches the installed Chrome is patched and used, and an already patched match is used as-is. Otherwise the patcher downloads a driver.

## v1.0.3

`find_patch_chromedriver` no longer calls `pdb.set_trace()`. The launch continues into the v1.0.2 search.

## v1.0.4

No default changed. The release is documentation.

## v1.0.5

- `WebBrowser.quit` and `WebBrowser.close` return immediately when no driver has been started. In v1.0.4 both read `driver`, and that read launches Chrome. A `finally` block can call `quit` after a failed start.
- `@describe` still returns the method's value when the return log reads a node that has gone stale. The log line is `Return: <stale>`. In v1.0.4 that read raised `StaleElementReferenceException` after the method had succeeded.
- The chromedriver patcher reads the dotted version from `chrome --version` (the line is `Google Chrome <version>`) and downloads the milestone build for that browser. In v1.0.4 the second word of the line was compared with a numeric driver version, and that comparison crashed. The published driver may be one patch ahead of the browser.

`page_hosts` is new and defaults to empty. A comparison with no extra hosts still requires the current host to equal the base URL.

## v1.0.6

A headless `WebBrowser` with no `user_agent` stores the reduced headed agent (`Chrome/<major>.0.0.0` and this OS's frozen platform token), built from `chrome --version`, and passes it as `--user-agent` on the launch. In v1.0.5 that launch sent Chrome's own headless agent, which contains `HeadlessChrome`. A headed browser, and an explicit `user_agent`, keep the string they were given. A failed lookup raises, and the browser does not start.

## v1.1.0

The headless override still runs when `user_agent` is omitted. `override_headless_user_agent` defaults to true. Set it to false to keep Chrome's own headless agent. v1.0.6 had no such flag.

The default override is applied after launch with `Emulation.setUserAgentOverride` and that browser's client hints. `--user-agent` is left unset for this path, so `Sec-CH-UA-Full-Version-List` stays populated. v1.0.6 passed `--user-agent`, which cleared those hints. The same override is applied again for a tab or window that does not have it yet.

When the reduced agent cannot be determined, the error is logged, `user_agent` stays unset, and Chrome's own agent is left in place. v1.0.6 raised and did not start the browser.

## v1.2.0

No default changed for existing callers.

`wait_page`, `wait_any_of_pages`, `wait_not_page`, and `wait_none_of_pages` accept `step` and `step_exp`. Leaving them unset keeps the v1.1.0 backoff.

`Context.fork`, `Context.log_target`, and `ContextListener` are new. An entity opened on a context that is not a fork still logs on that context. A `log(self, message)` override on a `Context` subclass still runs.

## v1.3.0

`Context.log_file` still defaults to text mode `"w"`. `"w"`, `"a"`, and `"x"` still return a text file, and the caller writes `str`.

`ContextListener.supports_binary` defaults to false. A binary mode (`"wb"`, `"ab"`, `"xb"`, or any other mode that contains `b`) is not offered to a listener that leaves the flag false. A listener that stores those bytes, including a page screenshot, sets `supports_binary` to true and returns a binary file from `open_file`.

A listener file of the wrong kind is closed and skipped. A `write` that raises `TypeError` closes that file, warns, and drops it. The other listeners still receive the write. When every listener is skipped, the write is discarded and `log_file` still returns.

<!-- release-notes:begin -->
## Default behavior

v1.4.0:

- A headless `WebBrowser` with no `user_agent` still stores the reduced headed agent and that browser's client hints, and it still does not pass `--user-agent`. A page that opens a new tab used to send `HeadlessChrome` on that tab's first request, because the override ran only after the driver switched to the tab. The new tab is now paused until the override is in place, so that first request uses the reduced agent and the full version list.
- Reading `WebBrowser.driver` after the current tab is closed used to raise `NoSuchWindowException`, because that read applied the override and inspected the current window. The property now returns the held driver, so `switch_to.window` can select a remaining tab. The remaining page keeps the override it received when that page was created.
- An explicit `user_agent`, a headed browser, and `override_headless_user_agent=False` are unchanged.

<!-- release-notes:end -->
