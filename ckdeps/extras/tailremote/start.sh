#!/bin/sh
# Starts the TailRemote host. Installed by CKDEPS.
# Tailscale's HTTPS address is used when the tailnet has HTTPS switched on.
# If it doesn't, asking for it would only fail every few seconds, so it's left
# out and the private link (http://<tailscale address>:7444/?token=…) is used.
if tailscale status --json 2>/dev/null | grep -q '"CertDomains": *\['; then
    exec /usr/bin/tailremote up
fi
exec /usr/bin/tailremote up --no-serve
