# RT-AC87U lean

An unofficial, security-updated and slimmed-down firmware for the **ASUS RT-AC87U**, built as a
fork of [Asuswrt-Merlin](https://github.com/RMerl/asuswrt-merlin.ng) **384.13_10**, the last
Asuswrt-Merlin release for this router (June 2020).

> [!WARNING]
> **Unofficial.** This is not an Asuswrt-Merlin release. It is not made, supported or endorsed
> by Eric Sauvageau (RMerlin), the Asuswrt-Merlin project or ASUSTeK. Please don't ask them, or
> the Asuswrt-Merlin forum on SNBForums, for help with it.
>
> **No warranty.** Flashing firmware can leave a router unusable until it is recovered (see
> "Going back"). You use this at your own risk; see sections 11 and 12 of the GPL in
> [LICENSE](LICENSE). It is published as-is, without support or a promise of further updates.

<!-- Screenshot: add an image to docs/ and uncomment the next line.
![The lean web interface](docs/screenshot.png)
-->

**Current release: `384.13_10-lean6` (December 2026).** Download it from the
[Releases](../../releases) page.

## What it is

Asuswrt-Merlin 384.13_10 with:

* **Network-facing software updated:** OpenSSL 1.1.1w (one version instead of 1.0.2u plus
  1.1.1g), dnsmasq 2.93, Dropbear 2026.95, curl 8.17.0, wget 1.25.0, MiniUPnPd 2.3.13,
  zlib 1.3.2 and current CA certificates.
* **Published vulnerabilities fixed:** the ones in ASUS's web server and in the TFTP server for
  the 5 GHz module, including the bandwidth-limiter command injection used in 2025 to backdoor
  thousands of ASUS routers (CVE-2023-39780). Also fixed: problems found by two further code
  reviews. Details are in [SECURITY-FIXES.md](SECURITY-FIXES.md).
* **Unused features removed:** Samba, FTP, media servers, AiCloud, Trend Micro AiProtection,
  QoS, OpenVPN and more (the full list is below). The firmware file is 17.5 MB instead of
  38.4 MB, and about 17 fewer processes run.
* **Tuned for many connections:** connection tracking and DNS caching suit many long-lived
  connections and a large ad-block list.
* **New features:**
  * LAN → Port Isolation: internet-only LAN ports, set up from the web interface.
  * A modern dark web interface.
  * A read-only discovery service, so the ASUS Router app still finds the router.

[CHANGELOG.md](CHANGELOG.md) has the full list of changes and removals.

## Is it for you?

**Only for the RT-AC87U.** The router refuses the image if the model doesn't match.

It was developed and tested in router mode with a DHCP internet connection, IPv4 only. PPPoE,
static IP, IPv6 and the other operating modes are still in the firmware, but weren't tested.

**Don't use it if you need any of these** (all removed):

* **File sharing and media:** USB file sharing (Samba, FTP, NFS), media servers (DLNA, iTunes),
  AiCloud, Download Master, the printer server, and NTFS or HFS+ USB drives. ext2/3/4 still
  works and was tested. FAT keeps the original firmware's driver, but wasn't tested.
* **ASUS cloud and security services:** AiProtection (Trend Micro), Adaptive QoS and the Traffic
  Analyzer, the notification centre, and the ASUS Router app away from home (on your own network
  the app still works).
* **QoS:** traditional QoS, the bandwidth limiter and the guest network bandwidth limiter.
* **VPN:** OpenVPN (server and client) and the PPTP server. The PPTP/L2TP client stays.
* **Other services:** Tor, SNMP, DNS-over-TLS, Let's Encrypt, the LLTD responder and the
  Windows network discovery service (wsdd2).
* **The interface in any language other than English.**

## Download and check

From the release, download `RT-AC87U_384.13_10-lean6.trx` and `SHA256SUMS.txt`. The image's
SHA-256 is:

```
3200f757b31710771ef6be33ea60899acdffba71fbd08c731af257c6b6b72404
```

* Windows: `certutil -hashfile RT-AC87U_384.13_10-lean6.trx SHA256`
* Linux: `sha256sum -c --ignore-missing SHA256SUMS.txt`
* macOS: `shasum -a 256 RT-AC87U_384.13_10-lean6.trx`, and compare with the line above

## Installing

The emulator tested two upgrade paths, plus a fresh install:

* from Asuswrt-Merlin 384.13_10, with the features this build removes switched on;
* from the previous lean build.

Settings, JFFS scripts and a USB stick with Entware came through, with no factory reset needed.

1. Administration → Restore/Save/Upload Setting → **Save setting**, to keep a copy.
2. If you use Entware add-ons (amtm, Diversion and so on), back up the USB stick and `/jffs`.
3. From a **wired** PC: Administration → Firmware Upgrade → upload
   `RT-AC87U_384.13_10-lean6.trx`.
4. Wait about 5 minutes. **Don't power off** while it writes.
5. Afterwards, check these:
   * Administration → Firmware Upgrade shows `384.13_10-lean6`.
   * Both Wi-Fi bands come up. The 5 GHz one appears about a minute after 2.4 GHz, as on the
     original firmware.
   * Any USB stick is mounted.

At every boot, the settings of removed features that would otherwise still do something are
switched off. That covers firewall openings for SNMP, AiCloud and Download Master, QoS, the
Traffic Analyzer and a non-English interface. The first time you press Apply on any page,
these values are also saved.

**From ASUS's own firmware, or another custom build:** this wasn't tested. If anything behaves
oddly afterwards, do a factory reset (Administration → Restore/Save/Upload Setting → Factory
default) and set the router up again.

### Entware, amtm and Diversion

These work as on Asuswrt-Merlin 384.13_10: JFFS custom scripts, `services-start`,
`post-mount`, `firewall-start`, the `dnsmasq.conf.add` hooks, `cru` and swap on the USB stick
are all kept.

The emulator tested an update of amtm (6.1.5 → 7.4) and Diversion (5.4.6 → 6.1.3) from their own
menus. Add-on pages in the web interface also get the dark theme.

## Going back

* **To Asuswrt-Merlin 384.13_10:** upload its `.trx` the same way. It's available from
  Asuswrt-Merlin's download site. Your settings stay.
  * Features that this build switched off stay off until you turn them on again, provided you
    pressed Apply on any page while running lean (see "Installing").
  * Port Isolation doesn't exist on the original firmware, so isolated ports become ordinary LAN
    ports. If you need the isolation, put a `firewall-start` script back first.
* **If the router doesn't come up (rescue mode):**
  1. Power the router off, hold Reset, and power it on.
  2. Keep holding Reset until the power LED blinks slowly, then release it.
  3. Give a wired PC on LAN 2 or LAN 3 the address 192.168.1.10, mask 255.255.255.0.
  4. Upload a firmware `.trx` with ASUS's Firmware Restoration utility.

## How it was tested

There is no Wi-Fi or switch hardware in an emulator, so most testing was done by booting the
firmware's own root filesystem in QEMU. The emulated router had 2 CPUs and 256 MB of RAM, like
the router. Around it were a simulated ISP, a LAN PC, a PC on an isolated port, JFFS flash and a
USB stick.

The tests ran on a fresh install, over Asuswrt-Merlin 384.13_10, and over the previous lean
build. Results for lean6 (passed / failed):

| Test phase | lean6 fresh | over 384.13_10 | over lean5 |
|---|---|---|---|
| Main: LAN, DHCP, DNS (UDP and TCP), internet, web interface, SSH, add-on hooks, cron, WAN side closed, tuning, USB drivers, Network Map clients, ASUS app discovery and sign-in | 63 / 0 | 63 / 0 | 63 / 0 |
| Security: the published attacks, run the way the exploits do | 40 / 0 | 40 / 0 | 40 / 0 |
| USB stick, Entware, reboot | all pass | all pass | all pass |
| Upgrade: settings and scripts carried over, removed features inert | | 15 / 0 | 15 / 0 |
| LAN → Port Isolation, switched on and off through its page | 46 / 0 | 46 / 0 | 46 / 0 |
| The image uploaded on the router's own Firmware Upgrade page, and a one-byte-damaged copy refused | | 6 / 0 | 6 / 0 |

Asuswrt-Merlin 384.13_10 itself fails 21 of the 40 security checks. Most are published attacks
that work on it; the rest find a service running that lean removes or restricts.

Checks on the image itself:

* the router's own upload checks, re-implemented (15 / 15);
* every program's libraries present and every imported function defined, apart from three
  faults already in ASUS's original image (see "Known limitations");
* removed features gone;
* the hardening flags present.

Every web page (65 of them) was also loaded signed in, in a headless browser, recording script
errors, failed loads and whether the side menu was drawn. That browser check isn't part of the
published scripts.

The emulator doesn't cover Wi-Fi (both radios, including the Quantenna 5 GHz module), the switch
chip or Broadcom's hardware acceleration. Those are ASUS's closed drivers, unchanged from
Asuswrt-Merlin. lean6 runs on a real RT-AC87U (since December 2026), where they work. That
router runs in router mode, with a DHCP WAN, Entware and Diversion on a USB stick, and Port
Isolation on.

[build-scripts/README.md](build-scripts/README.md) describes the emulator and the scripted tests.

## Known limitations

* **Closed ASUS parts can't be patched:**
  * The Wi-Fi drivers. The 2021 "FragAttacks" Wi-Fi flaws are unfixed for this model, as on
    every RT-AC87U firmware, so use WPA2 (AES) on both radios.
  * The Quantenna 5 GHz module's firmware. It has unpatched 2025 flaws (CVE-2025-3459 to 3461,
    CVE-2025-32455 to 32459). lean switches the module's passwordless telnet server off. Devices
    on the main LAN can still reach the module's control interface, so keep untrusted devices on
    guest Wi-Fi or an isolated port.
  * The Network Map's client scanner.
