"""One sudo password for the whole run.

The password is checked once, then kept in a private RAM-only file
($XDG_RUNTIME_DIR, mode 0600 inside a 0700 folder) and handed to sudo through
a tiny SUDO_ASKPASS helper.  Every privileged command — pacman, flatpak, and
the sudo calls yay/paru make internally — gets it from there, so nothing ever
prompts again and the password never appears in a command line or in the
environment of build scripts.  The folder is wiped when the run ends.
"""

from __future__ import annotations

import atexit
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


class Privilege:
    def __init__(self):
        self._dir: Path | None = None
        self.askpass: Path | None = None
        self.ready = False

    # ── checking ──
    @staticmethod
    def verify(password: str, timeout: float = 20) -> bool:
        """True if `password` is a valid sudo password for this user."""
        try:
            proc = subprocess.run(
                ["sudo", "-S", "-k", "-p", "", "-v"],
                input=password + "\n", text=True, capture_output=True, timeout=timeout,
            )
            return proc.returncode == 0
        except Exception:
            return False

    @staticmethod
    def has_sudo() -> bool:
        return shutil.which("sudo") is not None

    # ── lifecycle ──
    def start(self, password: str):
        self.close()
        base = os.environ.get("XDG_RUNTIME_DIR")
        if not base or not os.path.isdir(base):
            base = None
        self._dir = Path(tempfile.mkdtemp(prefix="ckdeps-", dir=base))
        os.chmod(self._dir, 0o700)
        secret = self._dir / "pw"
        fd = os.open(secret, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(password + "\n")
        self.askpass = self._dir / "askpass"
        self.askpass.write_text(f"#!/bin/sh\nexec cat '{secret}'\n")
        os.chmod(self.askpass, 0o700)
        self.ready = True
        atexit.register(self.close)

    def close(self):
        if self._dir and self._dir.exists():
            pw = self._dir / "pw"
            try:
                if pw.exists():
                    size = pw.stat().st_size
                    with open(pw, "r+b") as f:
                        f.write(b"\0" * size)
            except OSError:
                pass
            shutil.rmtree(self._dir, ignore_errors=True)
        self._dir = None
        self.askpass = None
        self.ready = False

    # ── use ──
    def env(self) -> dict:
        env = dict(os.environ)
        if self.askpass:
            env["SUDO_ASKPASS"] = str(self.askpass)
        return env

    def wrap(self, argv: list[str]) -> list[str]:
        return ["sudo", "-A", *argv] if self.ready else ["sudo", *argv]

    def aur_argv(self, helper: str, args: list[str]) -> list[str]:
        """yay/paru command that uses the askpass helper for its own sudo calls."""
        if self.ready:
            return [helper, "--sudoflags", "-A", *args]
        return [helper, *args]
