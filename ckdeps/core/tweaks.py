"""Shell and system tweaks (the old 'Extras')."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import firewall, system
from .runner import Task, OK, SKIPPED, FAILED

HOME = Path.home()
ALIASES = HOME / "CustomScripts" / "aliases.fish"
FISH_CONFIG = HOME / ".config" / "fish" / "config.fish"

ALIASES_FISH = r"""# Goodborn fish aliases — installed by CKDEPS
# Edit with: editalias

# Weather: `weather` uses your location (from IP); `weather Berlin` for a city.
# Set a permanent default with: set -U weather_city "YourCity"
function weather
    set -l location ""
    set -q weather_city; and set location $weather_city
    test (count $argv) -gt 0; and set location $argv[1]
    curl -s "wttr.in/$location"
end

# Nicer ls (only if eza is installed)
if type -q eza
    alias ls='eza --icons --group-directories-first --grid'
end

# Updates
function system_update
    sudo pacman -Syu
end

function aur_update
    if type -q yay
        yay -Syu
    else if type -q paru
        paru -Syu
    else
        sudo pacman -Syu
    end
end

# Remove a package, then offer cleanup
function remove
    if test (count $argv) -eq 0
        set_color red; echo "Usage: remove <package>"; set_color normal
        return 1
    end
    set -l pkg $argv[1]
    set -l helper pacman
    type -q yay; and set helper yay
    type -q paru; and test $helper = pacman; and set helper paru

    set_color blue; echo "Removing $pkg..."; set_color normal
    if test $helper = pacman
        sudo pacman -Rns "$pkg"; or return 1
    else
        $helper -Rns "$pkg"; or return 1
    end
    set_color green; echo "Removed: $pkg"; set_color normal

    echo
    echo "Cleanup options:"
    echo "  [1] Remove orphaned dependencies"
    echo "  [2] Clean package cache (keep last 3)"
    echo "  [3] Remove leftovers in ~/.config, ~/.cache, ~/.local/share"
    echo "  [Enter] Nothing"
    read -P "Choose (e.g. 1 2 3): " choices
    for choice in $choices
        switch $choice
            case 1
                set -l orphans (pacman -Qdtq)
                test -n "$orphans"; and sudo pacman -Rns $orphans; or echo "No orphans."
            case 2
                if type -q paccache
                    sudo paccache -r
                else
                    echo "paccache not found (install pacman-contrib)"
                end
            case 3
                set -l dirs "$HOME/.config/$pkg" "$HOME/.cache/$pkg" "$HOME/.local/share/$pkg"
                set -l found
                for d in $dirs
                    test -e "$d"; and set -a found $d
                end
                if test (count $found) -gt 0
                    printf '  %s\n' $found
                    read -P "Delete these? [y/N]: " ok
                    string match -qr '^[Yy]$' -- $ok; and rm -rf $found; and echo "Leftovers removed."
                else
                    echo "No leftovers found."
                end
        end
    end
end

# Edit this file and reload it
alias editalias='$EDITOR ~/CustomScripts/aliases.fish; and source ~/CustomScripts/aliases.fish'
"""

FISH_CONFIG_BODY = r"""# ═══════════════════════════════════════════════════════
#  fish config — written by CKDEPS (previous file saved as config.fish.bak)
# ═══════════════════════════════════════════════════════

# Distro defaults first (CachyOS ships aliases, fastfetch greeting, etc.)
if test -f /usr/share/cachyos-fish-config/cachyos-config.fish
    source /usr/share/cachyos-fish-config/cachyos-config.fish
end

# Prompt and helpers — each only if installed, so a missing tool never breaks the shell
type -q starship; and starship init fish | source
type -q thefuck;  and thefuck --alias fk | source
type -q atuin;    and atuin init fish | source
type -q zoxide;   and zoxide init fish | source

# Personal aliases
test -f ~/CustomScripts/aliases.fish; and source ~/CustomScripts/aliases.fish

