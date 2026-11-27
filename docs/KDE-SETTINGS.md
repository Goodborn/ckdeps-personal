# Goodborn KDE custom settings

Every setting the restore applies: what it does (TL;DR), why it's set that way,
and which files it touches. Generated from `ckdeps/kde/catalog.py` by `tools/gen_docs.py`, so it always matches the code.

Pick and choose with `./restore-kde.sh --only id1,id2` or `--skip id1,id2`, or use the switches in the app.

## Appearance

_How everything looks_

### Layan window borders  `theme-window-borders`

**TL;DR:** Rounded, flat Layan title bars on every window.

**Why:** Thin, borderless title bars that match the Layan style and keep the focus on the content.

- Installs: Layan by vinceliuice
- Files: `kwinrc`

### Layan Steam Plasma style  `theme-plasma-style`

**TL;DR:** Layan panel and popup style, edited so popups are darker and nearly solid.

**Why:** Stock Layan popups are see-through enough that text over busy windows gets hard to read. This edit makes them a deep navy at 97 % opacity with a slightly stronger shadow.

- Installs: Layan by vinceliuice, Goodborn's edit of Layan (darker, more solid popups)
- Files: `plasmarc`

### Space colour scheme  `theme-colors`

**TL;DR:** Deep navy dark colours. The accent colour follows your wallpaper.

**Why:** Space is darker and cooler than Breeze Dark, so it's easier on the eyes at night. Taking the accent from the wallpaper keeps highlights in tune with whatever background you pick.

- Installs: Space colour scheme
- Files: `kdeglobals`

### Reversal icons  `theme-icons`

**TL;DR:** Colourful, rounded macOS-style app and folder icons.

**Why:** Consistent, friendly icons that are easy to tell apart at a glance in the panel and launcher.

- Installs: Reversal icons by yeyushengfan258, Reversal icons by yeyushengfan258
- Files: `kdeglobals`

### Breeze cursor  `theme-cursor`

**TL;DR:** The standard KDE Breeze mouse pointer.

**Why:** Crisp and familiar. (The old config pointed at a Layan cursor that was never installed, so KDE was already showing Breeze. This sets it on purpose.)

- Files: `kcminputrc`, `~/.icons/default/index.theme`

### Layan global theme  `theme-global`

**TL;DR:** Marks Layan as the global theme and installs it, so System Settings shows it as selected.

**Why:** Keeps System Settings' Global Theme page and its 'Defaults' button pointing at the Layan family instead of whatever the distro shipped.

- Installs: Layan by vinceliuice
- Files: `kdeglobals`, `kdedefaults/kdeglobals`, `kdedefaults/kwinrc`, `kdedefaults/plasmarc`, `kdedefaults/ksplashrc`, `kdedefaults/package`

### Flat Remix GTK theme  `theme-gtk`

**TL;DR:** GTK and GNOME (libadwaita) apps get a matching dark blue Flat Remix look.

**Why:** Without it, apps like GNOME Disks, Bazaar or Blanket show up in light grey Adwaita and look out of place on a dark KDE desktop.

- Installs: Flat Remix GTK by daniruiz
- Files: `gtk-3.0/settings.ini`, `gtk-3.0/gtk.css`, `gtk-3.0/colors.css`, `gtk-4.0/settings.ini`, `gtk-4.0/gtk.css`, `gtk-4.0/colors.css`, `xsettingsd/xsettingsd.conf`, `gtkrc-2.0`, `gtkrc`, `gtk-4.0/gtk-dark.css`

### No splash screen  `no-splash`

**TL;DR:** Skips the loading animation after login and goes straight to the desktop.

**Why:** On a fast PC the splash only adds a few seconds of waiting.

- Files: `ksplashrc`

### Snappier animations  `animation-speed`

**TL;DR:** Animations run at half the time: twice as fast as stock KDE, a bit calmer than CachyOS's 4×.

**Why:** Stock KDE feels sluggish, and CachyOS's default is so fast that effects flicker. 0.5 is the sweet spot.

- Files: `kdeglobals`

## Panel

_The taskbar at the bottom of the screen_

### Bottom panel with Andromeda Launcher  `panel-layout`

**TL;DR:** Floating 46 px bottom panel: Andromeda Launcher, pinned kitty / CachyOS Package Installer / file manager, system tray, clock and show-desktop.

**Why:** A centred, dock-like taskbar. Andromeda is a full-screen-feeling launcher with a greeting and app grid. Panel Colorizer makes the panel glassy, then solid when a window is maximised.

- Installs: Andromeda Launcher by EliverLara, Panel Colorizer by luisbocanegra
- Packages: `adwaita-fonts`
- Files: `plasma-org.kde.plasma.desktop-appletsrc, plasmashellrc`, `panel-colorizer/presets/Glass/settings.json`

