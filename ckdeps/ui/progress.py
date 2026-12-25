"""Step 3 — live progress."""

from __future__ import annotations

import time

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk, Pango  # noqa: E402

from ..core.runner import OK, SKIPPED, FAILED, CANCELLED
from .widgets import enter, label, spinner, tween

STATUS_ICON = {OK: "object-select-symbolic", SKIPPED: "action-unavailable-symbolic",
               FAILED: "dialog-error-symbolic", CANCELLED: "media-playback-stop-symbolic"}
MAX_LOG_LINES = 4000


class TaskRow(Gtk.ListBoxRow):
    def __init__(self, task):
        super().__init__(activatable=False, selectable=False)
        self.add_css_class("task-row")
        box = Gtk.Box(spacing=14, margin_top=10, margin_bottom=10, margin_start=14, margin_end=14)
        self.state = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=220)
        self.state.set_size_request(22, 22)
        pending = Gtk.Image(icon_name="content-loading-symbolic")
        pending.add_css_class("dim-label")
        self.state.add_named(pending, "pending")
        self.state.add_named(spinner(), "running")
        self.done_icon = Gtk.Image()
        self.state.add_named(self.done_icon, "done")
        box.append(self.state)

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        self.title = label(task.title, ("task-title",), ellipsize=Pango.EllipsizeMode.END)
        self.sub = label(task.subtitle, ("dim-label", "caption"), ellipsize=Pango.EllipsizeMode.END)
        text.append(self.title)
        text.append(self.sub)
        box.append(text)
        self.group = label(task.group, ("group-tag",), valign=Gtk.Align.CENTER)
        box.append(self.group)
        self.time = label("", ("dim-label", "caption", "numeric"))
        box.append(self.time)
        self.set_child(box)

    def running(self):
        self.state.set_visible_child_name("running")
        self.add_css_class("running")

    def done(self, task):
        self.remove_css_class("running")
        self.done_icon.set_from_icon_name(STATUS_ICON.get(task.status, "object-select-symbolic"))
        self.done_icon.add_css_class(f"st-{task.status}")
        self.state.set_visible_child_name("done")
        self.add_css_class(f"row-{task.status}")
        if task.message:
            self.sub.set_label(task.message)
        if task.seconds >= 1:
            self.time.set_label(f"{task.seconds:.0f}s" if task.seconds < 60 else f"{task.seconds / 60:.1f}m")


