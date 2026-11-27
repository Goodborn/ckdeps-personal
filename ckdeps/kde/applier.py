#!/usr/bin/env python3
"""Goodborn KDE settings applier — standalone, standard library only.

This file is copied to ~/.local/share/ckdeps/kde/applier.py when settings
are queued, so it keeps working even if the ckdeps checkout is deleted.

Why "at next login"?  KWin, plasmashell and kglobalaccel keep their config
in memory and write it back to disk whenever something changes, so editing
their files while Plasma runs gets silently overwritten.  Instead a one-shot
script in ~/.config/plasma-workspace/env/ (sourced by startplasma *before*
KWin and plasmashell start) runs `applier.py presession`, which edits the
files while nothing is holding them.  Afterwards a one-shot autostart entry
runs `applier.py session` for the few things that need a live session
(GNOME/GTK gsettings, a "done" notification).

Every file is backed up before it is touched; `applier.py undo` queues the
backup to be restored the same safe way.

Usage:
    applier.py presession   # apply the queued plan (called from env script)
    applier.py session      # finish steps that need a running session
    applier.py undo         # queue restoring the files from the last apply
    applier.py status       # print what is queued
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")
DATA = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local" / "share")
STATE_DIR = DATA / "ckdeps" / "kde"
PLAN = STATE_DIR / "plan.json"
SESSION_PLAN = STATE_DIR / "session-plan.json"
UNDO_PLAN = STATE_DIR / "undo.json"
BACKUPS = STATE_DIR / "backups"
LOG = STATE_DIR / "apply.log"
ENV_SCRIPT = CONFIG / "plasma-workspace" / "env" / "ckdeps-kde-apply.sh"
AUTOSTART = CONFIG / "autostart" / "ckdeps-kde-finish.desktop"


# ════════════════════════════════════════════════════════════════════
#  KConfig-format file editor
# ════════════════════════════════════════════════════════════════════
#
# KDE rc files look like INI but have their own rules: nested group
# headers ([a][b][c]), keys with spaces, values stored *already escaped*
# (e.g. "Alt+\\\\" on disk means the key "Alt+\").  We never unescape:
# values are copied byte-for-byte from the captured profile, which is the
# only way to be sure nothing is mangled.

def group_header(group) -> str:
    if isinstance(group, str):
        group = [group]
    return "".join(f"[{g}]" for g in group)


class KConfig:
    """Minimal, order-preserving, lossless KConfig editor."""

    def __init__(self, path: Path):
        self.path = Path(path)
        # list of [header or None, [lines]]; header None = top-level keys
        self.groups: list[list] = [[None, []]]
        if self.path.exists():
            text = self.path.read_text(encoding="utf-8", errors="surrogateescape")
            cur = self.groups[0]
            for line in text.splitlines():
                s = line.strip()
                if s.startswith("[") and s.endswith("]") and "=" not in s.split("]")[0]:
                    cur = [s, []]
                    self.groups.append(cur)
                else:
                    cur[1].append(line)

    # ── lookups ──
    def _find(self, header):
        for g in self.groups:
            if g[0] == header:
                return g
        return None

    @staticmethod
    def _key_of(line: str):
        if "=" not in line or line.lstrip().startswith("#"):
            return None
        return line.split("=", 1)[0].strip()

    def get(self, group, key):
        g = self._find(group_header(group))
        if not g:
            return None
        for line in g[1]:
            if self._key_of(line) == key:
                return line.split("=", 1)[1]
        return None

    def group_items(self, group) -> dict:
        g = self._find(group_header(group))
        out = {}
        if g:
            for line in g[1]:
                k = self._key_of(line)
                if k is not None:
                    out[k] = line.split("=", 1)[1]
        return out

    def headers(self):
        return [g[0] for g in self.groups if g[0]]

    # ── edits ──
    def set(self, group, key, value):
        header = group_header(group)
        g = self._find(header)
        if g is None:
            g = [header, []]
            self.groups.append(g)
        for i, line in enumerate(g[1]):
            if self._key_of(line) == key:
                g[1][i] = f"{key}={value}"
                return
        # insert after the last non-blank line of the group
        idx = len(g[1])
        while idx > 0 and not g[1][idx - 1].strip():
            idx -= 1
        g[1].insert(idx, f"{key}={value}")

    def delete(self, group, key):
        g = self._find(group_header(group))
        if g:
            g[1] = [l for l in g[1] if self._key_of(l) != key]

    def delete_group(self, group, with_subgroups=False):
        header = group_header(group)
        self.groups = [
            g for g in self.groups
            if not (g[0] == header or (with_subgroups and g[0] and g[0].startswith(header + "[")))
        ]

    def replace_group(self, group, items: dict):
        self.delete_group(group)
        for k, v in items.items():
            self.set(group, k, v)

    def render(self) -> str:
        out = []
        for header, lines in self.groups:
            # drop trailing blanks inside a group, we add exactly one
            while lines and not lines[-1].strip():
                lines.pop()
            if header is None:
                if lines:
                    out.extend(lines)
                    out.append("")
                continue
            out.append(header)
            out.extend(lines)
            out.append("")
        return "\n".join(out).rstrip("\n") + "\n"

    def save(self):
        atomic_write(self.path, self.render())


def atomic_write(path: Path, content, mode: int | None = None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode is None:
        mode = (path.stat().st_mode & 0o777) if path.exists() else 0o644
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content.encode("utf-8", "surrogateescape") if isinstance(content, str) else content)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ════════════════════════════════════════════════════════════════════
#  Paths, logging, backups
# ════════════════════════════════════════════════════════════════════

def expand(p: str) -> Path:
    """'~/.config/x' or 'config:x' / 'data:x' → absolute path."""
    if p.startswith("config:"):
        return CONFIG / p[7:]
    if p.startswith("data:"):
        return DATA / p[5:]
    return Path(os.path.expanduser(p))


def rc(name: str) -> Path:
    """An rc file name ('kwinrc', 'kdedefaults/kwinrc') → path in config."""
    return CONFIG / name


def log(msg: str):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}\n")


class Backup:
    """Copies each file once before its first modification in this run."""

    def __init__(self):
        self.dir = BACKUPS / time.strftime("%Y%m%d-%H%M%S")
        self.seen: set[Path] = set()
        self.manifest: list[dict] = []

    def touch(self, path: Path):
        path = Path(path)
        if path in self.seen:
            return
        self.seen.add(path)
        rel = str(path.relative_to(HOME)) if path.is_relative_to(HOME) else str(path).lstrip("/")
        entry = {"path": str(path), "existed": path.exists() or path.is_symlink()}
        if path.is_symlink():
            entry["symlink"] = os.readlink(path)
        elif path.is_file():
            dest = self.dir / "files" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
            entry["copy"] = str(dest)
        self.manifest.append(entry)

    def finish(self):
        if not self.manifest:
            return
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "manifest.json").write_text(json.dumps(self.manifest, indent=1))
        # keep the 5 most recent backups
        all_b = sorted(p for p in BACKUPS.iterdir() if p.is_dir())
        for old in all_b[:-5]:
            shutil.rmtree(old, ignore_errors=True)


# ════════════════════════════════════════════════════════════════════
#  Runtime values (only knowable on the target machine)
# ════════════════════════════════════════════════════════════════════

def output_uuids() -> list[str]:
    """UUIDs KWin gave this machine's monitors (needed by tiling config)."""
    path = CONFIG / "kwinoutputconfig.json"
    try:
        data = json.loads(path.read_text())
        for section in data:
            if section.get("name") == "outputs":
                return [o["uuid"] for o in section.get("data", []) if o.get("uuid")]
    except Exception:
        pass
    return []