### kitty with the black-cat icon  `kitty-icon`

**TL;DR:** Kitty is the default terminal, uses the Adwaita Dark theme, and gets the black cat terminal icon.

**Why:** Kitty is fast and GPU-accelerated. The cat icon makes it easy to spot in the panel.

- Installs: kitty icon by DinkDonk
- Packages: `kitty`
- Files: `~/.local/share/applications/kitty.desktop`, `kdeglobals`, `kitty/kitty.conf`, `kitty/current-theme.conf`

### Notifications bottom-right  `notifications`

**TL;DR:** Notification pop-ups appear in the bottom-right corner, next to the clock.

**Why:** With a bottom panel, pop-ups should appear near the tray they come from.

- Files: `plasmanotifyrc`

## Windows

_Window effects, rules, desktops and tiling_

### Translucent and blurred windows  `window-effects`

**TL;DR:** Blur on. Inactive windows at 95 %, windows being moved or resized at 80 %. Menus, dialogs and fullscreen stay solid.

**Why:** A light see-through effect shows which window is focused and what's underneath while dragging. Menus, dialogs, games and videos stay fully opaque.

- Files: `kwinrc`

### Window rules  `window-rules`

**TL;DR:** Picture-in-picture stays on top for Zen, Firefox and Brave. Kitty opens at 650×535 and 96 % opacity. mpv, Jellyfin and vm-curator stay fully opaque.

**Why:** Videos and video calls float over everything while you work. Kitty gets a small, slightly see-through window. Video players never turn see-through.

- Files: `kwinrulesrc`

### Two virtual desktops  `virtual-desktops`

**TL;DR:** Two desktops side by side. Switching wraps around, and each monitor has its own desktops.

**Why:** One desktop for work and one for everything else. Wrap-around means Meta+Tab always flips between them.

- Files: `kwinrc`

### 25 / 50 / 25 tiling layout  `tiling-layout`

**TL;DR:** Meta+T tile layout of three columns: narrow left, wide centre, narrow right, with 4 px gaps. Hold Shift while dragging to snap.

**Why:** On a wide monitor the main app sits in the centre at a comfortable reading width, with chat or music on the sides.

- Files: `kwinrc`

### No top-left hot corner  `no-hot-corner`

**TL;DR:** Moving the mouse into the top-left corner no longer opens Overview.

**Why:** It kept triggering by accident when reaching for menus and tabs.

- Files: `kwinrc`

### No input-capture prompts for Steam  `xwayland-input`

**TL;DR:** Steam and old-style tray icons can read input without asking every time.

**Why:** Steam Input and legacy tray apps otherwise trigger a permission dialog on every launch.

- Files: `kwinrc`

### Monitor mode (same PC only)  `monitor-profile`

**TL;DR:** Brings back the saved resolution, refresh rate and VRR setting, only if the exact same monitor is connected.

**Why:** Sets the high-refresh mode and VRR choice right away. On any other monitor it does nothing.

- Files: `kwinoutputconfig.json`
- Applies only when the same monitor model is connected

## Shortcuts

_Keyboard and mouse shortcuts_

### Window shortcuts  `shortcuts-windows`

**TL;DR:** Meta+Q closes, Meta+Shift+Q kills a frozen app, Meta+F fullscreen, Meta+Space maximise.

**Why:** One-hand, tiling-WM-style keys. Meta+Q replaces the awkward Alt+F4. (Meta+Q no longer opens the Activity switcher.)

- Files: `kglobalshortcutsrc`

### Desktop switching  `shortcuts-desktops`

**TL;DR:** Meta+Tab goes to the next desktop, Meta+Shift+Tab moves the window to the desktop on the right. Alt+Tab still switches windows.

**Why:** Tab-based desktop switching is faster than Ctrl+F1/F2, which are freed up for apps.

- Files: `kglobalshortcutsrc`

### App and system shortcuts  `shortcuts-apps`

**TL;DR:** Meta+B opens Zen Browser, Meta+N toggles Night Light, Ctrl+Alt+P shows the logout screen, Meta+A / Meta+Shift+A cycle activities. KRunner stays on Alt+F2.

**Why:** Quick launch keys for daily use. Unused defaults (Meta+6–9, Ctrl+F12, Alt+Space, Ctrl+B / Ctrl+G inside apps) are freed so apps and games can use them.

- Files: `kglobalshortcutsrc`, `kdeglobals`

### US + German keyboard, Alt+Shift to switch  `keyboard-layouts`

**TL;DR:** English (US) and German layouts, switched with Alt+Shift like on Windows.

**Why:** Typing in two languages with the muscle memory everyone already has.

- Files: `kxkbrc`, `kglobalshortcutsrc`

### Mute keys and mouse side buttons  `mute-keys`

