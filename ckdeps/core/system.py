"""Facts about the machine — read at runtime, never assumed."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def os_release() -> dict:
    info = {}
    for path in ("/etc/os-release", "/usr/lib/os-release"):
        if os.path.isfile(path):
            with open(path) as f:
                for line in f:
                    key, sep, value = line.strip().partition("=")
                    if sep:
                        info[key] = value.strip('"')
            break
    return info


def distro_id() -> str:
    return os_release().get("ID", "").lower()


def distro_name() -> str:
    names = {"cachyos": "CachyOS", "manjaro": "Manjaro", "endeavouros": "EndeavourOS",
             "garuda": "Garuda Linux", "arch": "Arch Linux", "artix": "Artix Linux"}
    return names.get(distro_id()) or os_release().get("NAME") or "Linux"


def is_arch_based() -> bool:
    return bool(shutil.which("pacman")) and (
        distro_id() in ("arch", "cachyos", "manjaro", "endeavouros", "garuda", "artix")
        or "arch" in os_release().get("ID_LIKE", "").lower()
    )


def desktop() -> str:
    return os.environ.get("XDG_CURRENT_DESKTOP", "")


def is_kde() -> bool:
    return "KDE" in desktop().upper() or os.environ.get("KDE_FULL_SESSION") == "true"


def offer_kde_settings() -> bool:
    """The Plasma look is for KDE users only. Without a desktop (a text console
    or SSH) it counts if Plasma is installed."""
    return is_kde() or (not desktop() and shutil.which("plasmashell") is not None)


def desktop_name() -> str:
    """'Hyprland', 'GNOME', 'niri'… for showing to people."""
    parts = [p for p in desktop().split(":") if p]
    return parts[-1] if parts else ""


def plasma_version() -> str:
    try:
        out = subprocess.run(["plasmashell", "--version"], capture_output=True, text=True, timeout=5).stdout
        return out.split()[-1] if out.strip() else ""
    except Exception:
        return ""


def display_name() -> str:
    """The account's real/display name, or the username capitalised."""
    try:
        import pwd
        gecos = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
        if gecos:
            return gecos
    except Exception:
        pass
    return (os.environ.get("USER") or "friend").capitalize()


def has_network(timeout: float = 3.0) -> bool:
    for host, port in (("archlinux.org", 443), ("1.1.1.1", 443), ("flathub.org", 443)):
        try:
            socket.create_connection((host, port), timeout=timeout).close()
            return True
        except OSError:
            continue
    return False


def free_gb(path: str = "/") -> float | None:
    try:
        return shutil.disk_usage(path).free / 1024 ** 3
    except Exception:
        return None


def pacman_locked() -> bool:
    return Path("/var/lib/pacman/db.lck").exists()


def aur_helper() -> str | None:
    for h in ("yay", "paru"):
        if shutil.which(h):
            return h
    return None


# ── package state (batched: one call each, not one per package) ──

def installed_packages() -> set[str]:
    try:
        out = subprocess.run(["pacman", "-Qq"], capture_output=True, text=True, timeout=20).stdout
        return set(out.split())
    except Exception:
        return set()


def repo_packages() -> set[str]:
    """Every package available from the configured repos (not AUR)."""
    try:
        out = subprocess.run(["pacman", "-Slq"], capture_output=True, text=True, timeout=30).stdout
        return set(out.split())
    except Exception:
        return set()


def aur_packages(names: list[str]) -> set[str] | None:
    """Which of these the AUR has, or None if it can't be asked right now."""
    if not names:
        return set()
    query = urllib.parse.urlencode([("arg[]", n) for n in names])
    try:
        req = urllib.request.Request("https://aur.archlinux.org/rpc/v5/info?" + query, headers={"User-Agent": "ckdeps"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.load(r)
        return {p["Name"] for p in data["results"]} if data.get("type") == "multiinfo" else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def installed_flatpaks() -> set[str]:
    if not shutil.which("flatpak"):
        return set()
    try:
        out = subprocess.run(["flatpak", "list", "--app", "--columns=application"],
                             capture_output=True, text=True, timeout=20).stdout
        return {l.strip() for l in out.splitlines() if l.strip()}
    except Exception:
        return set()


def has_flathub() -> bool:
    if not shutil.which("flatpak"):
        return False
    try:
        out = subprocess.run(["flatpak", "remotes", "--columns=name"],
                             capture_output=True, text=True, timeout=10).stdout
        return "flathub" in out.split()
    except Exception:
        return False


def preflight() -> list[tuple[str, str, str]]:
    """[(level, title, detail)] — level is ok / warn / error."""
    checks = []
    if is_arch_based():
        checks.append(("ok", f"{distro_name()} detected", "Arch-based, pacman available"))
    else:
        checks.append(("error", "Not an Arch-based system",
                       f"Detected {distro_name()}. Package installs use pacman and will not work here."))
    if is_kde():
        v = plasma_version()
        checks.append(("ok", "KDE Plasma session", f"Plasma {v}" if v else "Running inside Plasma"))
    elif offer_kde_settings():
        checks.append(("warn", "Plasma is installed but not running",
                       "Apps install fine; the Goodborn KDE settings switch on at your next Plasma login."))
    else:
        name = desktop_name()
        checks.append(("ok", f"{name} desktop" if name else "No desktop running",
                       "All apps work here. The KDE settings are left out, they're only for KDE Plasma."))
    if has_network():
        checks.append(("ok", "Internet connection", "Package mirrors are reachable"))
    else:
        checks.append(("warn", "No internet connection", "Installs will fail until you're online."))
    gb = free_gb("/")
    if gb is None or gb >= 5:
        checks.append(("ok", "Disk space", f"{gb:.0f} GB free" if gb else "OK"))
    else:
        checks.append(("warn", "Low disk space", f"Only {gb:.1f} GB free on /"))
    if pacman_locked():
        checks.append(("warn", "Package manager is busy",
                       "/var/lib/pacman/db.lck exists — another update may be running."))
    return checks
