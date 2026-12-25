"""The app list and the base-setup steps."""

from __future__ import annotations

import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import system, tailremote
from .runner import Task, OK, SKIPPED, FAILED


@dataclass
class App:
    id: str                 # pacman/AUR package name, or a short id for flatpaks
    name: str
    description: str
    category: str
    source: str             # "repo" (pacman, falls back to AUR), "aur", "flatpak", "github"
    icon: str               # icon-theme name tried first
    domain: str | None = None
    flatpak_id: str | None = None
    extra: tuple = ()       # extra repo packages installed with it
    accounts: bool = False  # signs in through the browser and keeps passwords in the desktop's keyring
    default: bool = True
    install: Callable | None = None     # own installer: run(ctx) -> (status, message)
    ready: Callable | None = None       # own "already set up" check: ready(state) -> bool

    @property
    def key(self) -> str:
        return self.flatpak_id or self.id


APPS: list[App] = [
    # Internet
    App("zen-browser-bin", "Zen Browser", "Calm, privacy-focused Firefox-based browser", "Internet", "repo", "zen-browser", "zen-browser.app"),
    App("brave-origin-bin", "Brave", "Chromium-based browser with built-in ad blocking", "Internet", "repo", "brave-browser", "brave.com"),
    App("betterbird-bin", "Betterbird", "Thunderbird with extra fixes and features", "Internet", "repo", "betterbird", "betterbird.eu"),
    App("flectar-mail-bin", "Flectar Mail", "Fast, lightweight mail app with calendar and contacts (beta)", "Internet", "aur", "com.flectar.mail", "flectar.com", accounts=True),
    App("qbittorrent", "qBittorrent", "Open-source BitTorrent client", "Internet", "repo", "qbittorrent", "qbittorrent.org"),
    App("localsend", "LocalSend", "AirDrop-style file sharing with phones and PCs on your network", "Internet", "aur", "localsend", "localsend.org"),
    App("filen-desktop-bin", "Filen", "Encrypted cloud storage that syncs your folders", "Internet", "aur", "filen-desktop", "filen.io", extra=("fuse3",)),
    App("proton-vpn", "Proton VPN", "Secure, no-logs VPN", "Internet", "flatpak", "com.protonvpn.www", "protonvpn.com", "com.protonvpn.www"),
    App("discord", "Discord", "Voice, video and text chat", "Internet", "flatpak", "com.discordapp.Discord", "discord.com", "com.discordapp.Discord"),
    App("anydesk", "AnyDesk", "Remote desktop access", "Internet", "flatpak", "com.anydesk.Anydesk", "anydesk.com", "com.anydesk.Anydesk"),
    App("tailremote", "TailRemote", "See and control this PC from any browser over Tailscale. Sets up everything it needs", "Internet", "github", "tailremote", "github.com",
        install=tailremote.install, ready=tailremote.is_ready),
    # Media
    App("obs-studio", "OBS Studio", "Recording and live streaming", "Media", "repo", "com.obsproject.Studio", "obsproject.com"),
    App("gpu-screen-recorder", "GPU Screen Recorder", "ShadowPlay-style instant replay with almost no overhead", "Media", "repo", "gpu-screen-recorder", "git.dec05eba.com"),
    App("namida-bin", "Namida", "Beautiful music and video player", "Media", "aur", "namida", "github.com"),
    App("spotiflac-bin", "SpotiFLAC", "Get Spotify tracks in lossless FLAC from Tidal, Qobuz and Amazon Music", "Media", "aur", "audio-x-generic", "github.com"),
    App("kolourpaint", "KolourPaint", "Simple paint program", "Media", "repo", "kolourpaint", "kde.org"),
    App("cine", "Cine", "Clean MPV-based video player", "Media", "flatpak", "io.github.diegopvlk.Cine", "github.com", "io.github.diegopvlk.Cine"),
    App("kdenlive", "Kdenlive", "Professional video editor", "Media", "flatpak", "org.kde.kdenlive", "kdenlive.org", "org.kde.kdenlive"),
    App("upscayl", "Upscayl", "AI image upscaler", "Media", "flatpak", "org.upscayl.Upscayl", "upscayl.org", "org.upscayl.Upscayl"),
    App("blanket", "Blanket", "Ambient sounds for focus and sleep", "Media", "flatpak", "com.rafaelmardojai.Blanket", None, "com.rafaelmardojai.Blanket"),
    App("cozy", "Cozy", "Audiobook player", "Media", "flatpak", "com.github.geigi.cozy", None, "com.github.geigi.cozy"),
    # Productivity
    App("libreoffice-still", "LibreOffice", "Office suite: documents, spreadsheets, slides", "Productivity", "repo", "libreoffice-main", "libreoffice.org"),
    App("appflowy", "AppFlowy", "Open-source Notion alternative", "Productivity", "flatpak", "io.appflowy.AppFlowy", "appflowy.io", "io.appflowy.AppFlowy"),
    App("foliate", "Foliate", "Modern e-book reader", "Productivity", "flatpak", "com.github.johnfactotum.Foliate", None, "com.github.johnfactotum.Foliate"),
    App("gimagereader", "gImageReader", "OCR: turn images and PDFs into text", "Productivity", "flatpak", "io.github.manisandro.gImageReader", None, "io.github.manisandro.gImageReader"),
    # Development
    App("visual-studio-code-bin", "VS Code", "Code editor", "Development", "aur", "visual-studio-code", "code.visualstudio.com"),
    App("opencode-desktop-bin", "OpenCode Desktop", "AI coding assistant", "Development", "aur", "code", "opencode.ai"),
    App("vm-curator-bin", "VM Curator", "Friendly QEMU virtual machine manager", "Development", "aur", "computer", "github.com", extra=("qemu-full", "sdl2")),
    # Gaming
    App("eden", "Eden", "Nintendo Switch emulator", "Gaming", "aur", "dev.eden_emu.eden", "github.com"),
    App("millennium", "Millennium", "Themes and plugins for the Steam client", "Gaming", "aur", "steam", "github.com"),
    App("bolt-launcher", "Bolt Launcher", "Third-party RuneScape / OSRS launcher", "Gaming", "flatpak", "com.adamcake.Bolt", "adamcake.com", "com.adamcake.Bolt"),
    # System
    App("bazaar", "Bazaar", "App store focused on Flatpaks", "System", "repo", "io.github.kolunmi.Bazaar", "github.com"),
    App("gnome-disk-utility", "GNOME Disks", "Format drives and set them to mount at boot", "System", "repo", "org.gnome.DiskUtility", "gnome.org"),
    App("openrgb", "OpenRGB", "One app for all your RGB lighting", "System", "repo", "openrgb", "openrgb.org"),
    # Terminal
    App("fzf", "fzf", "Fuzzy finder for files and history", "Terminal", "repo", "utilities-terminal", "github.com"),
    App("atuin", "Atuin", "Searchable, synced shell history", "Terminal", "repo", "utilities-terminal", "atuin.sh"),
    App("zoxide", "zoxide", "Smarter cd that learns your folders", "Terminal", "repo", "folder", "github.com"),
    App("thefuck", "TheFuck", "Fixes your previous mistyped command", "Terminal", "repo", "utilities-terminal", "github.com"),
]

