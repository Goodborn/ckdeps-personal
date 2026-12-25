"""Open ports in whichever firewall the PC uses: ufw, firewalld, or none."""

from __future__ import annotations

import re
import shutil


def kind() -> str | None:
    """'ufw', 'firewalld' or None. ufw counts even while switched off, so the
    rule is there if it's ever turned on."""
    if shutil.which("ufw"):
        return "ufw"
    if shutil.which("firewall-cmd"):
        return "firewalld"
    return None


def active(ctx) -> bool:
    fw = kind()
    if fw == "ufw":
        code, out = ctx.run(["ufw", "status"], sudo=True)
        return code == 0 and re.search(r"^Status: active", out, re.M) is not None
    if fw == "firewalld":
        return ctx.run(["firewall-cmd", "--state"], sudo=True)[0] == 0
    return False


def _firewalld(ctx, *args) -> bool:
    """Save a firewalld rule and use it straight away."""
    if ctx.run(["firewall-cmd", "--state"], sudo=True)[0] == 0:
        return (ctx.run(["firewall-cmd", "--permanent", *args], sudo=True)[0] == 0
                and ctx.run(["firewall-cmd", "--reload"], sudo=True)[0] == 0)
    return ctx.run(["firewall-offline-cmd", *args], sudo=True)[0] == 0


def allow_from_subnet(ctx, subnet: str, port: str, protos=("tcp", "udp")) -> bool:
    for proto in protos:
        if kind() == "ufw":
            ok = ctx.run(["ufw", "allow", "from", subnet, "to", "any", "port", port, "proto", proto], sudo=True)[0] == 0
        else:
            ok = _firewalld(ctx, f"--add-rich-rule=rule family=ipv4 source address={subnet} "
                                 f"port port={port} protocol={proto} accept")
        if not ok:
            return False
    return True


def allow_on_interface(ctx, iface: str, ports: dict[str, str], name: str) -> bool:
    """ports: {'tcp': '7443-7444', ...}. Nothing is opened on other networks."""
    if kind() == "ufw":
        return all(ctx.run(["ufw", "allow", "in", "on", iface, "to", "any", "port", rng.replace("-", ":"),
                            "proto", proto, "comment", name], sudo=True)[0] == 0
                   for proto, rng in ports.items())
    running = ctx.run(["firewall-cmd", "--state"], sudo=True)[0] == 0
    query = ["firewall-cmd", "--permanent"] if running else ["firewall-offline-cmd"]
    # Respect a zone the interface is already in; otherwise give it its own.
    code, zone = ctx.run([*query, f"--get-zone-of-interface={iface}"], sudo=True)
    zone = zone.strip().splitlines()[-1] if code == 0 and zone.strip() else ""
    if not re.fullmatch(r"[\w-]+", zone):
        zone = "tailscale"
        _, zones = ctx.run([*query, "--get-zones"], sudo=True)
        if zone not in zones.split() and ctx.run([*query, f"--new-zone={zone}"], sudo=True)[0] != 0:
            return False
        if running and ctx.run(["firewall-cmd", "--reload"], sudo=True)[0] != 0:
            return False
        if not _firewalld(ctx, f"--zone={zone}", f"--add-interface={iface}"):
            return False
    return all(_firewalld(ctx, f"--zone={zone}", f"--add-port={rng}/{proto}") for proto, rng in ports.items())