**TL;DR:** Alt+] mutes the microphone and Alt+\ mutes the speakers. The two mouse side buttons send those keys.

**Why:** Instant push-to-mute from the mouse during calls and games, no hunting for the tray.

- Files: `kglobalshortcutsrc`, `kcminputrc`

## Behaviour

_Session, power, files and default apps_

### Start with a clean desktop  `empty-session`

**TL;DR:** Login always starts with no apps open instead of reopening the last session.

**Why:** Faster, predictable logins. Autostart apps still start.

- Files: `ksmserverrc`

### Autostart apps  `autostart-apps`

**TL;DR:** Betterbird (mail), LocalSend (hidden, ready to receive) and GPU Screen Recorder's replay daemon start at login, if installed.

**Why:** Mail arrives, files can be received from the phone, and instant replay is armed without starting anything by hand.

- Files: `autostart/`

### Never auto-sleep on AC power  `power`

**TL;DR:** A plugged-in PC never goes to sleep by itself.

**Why:** It's a desktop: downloads, streams, game servers and remote sessions should keep running.

- Files: `powerdevilrc`

### Night Light on  `night-light`

**TL;DR:** Screen colours get warmer after sunset (toggle with Meta+N).

**Why:** Less blue light in the evening is easier on the eyes and on sleep.

- Files: `kwinrc`

### Dolphin and file handling  `file-manager`

**TL;DR:** Dolphin has no menu bar, no selection toggles, no 'close all tabs?' prompt, and opens fresh. Moving to Trash doesn't ask, deleting does. Trash is capped at 10 % of the disk. Scripts run on double-click.

**Why:** A cleaner file manager with fewer pointless prompts. The confirmation stays on permanent delete, where it matters.

- Files: `dolphinrc`, `kiorc`, `ktrashrc`, `xdg-desktop-portal-kderc`

### KDE auto-mount off  `automount-off`

**TL;DR:** KDE no longer mounts every drive it sees by itself.

**Why:** Data drives are mounted on boot through GNOME Disks / fstab, at fixed paths that games and backups rely on.

- Files: `kded5rc`

### Default apps  `default-apps`

**TL;DR:** Web links → Zen Browser, video → mpv, music → Namida, PDF → Okular, mail links → Betterbird.

**Why:** Opens each file type in the app that suits it best. Apps that aren't installed yet start working as soon as they are.

- Files: `mimeapps.list`

### Bluetooth starts off  `bluetooth-off`

**TL;DR:** The Bluetooth radio is off at login. Turn it on from the tray when needed.

**Why:** It's rarely used on this PC. Keeping it off saves power and keeps the device from being discoverable.

- Files: `bluedevilglobalrc`

## Privacy

_What the desktop remembers_

### Don't remember opened files  `no-recent-docs`

**TL;DR:** KDE stops keeping a history of opened documents and apps.

**Why:** No 'recent files' lists showing up in the launcher, file dialogs or screen shares.

- Files: `kactivitymanagerd-pluginsrc`

### Clipboard without history  `clipboard-private`

**TL;DR:** The clipboard keeps only the current item and forgets it at logout.

**Why:** Copied passwords and private text don't pile up in clipboard history.

- Files: `klipperrc`

## Bundled themes and credits

| Bundle | Credit | License |
|---|---|---|
| `aurorae-layan` | Layan by vinceliuice — github.com/vinceliuice/Layan-kde | GPL-3.0 |
| `plasma-layan` | Layan by vinceliuice — github.com/vinceliuice/Layan-kde | GPL-3.0 |
| `plasma-layan-steam` | Goodborn's edit of Layan (darker, more solid popups) | GPL-3.0 |
| `laf-layan` | Layan by vinceliuice — github.com/vinceliuice/Layan-kde | GPL-3.0 |
| `colors-space` | Space colour scheme — store.kde.org/p/2231777 | GPL-3.0 |
| `icons-reversal` | Reversal icons by yeyushengfan258 — github.com/yeyushengfan258/Reversal-icon-theme | GPL-3.0 |
| `icons-reversal-dark` | Reversal icons by yeyushengfan258 — github.com/yeyushengfan258/Reversal-icon-theme | GPL-3.0 |
| `gtk-flat-remix` | Flat Remix GTK by daniruiz — github.com/daniruiz/flat-remix-gtk | GPL-3.0 |
| `plasmoid-andromeda` | Andromeda Launcher by EliverLara — github.com/EliverLara/AndromedaLauncher | GPL-3.0 |
| `plasmoid-panel-colorizer` | Panel Colorizer by luisbocanegra — github.com/luisbocanegra/plasma-panel-colorizer | GPL-3.0 |
| `icon-kitty-dark` | kitty icon by DinkDonk — github.com/DinkDonk/kitty-icon | MIT |
