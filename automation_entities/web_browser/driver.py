"""
module containing logic for creating the selenium webdriver
"""

import functools
import json
import platform
import queue
import subprocess
import threading
import urllib.request
import warnings
from typing import Any, Dict, Literal, Mapping, Optional, Tuple

import undetected_chromedriver as uc
import websocket
from selenium import webdriver
from selenium.webdriver.remote.webdriver import WebDriver

from .patcher import Patcher

Browser = Literal["chrome", "undetected-chrome"]


class UserAgentLookupError(Exception):
    """
    The reduced Chrome user agent could not be determined.

    Raised when this OS has no frozen platform token, Chrome cannot be
    found, or ``--version`` cannot be read. ``WebBrowser`` logs this,
    leaves ``user_agent`` unset, and launches with Chrome's own agent.
    """


# Frozen platform tokens from Chrome's reduced user agent. The major version
# is the only field that changes: Chrome/<major>.0.0.0.
_CHROME_PLATFORM: Dict[str, str] = {
    "Linux": "X11; Linux x86_64",
    "Darwin": "Macintosh; Intel Mac OS X 10_15_7",
    "Windows": "Windows NT 10.0; Win64; x64",
}


def reduced_chrome_user_agent(major: int, system: Optional[str] = None) -> str:
    """
    Reduced user agent a headed Chrome of major version *major* sends.

    The version is ``<major>.0.0.0``. The platform token is frozen:
    ``X11; Linux x86_64``, ``Macintosh; Intel Mac OS X 10_15_7``, or
    ``Windows NT 10.0; Win64; x64``. *system* is a ``platform.system()``
    value (``Linux``, ``Darwin``, or ``Windows``). The default is this
    machine. Any other value raises :class:`UserAgentLookupError`.
    """
    if system is None:
        system = platform.system()

    try:
        platform_token = _CHROME_PLATFORM[system]
    except KeyError:
        raise UserAgentLookupError(
            f"no reduced Chrome user agent for {system}"
        ) from None

    return (
        f"Mozilla/5.0 ({platform_token}) AppleWebKit/537.36 "
        f"(KHTML, like Gecko) Chrome/{major}.0.0.0 Safari/537.36"
    )


@functools.cache
def chrome_major_version() -> int:
    """
    Major version of the installed Chrome or Chromium.

    Runs ``--version`` on the discovered binary once per process. Does not
    start a webdriver. Raises :class:`UserAgentLookupError` when Chrome
    cannot be found or ``--version`` cannot be read.
    """
    executable = uc.find_chrome_executable()
    if not executable:
        raise UserAgentLookupError("could not find a chrome executable")

    try:
        version = Patcher.get_version_from_executable(executable)
    except (AssertionError, OSError, subprocess.SubprocessError) as exc:
        raise UserAgentLookupError(str(exc)) from exc

    return version[0]


def headless_user_agent() -> str:
    """
    Reduced headed user agent for the installed Chrome on this OS.

    Headless Chrome sends this same string with ``HeadlessChrome`` where
    headed Chrome sends ``Chrome``. ``WebBrowser`` applies the returned
    value with ``Emulation.setUserAgentOverride`` when headless mode is
    on, no user agent was given, and ``override_headless_user_agent`` is
    true. It does not pass the string as ``--user-agent``, which drops
    the full-version client hints. A new page is paused until that
    override is set, so the pause covers the page's first request.
    Raises :class:`UserAgentLookupError` when the platform or Chrome
    version cannot be determined.
    """
    return reduced_chrome_user_agent(chrome_major_version())


def user_agent_metadata(hints: Mapping[str, Any]) -> Dict[str, Any]:
    """
    ``userAgentMetadata`` for ``Emulation.setUserAgentOverride``.

    *hints* is a ``navigator.userAgentData.getHighEntropyValues`` result.
    ``brands``, ``fullVersionList``, ``platform``, ``platformVersion``,
    ``architecture``, ``model``, and ``mobile`` are required. ``bitness``,
    ``wow64``, and ``formFactors`` are copied when they are present.
    ``uaFullVersion`` is not a CDP field; ``fullVersionList`` carries
    those versions.
    """
    try:
        metadata: Dict[str, Any] = {
            "brands": hints["brands"],
            "fullVersionList": hints["fullVersionList"],
            "platform": hints["platform"],
            "platformVersion": hints["platformVersion"],
            "architecture": hints["architecture"],
            "model": hints["model"],
            "mobile": hints["mobile"],
        }
    except KeyError as exc:
        raise AssertionError(f"client hints missing {exc.args[0]}") from None

    for optional in ("bitness", "wow64", "formFactors"):
        if optional in hints and hints[optional] is not None:
            metadata[optional] = hints[optional]

    return metadata