# ───────── Command duration in the right prompt (> 0.5 s) ─────────
set -g __cmd_start 0
set -g __cmd_duration ""

function __cmd_timer_start --on-event fish_preexec
    set -g __cmd_start (date +%s%N)
end

function __cmd_timer_end --on-event fish_postexec
    set -l now (date +%s%N)
    set -l elapsed_ms (math "($now - $__cmd_start) / 1000000")
    if test $elapsed_ms -lt 500
        set -g __cmd_duration ""
    else if test $elapsed_ms -ge 60000
        set -g __cmd_duration (printf "󱎫 %dm %ds" (math -s0 "$elapsed_ms / 60000") (math -s0 "($elapsed_ms % 60000) / 1000"))
    else
        set -g __cmd_duration "󱎫 "(math -s2 "$elapsed_ms / 1000")"s"
    end
end

function fish_right_prompt
    if test -n "$__cmd_duration"
        set_color yellow; echo -n "$__cmd_duration"; set_color normal
    end
end
"""

FISH_MARKERS = ("starship init fish", "thefuck --alias", "atuin init fish",
                "zoxide init fish", "CustomScripts/aliases.fish", "__cmd_timer_start")


@dataclass
class Tweak:
    id: str
    title: str
    tldr: str
    why: str
    icon: str
    check: Callable[[], bool]
    run: Callable
    default: bool = True
    preview: str = ""
    available: Callable[[], bool] = lambda: True    # hidden on PCs where it can't work


# ── implementations ──

def _aliases_done():
    return ALIASES.exists()


def _need_fish(ctx) -> str | None:
    """Install fish if it's missing. Your login shell stays what it is."""
    if shutil.which("fish"):
        return None
    code, _ = ctx.run(["pacman", "-S", "--needed", "--noconfirm", "fish"], sudo=True)
    return None if code == 0 else "Could not install the fish shell"


def _aliases(ctx):
    if ALIASES.exists():
        return SKIPPED, "~/CustomScripts/aliases.fish already exists (left untouched)"
    problem = _need_fish(ctx)
    if problem:
        return FAILED, problem
    ALIASES.parent.mkdir(parents=True, exist_ok=True)
    ALIASES.write_text(ALIASES_FISH)
    if not FISH_CONFIG.exists() or "aliases.fish" not in FISH_CONFIG.read_text():
        FISH_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        with open(FISH_CONFIG, "a") as f:
            f.write("\n# CKDEPS aliases\ntest -f ~/CustomScripts/aliases.fish; and source ~/CustomScripts/aliases.fish\n")
    ctx.say(f"wrote {ALIASES}")
    return OK, "Aliases installed"


def _fish_done():
    try:
        text = FISH_CONFIG.read_text()
    except OSError:
        return False
    return all(m in text for m in FISH_MARKERS)


def _fish(ctx):
    if _fish_done():
        return SKIPPED, "config.fish already has all of this"
    problem = _need_fish(ctx)
    if problem:
        return FAILED, problem
    FISH_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    if FISH_CONFIG.exists():
        shutil.copy2(FISH_CONFIG, FISH_CONFIG.with_suffix(".fish.bak"))
    FISH_CONFIG.write_text(FISH_CONFIG_BODY)
    missing = [t for t in ("starship", "eza") if not shutil.which(t)]
    if missing and "repo" in ctx.shared:
        pkgs = [t for t in missing if t in ctx.shared["repo"]]
        if pkgs:
            ctx.run(["pacman", "-S", "--needed", "--noconfirm", *pkgs], sudo=True)
    if "fish" not in os.environ.get("SHELL", ""):
        return OK, "Ready: type fish to use it (your default shell is unchanged)"
    return OK, "config.fish written (old one saved as config.fish.bak)"


def _gtk_recent_done():
    try:
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.privacy", "remember-recent-files"],
                             capture_output=True, text=True, timeout=5).stdout
        return "false" in out
    except Exception:
        return False


