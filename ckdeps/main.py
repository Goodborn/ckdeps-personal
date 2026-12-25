"""CKDEPS — GTK4 / libadwaita application."""

import sys

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk  # noqa: E402

from . import __app_id__, __app_name__, __version__  # noqa: E402


class CKDEPSApp(Adw.Application):
    def __init__(self, demo=False):
        app_id = __app_id__ + (".Demo" if demo else "")
        super().__init__(application_id=app_id, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.demo = demo

    def do_startup(self):
        Adw.Application.do_startup(self)
        # Dark by default, but follow the system if it asks for light explicitly
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.PREFER_DARK)
        for name, cb, accels in (("about", self._about, []),
                                 ("quit", self._quit, ["<Control>q"])):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", cb)
            self.add_action(action)
            if accels:
                self.set_accels_for_action(f"app.{name}", accels)

    def do_activate(self):
        from .ui.window import MainWindow
        win = self.props.active_window or MainWindow(self, demo=self.demo)
        win.present()

    def _quit(self, *_):
        win = self.props.active_window
        win.close() if win else self.quit()

    def _about(self, *_):
        about = Adw.AboutDialog(
            application_name=__app_name__, application_icon=__app_id__, version=__version__,
            developer_name="Goodborn", developers=["Goodborn"], copyright="© 2026 Goodborn",
            license_type=Gtk.License.GPL_3_0,
            website="https://github.com/Goodborn/ckdeps-personal",
            issue_url="https://github.com/Goodborn/ckdeps-personal/issues",
            comments="Gets a fresh Arch-based install ready: apps and tweaks on any desktop, plus the Goodborn look on KDE.",
        )
        about.add_credit_section("Bundled themes and widgets", [
            "Layan — vinceliuice", "Reversal icons — yeyushengfan258", "Flat Remix GTK — daniruiz",
            "Andromeda Launcher — EliverLara", "Panel Colorizer — luisbocanegra",
            "Space colour scheme — KDE Store", "kitty icon — DinkDonk"])
        about.present(self.props.active_window)


def main(demo=False):
    return CKDEPSApp(demo=demo).run(sys.argv[:1])
