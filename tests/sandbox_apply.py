"""Simulate a fresh CachyOS user and run the full KDE restore in a sandbox.

Nothing touches the real home folder: HOME and all XDG dirs point into a
temp dir seeded from /etc/skel (what a brand-new user gets).  Then every
captured value is checked against the result.

    python3 tests/sandbox_apply.py [--keep]
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
keep = "--keep" in sys.argv
root = Path(tempfile.mkdtemp(prefix="ckdeps-sandbox-"))
home = root / "home" / "jordan"
shutil.copytree("/etc/skel", home, symlinks=True)
# a fresh first login also creates these
(home / ".config").mkdir(exist_ok=True)
(home / ".config/kactivitymanagerdrc").write_text("[activities]\n11111111-2222-3333-4444-555555555555=Default\n")
(home / ".config/kwinoutputconfig.json").write_text(json.dumps([
    {"name": "outputs", "data": [{"uuid": "aaaaaaaa-0000-0000-0000-000000000001", "edidIdentifier": "SAM 4106 999 50 2020 0",
                                  "edidHash": "x", "vrrPolicy": "Automatic", "scale": 1.25}]},
    {"name": "setups", "data": []}]))

env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
           XDG_DATA_HOME=str(home / ".local/share"), XDG_STATE_HOME=str(home / ".local/state"),
           XDG_CURRENT_DESKTOP="KDE", PYTHONPATH=str(REPO), PYTHONDONTWRITEBYTECODE="1")
env.pop("XDG_RUNTIME_DIR", None)

code = r'''
from ckdeps.kde.catalog import SETTINGS
from ckdeps.kde.engine import Profile, assets_task, queue_task
from ckdeps.core.runner import Runner
from ckdeps.core.privilege import Privilege
p = Profile()
sel = [s for s in SETTINGS if s.default]
tasks = [assets_task(sel), queue_task(sel, p)]
r = Runner(Privilege()); r.start(tasks); r.join()
for t in tasks: print("TASK", t.title, t.status, t.message)
'''
subprocess.run([sys.executable, "-c", code], env=env, check=True)
# simulate next login: run the env script exactly like startplasma would (sourced by sh)
script = home / ".config/plasma-workspace/env/ckdeps-kde-apply.sh"
assert script.exists(), "env hook missing"
subprocess.run(["sh", "-c", f'. "{script}"'], env=env, check=True)
assert not script.exists(), "env hook did not remove itself"

check = r'''
import json, sys
from ckdeps.kde.catalog import SETTINGS
from ckdeps.kde.engine import Profile
from ckdeps.kde import applier
from ckdeps.kde.applier import KConfig
p = Profile(); bad = 0
for s in SETTINGS:
    if not s.default: continue
    plan = p.plan_for(s)
    for op in plan["ops"]:
        k = op["op"]
        if k == "set":
            got = KConfig(applier.rc(op["file"])).get(op["group"], op["key"])
            if got != op["value"]: bad += 1; print("MISMATCH", s.id, op["file"], op["group"], op["key"], repr(got), "!=", repr(op["value"]))
        elif k == "group":
            got = KConfig(applier.rc(op["file"])).group_items(op["group"])
            if got != op["items"]: bad += 1; print("MISMATCH group", s.id, op["file"], op["group"], got, op["items"])
        elif k == "write" and not op["path"].endswith("settings.ini"):  # cursor key is edited after the write
            path = applier.expand(op["path"])
            if path.read_text() != op["content"]: bad += 1; print("MISMATCH file", path)
print("RESULT", json.loads((applier.STATE_DIR / "last-result.json").read_text()))
kw = KConfig(applier.rc("kwinrc"))
print("deco theme:", kw.get("org.kde.kdecoration2", "theme"), "| skel NoPlugin removed:", kw.get("org.kde.kdecoration2","NoPlugin") is None)
print("cursor:", KConfig(applier.rc("kcminputrc")).get("Mouse","cursorTheme"))
print("tiling groups:", [h for h in kw.headers() if h.startswith("[Tiling]")])
ap = KConfig(applier.rc("plasma-org.kde.plasma.desktop-appletsrc"))
panels = [h for h in ap.headers() if h.count("][")==1 and ap.group_items(h.strip("[]").split("][")).get("plugin")=="org.kde.panel"]
print("panels:", panels, "| desktop containments kept:", [h for h in ap.headers() if h.count("][")==1 and ap.group_items(h.strip("[]").split("][")).get("plugin")=="org.kde.plasma.folder"])
print("greeting:", [v for h in ap.headers() for k,v in ap.group_items(h.strip("[]").split("][")).items() if k=="customGreeting"])
print("monitor:", json.loads(applier.rc("kwinoutputconfig.json").read_text())[0]["data"][0].get("vrrPolicy"))
print("mismatches:", bad)
sys.exit(1 if bad else 0)
'''
rc = subprocess.run([sys.executable, "-c", check], env=env).returncode

# undo: queue it, "log in" again, and the skel kwinrc must be back
subprocess.run([sys.executable, "-m", "ckdeps", "kde", "undo"], env=env, check=True)
subprocess.run(["sh", "-c", f'. "{script}"'], env=env, check=True)
# (or gone again, on systems whose fresh user doesn't have one)
fresh, now = Path("/etc/skel/.config/kwinrc"), home / ".config/kwinrc"
undo_ok = now.read_bytes() == fresh.read_bytes() if fresh.exists() else not now.exists()
print("undo restored fresh kwinrc:", undo_ok)
rc = rc or (0 if undo_ok else 1)
leak = subprocess.run(["grep", "-rIl", str(Path.home()), str(home)], capture_output=True, text=True).stdout
print("real-home leaks into sandbox:", leak.strip() or "none")
print("sandbox:", root)
if not keep:
    shutil.rmtree(root)
sys.exit(rc)
