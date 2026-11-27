<div align="center">

<img src="data/com.goodborn.ckdeps.svg" width="96" alt="CKDEPS icon">

# CKDEPS

**Set up a fresh Arch-based KDE install in one go:** your apps, handy tweaks, and the
**Goodborn KDE custom settings**, a full Plasma look and workflow where every setting says what it does and why.

![GTK4 + libadwaita](https://img.shields.io/badge/GTK4-libadwaita-3584e4?style=flat-square)
![Arch based](https://img.shields.io/badge/Arch--based-CachyOS%20·%20Arch%20·%20EndeavourOS%20·%20Manjaro-1793d1?style=flat-square)
![Plasma 6](https://img.shields.io/badge/KDE%20Plasma-6-1d99f3?style=flat-square)
![License](https://img.shields.io/badge/license-GPL--3.0-green?style=flat-square)

</div>

---

## Quick start

On a fresh install, open a terminal and run:

```bash
git clone https://github.com/Goodborn/ckdeps-personal.git && cd ckdeps-personal
```

**Just the Goodborn KDE look** (one command, one password prompt):

```bash
./restore-kde.sh
```

**The full app** (apps + tweaks + KDE settings, with a UI):

```bash
python3 -m ckdeps
```

Want to look around first? `python3 -m ckdeps --demo` walks through every screen and changes nothing.

---

## What it does

| | |
|---|---|
| 🧩 **Apps** | 35 hand-picked apps from the official repos, the AUR and Flathub, grouped and searchable. Anything already installed is detected and skipped. |
| 🎨 **Goodborn KDE settings** | 34 settings: themes, panel, shortcuts, window rules, tiling, privacy and more. Each has its own switch, a TL;DR and a "why". [Full list →](docs/KDE-SETTINGS.md) |
| 🛠 **Tweaks** | Fish shell setup (Starship, Atuin, zoxide), handy aliases, a LocalSend firewall rule, a performance power profile. |
| 🔐 **One password** | Asked once and checked right away. It stays in RAM only, never in logs, files or command lines. |
| ↩️ **Safe and reversible** | KDE settings are applied at your next login, before Plasma starts, so nothing overwrites them. Every changed file is backed up first, and `ckdeps kde undo` restores them. |

## Goodborn KDE custom settings: at a glance

| Area | What you get |
|---|---|
| **Look** | Layan window borders, *Layan Steam* Plasma style (darker, near-solid popups), Space colour scheme with the accent taken from your wallpaper, Reversal icons, Breeze cursor, Flat Remix GTK so GNOME apps match, no splash, animations at 2× speed |
| **Panel** | Floating, centred 46 px bottom panel: Andromeda Launcher, pinned kitty (black cat icon), CachyOS Package Installer and file manager, tidy tray, weekday + date clock, Panel Colorizer glass → solid when a window is maximised |
| **Windows** | Light blur/translucency (never on menus, video or fullscreen), picture-in-picture always on top, two wrap-around virtual desktops, a 25 / 50 / 25 tile layout, no hot corner |
| **Shortcuts** | `Meta+Q` close · `Meta+F` fullscreen · `Meta+Space` maximise · `Meta+Tab` next desktop · `Meta+B` browser · `Meta+N` night light · `Alt+Shift` keyboard layout · `Alt+]` / `Alt+\` mute mic / speakers (mapped to the mouse side buttons) |
| **Behaviour** | Clean desktop at every login, never auto-sleep on AC, Night Light, a quieter Dolphin, sensible default apps, chosen apps autostart |
| **Privacy** | No recent-files history, clipboard keeps no history |

Every item, with its reason and the exact files it touches, is in **[docs/KDE-SETTINGS.md](docs/KDE-SETTINGS.md)**.

Pick and choose:

```bash
./restore-kde.sh --list                         # every setting, applied or not
./restore-kde.sh --skip power,bluetooth-off     # everything except these
./restore-kde.sh --only shortcuts-windows,theme-colors
```

## How the KDE restore works

1. **Packages:** installs the two it needs (`kitty`, `adwaita-fonts`). This is the only step that needs sudo.
2. **Themes and widgets:** unpacks the bundled themes, icons and plasmoids into your home folder (nothing system-wide).
3. **Queue:** writes a plan plus a one-shot script in `~/.config/plasma-workspace/env/`.
4. **Next login:** Plasma runs that script *before* KWin and plasmashell start. It backs up every file it touches, applies the plan and deletes itself. A desktop notification confirms it.

Why not apply live? KWin, plasmashell and the shortcut daemon keep their settings in memory and write them back, so live edits get silently lost. Applying before they start is the only way to get exactly the intended result.

**Agnostic by design:** nothing is tied to one PC. Home paths are resolved on the target machine, the launcher greeting uses *your* name, tiling is mapped onto *your* monitors, pinned apps your distro lacks are skipped, the monitor profile only applies to the same monitor model, and your existing desktop and wallpaper are left alone.

## Terminal commands

```text
ckdeps                       open the app
ckdeps --demo                tour the app, change nothing
ckdeps setup [--everything]  the whole wizard in the terminal
ckdeps kde list              settings with TL;DR and applied state
ckdeps kde apply [...]       queue settings (--only / --skip / --no-packages)
ckdeps kde status            what's queued / last result
ckdeps kde undo              restore the files from before the last apply
ckdeps kde backup [--full]   tarball of your current KDE config (local only)
ckdeps kde diff              your live desktop vs the saved profile
ckdeps kde capture           save your live desktop as the profile (maintainers)
```

(`ckdeps` = `python3 -m ckdeps` when running from the source folder.)

## Make it yours

The profile is just data. Fork the repo, tune your Plasma, then:

```bash
python3 -m ckdeps kde diff       # see what changed
python3 -m ckdeps kde capture    # save it into ckdeps/kde/data/
python3 tools/gen_docs.py        # refresh docs/KDE-SETTINGS.md
make test                        # simulated fresh user, never touches your home
make check-private               # make sure no personal paths slipped in
```

Capture scrubs private details automatically: home paths become placeholders, the greeting becomes the target user's name, and monitor serial numbers are dropped. Descriptions live in `ckdeps/kde/catalog.py`.

## Install as an app

```bash
make deps && sudo make install     # then search "CKDEPS" in your launcher
```

Or build a package with `makepkg -si -p PKGBUILD-local`.

**Requirements:** an Arch-based distro, `python` ≥ 3.10, `python-gobject`, `gtk4`, `libadwaita` ≥ 1.5 (missing GUI bits are offered on first launch). The KDE settings target Plasma 6.

## Credits

Bundled themes and widgets belong to their authors and keep their licenses:
[Layan](https://github.com/vinceliuice/Layan-kde) (vinceliuice, GPL-3.0) ·
[Reversal icons](https://github.com/yeyushengfan258/Reversal-icon-theme) (yeyushengfan258, GPL-3.0) ·
[Flat Remix GTK](https://github.com/daniruiz/flat-remix-gtk) (daniruiz, GPL-3.0) ·
[Andromeda Launcher](https://github.com/EliverLara/AndromedaLauncher) (EliverLara, GPL-3.0) ·
[Panel Colorizer](https://github.com/luisbocanegra/plasma-panel-colorizer) (luisbocanegra, GPL-3.0) ·
[Space colour scheme](https://store.kde.org/p/2231777) (GPL-3.0) ·
[kitty icon](https://github.com/DinkDonk/kitty-icon) (DinkDonk, MIT).
See [NOTICE](NOTICE).

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