* **The Linux kernel stays ASUS's 2.6.36,** because the closed drivers only work with it. It has
  the fixes for the remote TCP crash bugs of 2019 ("SACK Panic"). Nothing on the router listens
  on the internet side.
* **curl stays at 8.17.0:** later releases need OpenSSL 3. The one later advisory rated High
  needs HTTP/2, which this build doesn't include.
* **DNSSEC:** dnsmasq 2.93 has open advisories in its DNSSEC validation, which is off by default.
  Leave it off.
* **Any LAN device can read the 5 GHz module's boot files over TFTP,** as on the original
  firmware, because the module needs them. These reads are logged. Guest Wi-Fi and isolated
  ports can't reach TFTP.
* **The web server handles one request at a time** (as in Asuswrt-Merlin, 386 too). A device on
  the main LAN can slow the web page down. Routing, Wi-Fi and DNS aren't affected.
* **Three faults in ASUS's closed programs,** present in the original image too and unchanged:
  * `wlceventd` can't start: two ASUS libraries are missing from the official image.
  * `usbmode` crashes if run, but nothing runs it; modems use `usb_modeswitch`.
  * The WPS button handler `wps_monitor` refers to a function no library provides (named for a
    repeater mode). It behaves as on the original.
* **The firmware update check is still on,** as on Asuswrt-Merlin. Once a day the router asks
  Asuswrt-Merlin's update server whether there's new firmware.
  * Asuswrt-Merlin has no newer release for this router.
  * If it ever offers an update, that's Asuswrt-Merlin's firmware, not lean.
  * To stop it, set Administration → Firmware Upgrade → "Scheduled check for new firmware
    availability" to No. amtm checks its own updates separately.
