# Build and test scripts

These scripts turned Asuswrt-Merlin 384.13_10 into the lean RT-AC87U firmware, and test the
result in QEMU before it goes near a router. Each numbered script made one set of changes and
committed it to the `rt-ac87u-lean` branch; the result is the source published with each
release (see "Building from source" in the main README). To rebuild a released image you need
only step 1, that source, step 4 (`08-autotools-timestamps.sh`) and the last step
(`02-build.sh`). The steps in between record how the source was made. To redo them, run each
once, in order, on a fresh checkout of 384.13_10: some aren't safe to run again after later
steps.

Everything runs as root on an Ubuntu 22.04 host, in a VM or WSL2 distro kept for this (the
original used a WSL2 distro). The scripts change the host system-wide: `gcc`/`cc` become GCC 9,
`/bin/sh` becomes bash, `python` becomes Python 2. Keep the work trees on the Linux filesystem
(`/build`): the 2012 32-bit cross-compiler cannot read files on Windows drives mounted under
`/mnt`.

```
cd build-scripts
bash 01-setup-host.sh
bash 08-autotools-timestamps.sh /build/merlin-lean
bash 02-build.sh /build/merlin-lean lean
```

## Building

| Step | Script | What it does |
|---|---|---|
| 1 | `01-setup-host.sh` | Packages, the RMerl toolchains, clones of Merlin `384.13_10` (`/build/merlin`) and `386.14_2` (`/build/merlin-386`) |
| 2 | (by hand) | `/build/merlin-lean`: clone of 384.13_10 on branch `rt-ac87u-lean` (to rebuild a release, put the release's source here instead); `/build/merlin-main`: sparse checkout of Merlin `main` (3a50f191) with the package directories `25-main-updates.sh` copies |
| 3 | `05-buildfix.py <tree>` | Build fix: public PHY constants instead of Broadcom's confidential `d11.h` (no behaviour change) |
| 4 | `08-autotools-timestamps.sh <tree>` | Restores generated-file timestamps so make doesn't try to rerun automake 1.15 |
| 5 | `10-strip-features.py <lean>` | Removes the unused features from the RT-AC87U target; English-only web UI |
| 6 | `20-backport.sh <lean> <386>` | Packages from 386.14_2 (same Broadcom ARM platform); one OpenSSL (1.1.1w); current CA bundle; drops the ASUS blobs that need OpenSSL 1.0.2. The CA bundle is read from `/build/cacert/cacert.pem`: put curl's copy of Mozilla's list there first (https://curl.se/ca/cacert.pem; the releases used the one dated 3 December 2026) |
| 7 | `25-main-updates.sh <lean> <main>` | Network-facing packages and OpenSSL/BusyBox security fixes from Merlin `main` (Dec 2026); build rules in `25-main-updates.py` |
| 8 | `06-bwdpi-stubs.py`, `07-drop-infosvr.py` | Stubs for helpers ASUS's precompiled objects still call; ASUS's infosvr (UDP 9999) not built (lean's own replaces it, row 28) |
| 9 | `26-lean-compat.sh <lean>` | Stand-in `libnt`/`libbwdpi`/`libsqlite3` (sources in `lean-compat/`) so ASUS's closed `networkmap`, `protect_srv` etc. still load |
| 10 | `27-kernel-fs-trim.sh <lean>` | No HFS/HFS+ kernel modules |
| 11 | `28-pthread-link.py <lean>` | Links libpthread into `httpd` and `email`: with OpenSSL 1.1, uClibc crashes a program that loads libpthread after libc (stock got it via the removed Trend Micro / notification libraries) |
| 12 | `29-review-fixes.py <lean>` | Fixes from the independent review: dropbear hardening back (PIE/RELRO/stack protector), no ASUS curl/wget call logging to `/jffs`, curl with zlib, DNSSEC root key KSK-2024, avahi wide-area off, miniupnpd 2.3 port ranges and private-WAN mapping, no DSS key generation, `wps_monitor` installed |
| 13 | `30-security-fixes.py <lean>` | Fixes from the security inventory: httpd `unescape()` (CVE-2022-26376), udhcpc length check, l2tpd off-by-one, LLTD responder not started, Quantenna TFTP server unreachable from guest Wi-Fi, its files write-protected, and uploads accepted only from the module's own subnets (CVE-2023-47678) |
| 14 | `31-stale-settings.py <lean>` | At boot (not saved to flash), ignore stock settings of removed features that would still act: SNMP/AiCloud/Download Master WAN rules, Adaptive QoS, Traffic Analyzer, non-English language |
| 15 | `32-httpd-fixes.py <lean>` | Web server audit: `logmessage` format string (CVE-2023-35086), bandwidth-limiter command injection (CVE-2023-39780, on CISA's exploited list), pre-login hang on a huge `Content-Length`, bounded copies and `"%s"` formats |
| 16 | `33-upstream-refresh.sh <lean>` | `patches/`: dropbear 2026.95 and miniupnpd 2.3.13 merged with the ASUS/Merlin changes (from GPG-verified upstream releases). curl stays 8.17.0, the last release that builds with OpenSSL 1.1 |
| 17 | `34-port-isolation.py <lean>` | LAN > Port Isolation: web page and `portiso` script (sources in `portiso/`) that put chosen LAN ports (2-4; LAN 1 is wired through the 5 GHz module) in their own switch VLAN with internet-only access; rc re-applies it after LAN, Wi-Fi and firewall restarts |
| 18 | `35-remove-qos.py <lean>` | QoS removed: traditional QoS, bandwidth limiter (CVE-2023-39780's code), guest-network limiter, their pages and menu tabs, the ROG app's QoS API; `restart_qos` a no-op (it flushed the mangle and ebtables nat tables); QoS settings no longer turn hardware NAT (CTF/FA/LFP) off. Also Trend Micro's Traffic Analyzer leftovers (4 MB) and the ROG app API page. Traffic Monitor and Parental Controls stay |
| 19 | `36-tuning.py <lean>` | Connection and memory tuning: connection limit 65536 (131072 at most; 300000 needed ~100 MB of kernel memory), lookup table sized to it, TCP be_liberal for fast-path connections, 256 expectations, all-zero timeouts ignored, overcommit ratio 100, conntrack checksum checking off |
| 20 | `37-theme.py <lean>` | Modern dark web UI theme: `theme/lean_theme.css` installed as `www/lean_theme.css` and linked last from every page (dark slate page, header and menu, lighter content cards, flat buttons, rounded dark inputs, system font); the two live graphs (`tm.svg`, `fan.svg`) get a matching style block, replacing the one an earlier light version added. Styling only; delete the file from the image to get the stock look |
| 21 | `38-ui-leftovers.py <lean>` | Web UI leftovers of removed features: rc tells the UI there is no AiDisk / media server / Download Master (`noaidisk`, `nomedia`, `nodm`), so USB Application lists only 3G/4G (now found by page, not position); without OpenVPN the VPN Client tab opens the PPTP/L2TP client page instead of the OpenVPN one |
| 22 | `39-second-review.py <lean>` | Fixes from the second, from-scratch review: the Quantenna TFTP server no longer stops on one bad packet and no longer serves the saved configuration, the log or other `/tmp` files to the LAN (only the module's boot files; the rest only to the module's subnets), and refuses link-following writes; TCP timeouts for long-lived connections (idle 2 h 4 min instead of 40 min, closing states shorter; stock values moved over); dnsmasq `dns-forward-max` 1000; no ICMP redirects or source routing; httpd, dnsmasq, miniupnpd and tftpd built with stack protection and full RELRO; dead pages of removed features removed. Port Isolation's own fixes (never LAN 1, which goes through the 5 GHz module; refuses an ISP WAN tag on its VLAN) are in `portiso/` |
| 23 | `40-asus-code-review.py <lean>` | Fixes from the review of ASUS's own code: login cookie `SameSite=Strict` and `enable_remote_control.cgi` removed (cross-site request forgery could open the web UI to the WAN or replace `/jffs`); request-body drains stop at the first timeout (a pre-login request could hang httpd for days); `.gz/.tgz/.zip/.ipk/.part` files under `/www` (the Feedback archive) need login; data never used as a `printf` format; ROG `set_variables` unregistered; two unterminated strings; TFTP uploads from the module's subnets may add files but replace only the module's own; rc switches the Quantenna module's passwordless telnet off (CVE-2025-3461); `wsdd2` and `lld2d` not built |
| 24 | `41-tweaks.py <lean>` | Choices after the second review: dnsmasq caches 10,000 names instead of 1,500 (router mode). The 2 h 4 min idle timeout, UPnP, avahi and the VoIP/video NAT helpers were kept |
| 25 | `42-page-fixes.py <lean>` | Fixes from loading every web page in the emulator (stock has all of these): Wireless > General no longer loses its side menu and stops working while the 5 GHz module isn't answering (the first minute or two after boot), and keeps a fixed 5 GHz channel meanwhile instead of offering only Auto; FAQ links no longer load a script from www.asus.com into the admin page; Tools > Other Settings' folder picker gets its create/delete/rename pop-ups back (39 had removed all of `www/aidisk`); dead hidden pages removed (Notification, multiple LAN subnets, media server status). Version 384.13_10-lean5 |
| 26 | `43-usb-clients-fix.py <lean>` | Two faults found on the real router after flashing lean5, both side effects of removed features: the USB stick (and a 3G/4G modem's switch out of CD-ROM mode) needs the SCSI/storage/ext drivers that rc loaded only with Samba or FTP built in; and the Network Map showed 0 clients because httpd, rebuilt without BWDPI, read the shared client table of ASUS's prebuilt `networkmap` (built with BWDPI) with the wrong layout. Version 384.13_10-lean6 |
| 27 | `44-addon-theme.py <lean>` | The dark theme on add-on pages: add-ons such as Diversion write their page into `/www/user` (`userN.asp`) at run time, so it never had the theme link 37 adds to the firmware's pages. httpd's page processor (`ej.c`) now serves such a page (`userN.asp`, as the menu opens it through the firmware's `/www/userN.asp` links, or `user/<name>.asp`) from a temporary copy with the link added before `</head>`, as on the firmware's pages; the file is left alone, and anything unexpected serves the page as before |
| 28 | `45-discovery.py <lean>` | The ASUS Router app couldn't find the router (found after flashing lean5): the app finds routers by broadcasting a "get info" request to UDP 9999, which ASUS's infosvr answered. `discovery/lean_infosvr.c` is lean's own replacement, built as `/usr/sbin/infosvr` so rc starts it as before. It answers only the two "get info" requests, only on the LAN bridge and from LAN addresses, at most 20 a second; it runs no commands and changes no settings. Its answer is byte for byte ASUS's except the flags of features lean doesn't have (AiCloud, the app's remote-access tunnel). It also keeps `get_webdavInfo.asp`, the web server's copy of the same details for ASUS's apps, which 39 had removed with the AiCloud pages; ASUS serves it without sign-in, lean only after sign-in. The new checks also showed that Port Isolation let an isolated port's all-ones broadcasts (255.255.255.255) reach the router, so it got the discovery answer; `portiso/portiso.sh` now drops them except DHCP (applied by 34). `emu/asus-discover.py` is the test client |
| 29 | `02-build.sh <tree> <log>` | `make rt-ac87u`; log in `/build/logs/<log>.log`, image in `release/src-rt-6.x.4708/image/` |

Every change is also a commit on the `rt-ac87u-lean` branch in `/build/merlin-lean`.

## Checking an image without running it

* `55-rootfs-check.sh <rootfs> <trx>`: required programs present, removed features absent,
  every needed library resolvable, no OpenSSL 1.0.x, package versions, sizes, TRX header.
* `58-symcheck.py <rootfs>`: every function each program imports is defined by its libraries
  (uClibc binds lazily, so a gap would otherwise only show as a crash when first called), and
  libpthread is listed before libc wherever a library pulls it in.
* `60-trx-check.py <trx>`: the checks the stock 384.13_10 firmware makes when the image is
  uploaded (header, CRC, ASUS's key byte from its closed `check_imagefile`, version, product ID,
  4 KB alignment for the upload, partition size), whether the kernel and root filesystem unpack,
  and that damaged copies are refused. Exit status 0 = the router will take it.

## Emulation

The router's own root filesystem boots in QEMU (`virt` machine, 2 CPUs, 256 MB like the router)
on a current ARM kernel (`40-emu-kernel.sh`). What the Broadcom hardware provides is replaced:

* NVRAM: `emu/nvram_emu.c`, a file-backed `libnvram.so` on its own disk, seeded from
  `emu/nvram-seed.txt` (router mode, DHCP WAN, 192.168.0.1 LAN, SSH by key, Wi-Fi radios off).
  It also answers the switch's link-state query, so the firmware sees the WAN cable plugged in.
* JFFS: a 48 MB flash partition (`block2mtd`), so `/jffs` scripts persist across reboots.
* WAN: a tap to the host, where `dnsmasq` plays the ISP (DHCP, DNS) and NAT reaches the Internet.
* LAN: a tap bridged to a network namespace that plays a PC.
* USB: a USB 2.0 controller and a 2 GB ext4 stick labelled `ENTWARE`, hot-plugged on port 1.
  This kernel has the USB, SCSI and filesystem drivers built in, while the router loads them as
  modules when `rc` asks, so a stick mounting here proves nothing about the drivers:
  `/sbin/modprobe` records every request in `/tmp/modprobe.log` and `main` checks the storage
  ones were asked for.
* Isolated LAN port: the switch chip isn't emulated, so `robocfg` only records its commands
  (`/tmp/robocfg.log`), and `robocfg show` reports a real router's layout (LAN VLAN tagged on CPU
  port 8, as with hardware acceleration on) or what a test puts in `/jffs/.emu-robocfg-show`.
  The switch's tagged VLAN 10 arrives on a third NIC (`eth2`), with a network namespace `work`
  (interface `work0.10`) playing a PC on that port.
* The simulated ISP's DNS forwards to public resolvers (WSL's own DNS proxy answers UDP only,
  and the tests use DNS over TCP); only test names are looked up.

| Script | Use |
|---|---|
| `50-emu-image.sh <name> <trx>` | Unpack the firmware, add the NVRAM shim, create the disks |
| `51-emu-net.sh up\|down` | Host-side network |
| `52-emu-run.sh <name> [stop]` | Boot (console log `/build/emu/<name>/console.log`) or stop |
| `54-emu-test.sh <name> <phase>` | `main` (includes the Network Map client list showing the LAN PC, the storage drivers being requested, an add-on page in `/www/user` getting the theme, and the ASUS Router app: its discovery request answered, every other discovery request, bad packet and flood refused, no answer from the WAN side, and its login and status call), `security` (the review and security fixes, attacked the way the published exploits do; stock fails the ones marked "fix"), `usb`, `entware`, `reboot`, `upgrade`, `legacy` (a hand-written firewall-start isolation script of the kind Port Isolation replaces; it fails the checks marked "fix"), `portiso` (the Port Isolation page, on and off), `flash` (run on stock with `TRX=<image>`: uploads the image on stock's own Firmware Upgrade page and checks it is accepted and a damaged copy refused, stopping httpd just before it would write the flash) |
| `57-emu-all.sh <name> <trx>` | All of the above, from fresh disks; stops every other emulated router first and checks the router answering runs this image's `/sbin/rc`. With `DISKS_FROM=<name>` it boots on that router's NVRAM, JFFS and USB stick instead (the upgrade path) |
| `56-compare.sh <a> <b>` | Two images' results side by side |
| `59-emu-upgrade.sh <from> <to> <trx>` | The upgrade path: switches on removed features in the running `<from>` (stock) router, then boots `<trx>` on its NVRAM, JFFS and USB stick (with Entware) and runs every phase plus `upgrade` |

Not emulated: Wi-Fi (both radios, including the Quantenna 5 GHz module), the hardware switch,
and Broadcom's packet acceleration. Those parts of the firmware are ASUS's closed binaries and
are unchanged from stock.

Emulator quirk: Tools → Sysinfo reads the bootloader version with `cat /dev/mtd0ro | grep
bl_version`. On the router `mtd0` is the small bootloader partition; here it is QEMU's 128 MB
virtual flash, so that read takes minutes and the web server (one request at a time, as in
stock) stops answering until it ends. Kill that `cat` in the emulated router to carry on.
