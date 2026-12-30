# Maintainer: Bill Sideris <bill88t@feline.gr>

pkgname=beryllium-news
pkgver=1.31.0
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

sha256sums=('aeb4ce5d3a477fb412906bf6b0dbfe87e799b782aba828c8ecf049d386498323'
            '731645c479a99234dfea683ba05d9a7ce85301ca863076075fb3168021353966'
            'd36ed8518c3a2f0e4cc30f11bb80f5c962dec6386c3ff7c36cd957a56e6bc86f'
            'e3e32580c74b2db3b6abc70a4040381a8b43271ebdc85d5b78bbc368590bd980'
            'b13b6fb0d1e0f8a6d911035a006131abf323f979d7adeab42b162b7d87acfc43'
            '9d08f7f5dd0e1986fa1d87761ce73d802d2964238f8dfbd103ea78d511a3e6ac'
            '0d53441fbb06b2da9383c23da093cbeb732d04b75dba7f3d968c59981ee0c8e2'
            '9a20d50e1b6d3f2b532d24d8968a8a7641e7466e848997f9723630b355399e0d')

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
