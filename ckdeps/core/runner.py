"""Task model + sequential runner, shared by the GUI and the terminal mode.

A Task is one visible line in the progress list.  The runner executes the
selected tasks one by one in a worker thread and reports through plain
callbacks; the GUI wraps those in GLib.idle_add, the CLI prints them.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from .privilege import Privilege

OK, SKIPPED, FAILED, CANCELLED = "ok", "skipped", "failed", "cancelled"


class Cancelled(Exception):
    pass


@dataclass
class Task:
    id: str
    title: str
    group: str
    run: Callable[["Context"], tuple[str, str]]   # -> (status, message)
    subtitle: str = ""
    icon: str = "emblem-system-symbolic"
    weight: float = 1.0          # relative duration, for the progress bar
    status: str = ""
    message: str = ""
    seconds: float = 0.0


class Log:
    """Live log in ~/.local/state/ckdeps/logs; copied to ~/ckdeps-logs at the end."""

    def __init__(self, enabled: bool = True):
        self._lock = threading.Lock()
        self.path = None
        if not enabled:
            return
        state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
        self.dir = state / "ckdeps" / "logs"
        self.path = None
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            for old in sorted(self.dir.glob("ckdeps-*.log"))[:-9]:
                old.unlink(missing_ok=True)
            self.path = self.dir / f"ckdeps-{datetime.now():%Y%m%d-%H%M%S}.log"
            self.path.touch()
        except OSError:
            self.path = None

    def write(self, line: str):
        if not self.path:
            return
        with self._lock:
            try:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            except OSError:
                pass

    def finalize(self) -> Path | None:
        if not self.path:
            return None
        try:
            dest_dir = Path.home() / "ckdeps-logs"
            dest_dir.mkdir(exist_ok=True)
            for old in sorted(dest_dir.glob("ckdeps-*.log"))[:-9]:
                old.unlink(missing_ok=True)
            dest = dest_dir / self.path.name
            shutil.copy2(self.path, dest)
            return dest
        except OSError:
            return self.path


@dataclass
class Context:
    """What a task gets to do its work."""
    priv: Privilege
    log: Log
    emit: Callable[[str], None]
    cancel_event: threading.Event
    shared: dict = field(default_factory=dict)
    _proc: subprocess.Popen | None = None

    def say(self, line: str):
        self.log.write(line)
        self.emit(line)

    def run(self, argv: list[str], sudo=False, env=None, cwd=None, input_text=None) -> tuple[int, str]:
        """Run a command, streaming output to the log. Returns (code, output)."""
        if self.cancel_event.is_set():
            raise Cancelled()
        if sudo:
            argv = self.priv.wrap(argv)
        environment = env or self.priv.env()
        environment.setdefault("LC_ALL", "C.UTF-8")
        self.say("$ " + " ".join(a if " " not in a else repr(a) for a in argv))
        try:
            proc = subprocess.Popen(
                argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
                text=True, bufsize=1, env=environment, cwd=cwd, start_new_session=True,
                errors="replace",
            )
        except FileNotFoundError:
            self.say(f"command not found: {argv[0]}")
            return 127, ""
        self._proc = proc
        if input_text is not None:
            try:
                proc.stdin.write(input_text)
                proc.stdin.close()
            except OSError:
                pass
        out = []
        for line in iter(proc.stdout.readline, ""):
            line = line.rstrip("\n")
            out.append(line)
            self.say(line)
        proc.wait()
        self._proc = None
        return proc.returncode, "\n".join(out)

    def kill(self):
        p = self._proc
        if p and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGTERM)
                p.wait(timeout=8)
            except Exception:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except Exception:
                    pass


class Runner:
    """Runs tasks sequentially in a background thread.

    Callbacks (called from the worker thread):
        on_start(task, index, total)
        on_line(text)
        on_done(task, index, total)
        on_finish(tasks, log_path)
    """

    def __init__(self, priv: Privilege, on_start=None, on_line=None, on_done=None, on_finish=None,
                 log: bool = True):
        self.priv = priv
        self.on_start = on_start or (lambda *a: None)
        self.on_line = on_line or (lambda *a: None)
        self.on_done = on_done or (lambda *a: None)
        self.on_finish = on_finish or (lambda *a: None)
        self.cancel_event = threading.Event()
        self.busy = False
        self.log = Log(enabled=log)
        self.ctx: Context | None = None
        self._thread: threading.Thread | None = None

    def start(self, tasks: list[Task], shared: dict | None = None):
        self.busy = True
        self.cancel_event.clear()
        self.ctx = Context(self.priv, self.log, self.on_line, self.cancel_event, shared or {})
        self._thread = threading.Thread(target=self._work, args=(tasks,), daemon=True)
        self._thread.start()

    def stop_after_current(self):
        self.cancel_event.set()

    def force_stop(self):
        self.cancel_event.set()
        if self.ctx:
            self.ctx.kill()

    def join(self):
        if self._thread:
            self._thread.join()

    def _work(self, tasks: list[Task]):
        total = len(tasks)
        for i, task in enumerate(tasks):
            if self.cancel_event.is_set():
                task.status, task.message = CANCELLED, "Not started"
                self.on_done(task, i, total)
                continue
            self.on_start(task, i, total)
            self.ctx.say(f"── {task.title} ──")
            t0 = time.monotonic()
            try:
                task.status, task.message = task.run(self.ctx)
            except Cancelled:
                task.status, task.message = CANCELLED, "Stopped"
            except Exception as e:  # a bug in one task must never kill the run
                task.status, task.message = FAILED, f"Unexpected error: {e}"
                self.ctx.say(f"!! {e!r}")
            task.seconds = time.monotonic() - t0
            self.ctx.say(f"   → {task.status}: {task.message}")
            self.on_done(task, i, total)
        self.busy = False
        path = self.log.finalize()
        self.on_finish(tasks, path)
