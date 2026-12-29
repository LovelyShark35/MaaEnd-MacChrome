#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
command -v python3 >/dev/null || { print -u2 '请安装 Python 3.9 或以上版本。'; exit 1; }
exec python3 -B install.py --check
