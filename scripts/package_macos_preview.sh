#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
[[ "$(uname -sm)" == 'Darwin arm64' ]]
root="$PWD"
version="${1:?version required}"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9.-]+)?$ ]]
app="$root/src-tauri/target/bundle-release/bundle/macos/BOSS Zhipin Helper.app"
out="$root/dist/macos-arm64-preview"
temp="$(mktemp -d)"
trap 'rm -rf -- "$temp"' EXIT
mkdir -p "$out" "$temp/lite" "$temp/full"

BOSS_MAC_BUNDLES=app bash scripts/build_standalone.sh
lipo "$app/Contents/MacOS/boss-zhipin" -verify_arch arm64
ditto "$app" "$temp/lite/${app##*/}"
ditto "$app" "$temp/full/${app##*/}"

# Official open-source snapshot, pinned and verified before extracting.
browser=1774525
archive="$temp/chromium.zip"
curl --fail --silent --show-error --location --retry 4 --max-time 300 \
    "https://storage.googleapis.com/chromium-browser-snapshots/Mac_Arm/$browser/chrome-mac.zip" -o "$archive"
printf '%s  %s\n' 1edc3fded525859a45389ae83bacbee75e55db50e0f62c0cb6870eec01040807 "$archive" | shasum -a 256 -c -
ditto -x -k "$archive" "$temp/browser"
full_app="$temp/full/${app##*/}"
helper="$full_app/Contents/Helpers/Chromium.app"
mkdir -p "$full_app/Contents/Helpers"
ditto "$temp/browser/chrome-mac/Chromium.app" "$helper"
lipo "$helper/Contents/MacOS/Chromium" -verify_arch arm64
/usr/libexec/PlistBuddy -c 'Print CFBundleShortVersionString' "$helper/Contents/Info.plist"
cp scripts/chromium-LICENSE.txt "$temp/full/Chromium-LICENSE.txt"
printf '%s\n' "Chromium revision $browser. Third-party notices: chrome://credits in the bundled browser." > "$temp/full/Chromium-NOTICE.txt"

# Keep the original signature if valid. Otherwise sign nested code inside out.
if ! codesign --verify --deep --strict "$helper" 2>/dev/null; then
    framework="$helper/Contents/Frameworks/Chromium Framework.framework"
    version_dir="$(find "$framework/Versions" -mindepth 1 -maxdepth 1 -type d | sort | head -1)"
    test -n "$version_dir"
    while IFS= read -r -d '' binary; do
        codesign --force --sign - "$binary"
    done < <(find "$version_dir" -type f \( -name '*.dylib' -o -name 'chrome_crashpad_handler' \) -print0)
    while IFS= read -r -d '' component; do
        codesign --force --sign - "$component"
    done < <(find "$version_dir" -type d -name '*.app' -print0)
    codesign --force --sign - "$framework"
    codesign --force --sign - "$helper"
fi
codesign --verify --deep --strict "$helper"
codesign --force --sign - --options runtime --entitlements src-tauri/entitlements.plist "$full_app"
codesign --verify --deep --strict "$full_app"

for flavor in lite full; do
    ln -s /Applications "$temp/$flavor/Applications"
    name="BOSS-Zhipin-Helper-${version}-macOS-arm64-${flavor}"
    hdiutil create -ov -fs HFS+ -format UDZO -volname "BOSS Zhipin Helper ($flavor)" \
        -srcfolder "$temp/$flavor" "$out/$name.dmg"
done
