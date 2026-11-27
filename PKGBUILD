# Maintainer: Goodborn <goodborn@users.noreply.github.com>
# Local PKGBUILD — install from current directory (for testing)
pkgname=ckdeps
pkgver=2.0.0
pkgrel=1
pkgdesc="Set up a fresh Arch-based KDE install: apps, tweaks and the Goodborn KDE look"
arch=('any')
url="https://github.com/Goodborn/ckdeps-personal"
license=('GPL-3.0-or-later')
depends=(
    'python'
    'python-gobject'
    'gtk4'
    'libadwaita'
    'librsvg'
    'flatpak'
    'pacman'
)
optdepends=(
    'yay: AUR package installation support'
    'paru: Alternative AUR helper'
)

package() {
    cd "${startdir}"
    make DESTDIR="${pkgdir}" install
}
