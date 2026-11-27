#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────
#  Goodborn KDE custom settings — one-command restore
#
#  Run it from a fresh Arch-based KDE Plasma 6 install (CachyOS, Arch,
#  EndeavourOS, Manjaro, Garuda…), logged in as your normal user:
#
#      ./restore-kde.sh                  # everything (recommended)
#      ./restore-kde.sh --skip power,bluetooth-off
#      ./restore-kde.sh --only theme-colors,shortcuts-windows
#      ./restore-kde.sh --list           # what each setting does
#
#  It asks for your sudo password once (only to install kitty and the
#  clock font), unpacks the themes, and queues the settings for your next
#  login. Log out and back in — done. Undo: python3 -m ckdeps kde undo
# ─────────────────────────────────────────────────────────────────────
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

if [[ $EUID -eq 0 ]]; then
    echo "Run this as your normal user (it asks for sudo itself)." >&2
    exit 1
fi
if ! command -v python3 >/dev/null; then
    echo "python3 is missing — install it with: sudo pacman -S python" >&2
    exit 1
fi
if ! command -v pacman >/dev/null; then
    echo "This needs an Arch-based system (pacman not found)." >&2
    exit 1
fi

case "${1:-}" in
    --list|-l) exec python3 -m ckdeps kde list ;;
    --help|-h) sed -n '2,16p' "$0"; exit 0 ;;
esac

exec python3 -m ckdeps kde apply "$@"
