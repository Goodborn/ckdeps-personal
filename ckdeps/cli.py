"""Terminal mode.

    ckdeps                      open the app
    ckdeps kde list             every Goodborn KDE setting with its TL;DR
    ckdeps kde apply [--only a,b] [--skip a,b] [--yes]
    ckdeps kde status | undo | cancel
    ckdeps kde diff             live desktop vs saved profile
    ckdeps kde capture          save this desktop into the profile (maintainers)
    ckdeps kde backup [--full]  raw tarball of your KDE config (local safety net)
    ckdeps setup [--everything] terminal version of the whole wizard
    ckdeps thispc install | uninstall | status
                                optional "This PC" drive page for Dolphin
    ckdeps tailremote [status]  sign in to Tailscale and show your TailRemote link
"""

from __future__ import annotations

import argparse
import getpass
import os
import shutil
import subprocess
import sys
import tarfile
import time
import textwrap
from pathlib import Path

from .core import system
from .core.privilege import Privilege
from .core.runner import Runner, OK, SKIPPED, FAILED, CANCELLED

# ── tiny terminal styling (disabled when not a TTY) ──
_TTY = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def _c(code, s):
    return f"\033[{code}m{s}\033[0m" if _TTY else s


B = lambda s: _c("1", s)
DIM = lambda s: _c("2", s)
GREEN = lambda s: _c("32", s)
RED = lambda s: _c("31", s)
YELLOW = lambda s: _c("33", s)
ACCENT = lambda s: _c("38;5;111", s)

MARK = {OK: GREEN("✓"), SKIPPED: DIM("•"), FAILED: RED("✗"), CANCELLED: YELLOW("–")}


def banner(title):
    print()
    print(ACCENT("  ▍") + B(title))
    print()


def ask_password() -> Privilege:
    priv = Privilege()
    if os.geteuid() == 0:
        print(RED("Run this as your normal user, not root (it asks for sudo itself)."))
        sys.exit(1)
    for attempt in range(3):
        pw = getpass.getpass(f"  [sudo] password for {getpass.getuser()}: ")
        if Privilege.verify(pw):
            priv.start(pw)
            return priv
        print(RED("  Wrong password, try again."))
    print(RED("  Three wrong attempts — stopping."))
    sys.exit(1)


def run_tasks(tasks, priv, shared=None) -> list:
    width = shutil.get_terminal_size((80, 20)).columns
    verbose = os.environ.get("CKDEPS_VERBOSE") == "1"
    state = {"line": ""}

    def on_start(task, i, total):
        print(f"  {DIM(f'[{i + 1}/{total}]')} {task.title} …", flush=True)

    def on_line(text):
        if verbose:
            print("      " + DIM(text[: width - 8]))

    def on_done(task, i, total):
        msg = task.message or ""
        print(f"\033[1A\033[2K  {MARK.get(task.status, '?')} {task.title}  {DIM(msg)}" if _TTY and not verbose
              else f"  {MARK.get(task.status, '?')} {task.title}  {DIM(msg)}", flush=True)

    done = {}

    def on_finish(ts, log_path):
        done["log"] = log_path

    runner = Runner(priv, on_start, on_line, on_done, on_finish)
    runner.start(tasks, shared)
    try:
        runner.join()
    except KeyboardInterrupt:
        print(YELLOW("\n  Stopping after the current step…"))
        runner.stop_after_current()
        runner.join()
    if done.get("log"):
        print(DIM(f"\n  Full log: {done['log']}"))
    return tasks


def offer_logout(queued: int, assume_yes: bool):
    if not queued:
        return
    print()
    print(B(f"  {queued} KDE settings are queued.") +
          " They are applied the next time you log in, before Plasma starts.")
    if not system.is_kde():
        return
    if assume_yes:
        return
    try:
        answer = input("  Log out now to apply them? [Y/n] ").strip().lower()
    except EOFError:
        return
    if answer in ("", "y", "yes"):
        for cmd in (["qdbus6", "org.kde.Shutdown", "/Shutdown", "logout"],
                    ["qdbus", "org.kde.Shutdown", "/Shutdown", "logout"]):
            if shutil.which(cmd[0]):
                subprocess.run(cmd)
                return
        print("  Couldn't log out automatically — log out from the menu.")


