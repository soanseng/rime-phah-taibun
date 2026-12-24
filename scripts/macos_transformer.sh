#!/usr/bin/env bash
# 寫台文 Transformer 版（macOS 鼠鬚管，實驗版）
#
# 先照一般方式裝好寫台文，才閣跑這支：
#   bash macos_transformer.sh             裝整句重排
#   bash macos_transformer.sh uninstall   移除，轉去基本版
#
# 做三件事：共 librime-phah-rank.dylib 囥入 Squirrel.app 的外掛資料夾、
# 共模型囥入 Rime 資料夾、佇兩个方案掛重排設定。
set -euo pipefail

REPO="soanseng/rime-phah-taibun"
# 外掛是對這个版本的 librime 編的；版本無仝袂使載入（C++ ABI）
LIBRIME_VERSION="1.19.0"
PLUGIN_ASSET="librime-phah-rank-macos.dylib"
SQUIRREL_APP="${SQUIRREL_APP:-/Library/Input Methods/Squirrel.app}"
RIME_DIR="${RIME_DIR:-$HOME/Library/Rime}"
SUDO="${SUDO-sudo}"
LIBRIME="$SQUIRREL_APP/Contents/Frameworks/librime.1.dylib"
PLUGIN="$SQUIRREL_APP/Contents/Frameworks/rime-plugins/librime-phah-rank.dylib"
SCHEMAS=(phah_taibun phah_taibun_telex)
_TMP=""

cleanup() { if [ -n "$_TMP" ]; then rm -rf "$_TMP"; fi; }
die() {
    echo "錯誤：$1" >&2
    exit 1
}

# 掛重排設定（佮 scripts/build_trime_package.py 的 RANK_EDITS、RANK_BLOCK 仝款，測試有比）
rank_schema_enable() {
    local file="$1"
    if grep -q '^    - phah_rank_filter$' "$file"; then return 0; fi
    awk '
        /^  filters:$/ { print; print "    - phah_rank_filter"; filters++; next }
        /^  max_homophones:/ {
            print "  max_sentences: 32"
            print "  sentence_cutoff_threshold: 1000.0"
            homophones++
        }
        { print }
        END {
            if (filters != 1 || homophones != 1) exit 1
            printf "\n# 整句重排 (librime-phah-rank): 前 8 句照字元模型揀, 選單留一句\nphah_rank:\n  weight: 1.0\n  top: 8\n"
        }
    ' "$file" > "$file.rank" || {
        rm -f "$file.rank"
        return 1
    }
    mv -f "$file.rank" "$file"
}

rank_schema_disable() {
    local file="$1"
    if ! grep -q '^    - phah_rank_filter$' "$file"; then return 0; fi
    awk '
        $0 == "    - phah_rank_filter" || $0 == "  max_sentences: 32" || $0 == "  sentence_cutoff_threshold: 1000.0" { next }
        /^# 整句重排 \(librime-phah-rank\)/ { tail = 1 }
        tail { next }
        { lines[++n] = $0 }
        END {
            while (n && lines[n] == "") n--
            for (i = 1; i <= n; i++) print lines[i]
        }
    ' "$file" > "$file.rank" && mv -f "$file.rank" "$file"
}

restart_squirrel() {
    killall Squirrel 2>/dev/null || true
    sleep 1
    open -a "$SQUIRREL_APP" 2>/dev/null || echo "請家己重開鼠鬚管，抑是登出閣登入。"
}

require_librime() {
    [ -f "$LIBRIME" ] || die "揣無鼠鬚管（${SQUIRREL_APP}）。"
    # grep -c 會讀到底，毋免驚 pipefail 佮 SIGPIPE；袂使用 strings（愛 Xcode 工具）
    [ "$(LC_ALL=C tr '\0' '\n' < "$LIBRIME" | LC_ALL=C grep -Fxc "$LIBRIME_VERSION")" != 0 ] ||
        die "這个鼠鬚管的 librime 毋是 ${LIBRIME_VERSION}。
請裝開發版：https://github.com/rime/squirrel/releases/tag/latest
（開發版若已經換較新的 librime，請等寫台文更新。）"
}