def _gtk_recent(ctx):
    if _gtk_recent_done():
        return SKIPPED, "Already off"
    # Bare installs lack the list of GTK settings, or the place they're saved.
    missing = [p for p in ("gsettings-desktop-schemas", "dconf") if p not in system.installed_packages()]
    if missing:
        ctx.run(["pacman", "-S", "--needed", "--noconfirm", *missing], sudo=True)
    code, _ = ctx.run(["gsettings", "set", "org.gnome.desktop.privacy", "remember-recent-files", "false"])
    return (OK, "GTK recent files off") if code == 0 else (FAILED, "gsettings failed")


def _perf_done():
    if not shutil.which("powerprofilesctl"):
        return False
    try:
        out = subprocess.run(["powerprofilesctl", "get"], capture_output=True, text=True, timeout=5).stdout
        return out.strip() == "performance"
    except Exception:
        return False


def _perf(ctx):
    if not shutil.which("powerprofilesctl"):
        return SKIPPED, "power-profiles-daemon not installed"
    if _perf_done():
        return SKIPPED, "Already in performance mode"
    code, _ = ctx.run(["powerprofilesctl", "set", "performance"])
    return (OK, "Performance profile active") if code == 0 else (FAILED, "Could not switch profile")


def _lan_subnet():
    """The real LAN subnet (CIDR) of the default route's interface."""
    try:
        route = subprocess.run(["ip", "-4", "route", "show", "default"], capture_output=True, text=True, timeout=5).stdout.split()
        dev = route[route.index("dev") + 1]
        addrs = subprocess.run(["ip", "-4", "route", "show", "dev", dev, "scope", "link"],
                               capture_output=True, text=True, timeout=5).stdout.split()
        for tok in addrs:
            if "/" in tok:
                return tok
    except Exception:
        pass
    return None


def _ufw_done():
    if firewall.kind() is None:
        return False
    cmd = ["ufw", "status"] if firewall.kind() == "ufw" else ["firewall-cmd", "--list-all"]
    try:
        out = subprocess.run(["sudo", "-n", *cmd], capture_output=True, text=True, timeout=5).stdout
        return "53317" in out
    except Exception:
        return False


def _ufw(ctx):
    if firewall.kind() is None:
        return SKIPPED, "No firewall installed, nothing to open"
    subnet = _lan_subnet()
    if not subnet:
        return FAILED, "Could not detect your local network"
    _, status = ctx.run(["ufw", "status"] if firewall.kind() == "ufw" else ["firewall-cmd", "--list-all"], sudo=True)
    if "53317" in status:
        return SKIPPED, "Rules already present"
    if not firewall.allow_from_subnet(ctx, subnet, "53317"):
        return FAILED, "Could not add firewall rule"
    return OK, f"LocalSend allowed from {subnet}"


# ── optional: "This PC" drive page for Dolphin ──

THISPC_DIR = Path(__file__).resolve().parent.parent / "extras" / "dolphin_thispc"
THISPC_SCRIPT = THISPC_DIR / "thispc.sh"
THISPC_PREVIEW = Path(__file__).resolve().parent.parent / "resources" / "previews" / "dolphin-thispc.png"


def _thispc_done():
    try:
        return subprocess.run(["bash", str(THISPC_SCRIPT), "check"], capture_output=True, timeout=30).returncode == 0
    except Exception:
        return False


def _thispc(ctx):
    if not Path("/usr/bin/dolphin").exists():
        return SKIPPED, "Dolphin is not installed"
    if _thispc_done():
        return SKIPPED, "Already installed for this Dolphin version"
    # Only the build tools that are missing (asks for your password once).
    tools = {"git": "git", "cmake": "cmake", "ninja": "ninja", "c++": "base-devel"}
    pkgs = sorted({pkg for tool, pkg in tools.items() if not shutil.which(tool)})
    if not Path("/usr/share/ECM/cmake/ECMConfig.cmake").exists():
        pkgs.append("extra-cmake-modules")
    if pkgs and shutil.which("pacman"):
        code, _ = ctx.run(["pacman", "-S", "--needed", "--noconfirm", *pkgs], sudo=True)
        if code != 0:
            return FAILED, "Could not install the build tools: " + ", ".join(pkgs)
    code, out = ctx.run(["bash", str(THISPC_SCRIPT), "install"])
    if code == 0:
        return OK, "Installed: reopen Dolphin or press Super+E"
    errors = [line[len("ERROR: "):] for line in out.splitlines() if line.startswith("ERROR: ")]
    return FAILED, (errors[-1] if errors else "Install failed") + " Nothing was changed."