# ── kde subcommands ──────────────────────────────────────────────────

def kde_list():
    from .kde.catalog import SETTINGS, CATEGORIES
    from .kde.engine import Profile
    profile = Profile()
    width = min(shutil.get_terminal_size((100, 20)).columns, 110)
    for cat, _, desc in CATEGORIES:
        banner(f"{cat}  {DIM('— ' + desc)}")
        for s in (s for s in SETTINGS if s.category == cat):
            applied = profile.is_applied(s)
            state = GREEN("applied") if applied else DIM("not applied") if applied is False else ""
            print(f"  {B(s.title)}  {DIM('[' + s.id + ']')}  {state}")
            for line in textwrap.wrap(s.tldr, width - 6):
                print("    " + line)
            for line in textwrap.wrap("Why: " + s.why, width - 6):
                print("    " + DIM(line))
            print()


def kde_apply(args):
    from .kde.catalog import SETTINGS
    from .kde.engine import kde_tasks, Profile
    ids = [s.id for s in SETTINGS if s.default]
    if args.only:
        ids = [i.strip() for i in args.only.split(",")]
    if args.skip:
        skip = {i.strip() for i in args.skip.split(",")}
        ids = [i for i in ids if i not in skip]
    unknown = [i for i in ids if i not in {s.id for s in SETTINGS}]
    if unknown:
        print(RED("Unknown setting id(s): " + ", ".join(unknown)) + "  (see: ckdeps kde list)")
        return 2
    banner("Goodborn KDE settings")
    if not system.is_kde() and not shutil.which("plasmashell"):
        print(YELLOW("  KDE Plasma isn't installed here, so there is nothing to apply. Apps work on any desktop: ckdeps"))
        return 2
    if not system.is_kde():
        print(YELLOW("  Not running inside KDE Plasma — settings will still be queued for the next Plasma login."))
    profile = Profile()
    tasks = kde_tasks(ids, profile)
    if args.no_packages:
        tasks = [t for t in tasks if t.id != "kde:packages"]
    needs_root = any(t.id == "kde:packages" for t in tasks)
    priv = ask_password() if needs_root else Privilege()
    shared = {}
    run_tasks(tasks, priv, shared)
    priv.close()
    failed = [t for t in tasks if t.status == FAILED]
    offer_logout(shared.get("kde_queued", 0), args.yes)
    return 1 if failed else 0


def kde_backup(full: bool):
    home = Path.home()
    cfg = home / ".config"
    patterns = ["*rc", "kdedefaults", "gtk-3.0", "gtk-4.0", "gtkrc", "gtkrc-2.0", "xsettingsd",
                "kitty", "autostart", "plasma-workspace", "panel-colorizer", "mimeapps.list",
                "kwinoutputconfig.json", "Kvantum", "fish", "menus", "kdeconnect"]
    items = []
    for p in patterns:
        items += sorted(cfg.glob(p))
    share = home / ".local" / "share"
    for d in ["plasma", "aurorae", "color-schemes", "konsole", "kxmlgui5", "applications",
              "knewstuff3", "kwin", "plasma-systemmonitor", "kio/servicemenus"] + (["icons", "wallpapers"] if full else []):
        if (share / d).exists():
            items.append(share / d)
    for d in [".themes", ".icons"]:
        if (home / d).exists():
            items.append(home / d)
    out_dir = home / "ckdeps-backups"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"kde-backup-{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"
    with tarfile.open(out, "w:gz") as tar:
        for p in items:
            tar.add(p, arcname=str(p.relative_to(home)))
    print(GREEN("✓") + f" Backup written: {out}  ({out.stat().st_size // 1024 // 1024} MiB)")
    print(DIM("  Restore by hand with: tar xzf <file> -C ~   (log out first)"))
    return 0