# fetch <URL> <檔名>
fetch() {
    curl -fsSL --retry 3 --connect-timeout 10 --max-time 600 "$1" -o "$2" || die "下載失敗：$1"
}

install_rank() {
    require_librime
    local schema version plugin="${PHAH_RANK_PLUGIN:-}" model="${PHAH_RANK_MODEL:-}"
    for schema in "${SCHEMAS[@]}"; do
        [ -f "$RIME_DIR/$schema.schema.yaml" ] || die "猶未裝寫台文（揣無 $schema.schema.yaml），請先裝基本版。"
    done
    [ -f "$RIME_DIR/lua/phah_taibun_chain.lua" ] || die "寫台文版本傷舊（愛 1.2.0 以上），請先更新基本版。"
    _TMP="$(mktemp -d)"
    trap cleanup EXIT

    if [ -z "$plugin" ]; then
        plugin="$_TMP/$PLUGIN_ASSET"
        local base="https://github.com/$REPO/releases/latest/download"
        fetch "$base/$PLUGIN_ASSET" "$plugin"
        fetch "$base/$PLUGIN_ASSET.sha256" "$plugin.sha256"
        (cd "$_TMP" && shasum -a 256 -c "$PLUGIN_ASSET.sha256" > /dev/null) || die "外掛的 SHA-256 對袂起來。"
    fi
    if [ -z "$model" ]; then
        # 模型佮裝好的方案仝版
        version="$(sed -n 's/^  version: "\([0-9.]*\)".*/\1/p' "$RIME_DIR/phah_taibun.schema.yaml" | head -1)"
        [ -n "$version" ] || die "讀袂著寫台文的版本。"
        model="$_TMP/phah_taibun.rank"
        fetch "https://raw.githubusercontent.com/$REPO/v$version/packaging/android/phah_taibun.rank" "$model"
    fi
    [ "$(head -c 4 "$model")" = "PHRK" ] || die "模型檔毋著。"

    echo "欲共外掛囥入 ${SQUIRREL_APP}，需要管理員密碼。"
    if ! { $SUDO mkdir -p "$(dirname "$PLUGIN")" && $SUDO cp -f "$plugin" "$PLUGIN" && $SUDO chmod 644 "$PLUGIN"; }; then
        die "寫袂入 Squirrel.app。若看著「Operation not permitted」：
系統設定 → 隱私權與安全性 → App 管理，允許「終端機」，才閣跑一擺。"
    fi
    cp -f "$model" "$RIME_DIR/phah_taibun.rank"
    for schema in "${SCHEMAS[@]}"; do
        rank_schema_enable "$RIME_DIR/$schema.schema.yaml" || die "$schema.schema.yaml 掛袂起重排設定。"
    done
    restart_squirrel
    echo
    echo "裝好矣（實驗版）。部署了後，拍 tsit-nia-sann-tsin-sui，第一个應該是「這領衫真媠」。"
    echo "鼠鬚管更新抑是重裝寫台文了後，請重跑這支。移除：bash macos_transformer.sh uninstall"
}

uninstall_rank() {
    local schema
    if [ -f "$PLUGIN" ]; then
        $SUDO rm -f "$PLUGIN" || die "刣袂掉 ${PLUGIN}（系統設定 → 隱私權與安全性 → App 管理，允許「終端機」）。"
    fi
    for schema in "${SCHEMAS[@]}"; do
        if [ -f "$RIME_DIR/$schema.schema.yaml" ]; then
            rank_schema_disable "$RIME_DIR/$schema.schema.yaml"
        fi
    done
    rm -f "$RIME_DIR/phah_taibun.rank"
    restart_squirrel
    echo "已經移除，轉去基本版。"
}

main() {
    case "${1:-install}" in
        install) install_rank ;;
        uninstall) uninstall_rank ;;
        *) die "用法：macos_transformer.sh [install|uninstall]" ;;
    esac
}

# source 的時（測試）干焦載入函式；直接跑抑是 curl | bash 才執行
if [ "${BASH_SOURCE[0]:-$0}" = "$0" ]; then
    main "$@"
fi
