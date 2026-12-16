#!/usr/bin/env bash
set -euo pipefail

dmg="${1:?DMG required}"
flavor="${2:?lite or full required}"
[[ "$flavor" == lite || "$flavor" == full ]]
temp="$(mktemp -d)"
# On macOS TMPDIR may start with /var, a symlink Tauri rejects in current_exe().
temp="$(cd "$temp" && pwd -P)"
printf '\n==> Testing %s installer: %s\n' "$flavor" "$dmg"
mount="$temp/mount"
app_pid=""
attached=0
cleanup() {
    if [[ -n "$app_pid" ]]; then kill "$app_pid" 2>/dev/null || true; wait "$app_pid" 2>/dev/null || true; fi
    if (( attached )); then hdiutil detach -force "$mount" || return 1; fi
    rm -rf -- "$temp"
}
trap cleanup EXIT
mkdir -p "$mount"
[[ "$(uname -m)" == arm64 ]]
hdiutil verify "$dmg"
hdiutil attach -nobrowse -readonly -mountpoint "$mount" "$dmg"
attached=1
[[ -L "$mount/Applications" ]]
app="$temp/BOSS Zhipin Helper.app"
ditto "$mount/BOSS Zhipin Helper.app" "$app"
codesign --verify --deep --strict "$app"
lipo "$app/Contents/MacOS/boss-zhipin" -verify_arch arm64
if [[ "$flavor" == full ]]; then
    test -s "$mount/Chromium-LICENSE.txt"
    test -x "$app/Contents/Helpers/Chromium.app/Contents/MacOS/Chromium"
else
    test ! -e "$app/Contents/Helpers/Chromium.app"
fi

# Run the shipped desktop binary from a path with spaces.
export BOSS_APP_DATA_DIR="$temp/desktop-data"
"$app/Contents/MacOS/boss-zhipin" > "$temp/desktop.log" 2>&1 &
app_pid=$!
for _ in {1..12}; do
    kill -0 "$app_pid" 2>/dev/null || { cat "$temp/desktop.log"; exit 1; }
    sleep 1
done
cat "$temp/desktop.log"
test -d "$BOSS_APP_DATA_DIR"
grep -F 'standalone 模式' "$temp/desktop.log"

# Separately exercise browser selection and page control from the shipped Python.
export BOSS_MAC_APP_HELPERS="$app/Contents/Helpers" BOSS_TAURI_STANDALONE=1
export BOSS_CHROME_PROFILE="$temp/browser-profile"
"$app/Contents/Resources/bin/python3" -I - "$flavor" <<'PY'
import asyncio
import os
import sys
from pathlib import Path
from unittest.mock import patch

from boss_zhipin.website_oper import browser_choice, finding_jobs

async def main():
    if sys.argv[1] == "full":
        with patch.object(browser_choice, "_default_mac_browser", return_value=None), patch.object(
            browser_choice, "_mac_executable", return_value=None
        ):
            browser, executable = browser_choice.select_browser("auto")
        assert browser == "chromium"
        assert Path(executable).is_relative_to(Path(os.environ["BOSS_MAC_APP_HELPERS"]))
    else:
        browser, executable = browser_choice.select_browser("auto")
        assert browser in {"chrome", "edge"}
    try:
        await finding_jobs._open_selected_browser(
            "data:text/html,<title>BOSS macOS smoke test</title>", browser, executable
        )
        tab = finding_jobs.get_tab()
        assert tab is not None and await tab.evaluate("document.title") == "BOSS macOS smoke test"
        print(f"Browser launched and responded: {browser}")
    finally:
        await finding_jobs.shutdown()

asyncio.run(asyncio.wait_for(main(), timeout=90))
PY
