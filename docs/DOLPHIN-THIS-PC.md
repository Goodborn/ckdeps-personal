# "This PC" for Dolphin (optional)

A Windows-style **This PC** page in Dolphin: every drive with a usage bar, solid-state
drives, hard drives, USB sticks and network places in their own groups.
**Super + E** opens straight on it.

![This PC with the layout picker](../ckdeps/resources/previews/dolphin-thispc.png)

## Six layouts

The **view settings** button (top right of Dolphin) switches layouts while you are on
This PC. Its little arrow opens a picker with a preview of each one. On every other
folder the button works exactly as before.

![The six layouts](images/dolphin-thispc-layouts.png)

Fill rows · Big numbers · Segments · Table · Chips · Watermark

## What else it does

- Bars turn red when a drive is 85% full or more.
- Drives that are not mounted are dimmed; opening one mounts it (same as clicking it in the sidebar).
- Right-click a drive: Open, Open in New Tab, Mount, Unmount, Eject, Properties.
- Opening a drive is instant; cards fade in and bars fill with a short animation (off if you turn animations off in KDE).
- Works on any PC: drive types come from the kernel, the drive list from the same source as Dolphin's sidebar.

## Install

In the app: **Tweaks → Dolphin: This PC drive page**. Or in a terminal:

```
ckdeps thispc install
```

It downloads the source of the Dolphin version you have, adds the This PC page,
builds it (a few minutes) and installs it **for your user only**.

## Safety

- Never needs root for itself and never writes outside your home folder
  (the app may ask for your password once to install missing build tools).
- Checks every requirement first. The new build is started in a test run before it
  replaces anything. If any step fails, nothing changes.
- The `dolphin` launcher falls back to the normal system Dolphin if this build is
  ever missing or broken, so Super+E and "open folder" keep working.
- Files it replaces are backed up and put back on uninstall.
- After a Dolphin update, the app shows the tweak as not done again; run it once to
  rebuild for the new version.

## Undo

```
ckdeps thispc uninstall
```

Removes the build, the launcher and the This PC entry in Places. Reopen Dolphin to get
the system version back.

## Settings

In `~/.config/dolphinrc`, group `[ThisPc]`:

| Key | Meaning |
|---|---|
| `OpenOnStartup=false` | open Home instead of This PC when Dolphin starts |
| `Layout=` | last chosen layout (set by the button) |