class ProgressPage(Gtk.Box):
    def __init__(self, on_stop):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.on_stop = on_stop
        self.rows: list[TaskRow] = []
        self._fraction = 0.0
        self._anim = None
        self._weights = []
        self._done_weight = 0.0
        self._t0 = 0.0
        self._autoscroll = True

        clamp = Adw.Clamp(maximum_size=860, tightening_threshold=640, vexpand=True)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16,
                        margin_top=22, margin_bottom=14, margin_start=18, margin_end=18)
        clamp.set_child(outer)
        self.append(clamp)

        # header card
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        head.add_css_class("progress-card")
        top = Gtk.Box(spacing=12)
        self.headline = label("Getting started…", ("progress-title",), hexpand=True)
        self.percent = label("0%", ("progress-pct", "numeric"))
        top.append(self.headline)
        top.append(self.percent)
        self.bar = Gtk.ProgressBar()
        self.bar.add_css_class("big-bar")
        meta = Gtk.Box(spacing=12)
        self.counter = label("", ("dim-label", "caption", "numeric"), hexpand=True)
        self.eta = label("", ("dim-label", "caption", "numeric"))
        meta.append(self.counter)
        meta.append(self.eta)
        head.append(top)
        head.append(self.bar)
        head.append(meta)
        outer.append(head)

        # tasks + log
        self.paned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL, vexpand=True, wide_handle=False,
                               shrink_end_child=False, resize_end_child=False)
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.add_css_class("boxed-list")
        self.list.add_css_class("task-list")
        sw.set_child(self.list)
        self.task_scroll = sw
        self.paned.set_start_child(sw)

        self.log_view = Gtk.TextView(editable=False, cursor_visible=False, monospace=True,
                                     wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=10, bottom_margin=10,
                                     left_margin=12, right_margin=12)
        self.log_view.add_css_class("terminal")
        self.buffer = self.log_view.get_buffer()
        self.log_scroll = Gtk.ScrolledWindow(min_content_height=170)
        self.log_scroll.set_child(self.log_view)
        self.log_scroll.add_css_class("terminal-frame")
        self.revealer = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_UP,
                                     transition_duration=260, child=self.log_scroll)
        self.paned.set_end_child(self.revealer)
        outer.append(self.paned)

        # bottom bar
        bar = Gtk.Box(spacing=12, margin_start=18, margin_end=18, margin_top=6, margin_bottom=12)
        bar.add_css_class("bottom-bar")
        self.log_toggle = Gtk.ToggleButton(label="Show details")
        self.log_toggle.add_css_class("flat")
        self.log_toggle.connect("toggled", self._toggle_log)
        self.live = label("", ("dim-label", "caption", "live-line"), hexpand=True,
                          ellipsize=Pango.EllipsizeMode.END, xalign=0.5)
        self.stop_btn = Gtk.Button(label="Stop")
        self.stop_btn.add_css_class("pill")
        self.stop_btn.connect("clicked", lambda *_: self.on_stop())
        bar.append(self.log_toggle)
        bar.append(self.live)
        bar.append(self.stop_btn)
        self.append(bar)

    def _toggle_log(self, btn):
        on = btn.get_active()
        self.revealer.set_reveal_child(on)
        btn.set_label("Hide details" if on else "Show details")

    # ── API used by the window ──
    def setup(self, tasks):
        child = self.list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.list.remove(child)
            child = nxt
        self.rows = []
        for t in tasks:
            r = TaskRow(t)
            self.list.append(r)
            self.rows.append(r)
        self._weights = [t.weight for t in tasks]
        self._done_weight = 0.0
        self._fraction = 0.0
        self.bar.set_fraction(0)
        self.percent.set_label("0%")
        self.counter.set_label(f"0 of {len(tasks)} steps")
        self.eta.set_label("")
        self.buffer.set_text("")
        self.stop_btn.set_sensitive(True)
        self.stop_btn.set_label("Stop")
        self._t0 = time.monotonic()
        enter(self.rows[:12], delay=80, step=35)

    def task_started(self, task, i, total):
        self.rows[i].running()
        self.headline.set_label(task.title)
        self.counter.set_label(f"Step {i + 1} of {total}")
        self._scroll_to(i)

    def task_done(self, task, i, total):
        self.rows[i].done(task)
        self._done_weight += self._weights[i]
        frac = self._done_weight / max(sum(self._weights), 0.001)
        self._animate_to(frac)
        elapsed = time.monotonic() - self._t0
        if 0.05 < frac < 1:
            remaining = elapsed / frac * (1 - frac)
            self.eta.set_label(f"about {remaining / 60:.0f} min left" if remaining >= 90 else "less than a minute left"
                               if remaining < 50 else "about a minute left")
        else:
            self.eta.set_label("")

    def line(self, text):
        self.live.set_label(text.strip()[:160])
        end = self.buffer.get_end_iter()
        self.buffer.insert(end, text + "\n")
        if self.buffer.get_line_count() > MAX_LOG_LINES:
            start = self.buffer.get_start_iter()
            cut = self.buffer.get_iter_at_line(self.buffer.get_line_count() - MAX_LOG_LINES)[1]
            self.buffer.delete(start, cut)
        if self.revealer.get_reveal_child():
            adj = self.log_scroll.get_vadjustment()
            GLib.idle_add(lambda: adj.set_value(adj.get_upper()) or False)

    def stopping(self):
        self.stop_btn.set_sensitive(False)
        self.stop_btn.set_label("Stopping…")

    def finished(self):
        self._animate_to(1.0)
        self.stop_btn.set_sensitive(False)

    # ── helpers ──
    def _animate_to(self, target):
        start = self._fraction
        self._fraction = target

        def set_val(v):
            self.bar.set_fraction(v)
            self.percent.set_label(f"{round(v * 100)}%")

        if self._anim:
            self._anim.skip()
        self._anim = tween(self.bar, set_val, start, target, ms=500)

    def _scroll_to(self, i):
        row = self.rows[i]

        def do():
            ok, rect = row.compute_bounds(self.list)
            if ok:
                adj = self.task_scroll.get_vadjustment()
                target = max(0, rect.origin.y - adj.get_page_size() / 3)
                tween(self.task_scroll, adj.set_value, adj.get_value(), min(target, adj.get_upper()), ms=320)
            return False

        GLib.idle_add(do)
