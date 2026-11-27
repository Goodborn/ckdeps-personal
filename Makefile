PREFIX  ?= /usr
DESTDIR ?=
LIBDIR   = $(PREFIX)/lib/ckdeps
BINDIR   = $(PREFIX)/bin
DATADIR  = $(PREFIX)/share

.PHONY: run demo deps install uninstall test check-private

run:
	python3 -m ckdeps

demo:            ## walk through the app without changing anything
	python3 -m ckdeps --demo

deps:
	@command -v pacman >/dev/null && sudo pacman -S --needed --noconfirm python python-gobject gtk4 libadwaita || true

install:
	install -dm755 "$(DESTDIR)$(LIBDIR)"
	cp -r --no-preserve=ownership ckdeps "$(DESTDIR)$(LIBDIR)/"
	find "$(DESTDIR)$(LIBDIR)" -name __pycache__ -prune -exec rm -r {} +
	install -Dm755 bin/ckdeps "$(DESTDIR)$(BINDIR)/ckdeps"
	install -Dm644 data/com.goodborn.ckdeps.desktop "$(DESTDIR)$(DATADIR)/applications/com.goodborn.ckdeps.desktop"
	install -Dm644 data/com.goodborn.ckdeps.svg "$(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps/com.goodborn.ckdeps.svg"
	install -Dm644 data/com.goodborn.ckdeps.metainfo.xml "$(DESTDIR)$(DATADIR)/metainfo/com.goodborn.ckdeps.metainfo.xml"

uninstall:
	rm -r "$(DESTDIR)$(LIBDIR)/ckdeps"
	rmdir --ignore-fail-on-non-empty "$(DESTDIR)$(LIBDIR)"
	rm -f "$(DESTDIR)$(BINDIR)/ckdeps" \
	      "$(DESTDIR)$(DATADIR)/applications/com.goodborn.ckdeps.desktop" \
	      "$(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps/com.goodborn.ckdeps.svg" \
	      "$(DESTDIR)$(DATADIR)/metainfo/com.goodborn.ckdeps.metainfo.xml"

test:            ## simulated fresh user in a temp folder — never touches your home
	python3 tests/sandbox_apply.py

check-private:   ## fail if your home path or hostname slipped into the repo
	@! git grep -n -I -e "$$HOME" -e "$$(cat /etc/hostname 2>/dev/null || echo __none__)" -- . ':!*.tar.xz' || (echo "private info found"; exit 1)
	@echo "no private paths found"