def create_chrome_webdriver(
    headless: bool = False,
    user_data_dir: Optional[str] = None,
    user_agent: Optional[str] = None,
    use_undetected: bool = False,
) -> webdriver.Chrome:
    """
    Create and return a chrome webdriver from the given arguments.
    """
    options = webdriver.ChromeOptions()
    options.add_argument("--disble-dev-shm-usage")
    options.add_argument("--no-sandbox")

    if user_data_dir:
        options.add_argument(f"--user-data-dir={user_data_dir}")

    if user_agent:
        options.add_argument(f"--user-agent={user_agent}")

    if headless:
        options.add_argument("--headless")

    if use_undetected:
        driver_executable_path, version_main = patch_undetected()
        return uc.Chrome(
            options=options,
            driver_executable_path=driver_executable_path,
            version_main=version_main,
        )

    return webdriver.Chrome(options=options)


def patch_undetected() -> Tuple[str, int]:
    """
    Pre-patch the "undetected" chromedriver. This'll figure out the chrome
    executable that we're going to use and pre-patch it so that the
    "undetected_chromedriver" module doesn't try to do this itself and bungle
    it.

    The returned major is the browser's ``version_main``. Passing it into
    ``uc.Chrome`` keeps that library from logging that it could not detect
    a version and assuming ``--headless=new``.
    """
    patcher = Patcher()
    executable_path = patcher.find_patch_chromedriver()
    return executable_path, int(patcher.version_main)


