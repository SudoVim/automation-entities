import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List

import undetected_chromedriver as uc
from selenium.common.exceptions import NoSuchWindowException

from automation_entities.context import Context
from automation_entities.web_browser import WebBrowser

_PAGE = b"""<!doctype html>
<a id="open" href="/tab" target="_blank">open</a>
<script>
fetch("/probe?path=" + encodeURIComponent(location.pathname));
</script>
"""

_HINTS_SCRIPT = """
const done = arguments[arguments.length - 1];
const hints = navigator.userAgentData;
if (!hints || !hints.getHighEntropyValues) {
    done(null);
    return;
}
hints.getHighEntropyValues(["fullVersionList", "brands"]).then(
    done,
    (err) => done({error: String(err)})
);
"""


class _Recorder:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.requests: List[Dict[str, str]] = []

    def add(self, path: str, headers: Any) -> None:
        item = {
            "path": path,
            "ua": headers.get("User-Agent", ""),
            "full": headers.get("sec-ch-ua-full-version-list", ""),
        }
        with self._lock:
            self.requests.append(item)

    def matching(self, path: str) -> List[Dict[str, str]]:
        with self._lock:
            return [item for item in self.requests if item["path"] == path]

    def snapshot(self) -> List[Dict[str, str]]:
        with self._lock:
            return list(self.requests)


def _serve(recorder: _Recorder) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            recorder.add(self.path, self.headers)
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Accept-CH", "Sec-CH-UA-Full-Version-List")
            self.send_header("Content-Length", str(len(_PAGE)))
            self.end_headers()
            self.wfile.write(_PAGE)

        def log_message(self, fmt: str, *args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class TestNewTabUserAgent(unittest.TestCase):
    def setUp(self) -> None:
        if uc.find_chrome_executable():
            return
        if os.environ.get("CI"):
            self.fail("Chrome is not installed")
        self.skipTest("Chrome is not installed")

    def test_blank_target_first_request_is_not_headless(self) -> None:
        recorder = _Recorder()
        server = _serve(recorder)
        browser = WebBrowser(
            Context(),
            f"http://127.0.0.1:{server.server_port}/",
        )
        try:
            main = browser.driver.current_window_handle
            main_probe = self._wait_for(recorder, "/probe?path=%2F")
            browser.get_element("//a").click()
            tab = self._wait_for(recorder, "/tab")
            probe = self._wait_for(recorder, "/probe?path=%2Ftab")
            self._assert_reduced(tab, "/tab")
            self._assert_reduced(probe, "tab probe")
            self.assertEqual(main_probe["full"], tab["full"])
            self.assertEqual(main_probe["full"], probe["full"])
            for item in recorder.snapshot():
                self.assertNotIn("HeadlessChrome", item["ua"], item["path"])

            new_tab = next(
                handle for handle in browser.driver.window_handles if handle != main
            )
            browser.driver.switch_to.window(new_tab)
            js_ua = browser.driver.execute_script("return navigator.userAgent;")
            hints = browser.driver.execute_async_script(_HINTS_SCRIPT)
            self.assertEqual(browser.user_agent, js_ua)
            self.assertNotIn("HeadlessChrome", js_ua)
            self.assertIsInstance(hints, dict)
            assert isinstance(hints, dict)
            versions = [entry["version"] for entry in hints["fullVersionList"]]
            self.assertTrue(versions)
            self.assertTrue(all("." in version for version in versions))
        finally:
            try:
                browser.quit()
            finally:
                server.shutdown()
                server.server_close()

    def test_close_tab_and_switch_back_keeps_user_agent(self) -> None:
        recorder = _Recorder()
        server = _serve(recorder)
        browser = WebBrowser(
            Context(),
            f"http://127.0.0.1:{server.server_port}/",
        )
        try:
            main = browser.driver.current_window_handle
            self._wait_for(recorder, "/probe?path=%2F")
            browser.get_element("//a").click()
            self._wait_for(recorder, "/tab")
            tab = next(
                handle for handle in browser.driver.window_handles if handle != main
            )
            browser.driver.switch_to.window(tab)
            browser.driver.close()
            with self.assertRaises(NoSuchWindowException):
                browser.driver.current_window_handle

            browser.driver.switch_to.window(main)
            self.assertEqual(main, browser.driver.current_window_handle)
            js_ua = browser.driver.execute_script("return navigator.userAgent;")
            hints = browser.driver.execute_async_script(_HINTS_SCRIPT)
            self.assertEqual(browser.user_agent, js_ua)
            self.assertNotIn("HeadlessChrome", js_ua)
            self.assertIsInstance(hints, dict)
            assert isinstance(hints, dict)
            versions = [entry["version"] for entry in hints["fullVersionList"]]
            self.assertTrue(versions)
            self.assertTrue(all("." in version for version in versions))
        finally:
            try:
                browser.quit()
            finally:
                server.shutdown()
                server.server_close()

    def _wait_for(self, recorder: _Recorder, path: str) -> Dict[str, str]:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            found = recorder.matching(path)
            if found:
                return found[0]
            time.sleep(0.05)
        self.fail(f"no request for {path}; saw {recorder.snapshot()}")

    def _assert_reduced(self, item: Dict[str, str], label: str) -> None:
        self.assertNotIn("HeadlessChrome", item["ua"], label)
        self.assertIn("Chrome/", item["ua"], label)
        self.assertTrue(item["full"], label)
        self.assertNotIn("HeadlessChrome", item["full"], label)
        self.assertIn(".", item["full"], label)
