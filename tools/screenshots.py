#!/usr/bin/env python3
"""Render README screenshots of the app to docs/images/ (maintainer tool).

Runs the real UI with fake, generic data (a fresh PC: nothing installed,
nothing applied, no real paths), so no personal details end up in images.
Run it on a hidden display, e.g. GTK's broadway backend:

    gtk4-broadwayd :9 &  GDK_BACKEND=broadway BROADWAY_DISPLAY=:9 \
        dbus-run-session -- python3 tools/screenshots.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Graphene, Gtk  # noqa: E402

from ckdeps.core import apps as apps_mod, system  # noqa: E402
from ckdeps.core.runner import Task, OK, SKIPPED  # noqa: E402
from ckdeps.kde import engine  # noqa: E402

OUT = ROOT / "docs" / "images"
SCALE = 2

# ── generic, fresh-PC data ──
system.preflight = lambda: [
    ("ok", "CachyOS detected", "Arch-based, pacman available"),
    ("ok", "KDE Plasma session", "Plasma 6"),
    ("ok", "Internet connection", "Package mirrors are reachable"),
    ("ok", "Disk space", "412 GB free"),
]
system.is_kde = lambda: True
apps_mod.scan = lambda: {"installed": set(), "repo": set(), "flatpaks": set(), "flathub": True, "aur_helper": "paru"}
engine.Profile.is_applied = lambda self, s: False
for t in __import__("ckdeps.core.tweaks", fromlist=["TWEAKS"]).TWEAKS:
    t.check = lambda: False

from ckdeps.ui.window import MainWindow  # noqa: E402


def shoot(win, name):
    w, h = win.get_width(), win.get_height()
    paintable = Gtk.WidgetPaintable(widget=win)
    snap = Gtk.Snapshot()
    snap.scale(SCALE, SCALE)
    paintable.snapshot(snap, w, h)
    node = snap.to_node()
    tex = win.get_renderer().render_texture(node, Graphene.Rect().init(0, 0, w * SCALE, h * SCALE))
    OUT.mkdir(parents=True, exist_ok=True)
    tex.save_to_png(str(OUT / f"{name}.png"))
    print("saved", name)


def main():
    Gtk.Settings.get_default().props.gtk_enable_animations = False
    app = Adw.Application(application_id="com.goodborn.ckdeps.Shots")

    def activate(a):
        win = MainWindow(a, demo=True)
        win.set_default_size(1100, 780)
        win.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        win.present()
        steps = []

        def later(ms, fn):
            steps.append((ms, fn))

        later(1500, lambda: shoot(win, "app-welcome"))
        later(300, lambda: (win._after_password(""), None))
        later(2500, lambda: shoot(win, "app-apps"))
        later(300, lambda: win.choose.stack.set_visible_child_name("kde"))

        def expand():
            row = win.choose._kde_rows.get("panel-layout")
            if row:
                row.set_expanded(True)
        later(400, expand)
        later(800, lambda: shoot(win, "app-kde"))

        def fake_progress():
            tasks = apps_mod.base_tasks(["update", "base"]) + \
                apps_mod.app_tasks(apps_mod.APPS[:5]) + engine.kde_tasks(["theme-colors", "panel-layout"])
            win.progress.setup(tasks)
            win.go("progress")
            for i, t in enumerate(tasks[:4]):
                t.status, t.message, t.seconds = (OK, "Installed", 6 + i * 3) if i != 1 else (SKIPPED, "Already there", 0)
                win.progress.task_started(t, i, len(tasks))
                win.progress.task_done(t, i, len(tasks))
            win.progress.task_started(tasks[4], 4, len(tasks))
            for line in ("resolving dependencies...", "looking for conflicting packages...",
                         "downloading obs-studio-32.0.2-1-x86_64.pkg.tar.zst"):
                win.progress.line(line)
            win.progress.bar.set_fraction(0.46)
            win.progress.percent.set_label("46%")
            win.progress.eta.set_label("about 3 min left")
        later(400, fake_progress)
        later(900, lambda: shoot(win, "app-install"))

        def fake_done():
            tasks = [Task(str(i), "x", "g", None) for i in range(23)]
            for i, t in enumerate(tasks):
                t.status = SKIPPED if i % 6 == 0 else OK
            win.done.populate(tasks, None, 34, 431)
            win.go("done")
        later(300, fake_done)
        later(900, lambda: shoot(win, "app-done"))
        later(300, a.quit)

        def run(i=0, acc=0):
            if i >= len(steps):
                return
            ms, fn = steps[i]
            GLib.timeout_add(ms, lambda: (fn(), run(i + 1))[1] or False)
        run()

    app.connect("activate", activate)
    app.run([])


if __name__ == "__main__":
    main()
