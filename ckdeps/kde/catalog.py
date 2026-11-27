"""Goodborn KDE custom settings — the catalog.

Every entry is one thing you can switch on or off, with a one-line TL;DR and
the reason it is set that way.  Values are NOT typed here: each `K(...)` / `G(...)`
reference is filled from `data/captured.json`, which `ckdeps kde capture`
writes from a live desktop.  That keeps values byte-exact (KDE files store
some values pre-escaped) and lets `ckdeps kde diff` show when the live
desktop has drifted from the saved profile.

Ops reference (see applier.py for what each does):
    K(file, group, key)            set key to its captured value
    KV(file, group, key, value)    set key to a literal value
    D(file, group, key)            delete key (e.g. a distro default we don't want)
    G(file, group)                 replace a whole group with its captured keys
    F(path)                        write a whole captured file
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ── op helpers ───────────────────────────────────────────────────────

def _g(group):
    return [group] if isinstance(group, str) else list(group)


def K(file, group, key):
    return {"op": "set", "file": file, "group": _g(group), "key": key, "ref": True}


def KV(file, group, key, value):
    return {"op": "set", "file": file, "group": _g(group), "key": key, "value": value}


def D(file, group, key):
    return {"op": "del", "file": file, "group": _g(group), "key": key}


def G(file, group):
    return {"op": "group", "file": file, "group": _g(group), "ref": True}


def F(path, mode="644"):
    return {"op": "write", "path": path, "ref": True, "mode": mode}


def SC(component, action):
    """A global shortcut line, copied whole ("current,default,friendly name")."""
    return K("kglobalshortcutsrc", component, action)


# ── model ────────────────────────────────────────────────────────────

@dataclass
class Asset:
    """A folder bundled as data/assets/<name>.tar.xz and unpacked into `dest`."""
    name: str
    source: str          # live path the capture tool archives
    dest: str            # where it is unpacked (parent dir), config:/data:/~ prefixes
    credit: str = ""
    license: str = ""
    arcname: str = ""    # name inside the archive when it differs from the source's

    @property
    def member(self) -> str:
        import os
        return self.arcname or os.path.basename(self.source)


@dataclass
class Setting:
    id: str
    category: str
    title: str
    tldr: str
    why: str
    ops: list = field(default_factory=list)
    assets: list = field(default_factory=list)     # Asset names
    packages: list = field(default_factory=list)   # repo packages it needs
    session: list = field(default_factory=list)    # argv run once after next login
    default: bool = True
    icon: str = "preferences-desktop"
    same_pc_only: bool = False


ASSETS = {a.name: a for a in [
    Asset("aurorae-layan", "~/.local/share/aurorae/themes/Layan", "data:aurorae/themes",
          "Layan by vinceliuice — github.com/vinceliuice/Layan-kde", "GPL-3.0"),
    Asset("plasma-layan", "~/.local/share/plasma/desktoptheme/Layan", "data:plasma/desktoptheme",
          "Layan by vinceliuice — github.com/vinceliuice/Layan-kde", "GPL-3.0"),
    Asset("plasma-layan-steam", "~/.local/share/plasma/desktoptheme/Layan-Steam", "data:plasma/desktoptheme",
          "Goodborn's edit of Layan (darker, more solid popups)", "GPL-3.0"),
    Asset("laf-layan", "~/.local/share/plasma/look-and-feel/com.github.vinceliuice.Layan", "data:plasma/look-and-feel",
          "Layan by vinceliuice — github.com/vinceliuice/Layan-kde", "GPL-3.0"),
    Asset("colors-space", "~/.local/share/color-schemes/Space.colors", "data:color-schemes",
          "Space colour scheme — store.kde.org/p/2231777", "GPL-3.0"),
    Asset("icons-reversal", "~/.local/share/icons/Reversal", "data:icons",
          "Reversal icons by yeyushengfan258 — github.com/yeyushengfan258/Reversal-icon-theme", "GPL-3.0"),
    Asset("icons-reversal-dark", "~/.local/share/icons/Reversal-dark", "data:icons",
          "Reversal icons by yeyushengfan258 — github.com/yeyushengfan258/Reversal-icon-theme", "GPL-3.0"),
    Asset("gtk-flat-remix", "~/.themes/Flat-Remix-GTK-Blue-Dark", "~/.themes",
          "Flat Remix GTK by daniruiz — github.com/daniruiz/flat-remix-gtk", "GPL-3.0"),
    Asset("plasmoid-andromeda", "~/.local/share/plasma/plasmoids/AndromedaLauncher", "data:plasma/plasmoids",
          "Andromeda Launcher by EliverLara — github.com/EliverLara/AndromedaLauncher", "GPL-3.0"),
    Asset("plasmoid-panel-colorizer", "~/.local/share/plasma/plasmoids/luisbocanegra.panel.colorizer", "data:plasma/plasmoids",
          "Panel Colorizer by luisbocanegra — github.com/luisbocanegra/plasma-panel-colorizer", "GPL-3.0"),
    # source is read from the Icon= line of the user's kitty.desktop at capture time
    Asset("icon-kitty-dark", "desktop-icon:kitty.desktop", "data:icons/goodborn",
          "kitty icon by DinkDonk — github.com/DinkDonk/kitty-icon", "MIT", arcname="kitty-dark.png"),
]}


CATEGORIES = [
    ("Appearance", "preferences-desktop-theme", "How everything looks"),
    ("Panel", "preferences-desktop-display", "The taskbar at the bottom of the screen"),
    ("Windows", "preferences-system-windows", "Window effects, rules, desktops and tiling"),
    ("Shortcuts", "preferences-desktop-keyboard", "Keyboard and mouse shortcuts"),
    ("Behaviour", "preferences-system", "Session, power, files and default apps"),
    ("Privacy", "preferences-system-privacy", "What the desktop remembers"),
]


SETTINGS: list[Setting] = [

    # ═══════════════════════ Appearance ═══════════════════════
    Setting(
        "theme-window-borders", "Appearance", "Layan window borders",
        "Rounded, flat Layan title bars on every window.",
        "Thin, borderless title bars that match the Layan style and keep the focus on the content.",
        icon="preferences-system-windows-actions",
        assets=["aurorae-layan"],
        ops=[K("kwinrc", "org.kde.kdecoration2", "library"),
             KV("kwinrc", "org.kde.kdecoration2", "theme", "__aurorae__svg__Layan"),
             D("kwinrc", "org.kde.kdecoration2", "NoPlugin")],
    ),
    Setting(
        "theme-plasma-style", "Appearance", "Layan Steam Plasma style",
        "Layan panel and popup style, edited so popups are darker and nearly solid.",
        "Stock Layan popups are see-through enough that text over busy windows gets hard to read. "
        "This edit makes them a deep navy at 97 % opacity with a slightly stronger shadow.",
        icon="preferences-desktop-plasma-theme",
        assets=["plasma-layan", "plasma-layan-steam"],
        ops=[K("plasmarc", "Theme", "name")],
    ),
    Setting(
        "theme-colors", "Appearance", "Space colour scheme",
        "Deep navy dark colours. The accent colour follows your wallpaper.",
        "Space is darker and cooler than Breeze Dark, so it's easier on the eyes at night. "
        "Taking the accent from the wallpaper keeps highlights in tune with whatever background you pick.",
        icon="preferences-desktop-color",
        assets=["colors-space"],
        ops=[K("kdeglobals", "General", "ColorScheme"),
             K("kdeglobals", "General", "ColorSchemeHash"),
             K("kdeglobals", "General", "AccentColor"),
             K("kdeglobals", "General", "accentColorFromWallpaper"),
             K("kdeglobals", "KDE", "contrast"),
             K("kdeglobals", "KDE", "frameContrast"),
             K("kdeglobals", "KDE", "widgetStyle"),
             *[G("kdeglobals", g) for g in (
                 "ColorEffects:Disabled", "ColorEffects:Inactive", "Colors:Button",
                 "Colors:Complementary", "Colors:Selection", "Colors:Tooltip",
                 "Colors:View", "Colors:Window", "WM")]],
    ),
    Setting(
        "theme-icons", "Appearance", "Reversal icons",
        "Colourful, rounded macOS-style app and folder icons.",
        "Consistent, friendly icons that are easy to tell apart at a glance in the panel and launcher.",
        icon="preferences-desktop-icons",
        assets=["icons-reversal", "icons-reversal-dark"],
        ops=[K("kdeglobals", "Icons", "Theme")],
    ),
    Setting(
        "theme-cursor", "Appearance", "Breeze cursor",
        "The standard KDE Breeze mouse pointer.",
        "Crisp and familiar. (The old config pointed at a Layan cursor that was never installed, so KDE "
        "was already showing Breeze. This sets it on purpose.)",
        icon="input-mouse",
        ops=[KV("kcminputrc", "Mouse", "cursorTheme", "breeze_cursors"),
             {"op": "write", "path": "~/.icons/default/index.theme",
              "value": "[Icon Theme]\nName=Default\nComment=Default Cursor Theme\nInherits=breeze_cursors\n"}],
        session=[["gsettings", "set", "org.gnome.desktop.interface", "cursor-theme", "breeze_cursors"]],
    ),
    Setting(
        "theme-global", "Appearance", "Layan global theme",
        "Marks Layan as the global theme and installs it, so System Settings shows it as selected.",
        "Keeps System Settings' Global Theme page and its 'Defaults' button pointing at the Layan family "
        "instead of whatever the distro shipped.",
        icon="preferences-desktop-theme-global",
        assets=["laf-layan"],
        ops=[K("kdeglobals", "KDE", "LookAndFeelPackage"),
             F("config:kdedefaults/kdeglobals"), F("config:kdedefaults/kwinrc"),
             F("config:kdedefaults/plasmarc"), F("config:kdedefaults/ksplashrc"),
             F("config:kdedefaults/package")],
    ),
    Setting(
        "theme-gtk", "Appearance", "Flat Remix GTK theme",
        "GTK and GNOME (libadwaita) apps get a matching dark blue Flat Remix look.",
        "Without it, apps like GNOME Disks, Bazaar or Blanket show up in light grey Adwaita and look "
        "out of place on a dark KDE desktop.",
        icon="preferences-desktop-theme-applications",
        assets=["gtk-flat-remix"],
        ops=[F("config:gtk-3.0/settings.ini"), F("config:gtk-3.0/gtk.css"), F("config:gtk-3.0/colors.css"),
             F("config:gtk-4.0/settings.ini"), F("config:gtk-4.0/gtk.css"), F("config:gtk-4.0/colors.css"),
             F("config:xsettingsd/xsettingsd.conf"), F("config:gtkrc-2.0"), F("config:gtkrc"),
             {"op": "symlink", "path": "config:gtk-4.0/gtk-dark.css",
              "target": "~/.themes/Flat-Remix-GTK-Blue-Dark/gtk-4.0/gtk-dark.css"},
             # cursor in the GTK files follows the cursor setting above
             {"op": "set", "file": "gtk-3.0/settings.ini", "group": ["Settings"],
              "key": "gtk-cursor-theme-name", "value": "breeze_cursors"},
             {"op": "set", "file": "gtk-4.0/settings.ini", "group": ["Settings"],
              "key": "gtk-cursor-theme-name", "value": "breeze_cursors"}],
        session=[["gsettings", "set", "org.gnome.desktop.interface", "gtk-theme", "Flat-Remix-GTK-Blue-Dark"],
                 ["gsettings", "set", "org.gnome.desktop.interface", "icon-theme", "Reversal"],
                 ["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", "prefer-dark"]],
    ),
    Setting(
        "no-splash", "Appearance", "No splash screen",
        "Skips the loading animation after login and goes straight to the desktop.",
        "On a fast PC the splash only adds a few seconds of waiting.",
        icon="preferences-desktop-launch-feedback",
        ops=[K("ksplashrc", "KSplash", "Engine"), K("ksplashrc", "KSplash", "Theme")],
    ),
    Setting(
        "animation-speed", "Appearance", "Snappier animations",
        "Animations run at half the time: twice as fast as stock KDE, a bit calmer than CachyOS's 4×.",
        "Stock KDE feels sluggish, and CachyOS's default is so fast that effects flicker. 0.5 is the sweet spot.",
        icon="preferences-desktop-effects",
        ops=[K("kdeglobals", "KDE", "AnimationDurationFactor")],
    ),

    # ═══════════════════════ Panel ═══════════════════════
    Setting(
        "panel-layout", "Panel", "Bottom panel with Andromeda Launcher",
        "Floating 46 px bottom panel: Andromeda Launcher, pinned kitty / CachyOS Package Installer / "
        "file manager, system tray, clock and show-desktop.",
        "A centred, dock-like taskbar. Andromeda is a full-screen-feeling launcher with a greeting and app grid. "
        "Panel Colorizer makes the panel glassy, then solid when a window is maximised.",
        icon="preferences-desktop-display",
        assets=["plasmoid-andromeda", "plasmoid-panel-colorizer"],
        packages=["adwaita-fonts"],
        ops=[{"op": "panel", "ref": True},
             F("config:panel-colorizer/presets/Glass/settings.json")],
    ),
    Setting(
        "kitty-icon", "Panel", "kitty with the black-cat icon",
        "Kitty is the default terminal, uses the Adwaita Dark theme, and gets the black cat terminal icon.",
        "Kitty is fast and GPU-accelerated. The cat icon makes it easy to spot in the panel.",
        icon="utilities-terminal",
        assets=["icon-kitty-dark"],
        packages=["kitty"],
        ops=[F("data:applications/kitty.desktop"),
             K("kdeglobals", "General", "TerminalApplication"),
             K("kdeglobals", "General", "TerminalService"),
             F("config:kitty/kitty.conf"), F("config:kitty/current-theme.conf")],
    ),
    Setting(
        "notifications", "Panel", "Notifications bottom-right",
        "Notification pop-ups appear in the bottom-right corner, next to the clock.",
        "With a bottom panel, pop-ups should appear near the tray they come from.",
        icon="preferences-desktop-notification",
        ops=[K("plasmanotifyrc", "Notifications", "PopupPosition")],
    ),

    # ═══════════════════════ Windows ═══════════════════════
    Setting(
        "window-effects", "Windows", "Translucent and blurred windows",
        "Blur on. Inactive windows at 95 %, windows being moved or resized at 80 %. Menus, dialogs and fullscreen stay solid.",
        "A light see-through effect shows which window is focused and what's underneath while dragging. "
        "Menus, dialogs, games and videos stay fully opaque.",
        icon="preferences-desktop-effects",
        ops=[K("kwinrc", "Plugins", "blurEnabled"), K("kwinrc", "Plugins", "translucencyEnabled"),
             G("kwinrc", "Effect-translucency")],
    ),
    Setting(
        "window-rules", "Windows", "Window rules",
        "Picture-in-picture stays on top for Zen, Firefox and Brave. Kitty opens at 650×535 and 96 % opacity. "
        "mpv, Jellyfin and vm-curator stay fully opaque.",
        "Videos and video calls float over everything while you work. Kitty gets a small, slightly see-through "
        "window. Video players never turn see-through.",
        icon="preferences-system-windows-actions",
        ops=[F("config:kwinrulesrc")],
    ),
    Setting(
        "virtual-desktops", "Windows", "Two virtual desktops",
        "Two desktops side by side. Switching wraps around, and each monitor has its own desktops.",
        "One desktop for work and one for everything else. Wrap-around means Meta+Tab always "
        "flips between them.",
        icon="preferences-virtual-desktops",
        ops=[G("kwinrc", "Desktops"),
             K("kwinrc", "Windows", "RollOverDesktops"),
             K("kwinrc", "Windows", "PerOutputVirtualDesktops")],
    ),
    Setting(
        "tiling-layout", "Windows", "25 / 50 / 25 tiling layout",
        "Meta+T tile layout of three columns: narrow left, wide centre, narrow right, with 4 px gaps. "
        "Hold Shift while dragging to snap.",
        "On a wide monitor the main app sits in the centre at a comfortable reading width, "
        "with chat or music on the sides.",
        icon="view-split-left-right",
        ops=[{"op": "tiling", "ref": True}],
    ),
    Setting(
        "no-hot-corner", "Windows", "No top-left hot corner",
        "Moving the mouse into the top-left corner no longer opens Overview.",
        "It kept triggering by accident when reaching for menus and tabs.",
        icon="transform-move",
        ops=[K("kwinrc", "Effect-overview", "BorderActivate")],
    ),
    Setting(
        "xwayland-input", "Windows", "No input-capture prompts for Steam",
        "Steam and old-style tray icons can read input without asking every time.",
        "Steam Input and legacy tray apps otherwise trigger a permission dialog on every launch.",
        icon="input-gaming",
        ops=[K("kwinrc", "Xwayland", "XwaylandEisNoPromptApps")],
    ),
    Setting(
        "monitor-profile", "Windows", "Monitor mode (same PC only)",
        "Brings back the saved resolution, refresh rate and VRR setting, only if the exact same monitor is connected.",
        "Sets the high-refresh mode and VRR choice right away. On any other monitor it does nothing.",
        icon="video-display", same_pc_only=True,
        ops=[{"op": "monitor", "ref": True}],
    ),

    # ═══════════════════════ Shortcuts ═══════════════════════
    Setting(
        "shortcuts-windows", "Shortcuts", "Window shortcuts",
        "Meta+Q closes, Meta+Shift+Q kills a frozen app, Meta+F fullscreen, Meta+Space maximise.",
        "One-hand, tiling-WM-style keys. Meta+Q replaces the awkward Alt+F4. "
        "(Meta+Q no longer opens the Activity switcher.)",
        icon="preferences-system-windows-move",
        ops=[SC("kwin", "Window Close"), SC("kwin", "Kill Window"),
             SC("kwin", "Window Fullscreen"), SC("kwin", "Window Maximize"),
             SC("plasmashell", "manage activities")],
    ),
    Setting(
        "shortcuts-desktops", "Shortcuts", "Desktop switching",
        "Meta+Tab goes to the next desktop, Meta+Shift+Tab moves the window to the desktop on the right. Alt+Tab still switches windows.",
        "Tab-based desktop switching is faster than Ctrl+F1/F2, which are freed up for apps.",
        icon="preferences-virtual-desktops",
        ops=[SC("kwin", "Switch to Next Desktop"), SC("kwin", "Window One Desktop to the Right"),
             SC("kwin", "Walk Through Windows"), SC("kwin", "Walk Through Windows (Reverse)"),
             SC("kwin", "Switch to Desktop 1"), SC("kwin", "Switch to Desktop 2")],
    ),
    Setting(
        "shortcuts-apps", "Shortcuts", "App and system shortcuts",
        "Meta+B opens Zen Browser, Meta+N toggles Night Light, Ctrl+Alt+P shows the logout screen, "
        "Meta+A / Meta+Shift+A cycle activities. KRunner stays on Alt+F2.",
        "Quick launch keys for daily use. Unused defaults (Meta+6–9, Ctrl+F12, Alt+Space, Ctrl+B / Ctrl+G inside apps) "
        "are freed so apps and games can use them.",
        icon="preferences-desktop-keyboard-shortcut",
        ops=[K("kglobalshortcutsrc", ["services", "zen.desktop"], "_launch"),
             K("kglobalshortcutsrc", ["services", "org.kde.krunner.desktop"], "_launch"),
             SC("org_kde_powerdevil", "powerProfile"),
             SC("kwin", "Toggle Night Color"), SC("ksmserver", "Log Out"),
             SC("plasmashell", "next activity"), SC("plasmashell", "previous activity"),
             SC("plasmashell", "show dashboard"),
             *[SC("plasmashell", f"activate task manager entry {n}") for n in (6, 7, 8, 9)],
             G("kdeglobals", "Shortcuts")],
    ),
    Setting(
        "keyboard-layouts", "Shortcuts", "US + German keyboard, Alt+Shift to switch",
        "English (US) and German layouts, switched with Alt+Shift like on Windows.",
        "Typing in two languages with the muscle memory everyone already has.",
        icon="input-keyboard",
        ops=[G("kxkbrc", "Layout"),
             SC("KDE Keyboard Layout Switcher", "Switch to Next Keyboard Layout"),
             SC("KDE Keyboard Layout Switcher", "Switch to Last-Used Keyboard Layout")],
    ),
    Setting(
        "mute-keys", "Shortcuts", "Mute keys and mouse side buttons",
        "Alt+] mutes the microphone and Alt+\\ mutes the speakers. The two mouse side buttons send those keys.",
        "Instant push-to-mute from the mouse during calls and games, no hunting for the tray.",
        icon="audio-input-microphone-muted",
        ops=[SC("kmix", "mic_mute"), SC("kmix", "mute"), G("kcminputrc", ["ButtonRebinds", "Mouse"])],
    ),

    # ═══════════════════════ Behaviour ═══════════════════════
    Setting(
        "empty-session", "Behaviour", "Start with a clean desktop",
        "Login always starts with no apps open instead of reopening the last session.",
        "Faster, predictable logins. Autostart apps still start.",
        icon="system-log-out",
        ops=[K("ksmserverrc", "General", "loginMode")],
    ),
    Setting(
        "autostart-apps", "Behaviour", "Autostart apps",
        "Betterbird (mail), LocalSend (hidden, ready to receive) and GPU Screen Recorder's replay daemon start at login, if installed.",
        "Mail arrives, files can be received from the phone, and instant replay is armed without starting anything by hand.",
        icon="system-run",
        ops=[{"op": "autostart", "name": "eu.betterbird.Betterbird.desktop", "requires": "betterbird", "ref": True},
             {"op": "autostart", "name": "localsend_app.desktop", "requires": "/usr/lib/localsend/localsend", "ref": True},
             {"op": "autostart", "name": "gpu-screen-recorder-ui.desktop", "requires": "gsr-ui", "ref": True}],
    ),
    Setting(
        "power", "Behaviour", "Never auto-sleep on AC power",
        "A plugged-in PC never goes to sleep by itself.",
        "It's a desktop: downloads, streams, game servers and remote sessions should keep running.",
        icon="preferences-system-power-management",
        ops=[K("powerdevilrc", ["AC", "SuspendAndShutdown"], "AutoSuspendAction")],
    ),
    Setting(
        "night-light", "Behaviour", "Night Light on",
        "Screen colours get warmer after sunset (toggle with Meta+N).",
        "Less blue light in the evening is easier on the eyes and on sleep.",
        icon="redshift-status-on",
        ops=[K("kwinrc", "NightColor", "Active")],
    ),
    Setting(
        "file-manager", "Behaviour", "Dolphin and file handling",
        "Dolphin has no menu bar, no selection toggles, no 'close all tabs?' prompt, and opens fresh. "
        "Moving to Trash doesn't ask, deleting does. Trash is capped at 10 % of the disk. Scripts run on double-click.",
        "A cleaner file manager with fewer pointless prompts. The confirmation stays on permanent "
        "delete, where it matters.",
        icon="system-file-manager",
        ops=[K("dolphinrc", "General", "ConfirmClosingMultipleTabs"),
             K("dolphinrc", "General", "RememberOpenedTabs"),
             K("dolphinrc", "General", "ShowSelectionToggle"),
             K("dolphinrc", "MainWindow", "MenuBar"),
             G("dolphinrc", "KFileDialog Settings"),
             G("kiorc", "Confirmations"), G("kiorc", "Executable scripts"),
             {"op": "group", "file": "ktrashrc", "group": ["@HOME@/.local/share/Trash"], "ref": True},
             G("xdg-desktop-portal-kderc", "KFileDialog Settings")],
    ),
    Setting(
        "automount-off", "Behaviour", "KDE auto-mount off",
        "KDE no longer mounts every drive it sees by itself.",
        "Data drives are mounted on boot through GNOME Disks / fstab, at fixed paths that games and backups rely on.",
        icon="drive-harddisk",
        ops=[K("kded5rc", "Module-device_automounter", "autoload")],
    ),
    Setting(
        "default-apps", "Behaviour", "Default apps",
        "Web links → Zen Browser, video → mpv, music → Namida, PDF → Okular, mail links → Betterbird.",
        "Opens each file type in the app that suits it best. Apps that aren't installed yet start working as soon as they are.",
        icon="preferences-desktop-default-applications",
        ops=[{"op": "mimeapps", "ref": True}],
    ),
    Setting(
        "bluetooth-off", "Behaviour", "Bluetooth starts off",
        "The Bluetooth radio is off at login. Turn it on from the tray when needed.",
        "It's rarely used on this PC. Keeping it off saves power and keeps the device from being discoverable.",
        icon="preferences-system-bluetooth",
        ops=[K("bluedevilglobalrc", "General", "bluetoothBlocked")],
    ),

    # ═══════════════════════ Privacy ═══════════════════════
    Setting(
        "no-recent-docs", "Privacy", "Don't remember opened files",
        "KDE stops keeping a history of opened documents and apps.",
        "No 'recent files' lists showing up in the launcher, file dialogs or screen shares.",
        icon="document-open-recent",
        ops=[K("kactivitymanagerd-pluginsrc", "Plugin-org.kde.ActivityManager.Resources.Scoring", "what-to-remember")],
    ),
    Setting(
        "clipboard-private", "Privacy", "Clipboard without history",
        "The clipboard keeps only the current item and forgets it at logout.",
        "Copied passwords and private text don't pile up in clipboard history.",
        icon="edit-paste",
        ops=[K("klipperrc", "General", "KeepClipboardContents"), K("klipperrc", "General", "MaxClipItems")],
    ),
]


SETTINGS_BY_ID = {s.id: s for s in SETTINGS}


# Special captured blocks described here so `capture` knows what to read.
TILING_DESKTOP_KEYS = ("padding", "tiles")
DEFAULT_APP_MIMES_SKIP = (
    # registered by the apps themselves, or tied to software not in this profile
    "CiscoPacketTracer", "claude", "anytype", "opencode", "userapp-",
)