# ════════════════════════════════════════════════════════════════════
#  Operations
# ════════════════════════════════════════════════════════════════════

class Applier:
    def __init__(self, backup: Backup):
        self.backup = backup
        self.files: dict[Path, KConfig] = {}
        self.errors: list[str] = []

    def cfg(self, name: str) -> KConfig:
        path = rc(name)
        if path not in self.files:
            self.backup.touch(path)
            self.files[path] = KConfig(path)
        return self.files[path]

    def flush(self):
        for kc in self.files.values():
            kc.save()
        self.files.clear()

    # each op is a dict with "op" and arguments
    def run(self, op: dict):
        kind = op["op"]
        fn = getattr(self, "op_" + kind, None)
        if fn is None:
            raise ValueError(f"unknown op {kind}")
        fn(op)

    def op_set(self, op):
        self.cfg(op["file"]).set(op["group"], op["key"], op["value"])

    def op_del(self, op):
        self.cfg(op["file"]).delete(op["group"], op["key"])

    def op_group(self, op):
        """Replace a whole group with exactly these keys."""
        self.cfg(op["file"]).replace_group(op["group"], op["items"])

    def op_delgroup(self, op):
        self.cfg(op["file"]).delete_group(op["group"], op.get("subgroups", False))

    def op_write(self, op):
        path = expand(op["path"])
        if path in self.files:
            del self.files[path]
        self.backup.touch(path)
        if path.is_symlink():
            path.unlink()
        atomic_write(path, op["content"], int(op.get("mode", "644"), 8))

    def op_symlink(self, op):
        path = expand(op["path"])
        self.backup.touch(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink() or path.exists():
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
        os.symlink(os.path.expanduser(op["target"]), path)

    def op_tiling(self, op):
        """Custom tile layout for every desktop × every monitor."""
        kc = self.cfg("kwinrc")
        outs = [""] + output_uuids()
        for desk in op["desktops"]:
            # drop stale per-output layouts for this desktop first
            for h in list(kc.headers()):
                if h.startswith(f"[Tiling][{desk}]"):
                    kc.groups = [g for g in kc.groups if g[0] != h]
            for out in outs:
                grp = ["Tiling", desk, out]
                kc.set(grp, "padding", op["padding"])
                kc.set(grp, "tiles", op["tiles"])

    def op_monitor(self, op):
        """Apply saved monitor settings only to a monitor of the same model
        (manufacturer + product code from its EDID)."""
        path = CONFIG / "kwinoutputconfig.json"
        try:
            data = json.loads(path.read_text())
        except Exception:
            log("monitor: no kwinoutputconfig.json yet, skipped")
            return
        changed = False
        for section in data:
            if section.get("name") != "outputs":
                continue
            for out in section.get("data", []):
                ident = (out.get("edidIdentifier") or "").split()
                if ident[:2] == list(op["model"]):
                    out.update(op["fields"])
                    changed = True
        if changed:
            self.backup.touch(path)
            atomic_write(path, json.dumps(data, indent=4) + "\n")
            log(f"monitor: applied to {' '.join(op['model'])}")
        else:
            log("monitor: no matching monitor connected, skipped")

    def op_mimeapps(self, op):
        kc = self.cfg("mimeapps.list")
        for mime, desktop in op["defaults"].items():
            kc.set("Default Applications", mime, desktop)
            added = kc.get("Added Associations", mime) or ""
            items = [x for x in added.split(";") if x]
            if desktop not in items:
                items.insert(0, desktop)
                kc.set("Added Associations", mime, ";".join(items) + ";")

    def op_panel(self, op):
        """Swap the existing panels for the saved one, keep desktops (and
        their wallpapers) untouched.  Containment/applet ids are renumbered
        if they would collide with ids already in use."""
        name = "plasma-org.kde.plasma.desktop-appletsrc"
        kc = self.cfg(name)
        shellrc = self.cfg("plasmashellrc")

        def cid(header):
            # "[Containments][12][Applets][3]" -> "12"
            return header.split("][")[1].rstrip("]") if header.startswith("[Containments][") else None

        # 1. find existing panel containments and remove them
        panels = set()
        for h in kc.headers():
            parts = h.strip("[]").split("][")
            if len(parts) == 2 and parts[0] == "Containments":
                if kc.group_items(["Containments", parts[1]]).get("plugin") == "org.kde.panel":
                    panels.add(parts[1])
        for p in panels:
            kc.delete_group(["Containments", p], with_subgroups=True)
            shellrc.delete_group(["PlasmaViews", f"Panel {p}"], with_subgroups=True)

        # 2. collect ids still in use so we can avoid collisions
        used = set()
        for h in kc.headers():
            for part in h.strip("[]").split("]["):
                if part.isdigit():
                    used.add(int(part))

        groups = op["groups"]  # list of [header_parts, items]
        ids = set()
        for parts, _ in groups:
            for i, part in enumerate(parts):
                if part.isdigit() and i > 0 and parts[i - 1] in ("Containments", "Applets"):
                    ids.add(int(part))
        offset = 0
        if ids & used:
            offset = (max(used | ids) // 100 + 1) * 100
        remap = {i: i + offset for i in ids}

        def fix(parts):
            out = list(parts)
            for i, part in enumerate(out):
                if part.isdigit() and i > 0 and out[i - 1] in ("Containments", "Applets"):
                    out[i] = str(remap[int(part)])
            return out

        def desktop_exists(name):
            dirs = [DATA] + [Path(d) for d in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if d]
            return any((d / "applications" / name).exists() for d in dirs)

        def fix_value(key, value):
            if key == "launchers":
                # keep pinned apps as-is, but drop ones this distro doesn't have
                # (e.g. CachyOS's package installer on plain Arch)
                keep = [x for x in value.split(",") if not x.startswith("applications:")
                        or desktop_exists(x.split(":", 1)[1])]
                return ",".join(keep)
            if key in ("AppletOrder",) and offset:
                return ";".join(str(remap.get(int(x), int(x))) if x.isdigit() else x for x in value.split(";"))
            if key == "panelWidgets" and offset:
                try:
                    arr = json.loads(value)
                    for w in arr:
                        if isinstance(w.get("id"), int):
                            w["id"] = remap.get(w["id"], w["id"])
                    return json.dumps(arr, separators=(",", ":"))
                except Exception:
                    return value
            return value

        for parts, items in groups:
            grp = fix(parts)
            for k, v in items.items():
                kc.set(grp, k, fix_value(k, v))

        for panel_id, views in op["views"].items():
            new_id = remap.get(int(panel_id), int(panel_id))
            for sub, items in views.items():
                grp = ["PlasmaViews", f"Panel {new_id}"] + ([sub] if sub else [])
                for k, v in items.items():
                    shellrc.set(grp, k, v)
        log(f"panel: replaced {len(panels)} panel(s); id offset {offset}")

    def op_autostart(self, op):
        """Autostart entry, only if the program is installed."""
        exe = op.get("requires")
        if exe and not (shutil.which(exe) or Path(exe).exists()):
            log(f"autostart: {op['name']} skipped ({exe} not installed)")
            return
        path = CONFIG / "autostart" / op["name"]
        self.backup.touch(path)
        atomic_write(path, op["content"])


# ════════════════════════════════════════════════════════════════════
#  Stages
# ════════════════════════════════════════════════════════════════════

def remove_hooks():
    for p in (ENV_SCRIPT,):
        try:
            p.unlink()
        except FileNotFoundError:
            pass


def presession() -> int:
    if not PLAN.exists():
        remove_hooks()
        return 0
    try:
        plan = json.loads(PLAN.read_text())
    except Exception as e:
        log(f"presession: unreadable plan: {e}")
        PLAN.rename(PLAN.with_suffix(".broken.json"))
        remove_hooks()
        return 1

    backup = Backup()
    ap = Applier(backup)
    ok = failed = 0
    for setting in plan.get("settings", []):
        try:
            for op in setting["ops"]:
                ap.run(op)
            ok += 1
            log(f"applied  {setting['id']}")
        except Exception as e:
            failed += 1
            ap.errors.append(f"{setting.get('title', setting['id'])}: {e}")
            log(f"FAILED   {setting['id']}: {e!r}")
    try:
        ap.flush()
    except Exception as e:
        ap.errors.append(f"saving files: {e}")
        log(f"FAILED   saving: {e!r}")
    backup.finish()

    result = {"ok": ok, "failed": failed, "errors": ap.errors,
              "backup": str(backup.dir) if backup.manifest else None,
              "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    (STATE_DIR / "last-result.json").write_text(json.dumps(result, indent=1))
    PLAN.unlink(missing_ok=True)
    remove_hooks()
    log(f"presession done: {ok} ok, {failed} failed")
    return 0 if failed == 0 else 1


def session() -> int:
    """Runs from autostart once the desktop is up."""
    try:
        AUTOSTART.unlink()
    except FileNotFoundError:
        pass
    steps = []
    if SESSION_PLAN.exists():
        try:
            steps = json.loads(SESSION_PLAN.read_text())
        except Exception:
            steps = []
        SESSION_PLAN.unlink(missing_ok=True)
    for argv in steps:
        if not shutil.which(argv[0]):
            continue
        try:
            subprocess.run(argv, timeout=20, capture_output=True)
        except Exception as e:
            log(f"session step {argv[0]} failed: {e}")

    try:
        result = json.loads((STATE_DIR / "last-result.json").read_text())
    except Exception:
        result = None
    if result and shutil.which("notify-send"):
        if result["failed"]:
            body = f"{result['ok']} applied, {result['failed']} failed. Details: {LOG}"
        else:
            body = f"All {result['ok']} settings applied. Undo any time with: ckdeps kde undo"
        subprocess.run(["notify-send", "-a", "CKDEPS", "-i", "preferences-desktop-theme",
                        "Goodborn KDE settings", body], timeout=10, capture_output=True)
    return 0


def queue_undo() -> int:
    """Queue the newest backup to be restored at next login."""
    if not BACKUPS.exists():
        print("Nothing to undo — no backups yet.")
        return 1
    dirs = sorted(p for p in BACKUPS.iterdir() if (p / "manifest.json").exists())
    if not dirs:
        print("Nothing to undo — no backups yet.")
        return 1
    manifest = json.loads((dirs[-1] / "manifest.json").read_text())
    UNDO_PLAN.write_text(json.dumps({"backup": str(dirs[-1]), "manifest": manifest}))
    install_hooks(undo=True)
    print(f"Undo queued (backup {dirs[-1].name}). Log out and back in to restore.")
    return 0


def run_undo() -> int:
    data = json.loads(UNDO_PLAN.read_text())
    for e in data["manifest"]:
        p = Path(e["path"])
        try:
            if p.is_symlink() or p.is_file():
                p.unlink()
            if "copy" in e:
                p.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(e["copy"], p)
            elif "symlink" in e:
                os.symlink(e["symlink"], p)
        except Exception as ex:
            log(f"undo {p}: {ex}")
    UNDO_PLAN.unlink(missing_ok=True)
    shutil.rmtree(data["backup"], ignore_errors=True)
    remove_hooks()
    log("undo done")
    return 0


ENV_SCRIPT_BODY = """\
# CKDEPS one-shot: applies queued Goodborn KDE settings before Plasma starts.
# It removes itself afterwards. Safe to delete by hand.
if command -v python3 >/dev/null 2>&1 && [ -f "{applier}" ]; then
    timeout 60 python3 -I "{applier}" {mode} >/dev/null 2>&1 || true
fi
rm -f "{script}"
"""

AUTOSTART_BODY = """\
[Desktop Entry]
Type=Application
Name=CKDEPS — finish KDE settings
Exec=python3 -I "{applier}" session
NoDisplay=true
X-KDE-autostart-phase=2
OnlyShowIn=KDE;
"""


def install_hooks(undo: bool = False):
    """Install this file + the one-shot env script (+ autostart finisher)."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    target = STATE_DIR / "applier.py"
    if Path(__file__).resolve() != target.resolve():
        shutil.copy2(__file__, target)
    atomic_write(ENV_SCRIPT, ENV_SCRIPT_BODY.format(
        applier=target, script=ENV_SCRIPT, mode="undo-now" if undo else "presession"))
    if not undo:
        atomic_write(AUTOSTART, AUTOSTART_BODY.format(applier=target))


def cancel_queue():
    PLAN.unlink(missing_ok=True)
    SESSION_PLAN.unlink(missing_ok=True)
    UNDO_PLAN.unlink(missing_ok=True)
    remove_hooks()
    AUTOSTART.unlink(missing_ok=True)


def status() -> int:
    if PLAN.exists():
        plan = json.loads(PLAN.read_text())
        print(f"Queued for next login: {len(plan.get('settings', []))} settings")
        for s in plan.get("settings", []):
            print(f"  • {s.get('title', s['id'])}")
    elif UNDO_PLAN.exists():
        print("Undo queued for next login.")
    else:
        print("Nothing queued.")
    res = STATE_DIR / "last-result.json"
    if res.exists():
        r = json.loads(res.read_text())
        print(f"Last apply {r['time']}: {r['ok']} ok, {r['failed']} failed")
        for e in r.get("errors", []):
            print(f"  ✗ {e}")
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "status"
    try:
        if cmd == "presession":
            return presession()
        if cmd == "session":
            return session()
        if cmd == "undo":
            return queue_undo()
        if cmd == "undo-now":
            return run_undo()
        if cmd == "cancel":
            cancel_queue()
            print("Queue cleared.")
            return 0
        return status()
    except Exception as e:  # never let a login hook crash loudly
        log(f"{cmd}: unexpected error {e!r}")
        if cmd in ("presession", "undo-now"):
            remove_hooks()
        return 1


if __name__ == "__main__":
    sys.exit(main())
