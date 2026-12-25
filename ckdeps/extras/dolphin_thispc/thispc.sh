#!/usr/bin/env bash
# "This PC" drive page for Dolphin, installed for the current user only.
#
#   thispc.sh install     build against the installed Dolphin and switch to it
#   thispc.sh uninstall   remove everything and go back to the system Dolphin
#   thispc.sh status      show what is installed
#   thispc.sh check       exit 0 if installed and built for the current Dolphin
#
# Safety rules (each one is enforced below):
#   * never needs root and never writes outside your home folder
#   * checks every requirement before changing anything
#   * builds in a cache folder, smoke-tests the result, then swaps it in;
#     any failure leaves the previous state exactly as it was
#   * the "dolphin" launcher falls back to the system Dolphin if this one is
#     missing or broken, so Super+E / "open folder" can never stop working
#   * files it overrides are backed up first and restored on uninstall
#   * does not touch a running Dolphin (it keeps its files until reopened)
set -Eeuo pipefail

HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
PREFIX=${THISPC_PREFIX:-$HOME/.local/opt/dolphin-thispc}
DATA=${XDG_DATA_HOME:-$HOME/.local/share}
CACHE=${XDG_CACHE_HOME:-$HOME/.cache}/ckdeps/dolphin-thispc
BIN=$HOME/.local/bin
MARK="ckdeps-dolphin-thispc"          # tag inside every file we write
SYS_DOLPHIN=${THISPC_SYSTEM_DOLPHIN:-/usr/bin/dolphin}
DOLPHIN_GIT=https://invent.kde.org/system/dolphin.git
ECM_GIT=https://invent.kde.org/frameworks/extra-cmake-modules.git

say()  { printf '%s\n' "$*"; }
step() { printf '\n== %s\n' "$*"; }
die()  { printf 'ERROR: %s\n' "$1" >&2; printf 'Nothing was changed.\n' >&2; exit "${2:-1}"; }

# ---------------------------------------------------------------- helpers ---

system_dolphin_version() {
    local v=""
    if command -v pacman >/dev/null 2>&1; then
        v=$(pacman -Q dolphin 2>/dev/null | awk '{print $2}' | sed -E 's/^[0-9]+://; s/-[^-]*$//') || v=""
    fi
    if [[ -z $v && -x $SYS_DOLPHIN ]]; then
        v=$(QT_QPA_PLATFORM=offscreen "$SYS_DOLPHIN" --version 2>/dev/null | awk '/dolphin/ {print $2; exit}') || v=""
    fi
    # keep only x.y.z (distros sometimes add suffixes)
    printf '%s' "$v" | grep -oE '^[0-9]+\.[0-9]+\.[0-9]+' || true
}

kf_version() {
    local v=""
    if command -v pacman >/dev/null 2>&1; then
        v=$(pacman -Q kcoreaddons 2>/dev/null | awk '{print $2}' | sed -E 's/^[0-9]+://; s/-[^-]*$//') || v=""
    fi
    if [[ -z $v ]]; then
        v=$(grep -hoE 'PACKAGE_VERSION "[0-9.]+"' /usr/lib*/cmake/KF6CoreAddons/KF6CoreAddonsConfigVersion.cmake 2>/dev/null | grep -oE '[0-9.]+' | head -1) || v=""
    fi
    printf '%s' "$v" | grep -oE '^[0-9]+\.[0-9]+' || true
}

built_version() { [[ -f $PREFIX/.thispc-built-for ]] && cat "$PREFIX/.thispc-built-for" || true; }

# Ours = carries the tag, or points at this prefix's launcher (older installs
# made before the tag existed).
is_ours() {
    [[ -e $1 || -L $1 ]] || return 1
    [[ -L $1 && $(readlink "$1") == "$PREFIX/bin/dolphin-thispc" ]] && return 0
    grep -qsE "$MARK|$PREFIX/bin/dolphin-thispc" "$1"
}

# Write $2 to $1, backing up a file that is not ours (restored on uninstall).
put_file() {
    local dest=$1 content=$2 mode=${3:-644}
    mkdir -p "$(dirname "$dest")"
    if [[ -e $dest || -L $dest ]] && ! is_ours "$dest" && [[ ! -e $dest.ckdeps-bak ]]; then
        mv "$dest" "$dest.ckdeps-bak"
    fi
    local tmp
    tmp=$(mktemp "$dest.XXXXXX")
    printf '%s\n' "$content" > "$tmp"
    chmod "$mode" "$tmp"
    mv -f "$tmp" "$dest"
}

restore_file() {
    local dest=$1
    if is_ours "$dest"; then
        rm -f "$dest"
    fi
    if [[ -e $dest.ckdeps-bak && ! -e $dest ]]; then
        mv "$dest.ckdeps-bak" "$dest"
    fi
}

