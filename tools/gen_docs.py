#!/usr/bin/env python3
"""Regenerate docs/KDE-SETTINGS.md from the catalog (run from the repo root)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ckdeps.kde.catalog import ASSETS, CATEGORIES, SETTINGS  # noqa: E402


def files_touched(s):
    out = []
    for op in s.ops:
        name = op.get("file") or op.get("path") or {"panel": "plasma-org.kde.plasma.desktop-appletsrc, plasmashellrc",
                                                     "tiling": "kwinrc", "monitor": "kwinoutputconfig.json",
                                                     "mimeapps": "mimeapps.list", "autostart": "autostart/"}.get(op["op"], "")
        name = name.replace("config:", "").replace("data:", "~/.local/share/")
        if name and name not in out:
            out.append(name)
    return out


lines = [
    "# Goodborn KDE custom settings",
    "",
    "Every setting the restore applies: what it does (TL;DR), why it's set that way,",
    "and which files it touches. Generated from `ckdeps/kde/catalog.py` by `tools/gen_docs.py`, so it always matches the code.",
    "",
    "Pick and choose with `./restore-kde.sh --only id1,id2` or `--skip id1,id2`, or use the switches in the app.",
    "",
]
for cat, _icon, desc in CATEGORIES:
    items = [s for s in SETTINGS if s.category == cat]
    if not items:
        continue
    lines += [f"## {cat}", "", f"_{desc}_", ""]
    for s in items:
        lines.append(f"### {s.title}  `{s.id}`")
        lines.append("")
        lines.append(f"**TL;DR:** {s.tldr}")
        lines.append("")
        lines.append(f"**Why:** {s.why}")
        lines.append("")
        meta = []
        if s.assets:
            meta.append("Installs: " + ", ".join(ASSETS[a].credit.split(" — ")[0] for a in s.assets))
        if s.packages:
            meta.append("Packages: " + ", ".join(f"`{p}`" for p in s.packages))
        meta.append("Files: " + ", ".join(f"`{f}`" for f in files_touched(s)))
        if s.same_pc_only:
            meta.append("Applies only when the same monitor model is connected")
        if not s.default:
            meta.append("Off by default")
        lines += [f"- {m}" for m in meta]
        lines.append("")

lines += ["## Bundled themes and credits", "",
          "| Bundle | Credit | License |", "|---|---|---|"]
for a in ASSETS.values():
    lines.append(f"| `{a.name}` | {a.credit} | {a.license} |")
lines.append("")

out = ROOT / "docs" / "KDE-SETTINGS.md"
out.parent.mkdir(exist_ok=True)
out.write_text("\n".join(lines))
print(f"wrote {out.relative_to(ROOT)} ({len(SETTINGS)} settings)")
