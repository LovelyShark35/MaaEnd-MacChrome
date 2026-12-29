#!/bin/zsh
set -eu
profile="$HOME/Library/Application Support/MaaEnd-MacChrome-Alpha/chrome-profile"
chrome="${CHROME_APP:-/Applications/Google Chrome.app}"
if [[ -z "${CHROME_APP:-}" && ! -d "$chrome" ]]; then
    chrome="$HOME/Applications/Google Chrome.app"
fi
[[ -x "$chrome/Contents/MacOS/Google Chrome" ]] || { print -u2 '找不到 Google Chrome。'; exit 1; }
port_file="$profile/DevToolsActivePort"
if [[ -r "$port_file" ]]; then
    port=$(head -n 1 "$port_file")
    if [[ "$port" == <1-65535> ]] &&
        /usr/bin/curl --noproxy '*' -fsS --max-time 2 "http://127.0.0.1:$port/json/list" |
        /usr/bin/grep -E -q '"url"[[:space:]]*:[[:space:]]*"https://endfield\.hypergryph\.com/'; then
        print '专用 Chrome 已打开，请切换到现有云终末地窗口。'
        exit 0
    fi
fi
umask 077
mkdir -p "$profile"
/usr/bin/open -na "$chrome" --args \
    --user-data-dir="$profile" --remote-debugging-address=127.0.0.1 \
    --remote-debugging-port=0 --no-first-run --no-default-browser-check \
    --disable-sync --window-size=1280,800 --app=https://endfield.hypergryph.com/cloud
