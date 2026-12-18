# Notices

## What this is

RT-AC87U lean is an unofficial modification of Asuswrt-Merlin 384.13_10, which is itself a
modification of ASUSTeK's Asuswrt firmware. It isn't affiliated with, made by, supported or
endorsed by ASUSTeK Computer Inc., Eric Sauvageau (RMerlin) or the Asuswrt-Merlin project.

The base is the `384.13_10` tag (commit `26e1f3f17a2f29ba7cb9013c67142f8a8c8adfd7`) of
https://github.com/RMerl/asuswrt-merlin.ng. lean's changes are the 60 commits on the
`rt-ac87u-lean` branch on top of it. Release `384.13_10-lean6` is commit
`98a5e2dd7988515c43b20ee1490a0953c226ba99`.

## Licence

The firmware is a collection of programs under several licences. ASUS's and Asuswrt-Merlin's GPL
code, and lean's changes to it, are under the GNU General Public License, version 2
([LICENSE](LICENSE)). The other components keep their own licences (table below). lean's own
additions are under GPL version 2, the same as the code they change. That covers:

* the scripts in `build-scripts/`;
* the Port Isolation page and script;
* the theme;
* the discovery responder;
* the stand-in libraries;
* the emulator kit.

There is **no warranty**, to the extent permitted by law; see GPL sections 11 and 12.

## Source code

Every firmware image on this repository's Releases page is published together with its
complete corresponding source, on the same release:

* `RT-AC87U_<version>-source.tar.xz`: the source tree at the release commit, everything used to
  build the image. That is the RT-AC87U platform `release/src-rt-6.x.4708`, the shared
  `release/src` and `release/src-rt`, Merlin's `tools`, and the top-level licence and README
  files. A `lean/` folder in it holds this repository's files: the build scripts, these notices
  and the licence texts in `LICENSES/`.
* `rt-ac87u-lean<N>.bundle`: the same source as git history on top of Asuswrt-Merlin's tag.

The other chip platforms in Merlin's repository aren't used to build this image. They're
available from the same tag in Merlin's repository.

**What was changed, and when:** the bundle's commit history records every file lean changed,
with dates. Asuswrt-Merlin's history before that is in its own repository. `CHANGELOG.md`
describes the changes, and the scripts in `build-scripts/` made them.

**Building:** `build-scripts/02-build.sh` runs the tree's own `make rt-ac87u`. The cross
compiler is RMerl's public toolchain (https://github.com/RMerl/am-toolchains, commit
`534d20bd56e90838e4aeeacfcd9cb80199545ac1`, `hndtools-arm-linux-2.6.36-uclibc-4.5.3`), which
`build-scripts/01-setup-host.sh` fetches. The README's "Building from source" has the steps. The
published source archive was rebuilt from scratch this way before release.

## Installing modified versions

This covers what GPL v3 (wget, nano, dosfstools, phddns) and LGPL v3 (nettle) call
Installation Information. The RT-AC87U installs any correctly formed image for its model, with
no signature or key:

* through Administration → Firmware Upgrade;
* in rescue mode, through ASUS's Firmware Restoration utility.