safe_rm_dir() { # never follow mounts, never remove anything with a mount below it
    local d=$1
    [[ -d $d ]] || return 0
    if findmnt -rn -o TARGET 2>/dev/null | grep -qF -- "$(readlink -f "$d")"; then
        say "warning: something is mounted under $d, leaving it in place"
        return 0
    fi
    rm -r --one-file-system -- "$d"
}

# ---------------------------------------------------------------- install ---

preflight() {
    step "Checking requirements"
    [[ $(id -u) -ne 0 ]] || die "Run this as your normal user, not root." 2
    [[ -x $SYS_DOLPHIN ]] || die "Dolphin is not installed ($SYS_DOLPHIN missing)." 2
    VER=$(system_dolphin_version)
    [[ -n $VER ]] || die "Could not tell which Dolphin version is installed." 2
    KFV=$(kf_version)
    say "Dolphin $VER, KDE Frameworks ${KFV:-unknown}"

    local missing=()
    for t in git cmake ninja c++; do
        command -v "$t" >/dev/null 2>&1 || missing+=("$t")
    done
    if ((${#missing[@]})); then
        die "Missing build tools: ${missing[*]}
On Arch/CachyOS: sudo pacman -S --needed base-devel git cmake ninja extra-cmake-modules" 3
    fi
    mkdir -p "$CACHE"
    # leftovers of an earlier failed run (kept for their logs until now)
    local d
    for d in "$CACHE"/build.*; do
        [[ -d $d ]] && safe_rm_dir "$d"
    done
    local free_kb
    free_kb=$(df -Pk "$CACHE" | awk 'NR==2 {print $4}')
    ((free_kb > 2500000)) || die "Need about 2.5 GB free in $CACHE for the build." 3
}

fetch_and_patch() {
    step "Getting Dolphin $VER source"
    WORK=$(mktemp -d "$CACHE/build.XXXXXX")
    git -c advice.detachedHead=false clone -q --depth 1 -b "v$VER" "$DOLPHIN_GIT" "$WORK/dolphin" \
        || { safe_rm_dir "$WORK"; die "Could not download Dolphin $VER (no network, or that release tag does not exist)." 4; }
    step "Applying the This PC patch"
    if ! git -C "$WORK/dolphin" apply --check "$HERE/dolphin-thispc.patch" 2>/dev/null; then
        git -C "$WORK/dolphin" apply --3way "$HERE/dolphin-thispc.patch" >/dev/null 2>&1 \
            || { safe_rm_dir "$WORK"; die "The patch does not fit Dolphin $VER yet (it was made for 26.08). Your Dolphin is untouched." 5; }
    else
        git -C "$WORK/dolphin" apply "$HERE/dolphin-thispc.patch"
    fi
}

ecm_args() {
    if [[ -f /usr/share/ECM/cmake/ECMConfig.cmake ]]; then
        return
    fi
    step "Building extra-cmake-modules locally (build-time only)"
    local tag=master
    [[ -n $KFV ]] && git ls-remote --exit-code --tags "$ECM_GIT" "v$KFV.0" >/dev/null 2>&1 && tag="v$KFV.0"
    git -c advice.detachedHead=false clone -q --depth 1 -b "$tag" "$ECM_GIT" "$WORK/ecm" || die "Could not download extra-cmake-modules." 4
    cmake -S "$WORK/ecm" -B "$WORK/build-ecm" -G Ninja -DCMAKE_INSTALL_PREFIX="$WORK/ecm-prefix" -DBUILD_TESTING=OFF \
        -DBUILD_HTML_DOCS=OFF -DBUILD_MAN_DOCS=OFF -DBUILD_QTHELP_DOCS=OFF >/dev/null
    cmake --build "$WORK/build-ecm" >/dev/null && cmake --install "$WORK/build-ecm" >/dev/null
    ECM=(-DCMAKE_PREFIX_PATH="$WORK/ecm-prefix")
}

build_and_stage() {
    ECM=()
    ecm_args
    STAGE="$PREFIX.new"
    safe_rm_dir "$STAGE"
    local common=(-G Ninja "${ECM[@]}" -DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_INSTALL_PREFIX="$PREFIX"
                  -DKDE_INSTALL_USE_QT_SYS_PATHS=OFF -DBUILD_TESTING=OFF)
    step "Building Dolphin $VER with This PC (a few minutes)"
    cmake -S "$WORK/dolphin" -B "$WORK/build" "${common[@]}" >"$WORK/configure.log" 2>&1 \
        || { tail -20 "$WORK/configure.log" >&2; die "Configuring Dolphin failed; usually missing Qt 6 / KDE Frameworks 6 development files (log: $WORK/configure.log)." 6; }
    cmake --build "$WORK/build" -j"$(nproc)" >"$WORK/build.log" 2>&1 \
        || { tail -20 "$WORK/build.log" >&2; die "Building Dolphin failed (log: $WORK/build.log)." 6; }
    step "Building the thispc:/ drive helper"
    cmake -S "$HERE/kio-thispc" -B "$WORK/build-kio" "${common[@]}" >"$WORK/kio.log" 2>&1 \
        && cmake --build "$WORK/build-kio" >>"$WORK/kio.log" 2>&1 \
        || { tail -20 "$WORK/kio.log" >&2; die "Building the drive helper failed (log: $WORK/kio.log)." 6; }
    cmake --install "$WORK/build" --prefix "$STAGE" >/dev/null
    cmake --install "$WORK/build-kio" --prefix "$STAGE" >/dev/null
    printf '%s\n' "$VER" > "$STAGE/.thispc-built-for"
}

smoke_test() {
    step "Testing the new build before switching"
    local plugins
    plugins=$(cd "$STAGE" && find . -type d -path '*/plugins/kf6/kio' | head -1)
    [[ -n $plugins && -f $STAGE/$plugins/kio_thispc.so ]] || { safe_rm_dir "$STAGE"; die "Build is incomplete (drive helper missing)." 7; }
    PLUGIN_REL=${plugins#./}
    PLUGIN_REL=${PLUGIN_REL%/kf6/kio}
    local env=(env -u WAYLAND_DISPLAY -u DISPLAY QT_QPA_PLATFORM=offscreen LD_LIBRARY_PATH="$STAGE/lib")
    if ! "${env[@]}" "$STAGE/bin/dolphin" --version 2>/dev/null | grep -q "dolphin $VER"; then
        safe_rm_dir "$STAGE"
        die "The new Dolphin did not start in a test run." 7
    fi
    if ldd "$STAGE/bin/dolphin" 2>/dev/null | grep -q "not found"; then
        safe_rm_dir "$STAGE"
        die "The new Dolphin is missing libraries." 7
    fi
    if command -v kioclient >/dev/null 2>&1; then
        if ! "${env[@]}" QT_PLUGIN_PATH="$STAGE/$PLUGIN_REL" timeout 20 kioclient ls thispc:/ >/dev/null 2>&1; then
            safe_rm_dir "$STAGE"
            die "The thispc:/ drive helper did not answer in a test run." 7
        fi
    fi
    say "ok"
}

LAUNCHER_BODY() { # $1 = dolphin binary
    cat <<EOF
#!/bin/sh
# $MARK: starts Dolphin with the This PC page. If that build is missing or
# fails to load, falls back to the system Dolphin so this never breaks.
THISPC_BIN="$1"
if [ -x "\$THISPC_BIN" ] && ldd "\$THISPC_BIN" >/dev/null 2>&1 && ! ldd "\$THISPC_BIN" 2>/dev/null | grep -q "not found"; then
    QT_PLUGIN_PATH="$PREFIX/$PLUGIN_REL\${QT_PLUGIN_PATH:+:\$QT_PLUGIN_PATH}" exec "\$THISPC_BIN" "\$@"
fi
exec "$SYS_DOLPHIN" "\$@"
EOF
}

switch_over() {
    step "Switching to the new Dolphin"
    local old=""
    if [[ -d $PREFIX ]]; then
        old="$PREFIX.old.$$"
        mv "$PREFIX" "$old"
    fi
    if ! mv "$STAGE" "$PREFIX"; then
        [[ -n $old ]] && mv "$old" "$PREFIX"
        die "Could not move the new build into place." 8
    fi

    # Launcher: always inside the prefix; also as ~/.local/bin/dolphin when that
    # name is free (or already ours), so Super+E works without logging out.
    put_file "$PREFIX/bin/dolphin-thispc" "$(LAUNCHER_BODY "$PREFIX/bin/dolphin")" 755
    local launcher="$PREFIX/bin/dolphin-thispc"
    if [[ ! -e $BIN/dolphin && ! -L $BIN/dolphin ]] || is_ours "$BIN/dolphin"; then
        rm -f "$BIN/dolphin"
        put_file "$BIN/dolphin" "$(LAUNCHER_BODY "$PREFIX/bin/dolphin")" 755
        launcher="$BIN/dolphin"
    else
        say "note: $BIN/dolphin belongs to something else; left it alone (Super+E switches after the next login)"
    fi

    local desktop=/usr/share/applications/org.kde.dolphin.desktop entry
    if [[ -f $desktop ]]; then
        entry=$(sed -E "s|^Exec=dolphin |Exec=$launcher |; s|^Exec=dolphin$|Exec=$launcher|" "$desktop")
    else
        entry="[Desktop Entry]
Type=Application
Name=Dolphin
Exec=$launcher %u
Icon=system-file-manager
MimeType=inode/directory;
Categories=Qt;KDE;System;FileTools;FileManager;"
    fi
    entry="$entry
# $MARK"
    put_file "$DATA/applications/org.kde.dolphin.desktop" "$entry"
    put_file "$DATA/kglobalaccel/org.kde.dolphin.desktop" "$entry"
    put_file "$DATA/dbus-1/services/org.kde.dolphin.FileManager1.service" "[D-BUS Service]
# $MARK
Name=org.freedesktop.FileManager1
Exec=$launcher --daemon"
    command -v kbuildsycoca6 >/dev/null 2>&1 && kbuildsycoca6 >/dev/null 2>&1 || true

    if [[ -n $old ]]; then
        safe_rm_dir "$old"
    fi
}

cmd_install() {
    preflight
    trap 'rc=$?; [[ -n ${STAGE:-} ]] && safe_rm_dir "$STAGE" 2>/dev/null; exit $rc' INT TERM
    fetch_and_patch
    build_and_stage
    smoke_test
    switch_over
    safe_rm_dir "$WORK"
    step "Done"
    say "Close every Dolphin window and open Dolphin again (or press Super+E)."
    say "\"This PC\" is at the top of Places; the view settings button switches its layout."
    say "Undo any time with: $0 uninstall"
}

# -------------------------------------------------------------- uninstall ---

cmd_uninstall() {
    step "Removing the This PC Dolphin"
    restore_file "$DATA/applications/org.kde.dolphin.desktop"
    restore_file "$DATA/kglobalaccel/org.kde.dolphin.desktop"
    restore_file "$DATA/dbus-1/services/org.kde.dolphin.FileManager1.service"
    restore_file "$BIN/dolphin"
    safe_rm_dir "$PREFIX"
    safe_rm_dir "$PREFIX.new"

    # The system Dolphin cannot open thispc:/, so drop that one Places entry
    # (the rest of the file stays byte-for-byte) and our settings group.
    local places=$DATA/user-places.xbel
    if [[ -f $places ]] && grep -q 'href="thispc:' "$places"; then
        cp -p "$places" "$places.ckdeps-thispc-bak"
        python3 - "$places" <<'PY'
import re, sys
p = sys.argv[1]
t = open(p, encoding="utf-8").read()
n = re.sub(r'[ \t]*<bookmark href="thispc:[^"]*".*?</bookmark>[ \t]*\n?', "", t, flags=re.S)
if n != t:
    open(p, "w", encoding="utf-8").write(n)
PY
    fi
    if command -v kwriteconfig6 >/dev/null 2>&1; then
        for k in PlaceAdded Layout OpenOnStartup; do
            kwriteconfig6 --file dolphinrc --group ThisPc --key "$k" --delete 2>/dev/null || true
        done
    fi
    command -v kbuildsycoca6 >/dev/null 2>&1 && kbuildsycoca6 >/dev/null 2>&1 || true
    say "Removed. Close and reopen Dolphin to get the system version back."
}

# ----------------------------------------------------------------- status ---

cmd_status() {
    local sys built
    sys=$(system_dolphin_version)
    built=$(built_version)
    if [[ -x $PREFIX/bin/dolphin ]]; then
        say "installed: yes (built for Dolphin $built, system Dolphin is ${sys:-unknown})"
        if [[ -n $sys && $built != "$sys" ]]; then
            say "update: run '$0 install' to rebuild for $sys"
        fi
    else
        say "installed: no"
    fi
    for f in "$BIN/dolphin" "$DATA/applications/org.kde.dolphin.desktop" "$DATA/kglobalaccel/org.kde.dolphin.desktop" \
             "$DATA/dbus-1/services/org.kde.dolphin.FileManager1.service"; do
        if is_ours "$f"; then say "  ours: $f"; elif [[ -e $f ]]; then say "  other: $f"; fi
    done
}

cmd_check() {
    [[ -x $PREFIX/bin/dolphin ]] || exit 1
    local sys
    sys=$(system_dolphin_version)
    [[ -z $sys || $(built_version) == "$sys" ]]
}

main() {
    case ${1:-} in
        install) cmd_install ;;
        uninstall) cmd_uninstall ;;
        status) cmd_status ;;
        check) cmd_check ;;
        *) say "usage: $0 install|uninstall|status|check"; exit 64 ;;
    esac
}

# One line on purpose: bash reads a script while running it, so nothing after
# this point is ever read, even if the file is replaced mid-run (an update).
main "$@"; exit $?