TWEAKS: list[Tweak] = [
    Tweak("fish_config", "Fish shell setup",
          "Starship prompt, Atuin history, zoxide, TheFuck (fk) and a command timer in the right prompt.",
          "A fast, informative shell. Each tool loads only if installed, and CachyOS's own fish defaults are kept.",
          "utilities-terminal-symbolic", _fish_done, _fish),
    Tweak("aliases", "Handy fish aliases",
          "weather, a nicer ls (eza), system_update / aur_update, and remove with a cleanup menu.",
          "Shortcuts for everyday chores. remove also offers to clean orphans, cache and leftover config.",
          "accessories-text-editor-symbolic", _aliases_done, _aliases),
    Tweak("gtk_recent", "GTK apps: no recent files",
          "GNOME/GTK apps stop recording recently opened files.",
          "Matches the KDE privacy setting so no app keeps a file history.",
          "document-open-recent-symbolic", _gtk_recent_done, _gtk_recent),
    Tweak("performance", "Performance power profile",
          "Switches the power profile to Performance.",
          "Best for desktops: maximum clocks, no throttling for games and builds. Skip this on laptops.",
          "power-profile-performance-symbolic", _perf_done, _perf, default=False),
    Tweak("localsend_ufw", "LocalSend firewall rule",
          "Opens port 53317 for your local network only, if a firewall (ufw or firewalld) is installed.",
          "LocalSend can't find or receive from other devices while the firewall blocks it.",
          "network-transmit-receive-symbolic", _ufw_done, _ufw),
    Tweak("dolphin_thispc", "Dolphin: This PC drive page",
          "A Windows-style \"This PC\" page in Dolphin: every drive with a usage bar, SSDs, hard drives, USB and network apart. Super+E opens it.",
          "Built for your exact Dolphin version and installed in your home folder only, never system-wide. It is tested before it "
          "switches over; if anything fails, nothing changes. Six layouts, switched with the view settings button. "
          "Undo with: ckdeps thispc uninstall",
          "drive-harddisk-symbolic", _thispc_done, _thispc, default=False, preview=str(THISPC_PREVIEW),
          available=lambda: Path("/usr/bin/dolphin").exists()),
]


def _java_for_bolt(ctx):
    if not (shutil.which("flatpak") and "com.adamcake.Bolt" in system.installed_flatpaks()):
        return SKIPPED, "Bolt not installed"
    if "jre-openjdk" in system.installed_packages():
        return SKIPPED, "Java already installed"
    code, _ = ctx.run(["pacman", "-S", "--needed", "--noconfirm", "jre-openjdk"], sudo=True)
    return (OK, "Java installed for RuneLite in Bolt") if code == 0 else (FAILED, "Java install failed")


def tweak_tasks(ids: list[str], with_bolt: bool) -> list[Task]:
    tasks = [Task(f"tweak:{t.id}", t.title, "Tweaks", t.run, subtitle=t.tldr, icon=t.icon,
                  weight=8 if t.id == "dolphin_thispc" else 0.5)
             for t in TWEAKS if t.id in ids]
    if with_bolt:
        tasks.append(Task("tweak:bolt_java", "Java for Bolt Launcher", "Tweaks", _java_for_bolt,
                          subtitle="RuneLite inside Bolt needs a Java runtime", icon="applications-games-symbolic", weight=1))
    return tasks
