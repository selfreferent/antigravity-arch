# SPDX-License-Identifier: 0BSD
pkgname=antigravity-official-bin
pkgver=2.33.0
pkgrel=1
_build=4731201358004224
_sha256=a73387b229c6b1f5288860731133c5b26e153340eaed96d865032cd8a8535050
pkgdesc='Google Antigravity desktop app packaged for Artix and Arch'
arch=('x86_64')
url='https://antigravity.google'
license=('unknown')
provides=("antigravity=${pkgver}")
conflicts=('antigravity')
depends=(
    'alsa-lib' 'at-spi2-core' 'cairo' 'dbus' 'expat' 'glib2' 'glibc>=2.28'
    'gtk3' 'libcups' 'libgcc' 'libudev.so' 'libx11' 'libxcb' 'libxcomposite'
    'libxdamage' 'libxext' 'libxfixes' 'libxkbcommon' 'libxrandr' 'mesa'
    'nspr' 'nss' 'pango' 'xdg-utils'
)
makedepends=('python' 'binutils')
optdepends=('git: Git workflows' 'libsecret: desktop credential storage'
            'libnotify: desktop notifications' 'openssh: SSH workspaces')
_archive="Antigravity-${pkgver}-${_build}-linux-x64.tar.gz"
source=('upstream.py' 'upstream-layout.json' 'antigravity' 'antigravity.desktop')
sha256sums=('461470bf627dabd4ef1dfaa6acb5a70134d8d31f105b38a3cfa521295d50def7' '9ee3259dadd19910f0081f1ba405b8721b66572f2e75ef61b4ceb50267606a66' '99167652ceca1cc2da4981b6c3ee0e7d5cda60168f14eae244e8f1509cc29774' '7d0e72da66cbd3cf965616ee34388cb5824fa60c7e6f7b6e0958755b296be0c3')
source_x86_64=("${_archive}::https://storage.googleapis.com/antigravity-public/antigravity-hub/${pkgver}-${_build}/linux-x64/Antigravity.tar.gz")
sha256sums_x86_64=("${_sha256}")
noextract=("${_archive}")
options=('!strip' '!debug')

package() {
    local work
    work=$(mktemp -d "$srcdir/antigravity-package.XXXXXXXX") || return 1
    python "$srcdir/upstream.py" stage "$srcdir/$_archive" "$pkgver" "$srcdir/upstream-layout.json" "$work" || return 1
    install -d "$pkgdir/usr/lib"
    mv "$work/Antigravity-x64" "$pkgdir/usr/lib/antigravity"
    install -Dm755 "$srcdir/antigravity" "$pkgdir/usr/bin/antigravity"
    install -Dm644 "$srcdir/antigravity.desktop" "$pkgdir/usr/share/applications/antigravity.desktop"
    install -Dm644 "$work/icon.png" "$pkgdir/usr/share/icons/hicolor/512x512/apps/antigravity.png"
    # A root-owned package tree and Chromium's namespace sandbox protect the app.
    rmdir "$work" || return 1
}