def kde_main(argv):
    p = argparse.ArgumentParser(prog="ckdeps kde", description="Goodborn KDE custom settings")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("list")
    a = sub.add_parser("apply")
    a.add_argument("--only", help="comma-separated setting ids")
    a.add_argument("--skip", help="comma-separated setting ids to leave out")
    a.add_argument("--yes", "-y", action="store_true", help="don't ask to log out")
    a.add_argument("--no-packages", action="store_true",
                   help="don't install kitty / adwaita-fonts (no sudo needed)")
    sub.add_parser("status")
    sub.add_parser("undo")
    sub.add_parser("cancel")
    sub.add_parser("diff")
    c = sub.add_parser("capture")
    c.add_argument("--no-assets", action="store_true")
    b = sub.add_parser("backup")
    b.add_argument("--full", action="store_true", help="also include icon themes and wallpapers")
    args = p.parse_args(argv)

    from .kde import applier
    if args.cmd == "list":
        kde_list()
        return 0
    if args.cmd == "apply":
        return kde_apply(args)
    if args.cmd in ("status", "undo", "cancel"):
        return applier.main([args.cmd])
    if args.cmd == "diff":
        from .kde.capture import diff
        return diff()
    if args.cmd == "capture":
        from .kde.capture import capture
        return capture(with_assets=not args.no_assets)
    if args.cmd == "backup":
        return kde_backup(args.full)
    p.print_help()
    return 0


# ── whole setup in the terminal ──────────────────────────────────────

def setup_main(argv):
    p = argparse.ArgumentParser(prog="ckdeps setup",
                                description="Terminal version of the CKDEPS wizard (defaults = recommended picks)")
    p.add_argument("--everything", action="store_true", help="base setup + all default apps + tweaks + KDE settings")
    p.add_argument("--no-apps", action="store_true")
    p.add_argument("--no-kde", action="store_true")
    p.add_argument("--no-tweaks", action="store_true")
    p.add_argument("--yes", "-y", action="store_true")
    args = p.parse_args(argv)

    from .core import apps as apps_mod
    from .core.tweaks import TWEAKS, tweak_tasks
    from .kde.catalog import SETTINGS
    from .kde.engine import kde_tasks

    banner(f"CKDEPS — {system.distro_name()} setup")
    for level, title, detail in system.preflight():
        mark = {"ok": GREEN("✓"), "warn": YELLOW("!"), "error": RED("✗")}[level]
        print(f"  {mark} {title}  {DIM(detail)}")
        if level == "error":
            return 1
    print()
    priv = ask_password()
    state = apps_mod.scan()
    tasks = apps_mod.base_tasks(["update", "base", "aur", "flathub"])
    if not args.no_apps:
        chosen = [a for a in apps_mod.APPS if a.default and not apps_mod.is_installed(a, state)]
        for a in [a for a in chosen if not apps_mod.is_available(a, state)]:
            print(DIM(f"  Leaving out {a.name}: nobody packages it any more"))
            chosen.remove(a)
        tasks += apps_mod.app_tasks(chosen)
    if not args.no_tweaks:
        tasks += tweak_tasks([t.id for t in TWEAKS if t.default and t.available()], with_bolt=not args.no_apps)
    if not args.no_kde and system.offer_kde_settings():
        tasks += kde_tasks([s.id for s in SETTINGS if s.default])
    shared = {"repo": state["repo"]}
    print(DIM(f"  {len(tasks)} steps\n"))
    run_tasks(tasks, priv, shared)
    priv.close()
    failed = [t for t in tasks if t.status == FAILED]
    print()
    print(GREEN(f"  Done — {sum(t.status == OK for t in tasks)} done, "
                f"{sum(t.status == SKIPPED for t in tasks)} already in place, ") +
          (RED(f"{len(failed)} failed") if failed else GREEN("0 failed")))
    if shared.get("tailremote"):
        print("\n  " + B("TailRemote: ") + "run " + B("ckdeps tailremote") + " to sign in to Tailscale and get your link.")
    offer_logout(shared.get("kde_queued", 0), args.yes)
    return 1 if failed else 0


def main(argv) -> int:
    if not argv:
        return -1  # caller opens the GUI
    if argv[0] == "kde":
        return kde_main(argv[1:])
    if argv[0] == "setup":
        return setup_main(argv[1:])
    if argv[0] == "tailremote":
        from .core import tailremote
        return tailremote.main(argv[1:])
    if argv[0] == "thispc":
        from .core.tweaks import THISPC_SCRIPT
        return subprocess.call(["bash", str(THISPC_SCRIPT), *(argv[1:] or ["status"])])
    if argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if argv[0] in ("-V", "--version"):
        from . import __version__
        print(__version__)
        return 0
    return -1