def create_webdriver(
    browser: Browser,
    headless: bool = False,
    user_data_dir: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> WebDriver:
    """
    Create a webdriver from the given arguments.
    """
    if browser == "chrome":
        return create_chrome_webdriver(
            headless=headless,
            user_data_dir=user_data_dir,
            user_agent=user_agent,
        )

    if browser == "undetected-chrome":
        return create_chrome_webdriver(
            headless=headless,
            user_data_dir=user_data_dir,
            user_agent=user_agent,
            use_undetected=True,
        )


# How long the watcher waits for the next devtools message before it looks
# for a stop request. A new page is handled on the message that announces
# it, not on this timer.
_DEVTOOLS_POLL_SECONDS = 0.1

# Page targets are tabs and windows. Other target types are left alone so
# a worker or frame is not paused waiting for a command it may not accept.
_PAGE_TARGET_FILTER: Tuple[Dict[str, Any], ...] = (
    {"type": "page", "exclude": False},
    {"type": "browser", "exclude": True},
)


def _watcher_exit_detail(reason: Optional[BaseException], empty_frame: bool) -> str:
    if empty_frame:
        return "devtools socket returned an empty frame"
    if reason is None:
        return "devtools watch ended"
    return f"{type(reason).__name__}: {reason}"


class PageUserAgentOverride:
    """
    Pause every new page until ``Emulation.setUserAgentOverride`` has run.

    The command applies to one target. A link opened in a new tab sends
    that tab's first request before the caller can switch to it. Chrome
    pauses a new page when ``Target.setAutoAttach`` is set with
    ``waitForDebuggerOnStart``, and the request is held until
    ``Runtime.runIfWaitingForDebugger``. This watcher sets the override,
    then resumes the page.

    ``stop`` turns auto-attach off and closes the devtools socket. It is
    safe to call more than once. The paused page is resumed even when the
    override command fails, so a new tab cannot stay paused.

    If the watch ends on its own (the socket errors, returns an empty
    frame, or cannot set a read timeout), the socket is closed. Chrome
    drops that devtools session, which drops auto-attach, so later pages
    are not left paused. A ``RuntimeWarning`` reports the exit. Pages
    opened after that do not receive the reduced agent until the browser
    is launched again.

    ``flatten`` puts a ``sessionId`` on each attach event. A page that
    arrives without one is attached again by its ``targetId``. If that
    also fails, the override and the resume are sent to the target
    directly so the page is not left paused.
    """

    def __init__(
        self,
        websocket_client: Any,
        user_agent: str,
        metadata: Mapping[str, Any],
    ) -> None:
        self._ws = websocket_client
        self._user_agent = user_agent
        self._metadata = dict(metadata)
        self._outgoing: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._next_id = 1
        self._auto_attach_id: Optional[int] = None
        self._attach_error: Optional[str] = None
        self._pending_sessions: Dict[int, str] = {}
        self._ready = threading.Event()
        self._stopped = False
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """
        Begin watching, and return once auto-attach is on.

        Raises ``AssertionError`` when devtools rejects the command or
        does not answer.
        """
        self._thread = threading.Thread(
            target=self._listen,
            name="page-user-agent-override",
            daemon=True,
        )
        self._thread.start()
        # The id is stored before the command is queued. The watcher cannot
        # send it, or see the answer, before that store.
        self._queue(
            "Target.setAutoAttach",
            {
                "autoAttach": True,
                "waitForDebuggerOnStart": True,
                "flatten": True,
                "filter": list(_PAGE_TARGET_FILTER),
            },
            remember=True,
        )
        if not self._ready.wait(10):
            self.stop()
            raise AssertionError(
                "could not watch new pages for the headless user agent override"
            )
        if self._attach_error:
            message = self._attach_error
            self.stop()
            raise AssertionError(
                "could not watch new pages for the headless user agent override: "
                f"{message}"
            )

    def stop(self) -> None:
        """
        Stop pausing new pages and close the devtools socket.
        """
        if self._stopped:
            return
        self._stopped = True
        self._queue(
            "Target.setAutoAttach",
            {
                "autoAttach": False,
                "waitForDebuggerOnStart": False,
                "flatten": True,
            },
        )
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)
        self._close_devtools_socket()
        if (
            thread is not None
            and thread is not threading.current_thread()
            and thread.is_alive()
        ):
            thread.join(timeout=2)

    def _queue(
        self,
        method: str,
        params: Mapping[str, Any],
        session: Optional[str] = None,
        remember: bool = False,
    ) -> int:
        with self._lock:
            message_id = self._next_id
            self._next_id += 1
            if remember:
                self._auto_attach_id = message_id
        self._outgoing.put((message_id, method, dict(params), session))
        return message_id

    def _emit(
        self,
        message_id: int,
        method: str,
        params: Mapping[str, Any],
        session: Optional[str],
    ) -> None:
        payload: Dict[str, Any] = {
            "id": message_id,
            "method": method,
            "params": dict(params),
        }
        if session is not None:
            payload["sessionId"] = session
        self._ws.send(json.dumps(payload))

    def _flush(self) -> None:
        while True:
            try:
                message_id, method, params, session = self._outgoing.get_nowait()
            except queue.Empty:
                return
            try:
                self._emit(message_id, method, params, session)
            except Exception:
                return

    def _listen(self) -> None:
        # ``stop`` sets ``_stopped`` before it joins this thread, then
        # closes the socket itself. Any other exit closes the socket here.
        # Chrome drops auto-attach with the devtools session, so a dead
        # watcher cannot leave every new page paused.
        reason: Optional[BaseException] = None
        empty_frame = False
        try:
            try:
                self._ws.settimeout(_DEVTOOLS_POLL_SECONDS)
            except Exception as exc:
                reason = exc
                self._fail_pending_start(reason, empty_frame=False)
                return
            while not self._stopped:
                self._flush()
                try:
                    raw = self._ws.recv()
                except websocket.WebSocketTimeoutException:
                    continue
                except Exception as exc:
                    reason = exc
                    self._fail_pending_start(reason, empty_frame=False)
                    return
                if not raw:
                    empty_frame = True
                    self._fail_pending_start(None, empty_frame=True)
                    return
                try:
                    self._handle(raw)
                except Exception:
                    continue
            self._flush()
        finally:
            if not self._stopped:
                self._close_devtools_socket()
                self._warn_unexpected_exit(reason, empty_frame)

    def _fail_pending_start(
        self, reason: Optional[BaseException], empty_frame: bool
    ) -> None:
        """
        Unblock ``start`` when the watch dies before auto-attach answers.
        """
        if self._ready.is_set():
            return
        self._attach_error = _watcher_exit_detail(reason, empty_frame)
        self._ready.set()

    def _warn_unexpected_exit(
        self, reason: Optional[BaseException], empty_frame: bool
    ) -> None:
        detail = _watcher_exit_detail(reason, empty_frame)
        warnings.warn(
            "headless user agent watcher stopped unexpectedly "
            f"({detail}). The devtools socket was closed so Chrome drops "
            "auto-attach and does not leave new pages paused. Pages opened "
            "after this do not get the reduced user agent until the browser "
            "is launched again.",
            RuntimeWarning,
            stacklevel=2,
        )

    def _close_devtools_socket(self) -> None:
        try:
            self._ws.close()
        except Exception:
            pass

    def _handle(self, raw: str) -> None:
        try:
            message = json.loads(raw)
        except json.JSONDecodeError:
            return
        if not isinstance(message, dict):
            return
        message_id = message.get("id")
        if message_id == self._auto_attach_id and "method" not in message:
            error = message.get("error")
            if isinstance(error, dict):
                self._attach_error = str(error.get("message", error))
            elif error:
                self._attach_error = str(error)
            self._ready.set()
            return
        if message_id in self._pending_sessions and "method" not in message:
            target_id = self._pending_sessions.pop(message_id)
            result = message.get("result")
            session = result.get("sessionId") if isinstance(result, dict) else None
            if isinstance(session, str) and session and not message.get("error"):
                self._override_and_resume(session)
            else:
                self._warn(
                    "devtools did not attach page "
                    f"{target_id}; resuming it by target id"
                )
                self._resume_by_target_id(target_id)
            return
        if message.get("method") != "Target.attachedToTarget":
            return
        params = message.get("params")
        if isinstance(params, dict):
            self._on_attach(params)

    def _on_attach(self, params: Mapping[str, Any]) -> None:
        session = params.get("sessionId")
        if isinstance(session, str) and session:
            self._override_and_resume(session)
            return

        target_info = params.get("targetInfo")
        target_id = (
            target_info.get("targetId") if isinstance(target_info, dict) else None
        )
        if not isinstance(target_id, str) or not target_id:
            self._warn(
                "devtools attached a page with no session id and no target id; "
                "a paused page cannot be resumed"
            )
            return

        self._warn(
            "devtools attached a page without a session id; "
            f"attaching to target {target_id}"
        )
        message_id = self._next_message_id()
        self._pending_sessions[message_id] = target_id
        try:
            self._emit(
                message_id,
                "Target.attachToTarget",
                {"targetId": target_id, "flatten": True},
                None,
            )
        except Exception:
            self._pending_sessions.pop(message_id, None)
            self._resume_by_target_id(target_id)

    def _override_and_resume(self, session: str) -> None:
        try:
            self._emit(
                self._next_message_id(),
                "Emulation.setUserAgentOverride",
                {
                    "userAgent": self._user_agent,
                    "userAgentMetadata": self._metadata,
                },
                session,
            )
        except Exception:
            pass
        try:
            self._emit(
                self._next_message_id(),
                "Runtime.runIfWaitingForDebugger",
                {},
                session,
            )
        except Exception:
            pass

    def _resume_by_target_id(self, target_id: str) -> None:
        """
        Deliver the override and the resume without a flattened session.

        ``Target.sendMessageToTarget`` addresses the page by ``targetId``.
        The resume is sent even when the override command fails.
        """
        commands = (
            (
                "Emulation.setUserAgentOverride",
                {
                    "userAgent": self._user_agent,
                    "userAgentMetadata": self._metadata,
                },
            ),
            ("Runtime.runIfWaitingForDebugger", {}),
        )
        for method, params in commands:
            message = json.dumps(
                {
                    "id": self._next_message_id(),
                    "method": method,
                    "params": params,
                }
            )
            try:
                self._emit(
                    self._next_message_id(),
                    "Target.sendMessageToTarget",
                    {"message": message, "targetId": target_id},
                    None,
                )
            except Exception as exc:
                self._warn(
                    "could not reach paused page "
                    f"{target_id} ({type(exc).__name__}: {exc})"
                )

    def _warn(self, message: str) -> None:
        warnings.warn(message, RuntimeWarning, stacklevel=2)

    def _next_message_id(self) -> int:
        with self._lock:
            message_id = self._next_id
            self._next_id += 1
            return message_id


