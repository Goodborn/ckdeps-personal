"""Step 2 — choose apps, Goodborn KDE settings and tweaks."""

from __future__ import annotations

import threading
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from ..core import apps as apps_mod
from ..core import system
from ..core.apps import APPS, APP_CATEGORIES, BASE_STEPS
from ..core.tweaks import TWEAKS
from ..kde.catalog import CATEGORIES, SETTINGS
from ..kde.engine import Profile
from .widgets import app_icon, label, pill, spinner, tween

CATEGORY_ICONS = {"Internet": "web-browser-symbolic", "Media": "applications-multimedia-symbolic",
                  "Productivity": "x-office-document-symbolic", "Development": "applications-engineering-symbolic",
                  "Gaming": "applications-games-symbolic", "System": "applications-system-symbolic",
                  "Terminal": "utilities-terminal-symbolic"}


def _page(child) -> Gtk.ScrolledWindow:
    sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
    clamp = Adw.Clamp(maximum_size=820, tightening_threshold=600)
    child.set_margin_top(18)
    child.set_margin_bottom(28)
    child.set_margin_start(18)
    child.set_margin_end(18)
    clamp.set_child(child)
    sw.set_child(clamp)
    return sw


def _group(title, desc="", suffix=None) -> Adw.PreferencesGroup:
    g = Adw.PreferencesGroup(title=title, description=desc)
    if suffix:
        g.set_header_suffix(suffix)
    return g