APP_CATEGORIES = ["Internet", "Media", "Productivity", "Development", "Gaming", "System", "Terminal"]


# ── status ───────────────────────────────────────────────────────────

def scan() -> dict:
    """Snapshot of what's installed/available, one call per source."""
    repo = system.repo_packages()
    return {
        "installed": system.installed_packages(),
        "repo": repo,
        "aur": system.aur_packages([a.id for a in APPS if a.source in ("repo", "aur") and a.id not in repo]),
        "flatpaks": system.installed_flatpaks(),
        "flathub": system.has_flathub(),
        "aur_helper": system.aur_helper(),
    }


def is_available(app: App, state: dict) -> bool:
    """False only when we know for sure that nobody packages it any more."""
    if app.source not in ("repo", "aur") or state.get("aur") is None or not state["repo"]:
        return True
    return app.id in state["repo"] or app.id in state["aur"]


def is_installed(app: App, state: dict) -> bool:
    if app.ready:
        return app.ready(state)
    if app.source == "flatpak":
        return app.flatpak_id in state["flatpaks"]
    return app.id in state["installed"]


# ── base setup ───────────────────────────────────────────────────────

def _update(ctx):
    code, _ = ctx.run(["pacman", "-Syu", "--noconfirm"], sudo=True)
    ctx.shared["repo"] = system.repo_packages()     # a brand-new install has no package lists before this
    return (OK, "System is up to date") if code == 0 else (FAILED, "pacman -Syu failed — see log")


def _base(ctx):
    code, _ = ctx.run(["pacman", "-S", "--needed", "--noconfirm", "git", "base-devel", "flatpak"], sudo=True)
    return (OK, "git, base-devel and flatpak ready") if code == 0 else (FAILED, "Could not install base tools")


