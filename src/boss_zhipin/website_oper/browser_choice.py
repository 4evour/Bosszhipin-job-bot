from __future__ import annotations

import os
from pathlib import Path
import sys

from nodriver.core.config import find_chrome_executable

_WINDOWS_BROWSERS = {
    "edge": ("msedge.exe", "Microsoft/Edge/Application", "MSEdgeHTM", "Microsoft Edge"),
    "chrome": ("chrome.exe", "Google/Chrome/Application", "ChromeHTML", "Google Chrome"),
}


def _default_windows_browser() -> str | None:
    import winreg

    key = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            prog_id, _ = winreg.QueryValueEx(handle, "ProgId")
    except OSError:
        return None
    if isinstance(prog_id, str):
        family = prog_id.partition(".")[0].casefold()
        for browser, (_, _, registered, _) in _WINDOWS_BROWSERS.items():
            if family == registered.casefold():
                return browser
    return None


def _windows_executable(browser: str) -> str | None:
    import winreg

    exe, install_dir, _, _ = _WINDOWS_BROWSERS[browser]
    key = rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{exe}"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (0, winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as handle:
                    value, _ = winreg.QueryValueEx(handle, None)
            except OSError:
                continue
            if isinstance(value, str):
                path = Path(os.path.expandvars(value.strip().strip('"')))
                if path.is_absolute() and path.name.casefold() == exe and path.is_file():
                    return str(path)
    for directory in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        if base := os.environ.get(directory):
            path = Path(base) / install_dir / exe
            if path.is_file():
                return str(path)
    return None


def select_browser(preference: str) -> tuple[str, str]:
    """Resolve a supported browser and executable before touching the active session."""
    if preference not in {"auto", *_WINDOWS_BROWSERS}:
        raise ValueError("Choose the default browser, Microsoft Edge, or Google Chrome.")
    if sys.platform != "win32":
        if preference == "edge":
            raise ValueError("Choose Google Chrome on this operating system.")
        return "chrome", find_chrome_executable()

    if preference != "auto":
        if path := _windows_executable(preference):
            return preference, path
        label = _WINDOWS_BROWSERS[preference][3]
        raise FileNotFoundError(f"未找到 {label}。请安装它，或在工具中选择另一个浏览器。")

    default = _default_windows_browser()
    for browser in dict.fromkeys((default, *_WINDOWS_BROWSERS)):
        if browser and (path := _windows_executable(browser)):
            return browser, path
    raise FileNotFoundError("未找到 Microsoft Edge 或 Google Chrome。请安装其中一个后重试。")
