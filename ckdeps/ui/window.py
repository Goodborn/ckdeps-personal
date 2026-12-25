"""Main window: header with step indicator + a page stack."""

from __future__ import annotations

import time
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from ..core import apps as apps_mod
from ..core.privilege import Privilege
from ..core.runner import Runner
from ..core.tweaks import tweak_tasks
from ..kde.engine import kde_tasks
from .choose import ChoosePage
from .done import DonePage
from .progress import ProgressPage
from .welcome import WelcomePage
from .widgets import Steps


def load_icons():
    """Find the app icon when running from a source checkout."""
    theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
    data = Path(__file__).resolve().parent.parent.parent / "data"
    if data.is_dir():
        theme.add_search_path(str(data))


def load_css():
    provider = Gtk.CssProvider()
    for path in (Path(__file__).resolve().parent.parent / "resources" / "style.css",
                 Path("/usr/share/ckdeps/style.css")):
        if path.exists():
            provider.load_from_path(str(path))
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            return


class MainWindow(Adw.ApplicationWindow):
    ORDER = ["welcome", "choose", "progress", "done"]

    def __init__(self, app, demo=False):
        super().__init__(application=app, title="CKDEPS" + (" (demo)" if demo else ""))
        self.demo = demo
        self.set_default_size(1040, 760)
        self.set_size_request(380, 560)
        self.add_css_class("ckdeps")
        load_css()
        load_icons()

        self.privilege = Privilege()
        self.runner: Runner | None = None
        self.shared: dict = {}
        self._t0 = 0.0

        header = Adw.HeaderBar()
        self.steps = Steps()
        header.set_title_widget(self.steps)
        menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic", tooltip_text="Menu")
        from gi.repository import Gio
        menu = Gio.Menu()
        menu.append("About CKDEPS", "app.about")
        menu.append("Quit", "app.quit")
        menu_btn.set_menu_model(menu)
        header.pack_end(menu_btn)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT,
                               transition_duration=320, vexpand=True)
        self.welcome = WelcomePage(self._after_password, demo=demo)
        self.choose = ChoosePage(on_back=lambda: self.go("welcome"), on_install=self._install)
        self.progress = ProgressPage(on_stop=self._ask_stop)
        self.done = DonePage(on_close=self._really_close)
        for name, page in zip(self.ORDER, (self.welcome, self.choose, self.progress, self.done)):
            self.stack.add_named(page, name)

        self.toasts = Adw.ToastOverlay(child=self.stack)
        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.set_content(self.toasts)
        self.set_content(view)

        # narrow windows: hide step labels, keep numbers
        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 640sp"))
        bp.connect("apply", lambda *_: self.steps.add_css_class("compact"))
        bp.connect("unapply", lambda *_: self.steps.remove_css_class("compact"))
        self.add_breakpoint(bp)

        self.connect("close-request", self._on_close_request)
        GLib.idle_add(lambda: self.welcome.start() or False)

    # ── navigation ──
    def go(self, name):
        self.stack.set_visible_child_name(name)
        self.steps.set_active(self.ORDER.index(name))

    def _after_password(self, password):
        if not self.demo:
            self.privilege.start(password)
        self.go("choose")
        self.choose.load()

    # ── run ──
    def _install(self, sel):
        state = self.choose.state or {}
        tasks = apps_mod.base_tasks(sel["base"]) + apps_mod.app_tasks(sel["apps"])
        bolt = any(a.flatpak_id == "com.adamcake.Bolt" for a in sel["apps"]) or \
            "com.adamcake.Bolt" in state.get("flatpaks", set())
        tasks += tweak_tasks(sel["tweaks"], with_bolt=bolt)
        tasks += kde_tasks(sel["kde"], self.choose.profile)
        if not tasks:
            return
        self.shared = {"repo": state.get("repo")} if state.get("repo") else {}
        if self.demo:
            from ..core.demo import simulate
            simulate(tasks)
        self.progress.setup(tasks)
        self.go("progress")
        self._t0 = time.monotonic()
        ui = GLib.idle_add
        self.runner = Runner(
            self.privilege,
            on_start=lambda t, i, n: ui(self.progress.task_started, t, i, n),
            on_line=lambda line: ui(self.progress.line, line),
            on_done=lambda t, i, n: ui(self.progress.task_done, t, i, n),
            on_finish=lambda ts, log: ui(self._finished, ts, log),
            log=not self.demo,
        )
        self.runner.start(tasks, self.shared)

    def _finished(self, tasks, log_path):
        self.progress.finished()
        self.privilege.close()
        duration = time.monotonic() - self._t0
        GLib.timeout_add(650, self._show_done, tasks, log_path, duration)
        return False

    def _show_done(self, tasks, log_path, duration):
        self.done.populate(tasks, log_path, self.shared.get("kde_queued", 0), duration,
                           tailremote=self.shared.get("tailremote", False))
        self.go("done")
        return False

    # ── stopping / closing ──
    def _ask_stop(self, then_close=False):
        dlg = Adw.AlertDialog(
            heading="Stop installing?",
            body="The safest choice is to stop after the current step. Force-stopping in the middle "
                 "of a package install can leave pacman locked.")
        dlg.add_response("keep", "Keep going")
        dlg.add_response("soft", "Stop after this step")
        dlg.add_response("force", "Force stop")
        dlg.set_response_appearance("soft", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_response_appearance("force", Adw.ResponseAppearance.DESTRUCTIVE)
        dlg.set_default_response("keep")
        dlg.set_close_response("keep")

        def resp(_d, r):
            if not self.runner:
                return
            if r == "soft":
                self.runner.stop_after_current()
                self.progress.stopping()
            elif r == "force":
                self.runner.force_stop()
                self.progress.stopping()
                if then_close:
                    self._really_close()

        dlg.connect("response", resp)
        dlg.present(self)

    def _on_close_request(self, *_):
        if self.runner and self.runner.busy:
            self._ask_stop(then_close=True)
            return True
        self.privilege.close()
        return False

    def _really_close(self):
        self.privilege.close()
        self.get_application().quit()