* **The ASUS Router app works only on your own network.** Its remote-access tunnel (`mastiff`)
  is a closed ASUS program built on OpenSSL 1.0.2, which this build removes.

## Building from source

Each release has the complete source for its image:

* **`RT-AC87U_384.13_10-lean6-source.tar.xz`** is the full source tree at the release commit.
  It contains the RT-AC87U platform (`release/src-rt-6.x.4708`), the shared `release/src` and
  `release/src-rt`, Merlin's tools and top-level licence files, plus these build scripts and the
  licence texts. The other chip platforms in Merlin's repository aren't used for this router and
  aren't included.
* **`rt-ac87u-lean6.bundle`** is a git bundle of the `rt-ac87u-lean` branch: 60 commits on top of
  Asuswrt-Merlin's `384.13_10` tag. Each commit's subject says what changed, and the scripts
  in [build-scripts/](build-scripts/) explain why.

Build host: Ubuntu 22.04, as root, in a VM or WSL2 distro kept for this. The setup script
changes the host system-wide: `/bin/sh` becomes bash, `gcc` becomes GCC 9 and `python` becomes
Python 2. Keep the work tree on the Linux filesystem: the 2012 32-bit cross-compiler can't read
files on Windows drives mounted under `/mnt`.

```sh
# 1. Packages and RMerl's toolchains (https://github.com/RMerl/am-toolchains). It also clones
#    Merlin 384.13_10 and 386.14_2 into /build, which only the numbered change scripts use.
bash build-scripts/01-setup-host.sh

# 2a. Either unpack the source archive ...
mkdir -p /build/merlin-lean
tar -xJf RT-AC87U_384.13_10-lean6-source.tar.xz -C /build/merlin-lean --strip-components=1

# 2b. ... or apply the bundle to Merlin's own repository
git clone --depth 1 --branch 384.13_10 https://github.com/RMerl/asuswrt-merlin.ng.git /build/merlin-lean
git -C /build/merlin-lean fetch /path/to/rt-ac87u-lean6.bundle rt-ac87u-lean:rt-ac87u-lean
git -C /build/merlin-lean checkout rt-ac87u-lean

# 3. Restore the autotools timestamp order a fresh checkout loses, then build
bash build-scripts/08-autotools-timestamps.sh /build/merlin-lean
bash build-scripts/02-build.sh /build/merlin-lean lean
# The image is in /build/merlin-lean/release/src-rt-6.x.4708/image/
```