def _browser_devtools_websocket(driver: WebDriver) -> Any:
    options = driver.capabilities.get("goog:chromeOptions") or {}
    address = options.get("debuggerAddress") if isinstance(options, dict) else None
    if not isinstance(address, str) or not address:
        raise AssertionError("could not find the browser devtools address")

    try:
        with urllib.request.urlopen(
            f"http://{address}/json/version", timeout=5
        ) as response:
            payload = json.load(response)
    except (OSError, ValueError) as exc:
        raise AssertionError("could not read the browser devtools endpoint") from exc

    ws_url = payload.get("webSocketDebuggerUrl") if isinstance(payload, dict) else None
    if not isinstance(ws_url, str) or not ws_url:
        raise AssertionError("could not find the browser devtools websocket")

    try:
        return websocket.create_connection(ws_url, timeout=5, suppress_origin=True)
    except Exception as exc:
        raise AssertionError(
            "could not connect to the browser devtools websocket"
        ) from exc


def start_page_user_agent_override(
    driver: WebDriver,
    user_agent: str,
    metadata: Mapping[str, Any],
) -> PageUserAgentOverride:
    """
    Pause new pages on *driver* until *user_agent* and *metadata* are set.

    Connects to the browser devtools socket. ``suppress_origin`` is set so
    Chrome accepts the socket without ``--remote-allow-origins``. The
    returned override must be stopped when the driver is shut down.
    """
    override = PageUserAgentOverride(
        _browser_devtools_websocket(driver),
        user_agent,
        metadata,
    )
    try:
        override.start()
    except Exception:
        override.stop()
        raise
    return override
