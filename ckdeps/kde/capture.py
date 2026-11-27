"""Capture the Goodborn KDE profile from a live desktop (maintainer tool).

    python3 -m ckdeps kde capture        # refresh data/ from this desktop
    python3 -m ckdeps kde diff           # what changed since the last capture

Writes:
    data/captured.json   exact values for every K()/G() in the catalog
    data/files/...       whole files referenced with F()
    data/assets/*.tar.xz bundled themes / widgets / icons

Private details are scrubbed on the way in: the home path becomes @HOME@,
the launcher greeting becomes @NAME@ (filled with the account's display
name), monitor serial numbers are dropped, and nothing machine-specific
(desktop icon positions, window sizes, device ids) is kept.
"""

from __future__ import annotations

import io
import json
import os
import re
import tarfile
from pathlib import Path

from . import applier
from .applier import KConfig, group_header
from .catalog import ASSETS, SETTINGS, DEFAULT_APP_MIMES_SKIP

DATA_DIR = Path(__file__).resolve().parent / "data"
CAPTURED = DATA_DIR / "captured.json"
FILES_DIR = DATA_DIR / "files"
ASSETS_DIR = DATA_DIR / "assets"

HOME = str(Path.home())
APPLETSRC = "plasma-org.kde.plasma.desktop-appletsrc"
PANEL_DROP_KEYS = re.compile(r"^(ItemGeometries.*|positions|lastResolution|ToolBoxButton.*|changedPositions)$")
PANEL_DROP_GROUPS = ("ConfigDialog",)
MONITOR_FIELDS = ("mode", "scale", "vrrPolicy", "transform", "rgbRange", "overscan",
                  "highDynamicRange", "wideColorGamut", "sdrBrightness", "maxBitsPerColor",
                  "colorProfileSource")


def scrub(value: str) -> str:
    return value.replace(HOME, "@HOME@")


def vkey(file, group, key):
    return f"{file}|{group_header(group)}|{key}"


def gkey(file, group):
    return f"{file}|{group_header(group)}"


def file_store_path(path: str) -> Path:
    """'config:gtk-4.0/gtk.css' -> data/files/config/gtk-4.0/gtk.css"""
    prefix, _, rest = path.partition(":")
    if not rest:  # '~/...' style
        return FILES_DIR / "home" / path.lstrip("~/")
    return FILES_DIR / prefix / rest


# ── special blocks ───────────────────────────────────────────────────

def capture_panel() -> dict:
    kc = KConfig(applier.rc(APPLETSRC))
    panels = []
    for h in kc.headers():
        parts = h.strip("[]").split("][")
        if len(parts) == 2 and parts[0] == "Containments":
            if kc.group_items(parts).get("plugin") == "org.kde.panel":
                panels.append(parts[1])
    groups = []
    for h in kc.headers():
        parts = h.strip("[]").split("][")
        if len(parts) < 2 or parts[0] != "Containments" or parts[1] not in panels:
            continue
        if any(p in PANEL_DROP_GROUPS for p in parts):
            continue
        items = {}
        for k, v in kc.group_items(parts).items():
            if PANEL_DROP_KEYS.match(k):
                continue
            if k == "customGreeting":
                v = "@NAME@"
            items[k] = scrub(v)
        if items:
            groups.append([parts, items])

    shell = KConfig(applier.rc("plasmashellrc"))
    views = {}
    for p in panels:
        views[p] = {}
        for sub in ("", "Defaults"):
            grp = ["PlasmaViews", f"Panel {p}"] + ([sub] if sub else [])
            items = shell.group_items(grp)
            if items:
                views[p][sub] = items
    return {"op": "panel", "groups": groups, "views": views}


def capture_tiling() -> dict:
    kc = KConfig(applier.rc("kwinrc"))
    desks = [v for k, v in sorted(kc.group_items("Desktops").items()) if k.startswith("Id_")]
    padding, tiles = "4", None
    for h in kc.headers():
        if h.startswith("[Tiling]"):
            items = kc.group_items(h.strip("[]").split("]["))
            padding = items.get("padding", padding)
            tiles = items.get("tiles", tiles)
            if tiles:
                break
    return {"op": "tiling", "desktops": desks, "padding": padding, "tiles": tiles}


