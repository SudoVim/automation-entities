"""
module containing logic for creating the selenium webdriver
"""

import functools
import platform
import subprocess
from typing import Any, Dict, Literal, Mapping, Optional, Tuple

import undetected_chromedriver as uc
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

    return int(version.version[0])


def headless_user_agent() -> str:
    """
    Reduced headed user agent for the installed Chrome on this OS.

    Headless Chrome sends this same string with ``HeadlessChrome`` where
    headed Chrome sends ``Chrome``. ``WebBrowser`` applies the returned
    value with ``Emulation.setUserAgentOverride`` when headless mode is
    on, no user agent was given, and ``override_headless_user_agent`` is
    true. It does not pass the string as ``--user-agent``, which drops
    the full-version client hints. Raises :class:`UserAgentLookupError`
    when the platform or Chrome version cannot be determined.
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
