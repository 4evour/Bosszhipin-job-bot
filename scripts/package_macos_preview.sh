#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
[[ "$(uname -s)" == 'Darwin' ]] || { echo "This script only supports macOS." >&2; exit 1; }
machine="$(uname -m)"
case "$machine" in
    arm64)
        arch="arm64"
        chromium_dir="Mac_Arm"
        # SHA-256 of the pinned Chromium snapshot archive for this architecture.
        chromium_sha256="1edc3fded525859a45389ae83bacbee75e55db50e0f62c0cb6870eec01040807"
        ;;
    x86_64)
        arch="x64"
        chromium_dir="Mac"
        # SHA-256 of the pinned Chromium snapshot archive for this architecture.
        chromium_sha256="a5c1c97cf878a681bf56d19ec1f9f86128f5494bdfe59de247f0804ba7d8c8bb"
        ;;
    *)
        echo "Unsupported macOS architecture: $machine" >&2
        exit 1
        ;;
esac
root="$PWD"
version="${1:?version required}"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9.-]+)?$ ]]
app="$root/src-tauri/target/bundle-release/bundle/macos/BOSS Zhipin Helper.app"
out="$root/dist/macos-${arch}-preview"
temp="$(mktemp -d)"
trap 'rm -rf -- "$temp"' EXIT
mkdir -p "$out" "$temp/lite" "$temp/full"

BOSS_MAC_BUNDLES=app bash scripts/build_standalone.sh
lipo "$app/Contents/MacOS/boss-zhipin" -verify_arch "$machine"
ditto "$app" "$temp/lite/${app##*/}"
ditto "$app" "$temp/full/${app##*/}"

# Official open-source snapshot, pinned and verified before extracting.
# Chromium publishes separate archives per architecture: Mac_Arm (arm64) and Mac (x86_64).
browser=1774525
archive="$temp/chromium.zip"
curl --fail --silent --show-error --location --retry 4 --max-time 300 \
    "https://storage.googleapis.com/chromium-browser-snapshots/${chromium_dir}/$browser/chrome-mac.zip" -o "$archive"
printf '%s  %s\n' "$chromium_sha256" "$archive" | shasum -a 256 -c -
ditto -x -k "$archive" "$temp/browser"
full_app="$temp/full/${app##*/}"
helper="$full_app/Contents/Helpers/Chromium.app"
mkdir -p "$full_app/Contents/Helpers"
ditto "$temp/browser/chrome-mac/Chromium.app" "$helper"
lipo "$helper/Contents/MacOS/Chromium" -verify_arch "$machine"
/usr/libexec/PlistBuddy -c 'Print CFBundleShortVersionString' "$helper/Contents/Info.plist"
cp scripts/chromium-LICENSE.txt "$temp/full/Chromium-LICENSE.txt"
printf '%s\n' "Chromium revision $browser. Third-party notices: chrome://credits in the bundled browser." > "$temp/full/Chromium-NOTICE.txt"

# Keep the original signature if valid. Otherwise sign nested code inside out.
if ! codesign --verify --deep --strict "$helper" 2>/dev/null; then
    framework="$helper/Contents/Frameworks/Chromium Framework.framework"
    version_dir="$(find "$framework/Versions" -mindepth 1 -maxdepth 1 -type d | sort | head -1)"
    test -n "$version_dir"
    # Sign every binary before sealing the framework: all dylibs plus bare
    # helpers directly under Helpers/. Helper .app bundles are signed below;
    # their contents are sealed by the bundle signature. Intel snapshots ship
    # unsigned bare helpers (e.g. web_app_shortcut_copier, app_mode_loader)
    # that a name-only list misses, and deep verification then rejects them.
    while IFS= read -r -d '' binary; do
        codesign --force --sign - "$binary"
    done < <(find "$version_dir" -type f \
        \( -name '*.dylib' -o \( -path '*/Helpers/*' ! -path '*/Helpers/*.app/*' \) \) -print0)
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
    name="BOSS-Zhipin-Helper-${version}-macOS-${arch}-${flavor}"
    hdiutil create -ov -fs HFS+ -format UDZO -volname "BOSS Zhipin Helper ($flavor)" \
        -srcfolder "$temp/$flavor" "$out/$name.dmg"
done
