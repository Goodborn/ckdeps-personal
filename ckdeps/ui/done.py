"""Step 4 — results."""

from __future__ import annotations

import shutil
import subprocess
import threading

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from ..core import system
from ..core.tailremote import finish
from ..core.runner import OK, SKIPPED, FAILED, CANCELLED
from .widgets import enter, label


class DonePage(Gtk.ScrolledWindow):
    def __init__(self, on_close):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.on_close = on_close
        self.log_path = None
        clamp = Adw.Clamp(maximum_size=640)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0,
                           margin_top=36, margin_bottom=32, margin_start=24, margin_end=24)
        clamp.set_child(self.box)
        self.set_child(clamp)

    def populate(self, tasks, log_path, kde_queued: int, duration: float, tailremote=False):
        self.log_path = log_path
        child = self.box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.box.remove(child)
            child = nxt

        n = {s: sum(t.status == s for t in tasks) for s in (OK, SKIPPED, FAILED, CANCELLED)}
        failed = [t for t in tasks if t.status == FAILED]
        stopped = n[CANCELLED] > 0

        icon_name = "dialog-warning-symbolic" if failed or stopped else "object-select-symbolic"
        badge = Gtk.Image(icon_name=icon_name, pixel_size=56, halign=Gtk.Align.CENTER)
        badge.add_css_class("done-badge")
        badge.add_css_class("warn" if failed or stopped else "ok")
        title = ("Finished, with a few problems" if failed else "Stopped" if stopped else "All done")
        mins = duration / 60
        took = f"Took {mins:.0f} min" if mins >= 1 else f"Took {duration:.0f} s"
        parts = [label(title, ("hero-title",), xalign=0.5, margin_top=16),
                 label(took, ("dim-label",), xalign=0.5, margin_top=4)]

        stats = Gtk.Box(spacing=10, homogeneous=True, margin_top=24)
        for key, name, cls in ((OK, "done", "ok"), (SKIPPED, "already there", "neutral"),
                               (FAILED, "failed", "bad")):
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            t.add_css_class("tile")
            t.add_css_class(f"tile-{cls}")
            t.append(label(str(n[key]), ("tile-num",), xalign=0.5))
            t.append(label(name, ("tile-name",), xalign=0.5))
            stats.append(t)
        parts.append(stats)

        if kde_queued:
            card = Adw.PreferencesGroup(margin_top=24)
            row = Adw.ActionRow(title=f"{kde_queued} KDE settings are ready",
                                subtitle="They switch on the next time you log in. "
                                         "Undo any time with: ckdeps kde undo")
            row.add_prefix(Gtk.Image(icon_name="system-log-out-symbolic", pixel_size=24))
            if system.is_kde():
                btn = Gtk.Button(label="Log out now", valign=Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")
                btn.add_css_class("pill")
                btn.connect("clicked", lambda *_: self._logout())
                row.add_suffix(btn)
            card.add(row)
            parts.append(card)

        if tailremote:
            parts.append(self._tailremote_card())

        if failed:
            g = Adw.PreferencesGroup(title="What went wrong", margin_top=24,
                                     description="Everything else carried on. The log has the details.")
            for t in failed:
                r = Adw.ActionRow(title=t.title, subtitle=t.message)
                r.add_prefix(Gtk.Image(icon_name="dialog-error-symbolic", css_classes=["st-failed"]))
                g.add(r)
            parts.append(g)

        buttons = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER, margin_top=28)
        if log_path:
            logb = Gtk.Button(label="Open log")
            logb.add_css_class("pill")
            logb.connect("clicked", lambda *_: Gio.AppInfo.launch_default_for_uri(log_path.as_uri(), None))
            buttons.append(logb)
        close = Gtk.Button(label="Close")
        close.add_css_class("pill")
        if not kde_queued:
            close.add_css_class("suggested-action")
        close.connect("clicked", lambda *_: self.on_close())
        buttons.append(close)
        parts.append(buttons)
        if log_path:
            parts.append(label(f"Log saved to {log_path}", ("dim-label", "caption"), xalign=0.5,
                               margin_top=12, wrap=True, selectable=True))

        self.box.append(badge)
        for p in parts:
            self.box.append(p)
        badge.add_css_class("pop")
        enter(parts, delay=180, step=70)

    def _tailremote_card(self):
        """Last step for TailRemote: sign in to Tailscale, then copy the link."""
        card = Adw.PreferencesGroup(margin_top=24)
        row = Adw.ActionRow(title="TailRemote is installed", subtitle_selectable=True,
                            subtitle="Sign in to Tailscale to get the link for your phone or another PC.")
        row.add_prefix(Gtk.Image(icon_name="network-transmit-receive-symbolic", pixel_size=24))
        btn = Gtk.Button(label="Get my link", valign=Gtk.Align.CENTER)
        btn.add_css_class("pill")
        row.add_suffix(btn)
        card.add(row)
        found = {}

        def show(text, ready=None):
            row.set_subtitle(GLib.markup_escape_text(text))
            if ready is not None:
                btn.set_sensitive(True)
                btn.set_label("Copy link" if ready else "Try again")
            return False

        def work():
            last = []

            def say(line):
                last[:] = [line]
                GLib.idle_add(show, line)
            address = finish(say)
            found["link"] = address
            GLib.idle_add(show, address or (last[0] if last else "That didn't work."), bool(address))

        def clicked(*_):
            if found.get("link"):
                btn.get_clipboard().set(found["link"])
                btn.set_label("Copied")
                return
            btn.set_sensitive(False)
            threading.Thread(target=work, daemon=True).start()

        btn.connect("clicked", clicked)
        return card

    def _logout(self):
        for cmd in (["qdbus6", "org.kde.Shutdown", "/Shutdown", "logout"],
                    ["qdbus", "org.kde.Shutdown", "/Shutdown", "logout"]):
            if shutil.which(cmd[0]):
                subprocess.Popen(cmd)
                return
