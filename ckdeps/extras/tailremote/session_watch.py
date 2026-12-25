#!/usr/bin/env python3
"""Starts TailRemote on desktops that don't tell systemd they are running.

KDE, GNOME, niri-session and uwsm start graphical-session.target, and
TailRemote's own service hooks into that. Hyprland, Sway, river and friends
started by hand or from a login manager usually don't. A systemd path unit runs
this when a Wayland socket appears: if no graphical session shows up, it finds
the desktop's variables, starts TailRemote, and stops it when the desktop ends.
Installed by CKDEPS. No compositor config file is touched.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

RUN = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
ENV_FILE = RUN / "ckdeps-tailremote.env"
UNIT = "tailremote-host.service"
WANTED = ("WAYLAND_DISPLAY", "XDG_CURRENT_DESKTOP", "HYPRLAND_INSTANCE_SIGNATURE",
          "SWAYSOCK", "NIRI_SOCKET", "DISPLAY")
GRACE = float(os.environ.get("CKDEPS_SESSION_GRACE", "12"))


def ctl(*args) -> int:
    return subprocess.run(["systemctl", "--user", *args], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode


def sockets() -> list[Path]:
    return sorted(p for p in RUN.glob("wayland-*") if p.is_socket())


def from_programs(display: str) -> dict:
    """Variables of a program that is running on this display."""
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            raw = (proc / "environ").read_bytes()
        except OSError:
            continue
        env = dict(kv.split("=", 1) for kv in raw.decode(errors="replace").split("\0") if "=" in kv)
        if env.get("WAYLAND_DISPLAY") == display and env.get("XDG_CURRENT_DESKTOP"):
            return {k: env[k] for k in WANTED if env.get(k)}
    return {}


def from_files(display: str) -> dict:
    """Same, from the files Hyprland and Sway leave in the runtime folder."""
    env = {"WAYLAND_DISPLAY": display}
    for lock in RUN.glob("hypr/*/hyprland.lock"):
        try:
            if display in lock.read_text().split():
                return env | {"HYPRLAND_INSTANCE_SIGNATURE": lock.parent.name, "XDG_CURRENT_DESKTOP": "Hyprland"}
        except OSError:
            pass
    for sock in RUN.glob("sway-ipc.*.sock"):
        return env | {"SWAYSOCK": str(sock), "XDG_CURRENT_DESKTOP": "sway"}
    return env


def main() -> int:
    deadline = time.monotonic() + GRACE
    while time.monotonic() < deadline:
        if ctl("is-active", "--quiet", "graphical-session.target") == 0:
            break
        time.sleep(1)
    socks = sockets()
    if not socks:
        return 0
    ours = ctl("is-active", "--quiet", "graphical-session.target") != 0
    if ours:
        display = socks[0].name
        env = from_programs(display) or from_files(display)
        env["XDG_SESSION_TYPE"] = "wayland"
        ENV_FILE.write_text("".join(f'{k}="{v}"\n' for k, v in env.items()))
        print("starting TailRemote on", env.get("XDG_CURRENT_DESKTOP", "unknown desktop"), display, flush=True)
        ctl("restart", UNIT)
    # Stay until this desktop is gone, so stopping TailRemote by hand sticks.
    while socks[0].is_socket():
        time.sleep(5)
    if ours:
        ENV_FILE.unlink(missing_ok=True)
        ctl("stop", UNIT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
