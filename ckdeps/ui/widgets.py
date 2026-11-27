"""Shared widgets and motion helpers."""

from __future__ import annotations

import hashlib
import threading
import urllib.request
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402


def animations_on() -> bool:
    s = Gtk.Settings.get_default()
    return bool(s and s.props.gtk_enable_animations)


def tween(widget, setter, start, end, ms=380, easing=Adw.Easing.EASE_OUT_CUBIC, done=None):
    """Animate any numeric property; honours the 'reduce animations' setting."""
    target = Adw.CallbackAnimationTarget.new(setter)
    anim = Adw.TimedAnimation.new(widget, start, end, ms, target)
    anim.set_easing(easing)
    if done:
        anim.connect("done", lambda *_: done())
    anim.play()
    return anim


def enter(widgets, delay=60, step=55, ms=420):
    """Staggered fade-in using libadwaita animations (they finish instantly
    if a widget isn't on screen, so nothing can ever stay invisible)."""
    widgets = list(widgets)
    if not animations_on():
        for w in widgets:
            w.set_opacity(1)
        return
    for w in widgets:
        w.set_opacity(0)

    def start(w):
        tween(w, w.set_opacity, w.get_opacity(), 1.0, ms=ms)
        return False

    for i, w in enumerate(widgets):
        GLib.timeout_add(delay + i * step, start, w)

    def ensure_visible():
        # safety net: if the frame clock stalled (window hidden, remote
        # display…), never leave content invisible
        for w in widgets:
            if w.get_opacity() < 1:
                w.set_opacity(1)
        return False

    GLib.timeout_add(delay + len(widgets) * step + ms + 600, ensure_visible)


def shake(widget):
    if not animations_on():
        return
    widget.remove_css_class("shake")
    GLib.idle_add(lambda: widget.add_css_class("shake") or False)
    GLib.timeout_add(520, lambda: widget.remove_css_class("shake") or False)


def spinner() -> Gtk.Widget:
    if hasattr(Adw, "Spinner"):
        return Adw.Spinner()
    s = Gtk.Spinner()
    s.start()
    return s


def label(text="", classes=(), xalign=0.0, wrap=False, **kw) -> Gtk.Label:
    lb = Gtk.Label(label=text, xalign=xalign, wrap=wrap, **kw)
    if wrap:
        lb.set_wrap_mode(2)  # WORD_CHAR
    for c in classes:
        lb.add_css_class(c)
    return lb


def pill(text, kind="neutral") -> Gtk.Label:
    lb = Gtk.Label(label=text)
    lb.add_css_class("pill")
    lb.add_css_class(f"pill-{kind}")
    lb.set_valign(Gtk.Align.CENTER)
    return lb


# ── step indicator in the header ─────────────────────────────────────

class Steps(Gtk.Box):
    STEPS = ("Welcome", "Choose", "Install", "Done")

    def __init__(self):
        super().__init__(spacing=4, valign=Gtk.Align.CENTER)
        self.add_css_class("steps")
        self.items = []
        for i, name in enumerate(self.STEPS):
            if i:
                sep = Gtk.Box(valign=Gtk.Align.CENTER)
                sep.add_css_class("step-line")
                self.append(sep)
            b = Gtk.Box(spacing=6)
            b.add_css_class("step")
            num = Gtk.Label(label=str(i + 1))
            num.add_css_class("step-num")
            b.append(num)
            b.append(Gtk.Label(label=name))
            self.append(b)
            self.items.append(b)
        self.set_active(0)

    def set_active(self, idx):
        for i, b in enumerate(self.items):
            for c in ("active", "done"):
                b.remove_css_class(c)
            if i < idx:
                b.add_css_class("done")
            elif i == idx:
                b.add_css_class("active")


# ── app icons: icon theme first, then a cached favicon, then a symbol ──

_CACHE = Path(GLib.get_user_cache_dir()) / "ckdeps" / "icons"
_lock = threading.Lock()
_failed: set[str] = set()


def app_icon(names: list[str], domain: str | None, fallback: str, size=32) -> Gtk.Image:
    img = Gtk.Image(pixel_size=size)
    img.add_css_class("app-icon")
    theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
    for n in names:
        if n and theme.has_icon(n):
            img.set_from_icon_name(n)
            return img
    img.set_from_icon_name(fallback)
    if not domain or domain in ("github.com",) or domain in _failed:
        return img
    _CACHE.mkdir(parents=True, exist_ok=True)
    cached = _CACHE / (hashlib.sha1(domain.encode()).hexdigest()[:16] + ".png")

    def apply(data: bytes):
        try:
            tex = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
            img.set_from_paintable(tex)
        except GLib.Error:
            pass
        return False

    if cached.exists():
        apply(cached.read_bytes())
        return img

    def fetch():
        with _lock:  # one request at a time, gentle on the icon service
            try:
                req = urllib.request.Request(f"https://icon.horse/icon/{domain}",
                                             headers={"User-Agent": "ckdeps"})
                with urllib.request.urlopen(req, timeout=6) as r:
                    data = r.read()
                if len(data) > 200:
                    cached.write_bytes(data)
                    GLib.idle_add(apply, data)
            except Exception:
                _failed.add(domain)

    threading.Thread(target=fetch, daemon=True).start()
    return img
