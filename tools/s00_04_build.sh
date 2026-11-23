#!/bin/sh
# Biên dịch + ký launcher. Dùng identity cố định nếu có (CODESIGN_ID), nếu không ký ad-hoc (cdhash đổi mỗi build).
set -e
R="$(cd "$(dirname "$0")/.." && pwd)"
APP="$R/tools/s00_04_out/ABSLauncher.app"
rm -rf "$APP"; mkdir -p "$APP/Contents/MacOS"
swiftc -O -sdk "${SDKROOT:-/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk}" "$R/native/launcher/main.swift" -o "$APP/Contents/MacOS/ABSLauncher"
cp "$R/native/launcher/Info.plist" "$APP/Contents/Info.plist"
codesign --force --sign "${CODESIGN_ID:--}" "$APP"
codesign -dv "$APP" 2>&1 | grep -E "Identifier|Signature|CDHash"
