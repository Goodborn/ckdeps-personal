"""`python -m ckdeps` — terminal commands, or the app when run without arguments."""

import shutil
import subprocess
import sys

GUI_DEPS = ["python-gobject", "gtk4", "libadwaita"]


def _gui_available() -> bool:
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw  # noqa: F401
        return True
    except (ImportError, ValueError):
        return False


def _ensure_gui() -> None:
    if _gui_available():
        return
    if not shutil.which("pacman"):
        print("CKDEPS needs GTK4 + libadwaita (python-gobject, gtk4, libadwaita).")
        sys.exit(1)
    print(f"Installing what the app needs to open: {' '.join(GUI_DEPS)}")
    if subprocess.call(["sudo", "pacman", "-S", "--needed", "--noconfirm", *GUI_DEPS]) != 0 or not _gui_available():
        print(f"Could not set up GTK4. Install by hand: sudo pacman -S {' '.join(GUI_DEPS)}")
        sys.exit(1)


def run() -> int:
    args = sys.argv[1:]
    demo = "--demo" in args
    if not demo:
        from .cli import main as cli_main
        code = cli_main(args)
        if code != -1:
            return code
    _ensure_gui()
    from .main import main
    return main(demo=demo)


if __name__ == "__main__":
    sys.exit(run())
