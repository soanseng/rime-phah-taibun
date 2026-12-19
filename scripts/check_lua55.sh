#!/usr/bin/env bash
# Lua 5.5 語法檢查：Arch 的 librime-lua 用 Lua 5.5，for 迴圈變數變做唯讀，
# 對伊賦值編譯就失敗，規个模組（全部 Lua 功能）靜靜無去（1.0.2：全羅、POJ、LKK 攏失效）。
# Debian／Ubuntu 無 5.5 套件，對 lua.org 原始碼編（約 10 秒，釘 sha256）。
set -euo pipefail

LUA_VERSION="5.5.1"
LUA_SHA256="1c4b4068d67061f2a2231ad2b5422e77acea1487ea9890f6320af614f4373dce"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CACHE="${LUA55_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/phah-taibun/lua-$LUA_VERSION}"
LUAC="$CACHE/src/luac"

if [ ! -x "$LUAC" ]; then
    tmp="$(mktemp -d)"
    trap 'rm -rf "$tmp"' EXIT
    curl -fsSL --connect-timeout 10 --max-time 120 -o "$tmp/lua.tar.gz" "https://www.lua.org/ftp/lua-$LUA_VERSION.tar.gz"
    echo "$LUA_SHA256  $tmp/lua.tar.gz" | sha256sum -c --quiet -
    tar -xzf "$tmp/lua.tar.gz" -C "$tmp"
    make -s -C "$tmp/lua-$LUA_VERSION" linux >/dev/null
    mkdir -p "$(dirname "$CACHE")"
    rm -rf "$CACHE"
    mv "$tmp/lua-$LUA_VERSION" "$CACHE"
fi

status=0
for file in "$ROOT"/rime.lua "$ROOT"/lua/*.lua; do
    "$LUAC" -p "$file" || status=1
done
exit "$status"
