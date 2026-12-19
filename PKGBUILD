# SPDX-License-Identifier: 0BSD
# Maintainer: selfreferent
pkgname=antigravity-official-bin
pkgver=2.41.2
pkgrel=1
_build=6477684595884032
_sha256=bc92064975789aae9fed305cc466351fc94b77a037eab8d7fd87d1111d75dd8e
pkgdesc='Google Antigravity desktop app packaged for Artix and Arch'
arch=('x86_64')
url='https://antigravity.google'
license=('unknown')
provides=("antigravity=${pkgver}")
conflicts=('antigravity')
depends=(
    'alsa-lib' 'at-spi2-core' 'bash' 'cairo' 'dbus' 'expat' 'glib2' 'glibc>=2.28'
    'gtk3' 'hicolor-icon-theme' 'libcups' 'libgcc' 'libudev.so' 'libx11' 'libxcb' 'libxcomposite'
    'libxdamage' 'libxext' 'libxfixes' 'libxkbcommon' 'libxrandr' 'mesa'
    'nspr' 'nss' 'pango' 'xdg-utils'
)
makedepends=('python' 'binutils')
optdepends=('git: Git workflows' 'nodejs: standalone bundled browser helper scripts' 'libsecret: desktop credential storage'
            'libnotify: desktop notifications' 'openssh: SSH workspaces')
_archive="Antigravity-${pkgver}-${_build}-linux-x64.tar.gz"
source=('upstream.py' 'upstream-layout.json' 'antigravity' 'antigravity.desktop')
sha256sums=('ea968a105fc8caf1c7ad861159da7fa340e0cc2f73512a857f44dffe6a6b1f22' '30333b30359c1cfeae435f22835a0a3505ae1add6a8914d5ed9c083c0c74c4b0' '44dd4a55ba0ed5587db2720827d21c7a21ca4b22c4a905685b77dee5e68502f7' '7d0e72da66cbd3cf965616ee34388cb5824fa60c7e6f7b6e0958755b296be0c3')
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
    rm -- "$work/icon.png"
    rmdir -- "$work"
}