The release's source was rebuilt this way from scratch before publishing. The result had the
same files as the released image; builds aren't byte-identical, because the build stamps the
date, time and build folder into some files.

The numbered scripts in [build-scripts/](build-scripts/) are how the source was made. Each one
made one set of changes and committed it. They're kept as a record and for anyone who wants to
redo the work on another base: run them once each, in order, on a fresh checkout of 384.13_10.
The emulator and test kit are there too.

## Licence

The firmware is a collection of programs under several licences. ASUS's and Asuswrt-Merlin's GPL
code, lean's changes and the scripts in this repository are under the **GNU General Public
License version 2** ([LICENSE](LICENSE)). The other components keep their own licences, with
texts in [LICENSES/](LICENSES/):

* GPL v3 (wget, nano, dosfstools, phddns);
* LGPL (uClibc, avahi, nettle, libusb);
* OpenSSL licence;
* MIT-style (Dropbear, curl);
* BSD (MiniUPnPd);
* zlib.

The image also contains closed components from ASUSTeK, Broadcom, Quantenna and Tuxera (Wi-Fi
drivers, the 5 GHz module firmware, the FAT driver and some ASUS programs). As on
Asuswrt-Merlin, these are licensed for use on ASUS devices only
([LICENSES/README.proprietary.txt](LICENSES/README.proprietary.txt)).

[NOTICE.md](NOTICE.md) has the attributions, the source offer and installation details, and
trademarks.

## Credits

* ASUSTeK, for Asuswrt and its GPL source release.
* Eric Sauvageau (RMerlin), for Asuswrt-Merlin, on which everything here is built. The package
  updates and several fixes are backported from Asuswrt-Merlin 386.14_2 and its current `main`
  branch.
* The authors of OpenSSL, dnsmasq, Dropbear, curl, wget, MiniUPnPd, zlib, BusyBox, the Linux
  kernel and the other open-source components.
* thelonelycoder's amtm and Diversion work with this firmware, but they aren't part of it.

ASUS, Asuswrt and RT-AC87U are trademarks of ASUSTeK Computer Inc. Asuswrt-Merlin is Eric
Sauvageau's project. Both names are used here only to say what this firmware is and what it is
based on.
