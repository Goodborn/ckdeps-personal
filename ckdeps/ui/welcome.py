"""Step 1 — welcome, system check and the one-time password."""

from __future__ import annotations

import threading

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from ..core import system
from ..core.apps import APPS
from ..core.privilege import Privilege
from ..core.tweaks import TWEAKS
from ..kde.catalog import SETTINGS
from .widgets import enter, label, shake, spinner

LEVEL_ICON = {"ok": "object-select-symbolic", "warn": "dialog-warning-symbolic", "error": "dialog-error-symbolic"}


class WelcomePage(Gtk.ScrolledWindow):
    def __init__(self, on_continue, demo=False):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.demo = demo
        self.on_continue = on_continue
        self._blocked = False

        clamp = Adw.Clamp(maximum_size=620, tightening_threshold=480)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0,
                      margin_top=28, margin_bottom=32, margin_start=24, margin_end=24)
        clamp.set_child(box)
        self.set_child(clamp)

        # ── hero ──
        logo = Gtk.Image(icon_name="com.goodborn.ckdeps", pixel_size=96, halign=Gtk.Align.CENTER)
        logo.add_css_class("hero-logo")
        title = label("Let's set up your PC", ("hero-title",), xalign=0.5)
        kde = system.offer_kde_settings()
        sub = label(f"CKDEPS gets a fresh {system.distro_name()} ready in one go: your apps"
                    + (", handy tweaks and the Goodborn KDE look" if kde else " and handy tweaks")
                    + ". Pick what you want and it handles the rest.",
                    ("hero-sub",), xalign=0.5, wrap=True, justify=Gtk.Justification.CENTER)

        tiles = Gtk.Box(spacing=12, homogeneous=True, margin_top=26)
        for icon, num, name in (("system-software-install-symbolic", len(APPS), "apps"),
                                ("preferences-desktop-theme-symbolic", len(SETTINGS), "KDE settings"),
                                ("applications-utilities-symbolic", sum(t.available() for t in TWEAKS), "tweaks")):
            if name == "KDE settings" and not kde:
                continue
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            t.add_css_class("tile")
            t.append(Gtk.Image(icon_name=icon, pixel_size=22, css_classes=["tile-icon"]))
            t.append(label(str(num), ("tile-num",), xalign=0.5))
            t.append(label(name, ("tile-name",), xalign=0.5))
            tiles.append(t)

        # ── checks ──
        self.checks = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, margin_top=26)
        self.checks.add_css_class("boxed-list")
        self._checking = Adw.ActionRow(title="Checking this system…")
        self._checking.add_prefix(spinner())
        self.checks.append(self._checking)

        # ── password ──
        pw_group = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, margin_top=18)
        pw_group.add_css_class("boxed-list")
        self.pw = Adw.PasswordEntryRow(title="Your password (for sudo)")
        self.pw.connect("entry-activated", lambda *_: self._submit())
        self.pw.connect("changed", lambda *_: self._sync())
        pw_group.append(self.pw)
        self.pw_group = pw_group
        hint = label("Asked once and kept only in memory for this run. It's never saved to disk or logs.",
                     ("dim-label", "caption"), xalign=0.5, wrap=True, margin_top=8,
                     justify=Gtk.Justification.CENTER)

        self.btn = Gtk.Button(halign=Gtk.Align.CENTER, margin_top=22, sensitive=False)
        self.btn.add_css_class("suggested-action")
        self.btn.add_css_class("pill")
        self.btn.add_css_class("cta")
        self._btn_label = Gtk.Label(label="Continue")
        self._btn_spin = spinner()
        self._btn_spin.set_visible(False)
        bb = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        bb.append(self._btn_spin)
        bb.append(self._btn_label)
        self.btn.set_child(bb)
        self.btn.connect("clicked", lambda *_: self._submit())

        if demo:
            self.pw.set_title("Demo mode — no password needed, nothing is changed")
        self.parts = [logo, title, sub, tiles, self.checks, pw_group, hint, self.btn]
        for w in self.parts:
            box.append(w)

    # ── lifecycle ──
    def start(self):
        enter(self.parts)
        threading.Thread(target=self._run_checks, daemon=True).start()
        GLib.timeout_add(450, lambda: self.pw.grab_focus() or False)

    def _run_checks(self):
        results = system.preflight()
        GLib.idle_add(self._show_checks, results)

    def _show_checks(self, results):
        self.checks.remove(self._checking)
        rows = []
        for level, title, detail in results:
            row = Adw.ActionRow(title=title, subtitle=detail)
            icon = Gtk.Image(icon_name=LEVEL_ICON[level])
            icon.add_css_class(f"check-{level}")
            row.add_prefix(icon)
            self.checks.append(row)
            rows.append(row)
            if level == "error":
                self._blocked = True
        enter(rows, delay=0, step=70)
        self._sync()
        return False

    def _sync(self):
        ready = bool(self.pw.get_text()) or self.demo
        self.btn.set_sensitive(ready and not self._blocked and not self._btn_spin.get_visible())

    def _submit(self):
        if not self.btn.get_sensitive():
            return
        password = self.pw.get_text()
        self._btn_spin.set_visible(True)
        self._btn_label.set_label("Checking…")
        self._sync()

        def work():
            ok = True if self.demo else Privilege.verify(password)
            GLib.idle_add(self._verified, ok, password)

        threading.Thread(target=work, daemon=True).start()

    def _verified(self, ok, password):
        self._btn_spin.set_visible(False)
        self._btn_label.set_label("Continue")
        if ok:
            self.pw.remove_css_class("error")
            self.on_continue(password)
        else:
            self.pw.add_css_class("error")
            self.pw.set_text("")
            self.pw.set_title("Wrong password, try again")
            shake(self.pw_group)
            self.pw.grab_focus()
        self._sync()
        return False
