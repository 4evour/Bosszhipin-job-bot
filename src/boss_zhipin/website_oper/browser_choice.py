from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

from nodriver.core.config import find_chrome_executable

_WINDOWS_BROWSERS = {
    "edge": ("msedge.exe", "Microsoft/Edge/Application", "MSEdgeHTM", "Microsoft Edge"),
    "chrome": ("chrome.exe", "Google/Chrome/Application", "ChromeHTML", "Google Chrome"),
}


_MAC_BROWSERS = {
    "chrome": ("Google Chrome.app", "Google Chrome", "com.google.Chrome"),
    "edge": ("Microsoft Edge.app", "Microsoft Edge", "com.microsoft.edgemac"),
}

# Ask Launch Services without starting a browser or altering system preferences.
_MAC_DEFAULT_QUERY = """
ObjC.import('AppKit');
const url = $.NSURL.URLWithString('https://example.com');
const app = $.NSWorkspace.sharedWorkspace.URLForApplicationToOpenURL(url);
if (app) {
    const bundle = $.NSBundle.bundleWithURL(app);
    ObjC.unwrap(bundle.bundleIdentifier) + '\\n' + ObjC.unwrap(app.path);
}
"""


def _default_mac_browser() -> tuple[str, Path] | None:
    try:
        result = subprocess.run(
            ["/usr/bin/osascript", "-l", "JavaScript", "-e", _MAC_DEFAULT_QUERY],
            capture_output=True, text=True, check=True, timeout=4,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    bundle_id, _, path = result.stdout.strip().partition("\n")
    for browser, (_, _, identifier) in _MAC_BROWSERS.items():
        if bundle_id.casefold() == identifier.casefold() and path and Path(path).is_absolute():
            return browser, Path(path)
    return None


def _mac_executable(browser: str, default_app: Path | None = None) -> str | None:
    bundle, executable, _ = _MAC_BROWSERS[browser]
    apps = (default_app, Path("/Applications") / bundle, Path.home() / "Applications" / bundle)
    for app in apps:
        if app is not None:
            path = app / "Contents" / "MacOS" / executable
            if path.is_file() and os.access(path, os.X_OK):
                return str(path)
    return None


def _bundled_chromium() -> str | None:
    # The standalone Rust launcher sets this to a path inside its own app bundle.
    if os.environ.get("BOSS_TAURI_STANDALONE") != "1":
        return None
    if value := os.environ.get("BOSS_MAC_APP_HELPERS"):
        path = Path(value) / "Chromium.app" / "Contents" / "MacOS" / "Chromium"
        if path.is_absolute() and path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return None


def _select_mac_browser(preference: str) -> tuple[str, str]:
    default = _default_mac_browser()
    if preference != "auto":
        default_app = default[1] if default and default[0] == preference else None
        if path := _mac_executable(preference, default_app):
            return preference, path
        raise FileNotFoundError(f"未找到 {_MAC_BROWSERS[preference][1]}。可改选「自动选择」。")

    if default and (path := _mac_executable(*default)):
        return default[0], path
    for browser in _MAC_BROWSERS:
        if path := _mac_executable(browser):
            return browser, path
    if path := _bundled_chromium():
        return "chromium", path
    raise FileNotFoundError("未找到 Chrome 或 Edge。请安装其中一个，或下载含浏览器的 Mac 版本。")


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
    if sys.platform == "darwin":
        return _select_mac_browser(preference)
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
