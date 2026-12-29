#!/bin/sh
set -eu
cd "$(dirname "$0")"
output=libMaaEndChromeController.dylib
temp=$(mktemp "$output.XXXXXX")
trap 'rm -f "$temp"' EXIT
sdk=$(xcrun --show-sdk-path)
xcrun clang++ -isystem "$sdk/usr/include/c++/v1" -std=c++20 -arch arm64 -mmacosx-version-min=13.0 -fobjc-arc \
  -Wall -Wextra -Werror -O2 -fvisibility=hidden -dynamiclib -framework Foundation \
  -install_name "@loader_path/$output" chrome-controller.mm -o "$temp"
codesign --force --sign - "$temp"
mv -f "$temp" "$output"
