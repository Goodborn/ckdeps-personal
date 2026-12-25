"""TailRemote: see and control this PC from any browser, over Tailscale.

Works for any user on any Wayland desktop. Everything is decided from the
machine: the desktop, the graphics card, the firewall. The link key is made
fresh on each PC and only ever stored in the user's own settings file.

    ckdeps tailremote           sign in to Tailscale if needed, then show the link
    ckdeps tailremote status    what is and isn't ready
"""

from __future__ import annotations

import getpass
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import firewall, system
from .runner import OK, SKIPPED, FAILED

RELEASES = "https://github.com/LewisOrton/tailremote/releases/latest/download/"
PACKAGE = "tailremote-x86_64.pkg.tar.zst"
UNIT = "tailremote-host.service"
WATCH = "ckdeps-tailremote-session"
PORT = 7444                       # TailRemote's own default for its private link
PORTS = {"tcp": "7443-7444", "udp": "1024-65535"}   # page, and WebRTC picture/sound

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
SETTINGS = CONFIG / "tailremote" / "settings.json"
UNITS = CONFIG / "systemd" / "user"
DROPIN = UNITS / f"{UNIT}.d" / "ckdeps.conf"
SCRIPTS = DATA / "ckdeps" / "tailremote"
SOURCE = Path(__file__).resolve().parent.parent / "extras" / "tailremote"


# ── facts ────────────────────────────────────────────────────────────

def _out(*argv, timeout=10) -> str:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _user(*args) -> str:
    return _out("systemctl", "--user", *args)


def installed(packages: set[str] | None = None) -> bool:
    have = system.installed_packages() if packages is None else packages
    return "tailremote" in have or "tailremote-bin" in have


def is_ready(state: dict | None = None) -> bool:
    """Installed and set to start by itself (signing in is a separate step)."""
    return (installed(state["installed"] if state else None)
            and _user("is-enabled", UNIT) == "enabled"
            and _out("systemctl", "is-enabled", "tailscaled.service") == "enabled")


def tailscale_state() -> dict:
    try:
        return json.loads(_out("tailscale", "status", "--json") or "{}")
    except ValueError:
        return {}


def signed_in() -> bool:
    return tailscale_state().get("BackendState") == "Running"


def needed_packages() -> list[str]:
    pkgs = ["tailscale", "pipewire", "wireplumber", "wl-clipboard", "libei", "x264", "libva",
            "cairo", "pango", "libnotify", "xdg-utils", "curl", "openssl"]
    desktop = system.desktop().upper()
    if system.offer_kde_settings():         # also when set up from a text console
        pkgs += ["xdg-desktop-portal", "xdg-desktop-portal-kde"]
    elif "GNOME" in desktop:
        pkgs += ["xdg-desktop-portal", "xdg-desktop-portal-gnome"]
    # Hyprland, Sway, Niri and other wlroots-style desktops are captured directly.
    vendors = set()
    for f in Path("/sys/class/drm").glob("card*/device/vendor"):
        try:
            vendors.add(f.read_text().strip())
        except OSError:
            pass
    if "0x8086" in vendors:
        pkgs.append("intel-media-driver")   # AMD's comes with mesa, NVIDIA's with its driver
    return pkgs


def _settings() -> dict:
    try:
        doc = json.loads(SETTINGS.read_text())
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def _own_start_command() -> bool:
    """True if the user already wrote their own way of starting TailRemote."""
    files = [UNITS / UNIT, *(UNITS / f"{UNIT}.d").glob("*.conf")]
    return any(f != DROPIN and f.is_file() and re.search(r"^ExecStart=.", f.read_text(errors="replace"), re.M)
               for f in files)


def link() -> str | None:
    """The address to open on another device, or None if it isn't up yet."""
    if _own_start_command():
        return None
    direct = _settings().get("directNetwork") or {}
    ips = [ip for ip in (tailscale_state().get("TailscaleIPs") or []) if ":" not in ip]
    if not (direct.get("enabled") and direct.get("token") and ips):
        return None
    return f"http://{ips[0]}:{direct.get('port') or PORT}/?token={direct['token']}"


# ── install ──────────────────────────────────────────────────────────