`build-scripts/60-trx-check.py` re-implements every check the router makes on an uploaded image
(header, CRC, ASUS's key byte, model and version rules, size and alignment). An image you build
from the source with your own changes installs the same way, and the original firmware can
always be put back the same way.

## Components and their licences

The full texts are in [LICENSES/](LICENSES/), copied from the source tree or from the
component's signed release. The source tree has each component's own licence file, with one
exception. MiniUPnPd's `LICENSE` is a link to a file Asuswrt-Merlin's tree doesn't have, so its
text is in [LICENSES/MiniUPnPd.txt](LICENSES/MiniUPnPd.txt), which the source archive also
contains as `lean/LICENSES/MiniUPnPd.txt`.

| Component | Licence | Text |
|---|---|---|
| Asuswrt (ASUSTeK's GPL code), Asuswrt-Merlin, Linux 2.6.36, BusyBox, dnsmasq, iptables, ebtables, ipset and most other components | GNU GPL v2 (dnsmasq: v2 or v3) | [LICENSE](LICENSE), [LICENSES/GPL-2.0-ASUS-Merlin-License.txt](LICENSES/GPL-2.0-ASUS-Merlin-License.txt) |
| wget 1.25.0, nano, dosfstools (`mkdosfs`), phddns | GNU GPL v3 or later (phddns: GPL v3) | [LICENSES/GPL-3.0.txt](LICENSES/GPL-3.0.txt) |
| uClibc (the C library), avahi 0.8, libusb | GNU LGPL v2.1 or later | [LICENSES/LGPL-2.1.txt](LICENSES/LGPL-2.1.txt) |
| nettle | GNU LGPL v3 or later, or GPL v2 or later | [LICENSES/LGPL-3.0.txt](LICENSES/LGPL-3.0.txt) |
| OpenSSL 1.1.1w | OpenSSL License and original SSLeay License | [LICENSES/OpenSSL.txt](LICENSES/OpenSSL.txt) |
| Dropbear 2026.95 | MIT-style, with some parts under other permissive licences | [LICENSES/Dropbear.txt](LICENSES/Dropbear.txt) |
| curl 8.17.0 | curl licence (MIT-style) | [LICENSES/curl.txt](LICENSES/curl.txt) |
| MiniUPnPd 2.3.13 | BSD 3-Clause | [LICENSES/MiniUPnPd.txt](LICENSES/MiniUPnPd.txt) |
| zlib 1.3.2 | zlib licence | [LICENSES/zlib.txt](LICENSES/zlib.txt) |
| Closed components from ASUSTeK, Broadcom, Quantenna and Tuxera (Wi-Fi drivers, the 5 GHz module firmware, the FAT driver, `networkmap`, the WPS handler and other prebuilt ASUS programs and objects) | Proprietary, redistributed as in ASUSTeK's GPL release and Asuswrt-Merlin; for use on ASUS devices only | [LICENSES/README.proprietary.txt](LICENSES/README.proprietary.txt) |

zlib's licence asks that altered versions be marked. zlib itself isn't altered here, only
updated to 1.3.2.

## Acknowledgements required by the licences

* This product includes software developed by the OpenSSL Project for use in the OpenSSL
  Toolkit (http://www.openssl.org/).
* This product includes cryptographic software written by Eric Young (eay@cryptsoft.com).
* This product includes software written by Tim Hudson (tjh@cryptsoft.com).
* Dropbear: copyright (c) 2002-2020 Matt Johnston, portions copyright (c) 2004 Mihnea Stoenescu
  and the other authors named in [LICENSES/Dropbear.txt](LICENSES/Dropbear.txt).
* curl: copyright (c) 1996 - 2025, Daniel Stenberg and many contributors.
* MiniUPnPd: copyright (c) 2005-2026, Thomas BERNARD.
* zlib: (C) 1995-2026 Jean-loup Gailly and Mark Adler.

## Proprietary components

Asuswrt-Merlin's notice, which applies here unchanged:

> This project contains proprietary components from ASUSTeK, Broadcom, Trend Micro and Tuxera
> (and possibly others). These components are only licensed for use on original ASUSTeK
> devices. Any use of these components on devices from other manufacturers is strictly
> forbidden, and might be illegal in your country according to your local laws.

lean removes the Trend Micro components, Tuxera's NTFS and HFS+ drivers, and the ASUS programs
that needed OpenSSL 1.0.2. The rest are used unchanged.

## SgtPepperKSU VPN GUI (Keith Moyer)

The source tree, like Asuswrt-Merlin's, contains code under the redistribution licence in
`COPYING.VPN`. That licence asks for its conditions to be shown to everyone with access to the
source, so they're included at [LICENSES/COPYING.VPN.txt](LICENSES/COPYING.VPN.txt) and at the
top of the source archive. lean doesn't change any file carrying Keith Moyer's copyright notice;
OpenVPN, which used that code, isn't built.

## Trademarks

ASUS, Asuswrt and RT-AC87U are trademarks or registered trademarks of ASUSTeK Computer Inc.
Asuswrt-Merlin is the name of Eric Sauvageau's project. All other names are their owners'.
These names are used only to identify the hardware and the software this firmware is based on.
