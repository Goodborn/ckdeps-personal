"""Turns selected catalog settings into runnable tasks.

Three tasks, in order:
  1. install the repo packages the settings need (kitty, adwaita-fonts)
  2. unpack bundled themes / widgets / icons into the home folder
  3. resolve every setting into a plan and queue it for the next login
"""

from __future__ import annotations

import json
import os
import shutil
import tarfile
from pathlib import Path

from ..core import system
from ..core.runner import Task, OK, SKIPPED, FAILED
from . import applier
from .applier import KConfig, group_header
from .capture import ASSETS_DIR, load_captured, vkey, gkey
from .catalog import ASSETS, SETTINGS, SETTINGS_BY_ID, Setting


class Profile:
    """The catalog joined with the captured values."""

    def __init__(self):
        try:
            self.captured = load_captured()
        except FileNotFoundError:
            self.captured = {"values": {}, "groups": {}, "files": {}, "special": {}}
        self.placeholders = {
            "@HOME@": str(Path.home()),
            "@DATA@": str(applier.DATA),
            "@NAME@": system.display_name(),
        }

    # ── resolution ──
    def _sub(self, obj):
        if isinstance(obj, str):
            for k, v in self.placeholders.items():
                obj = obj.replace(k, v)
            return obj
        if isinstance(obj, list):
            return [self._sub(x) for x in obj]
        if isinstance(obj, dict):
            return {self._sub(k): self._sub(v) for k, v in obj.items()}
        return obj

    def resolve_op(self, op: dict) -> dict | None:
        op = dict(op)
        ref = op.pop("ref", False)
        kind = op["op"]
        cap = self.captured
        if kind == "set" and ref:
            v = cap["values"].get(vkey(op["file"], op["group"], op["key"]))
            if v is None:
                return None
            op["value"] = v
        elif kind == "group" and ref:
            items = cap["groups"].get(gkey(op["file"], op["group"]))
            if items is None:
                return None
            op["items"] = items
        elif kind == "write":
            if ref:
                content = cap["files"].get(op["path"])
                if content is None:
                    return None
                op["content"] = content
            else:
                op["content"] = op.pop("value")
        elif kind == "autostart":
            content = cap["files"].get("autostart:" + op["name"])
            if content is None:
                return None
            op["content"] = content
        elif kind in ("panel", "tiling", "monitor", "mimeapps"):
            block = cap["special"].get(kind)
            if block is None:
                return None
            op = dict(block)
        return self._sub(op)

    def plan_for(self, setting: Setting) -> dict:
        ops = [r for r in (self.resolve_op(o) for o in setting.ops) if r is not None]
        return {"id": setting.id, "title": setting.title, "ops": ops}

    def available(self, setting: Setting) -> bool:
        """False if this profile has no captured data for the setting."""
        return bool(self.plan_for(setting)["ops"])

    # ── state on this machine ──
    def is_applied(self, setting: Setting) -> bool | None:
        """True when every key/file of the setting already matches, False if
        something differs, None when it can't be checked cheaply (panel,
        tiling, monitor, default apps)."""
        checked = 0
        cache: dict[str, KConfig] = {}

        def effective(file, group, key):
            # KDE reads ~/.config/<file> first, then the global theme's
            # defaults in ~/.config/kdedefaults/<file>
            for name in (file, "kdedefaults/" + file):
                kc = cache.setdefault(name, KConfig(applier.rc(name)))
                v = kc.get(group, key)
                if v is not None:
                    return v
            return None

        for op in self.plan_for(setting)["ops"]:
            if op["op"] == "set":
                if effective(op["file"], op["group"], op["key"]) != op["value"]:
                    return False
                checked += 1
            elif op["op"] == "group":
                kc = cache.setdefault(op["file"], KConfig(applier.rc(op["file"])))
                if kc.group_items(op["group"]) != op["items"]:
                    return False
                checked += 1
            elif op["op"] == "write":
                path = applier.expand(op["path"])
                try:
                    if path.read_text(encoding="utf-8", errors="surrogateescape") != op["content"]:
                        return False
                except OSError:
                    return False
                checked += 1
            elif op["op"] in ("panel", "tiling", "monitor", "mimeapps", "autostart"):
                return None
        for name in setting.assets:
            a = ASSETS[name]
            dest = applier.expand(a.dest) / a.member
            if not dest.exists():
                return False
        return True if checked else None


