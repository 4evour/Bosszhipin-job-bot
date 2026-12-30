#!/usr/bin/env bash
set -euo pipefail

dmg="${1:?DMG required}"
flavor="${2:?lite or full required}"
[[ "$flavor" == lite || "$flavor" == full ]]
browser_report="${3:-}"
# Give Tauri a physical path and keep the temporary browser profile path short.
temp="$(mktemp -d /private/tmp/boss-smoke.XXXXXX)"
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
machine="$(uname -m)"
case "$machine" in
    arm64|x86_64) ;;
    *) echo "Unsupported macOS architecture: $machine" >&2; exit 1 ;;
esac
hdiutil verify "$dmg"
hdiutil attach -nobrowse -readonly -mountpoint "$mount" "$dmg"
attached=1
[[ -L "$mount/Applications" ]]
app="$temp/BOSS Zhipin Helper.app"
ditto "$mount/BOSS Zhipin Helper.app" "$app"
codesign --verify --deep --strict "$app"
lipo "$app/Contents/MacOS/boss-zhipin" -verify_arch "$machine"
if [[ "$flavor" == full ]]; then
    test -s "$mount/Chromium-LICENSE.txt"
    test -x "$app/Contents/Helpers/Chromium.app/Contents/MacOS/Chromium"
    lipo "$app/Contents/Helpers/Chromium.app/Contents/MacOS/Chromium" -verify_arch "$machine"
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
if "$app/Contents/Resources/bin/python3" -I - "$flavor" "$temp" <<'PY'
import asyncio
import os
import shlex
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
    print(f"Testing browser: {browser} ({executable})", flush=True)
    try:
        await finding_jobs._open_selected_browser(
            "data:text/html,<title>BOSS macOS smoke test</title>", browser, executable
        )
        tab = finding_jobs.get_tab()
        assert tab is not None and await tab.evaluate("document.title") == "BOSS macOS smoke test"
        print(f"Browser launched and responded: {browser}")
    finally:
        await finding_jobs.shutdown()

    # Simulate a cold start slower than nodriver's built-in (~3s) CDP window.
    # The old retry logic killed the browser and relaunched it 3 times before
    # it had a chance to open the debugging port. Let the wrapper sleep 6s,
    # then exec the real browser with the exact same arguments.
    slow_targets = [(browser, executable)]
    if sys.argv[1] == "lite" and browser != "edge":
        try:
            slow_targets.append(browser_choice.select_browser("edge"))
        except FileNotFoundError:
            print("Microsoft Edge not installed; skipping Edge slow-start test", flush=True)
    for target_browser, target_executable in slow_targets:
        wrapper_dir = Path(sys.argv[2]) / f"slow-{target_browser}"
        wrapper_dir.mkdir(parents=True, exist_ok=True)
        wrapper = wrapper_dir / f"slow-{target_browser}.sh"
        wrapper.write_text(
            "#!/bin/sh\n/bin/sleep 6\n"
            f"exec {shlex.quote(target_executable)} \"$@\"\n",
            encoding="utf-8",
        )
        wrapper.chmod(0o755)
        print(f"Testing 6s-delayed browser start: {target_browser} ({target_executable})", flush=True)
        try:
            await finding_jobs._open_selected_browser(
                "data:text/html,<title>BOSS macOS slow-start test</title>",
                target_browser,
                str(wrapper),
            )
            tab = finding_jobs.get_tab()
            assert tab is not None and await tab.evaluate("document.title") == "BOSS macOS slow-start test"
            print(f"Slow-start browser launched and responded: {target_browser}", flush=True)
        finally:
            await finding_jobs.shutdown()

asyncio.run(asyncio.wait_for(main(), timeout=90))
PY
then
    browser_status=passed
else
    browser_status=failed
    echo "Browser smoke test did not pass for $flavor" >&2
fi

# Without a report path, the script remains strict. A public experimental build
# can record the browser result, but checks above this block must still pass.
if [[ -n "$browser_report" ]]; then
    printf '%s\n' "$browser_status" > "$browser_report"
else
    [[ "$browser_status" == passed ]]
fi
