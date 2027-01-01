# SPDX-License-Identifier: 0BSD
# Maintainer: selfreferent
pkgname=antigravity-official-bin
pkgver=2.43.1
pkgrel=1
_build=4643048328658944
_sha256=2aed59bc5be8c50df6b3b7500ba79b873dccd77d808606e87ce54f1971cce44a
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
sha256sums=('bad109f873e386bba57885cd372446ed85fa280ccafb0c017201a82a81148cf7' '8857ac94fa9944ce3897bdffd26acc4b1a543b58057d849b5eddb04978253822' 'ec0e881593de88b34a9823aa8f2709feeca4d96d432a17256838851be989cfc7' '7d0e72da66cbd3cf965616ee34388cb5824fa60c7e6f7b6e0958755b296be0c3')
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