def _aur_helper(ctx):
    have = system.aur_helper()
    if have:
        return SKIPPED, f"{have} is already installed"
    # Prefer a repo build (CachyOS, Chaotic-AUR, EndeavourOS ship yay/paru)
    repo = ctx.shared.get("repo") or system.repo_packages()
    for helper in ("yay", "paru"):
        if helper in repo:
            code, _ = ctx.run(["pacman", "-S", "--needed", "--noconfirm", helper], sudo=True)
            return (OK, f"{helper} installed from the repos") if code == 0 else (FAILED, f"Could not install {helper}")
    # Build yay from the AUR
    ctx.run(["pacman", "-S", "--needed", "--noconfirm", "git", "base-devel", "go"], sudo=True)
    tmp = tempfile.mkdtemp(prefix="ckdeps-yay-")
    try:
        code, _ = ctx.run(["git", "clone", "--depth=1", "https://aur.archlinux.org/yay.git", tmp + "/yay"])
        if code == 0:
            code, _ = ctx.run(["makepkg", "--noconfirm", "--needed"], cwd=tmp + "/yay")
        if code == 0:
            pkgs = sorted(str(p) for p in Path(tmp, "yay").glob("yay-*.pkg.tar.*") if "debug" not in p.name)
            code, _ = ctx.run(["pacman", "-U", "--noconfirm", *pkgs], sudo=True) if pkgs else (1, "")
        return (OK, "yay built and installed") if code == 0 else (FAILED, "Building yay failed")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _flathub(ctx):
    if system.has_flathub():
        return SKIPPED, "Flathub already added"
    code, _ = ctx.run(["flatpak", "remote-add", "--if-not-exists", "flathub",
                       "https://dl.flathub.org/repo/flathub.flatpakrepo"], sudo=True)
    return (OK, "Flathub added") if code == 0 else (FAILED, "Could not add Flathub")


BASE_STEPS = [
    ("update", "Update the system", "Full pacman -Syu so new packages match the rest of the system", "software-update-available-symbolic", _update, 4.0),
    ("base", "Base tools", "git, base-devel and flatpak — needed to build and install everything else", "applications-engineering-symbolic", _base, 1.5),
    ("aur", "AUR helper", "yay (or paru) for community packages; uses the repo build when one exists", "system-software-install-symbolic", _aur_helper, 2.0),
    ("flathub", "Flathub", "The main Flatpak app store", "folder-download-symbolic", _flathub, 0.5),
]


def base_tasks(selected: list[str]) -> list[Task]:
    return [Task(f"base:{i}", t, "Base setup", fn, subtitle=s, icon=ic, weight=w)
            for i, t, s, ic, fn, w in BASE_STEPS if i in selected]


# ── app installs ─────────────────────────────────────────────────────

def _account_support(ctx) -> bool:
    """KDE and GNOME come with a keyring and a portal that opens the browser; bare Hyprland, Sway or Niri often don't."""
    need = []
    code, _ = ctx.run(["pacman", "-T", "org.freedesktop.secrets"])
    if code != 0:
        need.append("gnome-keyring")
    portals = Path("/usr/share/xdg-desktop-portal/portals").glob("*.portal")
    if not any("impl.portal.AppChooser" in p.read_text(errors="replace") for p in portals):
        need += ["xdg-desktop-portal", "xdg-desktop-portal-gtk"]
    if not need:
        return True
    code, _ = ctx.run(["pacman", "-S", "--needed", "--noconfirm", *need], sudo=True)
    return code == 0


def _install_app(app: App):
    if app.install:
        return app.install

    def run(ctx):
        state = ctx.shared.setdefault("state", {})
        if app.source == "flatpak":
            if app.flatpak_id in system.installed_flatpaks():
                return SKIPPED, "Already installed"
            if not shutil.which("flatpak"):
                return FAILED, "flatpak is not installed (enable Base tools)"
            code, _ = ctx.run(["flatpak", "install", "-y", "--noninteractive", "flathub", app.flatpak_id], sudo=True)
            return (OK, "Installed from Flathub") if code == 0 else (FAILED, "flatpak install failed")

        if app.id in system.installed_packages():
            return SKIPPED, "Already installed"
        repo = ctx.shared.get("repo")
        if repo is None:
            repo = ctx.shared["repo"] = system.repo_packages()
        if app.id in repo:
            code, _ = ctx.run(["pacman", "-S", "--needed", "--noconfirm", app.id, *app.extra], sudo=True)
            where = "repos"
        else:
            helper = system.aur_helper()
            if not helper:
                return FAILED, "Needs the AUR — enable 'AUR helper' in Base setup"
            code, _ = ctx.run(ctx.priv.aur_argv(helper, ["-S", "--needed", "--noconfirm", app.id]))
            if code == 0 and app.extra:
                ctx.run(["pacman", "-S", "--needed", "--noconfirm", *app.extra], sudo=True)
            where = "AUR"
        if code == 0 and app.accounts and not _account_support(ctx):
            return FAILED, "Installed, but the keyring and portal it needs to sign in could not be installed"
        return (OK, f"Installed from the {where}") if code == 0 else (FAILED, "Install failed — see log")
    return run


def app_tasks(apps: list[App]) -> list[Task]:
    return [Task(f"app:{a.key}", a.name, "Apps", _install_app(a), subtitle=a.description,
                 icon=a.icon, weight=1.5 if a.source == "repo" else 2.5) for a in apps]
