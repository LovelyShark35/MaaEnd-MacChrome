#!/bin/zsh
set -eu
project_dir=${0:A:h}
app="$project_dir/MaaEnd Chrome Alpha.app"
if [[ ! -x "$app/Contents/MacOS/MaaEnd" ]]; then
    print -u2 '找不到 MaaEnd Chrome Alpha.app，请检查本地安装。'
    exit 1
fi
if ! /usr/bin/open "$app"; then
    exec "$app/Contents/MacOS/MaaEnd"
fi