def capture_monitor() -> dict | None:
    try:
        data = json.loads((applier.CONFIG / "kwinoutputconfig.json").read_text())
    except Exception:
        return None
    for section in data:
        if section.get("name") == "outputs":
            for out in section.get("data", []):
                ident = (out.get("edidIdentifier") or "").split()
                if len(ident) < 2:
                    continue
                # manufacturer + product code only — never the serial number
                return {"op": "monitor", "model": ident[:2],
                        "fields": {k: out[k] for k in MONITOR_FIELDS if k in out}}
    return None


def capture_mimeapps() -> dict:
    kc = KConfig(applier.rc("mimeapps.list"))
    defaults = {}
    for mime, value in kc.group_items("Default Applications").items():
        desktop = value.split(";")[0]
        if not desktop or any(s in desktop or s in mime for s in DEFAULT_APP_MIMES_SKIP):
            continue
        defaults[mime] = desktop
    return {"op": "mimeapps", "defaults": defaults}


# ── assets ───────────────────────────────────────────────────────────

def _reset(ti: tarfile.TarInfo) -> tarfile.TarInfo:
    ti.uid = ti.gid = 0
    ti.uname = ti.gname = ""
    ti.mtime = 1_700_000_000
    if ti.isdir():
        ti.mode = 0o755
    elif ti.isfile():
        ti.mode = 0o755 if ti.mode & 0o111 else 0o644
    return ti


def _source_path(asset) -> Path:
    if asset.source.startswith("desktop-icon:"):
        desk = applier.DATA / "applications" / asset.source.split(":", 1)[1]
        icon = KConfig(desk).get("Desktop Entry", "Icon") if desk.exists() else None
        if not icon or not os.path.isabs(icon):
            raise FileNotFoundError(f"{desk} has no absolute Icon= path")
        return Path(icon)
    return Path(os.path.expanduser(asset.source))


def build_asset(asset) -> Path:
    src = _source_path(asset)
    if not src.exists():
        raise FileNotFoundError(src)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    out = ASSETS_DIR / f"{asset.name}.tar.xz"
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz", preset=9) as tar:
        paths = [src] if src.is_file() else [src, *sorted(src.rglob("*"))]
        for p in paths:
            arc = Path(asset.member) / p.relative_to(src) if p != src else Path(asset.member)
            if p.is_symlink() and os.path.isabs(os.readlink(p)):
                target = Path(os.readlink(p))
                if not target.is_relative_to(src):
                    continue  # dangling link to someone else's machine — drop it
                ti = tarfile.TarInfo(str(arc))
                ti.type = tarfile.SYMTYPE
                ti.linkname = os.path.relpath(target, p.parent)
                tar.addfile(_reset(ti))
                continue
            tar.add(p, arcname=str(arc), recursive=False, filter=_reset)
    data = buf.getvalue()
    if not out.exists() or out.read_bytes() != data:
        out.write_bytes(data)
    return out


# ── main entry points ────────────────────────────────────────────────