class ChoosePage(Gtk.Box):
    def __init__(self, on_back, on_install):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.on_back = on_back
        self.on_install = on_install
        self.state = None
        self.profile = Profile()
        self.app_checks: dict[str, tuple] = {}     # key -> (check, app, row)
        self.base_checks: dict[str, Gtk.CheckButton] = {}
        self.kde_switches: dict[str, Gtk.Switch] = {}
        self.tweak_switches: dict[str, Gtk.Switch] = {}
        self._shown_total = 0.0

        self.stack = Adw.ViewStack(vexpand=True)
        switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE,
                                    halign=Gtk.Align.CENTER, margin_top=10, margin_bottom=2)
        switcher.add_css_class("tabs")
        self.append(switcher)

        self._loading = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                                valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER, vexpand=True)
        sp = spinner()
        sp.set_size_request(32, 32)
        self._loading.append(sp)
        self._loading.append(label("Looking at what's already installed…", ("dim-label",), xalign=0.5))
        self.body = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=250, vexpand=True)
        self.body.add_named(self._loading, "loading")
        self.body.add_named(self.stack, "ready")
        self.append(self.body)

        # bottom bar
        bar = Gtk.Box(spacing=12, margin_start=18, margin_end=18, margin_top=10, margin_bottom=12)
        bar.add_css_class("bottom-bar")
        back = Gtk.Button(label="Back")
        back.add_css_class("flat")
        back.connect("clicked", lambda *_: self.on_back())
        self.summary = label("", ("summary",), hexpand=True, xalign=0.5)
        self.install_btn = Gtk.Button(label="Install")
        self.install_btn.add_css_class("suggested-action")
        self.install_btn.add_css_class("pill")
        self.install_btn.connect("clicked", lambda *_: self._confirm())
        bar.append(back)
        bar.append(self.summary)
        bar.append(self.install_btn)
        self.append(bar)

        self._apps_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, vexpand=True)
        self.stack.add_titled_with_icon(self._apps_holder, "apps", "Apps", "system-software-install-symbolic")
        self._kde_rows = {}
        if system.offer_kde_settings():
            self._build_kde()
        self._build_tweaks()

    # ── data load ──
    def load(self):
        if self.state is not None:
            return
        self.body.set_visible_child_name("loading")
        threading.Thread(target=self._scan, daemon=True).start()

    def _scan(self):
        state = apps_mod.scan()
        kde_applied = {s.id: self.profile.is_applied(s) for s in SETTINGS}
        tweak_done = {}
        for t in TWEAKS:
            try:
                tweak_done[t.id] = t.check()
            except Exception:
                tweak_done[t.id] = False
        GLib.idle_add(self._loaded, state, kde_applied, tweak_done)

    def _loaded(self, state, kde_applied, tweak_done):
        self.state = state
        self._build_apps()
        for sid, applied in kde_applied.items():
            if applied and sid in self._kde_rows:
                self._kde_rows[sid].add_suffix(pill("Applied", "ok"))
        for tid, done in tweak_done.items():
            if done and tid in self._tweak_rows:
                self._tweak_rows[tid].add_suffix(pill("Done", "ok"))
                self.tweak_switches[tid].set_active(False)
        self.body.set_visible_child_name("ready")
        self._update_summary()
        return False

    # ── apps tab ──
    def _build_apps(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22)
        st = self.state

        search = Gtk.SearchEntry(placeholder_text="Search apps", hexpand=True)
        search.connect("search-changed", self._filter)
        box.append(search)

        base = _group("Before the apps", "Recommended on a fresh install. Already-done steps are skipped.")
        base_done = {"aur": bool(st["aur_helper"]), "flathub": st["flathub"]}
        for sid, title, sub, icon, _fn, _w in BASE_STEPS:
            row = Adw.ActionRow(title=title, subtitle=sub, activatable=True)
            row.add_prefix(Gtk.Image(icon_name=icon, pixel_size=24))
            chk = Gtk.CheckButton(active=not base_done.get(sid, False), valign=Gtk.Align.CENTER)
            chk.connect("toggled", lambda *_: self._update_summary())
            if base_done.get(sid):
                row.add_suffix(pill("Ready", "ok"))
            row.add_suffix(chk)
            row.set_activatable_widget(chk)
            base.add(row)
            self.base_checks[sid] = chk
        box.append(base)

        self._app_groups = []
        for cat in APP_CATEGORIES:
            items = [a for a in APPS if a.category == cat]
            if not items:
                continue
            toggle = Gtk.Button(label="Select all", valign=Gtk.Align.CENTER)
            toggle.add_css_class("flat")
            toggle.add_css_class("small-btn")
            g = _group(cat, suffix=toggle)
            rows = []
            for a in items:
                installed = apps_mod.is_installed(a, st)
                usable = not installed and apps_mod.is_available(a, st)
                row = Adw.ActionRow(title=a.name, subtitle=a.description, activatable=usable)
                row.add_prefix(app_icon([a.icon, a.flatpak_id, a.id], a.domain,
                                        CATEGORY_ICONS.get(cat, "application-x-executable-symbolic")))
                if installed:
                    row.add_suffix(pill("Installed", "ok"))
                elif not usable:
                    row.add_suffix(pill("Not available"))
                    row.set_tooltip_text("Nobody packages this any more, so it can't be installed right now")
                else:
                    src = {"flatpak": "Flatpak", "aur": "AUR", "github": "GitHub"}.get(a.source)
                    if src:
                        row.add_suffix(pill(src))
                chk = Gtk.CheckButton(active=a.default and usable, sensitive=usable,
                                      valign=Gtk.Align.CENTER)
                chk.connect("toggled", lambda *_: self._update_summary())
                row.add_suffix(chk)
                if usable:
                    row.set_activatable_widget(chk)
                g.add(row)
                rows.append((row, a))
                self.app_checks[a.key] = (chk, a, row)
            toggle.connect("clicked", self._toggle_group, [self.app_checks[a.key][0] for _, a in rows], toggle)
            self._app_groups.append((g, rows))
            box.append(g)

        self._apps_holder.append(_page(box))
        self.stack.set_visible_child_name("apps")

    def _toggle_group(self, _btn, checks, button):
        usable = [c for c in checks if c.get_sensitive()]
        target = not all(c.get_active() for c in usable)
        for c in usable:
            c.set_active(target)
        button.set_label("Select none" if target else "Select all")

    def _filter(self, entry):
        q = entry.get_text().strip().lower()
        for g, rows in self._app_groups:
            any_visible = False
            for row, a in rows:
                vis = not q or q in a.name.lower() or q in a.description.lower() or q in a.category.lower()
                row.set_visible(vis)
                any_visible |= vis
            g.set_visible(any_visible)

    # ── KDE tab ──
    def _build_kde(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22)
        intro = Gtk.Box(spacing=14)
        intro.add_css_class("intro-card")
        intro.append(Gtk.Image(icon_name="preferences-desktop-theme-symbolic", pixel_size=32, valign=Gtk.Align.START))
        txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        txt.append(label("Goodborn KDE custom settings", ("title-4",)))
        txt.append(label("Goodborn's Plasma setup, one switch per setting. Each one says what it does and why. "
                         "They're applied the next time you log in, before Plasma starts, so nothing overwrites them. "
                         "Every changed file is backed up first, and `ckdeps kde undo` puts it all back.",
                         ("dim-label",), wrap=True))
        intro.append(txt)
        box.append(intro)
        for cat, icon, desc in CATEGORIES:
            items = [s for s in SETTINGS if s.category == cat and self.profile.available(s)]
            if not items:
                continue
            toggle = Gtk.Button(label="Select none", valign=Gtk.Align.CENTER)
            toggle.add_css_class("flat")
            toggle.add_css_class("small-btn")
            g = _group(cat, desc, suffix=toggle)
            sws = []
            for s in items:
                row = Adw.ExpanderRow(title=s.title, subtitle=s.tldr)
                row.set_subtitle_lines(2)
                row.add_prefix(Gtk.Image(icon_name=s.icon, pixel_size=28))
                sw = Gtk.Switch(active=s.default, valign=Gtk.Align.CENTER)
                sw.connect("notify::active", lambda *_: self._update_summary())
                row.add_suffix(sw)
                why = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                              margin_top=10, margin_bottom=12, margin_start=14, margin_end=14)
                why.append(label("Why", ("why-title",)))
                why.append(label(s.why, ("why-text",), wrap=True))
                extras = []
                if s.packages:
                    extras.append("Installs " + ", ".join(s.packages))
                if s.same_pc_only:
                    extras.append("Only applies on the same monitor model")
                if extras:
                    why.append(label(" · ".join(extras), ("dim-label", "caption"), wrap=True))
                row.add_row(why)
                g.add(row)
                self.kde_switches[s.id] = sw
                self._kde_rows[s.id] = row
                sws.append(sw)
            toggle.connect("clicked", self._toggle_switches, sws, toggle)
            box.append(g)
        self.stack.add_titled_with_icon(_page(box), "kde", "Goodborn KDE", "preferences-desktop-theme-symbolic")

    def _toggle_switches(self, _btn, switches, button):
        target = not all(s.get_active() for s in switches)
        for s in switches:
            s.set_active(target)
        button.set_label("Select none" if target else "Select all")

    # ── tweaks tab ──
    def _build_tweaks(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22)
        g = _group("Shell and system tweaks", "Small extras. Each one checks first and skips itself if already done.")
        self._tweak_rows = {}
        for t in [t for t in TWEAKS if t.available()]:
            row = Adw.ExpanderRow(title=t.title, subtitle=t.tldr)
            row.set_subtitle_lines(2)
            row.add_prefix(Gtk.Image(icon_name=t.icon, pixel_size=24))
            sw = Gtk.Switch(active=t.default, valign=Gtk.Align.CENTER)
            sw.connect("notify::active", lambda *_: self._update_summary())
            row.add_suffix(sw)
            why = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                          margin_top=10, margin_bottom=12, margin_start=14, margin_end=14)
            why.append(label("Why", ("why-title",)))
            why.append(label(t.why, ("why-text",), wrap=True))
            if t.preview and Path(t.preview).is_file():
                pic = Gtk.Picture.new_for_filename(t.preview)
                pic.set_can_shrink(True)
                pic.set_content_fit(Gtk.ContentFit.CONTAIN)
                pic.set_size_request(-1, 260)
                pic.set_margin_top(8)
                pic.add_css_class("preview-picture")
                why.append(pic)
            row.add_row(why)
            g.add(row)
            self.tweak_switches[t.id] = sw
            self._tweak_rows[t.id] = row
        box.append(g)
        self.stack.add_titled_with_icon(_page(box), "tweaks", "Tweaks", "applications-utilities-symbolic")

    # ── selection ──
    def selection(self) -> dict:
        return {
            "base": [k for k, c in self.base_checks.items() if c.get_active()],
            "apps": [a for c, a, _ in self.app_checks.values() if c.get_active() and c.get_sensitive()],
            "kde": [k for k, s in self.kde_switches.items() if s.get_active()],
            "tweaks": [k for k, s in self.tweak_switches.items() if s.get_active()],
        }

    def _update_summary(self):
        sel = self.selection()
        parts = []
        if sel["apps"]:
            parts.append(f"{len(sel['apps'])} app{'s' * (len(sel['apps']) != 1)}")
        if sel["kde"]:
            parts.append(f"{len(sel['kde'])} KDE setting{'s' * (len(sel['kde']) != 1)}")
        if sel["tweaks"]:
            parts.append(f"{len(sel['tweaks'])} tweak{'s' * (len(sel['tweaks']) != 1)}")
        if sel["base"]:
            parts.append(f"{len(sel['base'])} base step{'s' * (len(sel['base']) != 1)}")
        total = sum(len(v) for v in sel.values())
        self.summary.set_label(" · ".join(parts) if parts else "Nothing selected")
        self.install_btn.set_sensitive(total > 0 and self.state is not None)
        # little pulse on change
        self.summary.remove_css_class("pulse")
        GLib.idle_add(lambda: self.summary.add_css_class("pulse") or False)

    def _confirm(self):
        sel = self.selection()
        def n(count, word):
            return f"{count} {word}{'s' if count != 1 else ''}"
        lines = []
        if sel["base"]:
            lines.append(n(len(sel["base"]), "base setup step"))
        if sel["apps"]:
            lines.append(n(len(sel["apps"]), "app"))
        if sel["tweaks"]:
            lines.append(n(len(sel["tweaks"]), "tweak"))
        if sel["kde"]:
            lines.append(n(len(sel["kde"]), "Goodborn KDE setting") + " — they switch on at your next login")
        dlg = Adw.AlertDialog(heading="Ready to install?",
                              body="\n".join(lines) + "\n\nYou can keep using the PC while this runs.")
        dlg.add_response("cancel", "Not yet")
        dlg.add_response("go", "Install")
        dlg.set_response_appearance("go", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("go")
        dlg.set_close_response("cancel")
        dlg.connect("response", lambda _d, r: r == "go" and self.on_install(sel))
        dlg.present(self.get_root())