def _download(ctx) -> str | None:
    """TailRemote's own Arch package, checked against its published checksum."""
    tmp = tempfile.mkdtemp(prefix="ckdeps-tailremote-")
    try:
        for name in (PACKAGE, PACKAGE + ".sha256"):
            code, _ = ctx.run(["curl", "-fsSL", "--retry", "3", "--proto", "=https", "-o", f"{tmp}/{name}", RELEASES + name])
            if code != 0:
                return "Could not download TailRemote"
        import hashlib
        want = Path(tmp, PACKAGE + ".sha256").read_text().split()
        got = hashlib.sha256(Path(tmp, PACKAGE).read_bytes()).hexdigest()
        if not want or want[0].lower() != got:
            return "The TailRemote download is damaged (checksum mismatch), so it was not installed"
        code, _ = ctx.run(["pacman", "-U", "--needed", "--noconfirm", f"{tmp}/{PACKAGE}"], sudo=True)
        return None if code == 0 else "Could not install TailRemote (see log)"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _write(path: Path, text: str, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(path, mode)


def _configure(ctx) -> None:
    doc = _settings()
    direct = doc.get("directNetwork") if isinstance(doc.get("directNetwork"), dict) else {}
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(SETTINGS.parent, 0o700)
    doc["directNetwork"] = {"enabled": True, "port": direct.get("port") or PORT,
                            "token": direct.get("token") or secrets.token_hex(12)}
    doc.setdefault("shareTab", "direct")
    _write(SETTINGS, json.dumps(doc), 0o600)

    SCRIPTS.mkdir(parents=True, exist_ok=True)
    for f in ("start.sh", "session_watch.py"):
        shutil.copyfile(SOURCE / f, SCRIPTS / f)
        os.chmod(SCRIPTS / f, 0o755)
    start = str(SCRIPTS / "start.sh").replace("%", "%%")
    _write(DROPIN, "# Written by CKDEPS\n[Service]\n"
                   "EnvironmentFile=-%t/ckdeps-tailremote.env\n"
                   f'ExecStart=\nExecStart="{start}"\n')


def _start_with_desktop(ctx) -> None:
    """Desktops that never start graphical-session.target get the watcher."""
    if _user("is-active", "graphical-session.target") == "active":
        return
    watcher = str(SCRIPTS / "session_watch.py").replace("%", "%%")
    _write(UNITS / f"{WATCH}.service",
           "# Written by CKDEPS\n[Unit]\nDescription=Start TailRemote with the desktop\n\n"
           f'[Service]\nExecStart=/usr/bin/python3 "{watcher}"\n')
    _write(UNITS / f"{WATCH}.path",
           "# Written by CKDEPS\n[Unit]\nDescription=Wait for a Wayland desktop (TailRemote)\n\n"
           "[Path]\nPathExistsGlob=%t/wayland-[0-9]\n\n[Install]\nWantedBy=default.target\n")
    ctx.run(["systemctl", "--user", "daemon-reload"])
    ctx.run(["systemctl", "--user", "enable", "--now", f"{WATCH}.path"])


def install(ctx) -> tuple[str, str]:
    if is_ready():
        return SKIPPED, "Already set up"
    if platform.machine() != "x86_64" and not installed():
        return SKIPPED, "TailRemote has no Arch package for this processor"

    have = system.installed_packages()
    missing = [p for p in needed_packages() if p not in have]
    if missing:
        code, _ = ctx.run(["pacman", "-S", "--needed", "--noconfirm", *missing], sudo=True)
        if code != 0:
            return FAILED, "Could not install what TailRemote needs (see log)"
    if not installed():
        problem = _download(ctx)
        if problem:
            return FAILED, problem

    if ctx.run(["systemctl", "enable", "tailscaled.service"], sudo=True)[0] != 0:
        return FAILED, "Installed, but the Tailscale service could not be switched on (see log)"
    # An update that replaced the running kernel took its drivers along, and
    # Tailscale's network can't start without them until the PC restarts.
    started = ctx.run(["systemctl", "start", "tailscaled.service"], sudo=True)[0] == 0
    reboot = not started and not Path("/usr/lib/modules", platform.release()).is_dir()
    if not started and not reboot:
        return FAILED, "Installed, but the Tailscale service did not start (see log)"
    # Lets this user sign in and share without root.
    ctx.run(["tailscale", "set", f"--operator={getpass.getuser()}"], sudo=True)

    notes = []
    if firewall.kind():
        if not firewall.allow_on_interface(ctx, "tailscale0", PORTS, "TailRemote"):
            return FAILED, "Installed, but the firewall rule could not be added (see log)"
    if not firewall.active(ctx):
        notes.append("no firewall is on, so your home network can reach the page too (it still needs the secret link)")

    if not _own_start_command():
        _configure(ctx)
    if ctx.run(["systemctl", "--user", "daemon-reload"])[0] != 0:
        return FAILED, "Installed, but it can't be set to start by itself: log in to your desktop and run this again"
    if ctx.run(["systemctl", "--user", "enable", UNIT])[0] != 0:
        return FAILED, "Installed, but it could not be set to start by itself (see log)"
    _start_with_desktop(ctx)
    if _user("is-active", "graphical-session.target") == "active":
        ctx.run(["systemctl", "--user", "restart", UNIT])

    if reboot:
        done = "Installed: restart the PC (the system update needs it), then run: ckdeps tailremote"
    else:
        ctx.shared["tailremote"] = True
        done = "Installed" if signed_in() else "Installed: sign in to Tailscale to finish (ckdeps tailremote)"
    return OK, "; ".join([done, *notes])


# ── last step: sign in and show the link ─────────────────────────────

def _answers() -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{_settings()['directNetwork']['port']}/", timeout=2).close()
        return True
    except urllib.error.HTTPError:
        return True          # it's up, and refusing visitors without the key
    except (OSError, KeyError, TypeError):
        return False


def finish(say=lambda s: print(s, flush=True), open_browser=True) -> str | None:
    """Sign in to Tailscale if needed. Returns the link, or None on failure."""
    if not shutil.which("tailscale") or not installed():
        say("TailRemote isn't installed yet. Pick it in CKDEPS first.")
        return None
    if not signed_in():
        say("Opening Tailscale's sign-in page…")
        if (json.loads(_out("tailscale", "debug", "prefs") or "{}").get("OperatorUser") != getpass.getuser()
                and sys.stdin.isatty()):
            subprocess.run(["sudo", "systemctl", "start", "tailscaled.service"])
            subprocess.run(["sudo", "tailscale", "set", f"--operator={getpass.getuser()}"])
        # Without --operator, "up" forgets this user may sign in and refuses itself.
        proc = subprocess.Popen(["tailscale", "up", f"--operator={getpass.getuser()}"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in proc.stdout:
            url = re.search(r"https://\S+", line)
            if url:
                say(f"Sign in here: {url.group()}")
                if open_browser and shutil.which("xdg-open"):
                    subprocess.Popen(["xdg-open", url.group()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif line.strip():
                say(line.strip())
        if proc.wait() != 0 or not signed_in():
            say("Tailscale sign-in did not finish. Run this again to retry.")
            return None
    if _own_start_command():
        say("You start TailRemote with your own command, so its link is the one you already use.")
        return None
    _user("restart", UNIT)
    for _ in range(20):
        if _answers():
            address = link()
            if address:
                return address
        time.sleep(0.5)
    say("TailRemote isn't answering yet. Check: journalctl --user -u tailremote-host -n 30")
    return None


def status(say=print) -> bool:
    rows = [("TailRemote installed", installed()),
            ("Tailscale signed in", signed_in()),
            ("Starts with your desktop", _user("is-enabled", UNIT) == "enabled"),
            ("Running now", _user("is-active", UNIT) == "active")]
    for name, good in rows:
        say(f"  {'✓' if good else '✗'} {name}")
    return all(g for _, g in rows)


def main(argv: list[str]) -> int:
    if argv[:1] == ["status"]:
        return 0 if status() else 1
    if argv:
        print(__doc__)
        return 2
    address = finish()
    if not address:
        return 1
    print("\nOpen this on your phone or another PC that is signed in to the same Tailscale account:")
    print(f"\n  {address}\n")
    print("Keep it private: anyone in your Tailscale network with this link can control this PC.")
    print("The first time you connect, your desktop may ask you to allow it. Do that once, sitting at the PC.")
    return 0