def selected_settings(ids) -> list[Setting]:
    return [SETTINGS_BY_ID[i] for i in ids if i in SETTINGS_BY_ID]


# ── tasks ────────────────────────────────────────────────────────────

def _safe_extract(archive: Path, dest: Path):
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:xz") as tar:
        try:
            tar.extractall(dest, filter="data")
        except TypeError:  # Python < 3.12
            for m in tar.getmembers():
                target = (dest / m.name).resolve()
                if not str(target).startswith(str(dest.resolve())):
                    raise ValueError(f"unsafe path in {archive.name}: {m.name}")
            tar.extractall(dest)


def package_task(settings: list[Setting]) -> Task | None:
    pkgs = sorted({p for s in settings for p in s.packages})
    if not pkgs:
        return None

    def run(ctx):
        have = system.installed_packages()
        missing = [p for p in pkgs if p not in have]
        if not missing:
            return SKIPPED, "Already installed: " + ", ".join(pkgs)
        code, _ = ctx.run(["pacman", "-S", "--needed", "--noconfirm", *missing], sudo=True)
        return (OK, "Installed " + ", ".join(missing)) if code == 0 else (FAILED, "pacman failed — see log")

    return Task("kde:packages", "Packages for the KDE look", "Goodborn KDE",
                run, subtitle=", ".join(pkgs), icon="package-x-generic-symbolic", weight=1.5)


def assets_task(settings: list[Setting]) -> Task | None:
    names = []
    for s in settings:
        for a in s.assets:
            if a not in names:
                names.append(a)
    if not names:
        return None

    def run(ctx):
        done = []
        for name in names:
            a = ASSETS[name]
            archive = ASSETS_DIR / f"{name}.tar.xz"
            if not archive.exists():
                ctx.say(f"missing bundled asset {archive.name}")
                return FAILED, f"Bundled file {archive.name} is missing"
            dest = applier.expand(a.dest)
            target = dest / a.member
            # replace an old copy cleanly so removed files don't linger
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            _safe_extract(archive, dest)
            ctx.say(f"unpacked {name} → {dest}")
            done.append(name)
        return OK, f"{len(done)} themes, widgets and icons unpacked"

    return Task("kde:assets", "Themes, widgets and icons", "Goodborn KDE", run,
                subtitle="Layan, Space, Reversal, Flat Remix, Andromeda, Panel Colorizer",
                icon="preferences-desktop-theme-symbolic", weight=1.0)


def queue_task(settings: list[Setting], profile: Profile) -> Task:
    def run(ctx):
        plan = {"version": 1, "settings": [profile.plan_for(s) for s in settings]}
        plan["settings"] = [p for p in plan["settings"] if p["ops"]]
        session_steps = [argv for s in settings for argv in s.session]
        applier.STATE_DIR.mkdir(parents=True, exist_ok=True)
        applier.atomic_write(applier.PLAN, json.dumps(plan, indent=1, ensure_ascii=False))
        applier.atomic_write(applier.SESSION_PLAN, json.dumps(session_steps))
        applier.UNDO_PLAN.unlink(missing_ok=True)
        applier.install_hooks()
        ctx.shared["kde_queued"] = len(plan["settings"])
        ctx.say(f"queued {len(plan['settings'])} settings in {applier.PLAN}")
        return OK, f"{len(plan['settings'])} settings apply at your next login"

    return Task("kde:queue", "Queue settings for next login", "Goodborn KDE", run,
                subtitle="Applied before Plasma starts, so nothing overwrites them",
                icon="system-log-out-symbolic", weight=0.3)


def kde_tasks(ids, profile: Profile | None = None) -> list[Task]:
    settings = selected_settings(ids)
    if not settings:
        return []
    profile = profile or Profile()
    tasks = [package_task(settings), assets_task(settings), queue_task(settings, profile)]
    return [t for t in tasks if t]
