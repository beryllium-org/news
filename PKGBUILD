# Maintainer: Bill Sideris <bill88t@feline.gr>

pkgname=beryllium-news
pkgver=1.30.2
pkgrel=1
pkgdesc='Beryllium OS news and system information utility'
arch=('any')
url=https://github.com/beryllium-org/news
license=('GPL3')
groups=(beryllium)

replaces=('bredos-news')
provides=('bredos-news')
conflicts=('bredos-news')

depends=(
    'python'
    'python-requests'
    'python-psutil'
    'python-pyinotify'
    'smartmontools'
    'mmc-utils-git'
    'pacman-contrib'
    'sudo'
)

optdepends=(
    'yay: Check for updatable development packages'
    'flatpak: Check for flatpak updates'
    'upower: For battery readings'
    'procps-ng: For live monitoring of flatpak changes'
    'zfs-utils: Monitor ZFS pool health'
    'storcli: Monitor MegaRAID virtual drives'
)

makedepends=()
install=news.install

source=(
  'client.py'
  'server.py'
  'disk_monitor.py'
  'smart_metrics.py'
  'storage_arrays.py'
  '99-beryllium-news.sh'
  'beryllium-news-update.service'
  'beryllium-news.1'
)

sha256sums=('f5dffe81054ded415c8cd61a4486d6b82ea069f1a8eb55d8a25779ca63796274'
            '959f85b3f4b75e494c98724f9d6c5abae3a054a2c915fcce4d06f443a74b521f'
            '68009edfe0c23303cb807db15a05c9130e6d6d057c8f00f00e30b8a3caaa3a5a'
            'a5bbaa20e40704666e1b75d66fedcaa68ff4b97e4deae5108e4147f5b64f7cfb'
            'f27a4855a9c8be82b7d694612f991705117f450473d49d235895a407bcd48570'
            '9d08f7f5dd0e1986fa1d87761ce73d802d2964238f8dfbd103ea78d511a3e6ac'
            '0d53441fbb06b2da9383c23da093cbeb732d04b75dba7f3d968c59981ee0c8e2'
            'd9a9ff2a216c4b9f5d452650591f42e808dd6e0bff3b7ecb0c06866e76c12e80')

package() {
    install -d "$pkgdir/usr/bin"
    install -d "$pkgdir/usr/share/beryllium-news"
    install -d "$pkgdir/usr/share/man/man1"
    install -d "$pkgdir/etc/profile.d"
    install -d "$pkgdir/usr/lib/systemd/system"

    # Main things
    install -m755 "$srcdir/client.py" "$pkgdir/usr/bin/beryllium-news"
    ln -s /usr/bin/beryllium-news "$pkgdir/usr/bin/bredos-news"
    ln -s /usr/bin/beryllium-news "$pkgdir/usr/bin/beryl-news"
    install -Dm755 "$srcdir/server.py" "$pkgdir/usr/lib/beryllium-news/server.py"
    install -m644 "$srcdir/"{disk_monitor,smart_metrics,storage_arrays}.py "$pkgdir/usr/lib/beryllium-news/"
    ln -s ../lib/beryllium-news/server.py "$pkgdir/usr/bin/beryllium-news-server"

    # Service and manpage
    install -m644 "$srcdir/beryllium-news-update.service" "$pkgdir/usr/lib/systemd/system/beryllium-news-update.service"
    install -m644 "$srcdir/beryllium-news.1" "$pkgdir/usr/share/man/man1/beryllium-news.1"

    # Profile script
    install -m755 "$srcdir/99-beryllium-news.sh" "$pkgdir/etc/profile.d/99-beryllium-news.sh"
}
