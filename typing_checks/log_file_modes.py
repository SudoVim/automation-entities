"""Pyright checks these calls. Pytest does not collect this module."""

from automation_entities.context import Context
from automation_entities.web_browser import WebBrowser


def text_log_file(ctx: Context) -> None:
    handle = ctx.log_file("note", "txt")
    _ = handle.write("hello")
    appended = ctx.log_file("note", "txt", "a")
    _ = appended.write("more")


def binary_log_file(ctx: Context) -> None:
    handle = ctx.log_file("shot", "png", "wb")
    _ = handle.write(b"\x89PNG")


def screenshot_is_bytes(browser: WebBrowser) -> bytes:
    png: bytes = browser.screenshot()
    named: bytes = browser.screenshot("checkout.png", name="checkout")
    # Same bytes overload screenshot() uses for the artifact.
    stored = browser.context.log_file("checkout", "png", "wb")
    _ = stored.write(png)
    _ = stored.write(named)
    return png