def snapshot() -> dict:
    """Read every catalog reference from the live desktop."""
    values, groups, files, special = {}, {}, {}, {}
    cache: dict[str, KConfig] = {}

    def kc(name):
        if name not in cache:
            cache[name] = KConfig(applier.rc(name))
        return cache[name]

    for s in SETTINGS:
        for op in s.ops:
            if not op.get("ref"):
                continue
            kind = op["op"]
            if kind == "set":
                v = kc(op["file"]).get(op["group"], op["key"])
                if v is not None:
                    values[vkey(op["file"], op["group"], op["key"])] = scrub(v)
            elif kind == "group":
                live_group = [g.replace("@HOME@", HOME) for g in op["group"]]
                items = {k: scrub(v) for k, v in kc(op["file"]).group_items(live_group).items()}
                if items:
                    groups[gkey(op["file"], op["group"])] = items
            elif kind == "write":
                p = applier.expand(op["path"])
                if p.is_file():
                    text = p.read_text(encoding="utf-8", errors="surrogateescape")
                    if op["path"] == "data:applications/kitty.desktop":
                        text = re.sub(r"(?m)^Icon=.*$", "Icon=@DATA@/icons/goodborn/kitty-dark.png", text)
                    files[op["path"]] = scrub(text)
            elif kind == "autostart":
                p = applier.CONFIG / "autostart" / op["name"]
                if p.is_file():
                    files["autostart:" + op["name"]] = scrub(p.read_text())
            elif kind == "panel":
                special["panel"] = capture_panel()
            elif kind == "tiling":
                special["tiling"] = capture_tiling()
            elif kind == "monitor":
                m = capture_monitor()
                if m:
                    special["monitor"] = m
            elif kind == "mimeapps":
                special["mimeapps"] = capture_mimeapps()
    return {"values": values, "groups": groups, "files": files, "special": special}


def write_snapshot(snap: dict):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for path, text in snap["files"].items():
        dest = FILES_DIR / "autostart" / path.split(":", 1)[1] if path.startswith("autostart:") \
            else file_store_path(path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8", errors="surrogateescape")
    meta = {k: snap[k] for k in ("values", "groups", "special")}
    meta["files"] = sorted(snap["files"])
    CAPTURED.write_text(json.dumps(meta, indent=1, ensure_ascii=False, sort_keys=True) + "\n")


def load_captured() -> dict:
    meta = json.loads(CAPTURED.read_text())
    files = {}
    for path in meta.get("files", []):
        src = FILES_DIR / "autostart" / path.split(":", 1)[1] if path.startswith("autostart:") \
            else file_store_path(path)
        if src.exists():
            files[path] = src.read_text(encoding="utf-8", errors="surrogateescape")
    meta["files"] = files
    return meta


def _xz_names(path: Path) -> bytes:
    """Member names + link targets + small text files of an archive, for the leak scan."""
    out = []
    with tarfile.open(path, "r:xz") as tar:
        for m in tar.getmembers():
            out += [m.name, m.linkname]
            if m.isfile() and m.size < 200_000 and not m.name.endswith((".png", ".jpg", ".svgz")):
                out.append(tar.extractfile(m).read().decode("utf-8", "replace"))
    return "\n".join(out).encode()


def capture(with_assets=True, echo=print) -> int:
    snap = snapshot()
    write_snapshot(snap)
    echo(f"✓ {len(snap['values'])} values, {len(snap['groups'])} groups, "
         f"{len(snap['files'])} files, {len(snap['special'])} special blocks")
    if with_assets:
        for a in ASSETS.values():
            try:
                out = build_asset(a)
                echo(f"✓ asset {a.name}  ({out.stat().st_size // 1024} KiB)")
            except FileNotFoundError as e:
                echo(f"✗ asset {a.name}: missing {e}")
    leaks = [str(p) for p in DATA_DIR.rglob("*") if p.is_file() and HOME.encode() in
             (_xz_names(p) if p.suffix == ".xz" else p.read_bytes())]
    if leaks:
        echo("⚠ home path still present in: " + ", ".join(leaks))
    return 0


def diff(echo=print) -> int:
    """Compare the live desktop against the saved profile."""
    try:
        saved = load_captured()
    except FileNotFoundError:
        echo("No saved profile yet — run: ckdeps kde capture")
        return 1
    live = snapshot()
    changes = 0
    for section in ("values", "groups", "files"):
        a, b = saved.get(section, {}), live[section]
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                changes += 1
                state = "removed" if k not in b else "new" if k not in a else "changed"
                echo(f"  {state:8} {k}")
    for k in sorted(set(saved["special"]) | set(live["special"])):
        if saved["special"].get(k) != live["special"].get(k):
            changes += 1
            echo(f"  changed  {k}")
    echo("Profile is up to date." if not changes else
         f"{changes} difference(s). Run `ckdeps kde capture` to save them.")
    return 0
