# Changelog

Everything this firmware changes, compared with Asuswrt-Merlin 384.13_10 for the RT-AC87U (the
`384.13_10` tag of [RMerl/asuswrt-merlin.ng](https://github.com/RMerl/asuswrt-merlin.ng),
commit `26e1f3f17`).

Each change is a commit on the `rt-ac87u-lean` branch in the release's source (the git bundle on
each release). Each commit's subject says what changed. The scripts in
[build-scripts/](build-scripts/) made the changes, and their header comments explain why. A
subject repeats where a script was run again with fixes. Security changes are also listed, with
CVE numbers, in [SECURITY-FIXES.md](SECURITY-FIXES.md).

## 384.13_10-lean6 (December 2026), first public release

### Removed

| Area | Removed |
|---|---|
| USB storage sharing | Samba (and its `wsdd2` discovery service), FTP, NFS, AiDisk |
| Media | Media servers (DLNA and iTunes), Download Master |
| ASUS cloud | AiCloud (including its WebDAV server), the ASUS Router app's remote-access tunnel (`mastiff`, `aaews`), the notification centre (`nt_center`, `nt_monitor`, `nt_actMail`) |
| Trend Micro | AiProtection, Adaptive QoS, the Traffic Analyzer (`bwdpi`), and 4 MB of their pages and images the original left in |
| QoS | Traditional QoS, the bandwidth limiter, the guest network's bandwidth limiter, their pages and menu tabs, and the ROG gaming app's QoS interface |
| VPN | OpenVPN server and client, the PPTP server. The PPTP/L2TP client stays |
| Other services | Tor, SNMP, DNS-over-TLS (Stubby), Let's Encrypt, the printer server (`lpd`, `u2ec`), the LLTD responder (`lld2d`) |
| ASUS discovery | ASUS's `infosvr` (UDP 9999), which once ran any command it was sent (CVE-2014-9583). A read-only replacement is built in (see "New") |
| Drivers | NTFS and HFS+ drivers. ext2/3/4 and FAT stay |
| Languages | Every interface language except English |
| Libraries | OpenSSL 1.0.2 (end of life since 2019); everything now uses 1.1.1w. The closed ASUS programs that needed 1.0.2 went with their features |
| Leftover pages | 11 pages of removed features (AiDisk, printer server, media server, OpenVPN) that could still be opened by address; the hidden Notification and multiple-LAN-subnet pages (both broken on the original); a media-server status file |

At every boot, the stored settings of removed features that would otherwise still do something
are switched off. That covers firewall openings for SNMP, AiCloud and Download Master, QoS,
Adaptive QoS, the Traffic Analyzer and a non-English interface. The first Apply on any page also
saves these values, so going back to Asuswrt-Merlin doesn't silently switch those features on.

### Kept

* **Main features:** router mode with any WAN type the original offers, the web interface and
  SSH (Dropbear).
* **Add-on support:** JFFS custom scripts, `cru`/cron, and USB storage auto-mount with the
  `post-mount` hook. Entware and amtm, and Diversion's dnsmasq hooks, keep working.
* **Network services:** UPnP and NAT-PMP, avahi (mDNS, local network only), the VoIP and video
  NAT helpers, Parental Controls and Traffic Monitor (live, 24-hour and daily graphs).
* **3G/4G modem backup:** `usb_modeswitch`, `comgt`, PPP and the modem drivers.
* **Unused programs left in place:** the L2TP client, the routing daemon, the WPA supplicant and
  the IPv6 helpers, because the WAN pages offer them.
* **Closed ASUS code, unchanged:** the Wi-Fi drivers, the Quantenna 5 GHz module firmware,
  `networkmap` and the WPS button handler.

### Updated components

| Component | Asuswrt-Merlin 384.13_10 | lean6 |
|---|---|---|
| OpenSSL | 1.0.2u (+ 1.1.1g for a few programs) | 1.1.1w with Asuswrt-Merlin's later security fixes, one version for everything |
| dnsmasq | 2.81 | 2.93, with the 2024 DNSSEC root key (KSK-2024) |
| Dropbear (SSH) | 2020.80 | 2026.95, built hardened (PIE, full RELRO, stack protector); no DSS host keys |
| curl | 7.67.0 | 8.17.0, with compression |
| wget | 1.20 | 1.25.0 |
| MiniUPnPd | 2.1 | 2.3.13 |
| zlib | 1.2.5 | 1.3.2 |
| BusyBox | 1.25.1 | 1.25.1 with Asuswrt-Merlin's later security fixes (DHCP client and server, awk, ash, unpackers, wget) plus a DHCP client length check |
| CA certificates | 138 (2020) | 113 (Mozilla's list as of 3 December 2026; distrusted and expired CAs removed) |
| Others | | avahi 0.8, nettle (for DNSSEC), and the rest of Asuswrt-Merlin 386.14_2's package updates for this platform |

Dropbear 2026.95 and MiniUPnPd 2.3.13 came from the projects' signed releases, merged with
ASUS's and Merlin's changes to them (`build-scripts/patches/`). curl stays at 8.17.0, the last
release that builds with OpenSSL 1.1.

### Security

The changes are summarised here and listed in full, with CVE numbers, in
[SECURITY-FIXES.md](SECURITY-FIXES.md).

* **Web server (`httpd`):**
  * the bandwidth-limiter command injection (CVE-2023-39780) is gone with QoS;
  * the format-string bug (CVE-2023-35086) is fixed, and request or settings data is never used
    as a format;
  * the crash on malformed `%` escapes is fixed (CVE-2022-26376);
  * before sign-in, a huge `Content-Length`, or a body that never arrives, no longer hangs it;
  * the sign-in cookie is `SameSite=Strict`, which stops cross-site requests from opening the
    interface to the internet or replacing `/jffs`;
  * the Feedback archive needs sign-in.
* **TFTP server for the 5 GHz module:**
  * only the module's own subnets may upload (CVE-2023-47678), and its boot files can't be
    overwritten;
  * it never serves saved configurations or logs, and doesn't stop on a bad packet;
  * guest Wi-Fi can't reach it.
* **5 GHz module:** its passwordless telnet server is switched off at every start
  (CVE-2025-3461).
* **Hardening:**
  * httpd, dnsmasq, MiniUPnPd and the TFTP server are built with a stack protector and full
    RELRO;
  * no ICMP redirects or source routing;
  * avahi doesn't publish to wide-area DNS;
  * the updated curl and wget, as taken from Asuswrt-Merlin 386 and `main`, logged every call
    to `/jffs` (ASUS debugging that 384.13_10 didn't have); that's switched off.
* **Smaller fixes:** the DHCP client's short-packet over-read, and the L2TP host-name off-by-one.

### Tuned for many connections and a large ad-block list

| Setting | Asuswrt-Merlin 384.13_10 | lean6 | Why |
|---|---|---|---|
| Connection limit | 300,000 | 65,536 (up to 131,072 in Tools → Other Settings) | 300,000 needs about 100 MB of kernel memory, more than the router can spare, so memory ran out before the limit applied. 65,536 needs at most about 22 MB. A router still on the old default is moved over; a value set by hand below 131,072 is kept |
| Connection lookup table | about 4,096 slots | a quarter of the limit (16,384) | Fewer collisions, less CPU per packet with many connections. Costs 64 KB |
| TCP window checking | strict | lenient (only stray resets rejected) | Hardware acceleration skips the kernel's TCP tracking, so a long-lived connection falling back to the kernel could otherwise be dropped as invalid. Merlin 386 does the same |
| FTP/SIP/H.323 helper slots | about 64 | 256 | Room for more simultaneous calls and transfers |
| Memory programs may reserve | half the RAM plus swap | all the RAM plus swap | dnsmasq with a large block list forks copies for some queries; with half the RAM those forks could fail. Merlin 386 does the same |
| Saved all-zero timeouts | applied (every connection expires at once) | ignored | From Merlin 386 |
| Idle TCP connection kept | 40 minutes | 2 hours 4 minutes | The minimum RFC 5382 recommends. Chat apps, push notifications and remote desktops sit idle for long periods. Stock values are moved over; values set by hand are kept |
| Closing and half-open TCP connections kept | 1–2 minutes | 30 s – 1 minute | Frees their slots sooner, offsetting the longer idle time |
| DNS queries waiting upstream at once | 150 | 1,000 | 150 could fill up at peak ("Maximum number of concurrent DNS queries reached") |
| DNS answers cached | 1,500 names | 10,000 names | Fewer repeat lookups with many devices. About 1–2 MB of RAM |
| Connection-tracker checksum checks | every packet | off | Less CPU for packets that miss the hardware fast path; the end devices still check every checksum. OpenWrt's default |

UDP timeouts are unchanged. Hardware acceleration (CTF, plus FA where the router enables it)
stays on. With QoS gone, nothing can switch it off behind your back any more. The only settings
left that turn it off are NAT Acceleration (LAN → Switch Control; leave it on Auto) and
per-device traffic monitoring (Tools → Other Settings → "Enable IPTraffic"; leave it on No).

### New: LAN → Port Isolation

A page under LAN that gives chosen LAN ports internet-only access. This is the common
`firewall-start` recipe (robocfg, vconfig, brctl and ebtables), done properly:

* LAN 2, 3 and 4 can be isolated. LAN 1 can't: on the RT-AC87U it is wired through the 5 GHz
  module, and isolating it would cut the module off.
* Isolated ports get their own switch VLAN, bridged into the LAN and filtered. Devices on them
  get DHCP, DNS (UDP and TCP), ping to the router, and the internet; nothing else.
  * They can't reach the router's web page, SSH, TFTP (including the 5 GHz module's settings
    file), UPnP/NAT-PMP port mapping, the module's control port or device discovery.
  * They can't reach the rest of the LAN, multicast or IPv6.
  * Two options, both off by default, allow the router's web page and SSH, and the rest of the
    LAN.
* It applies as soon as the LAN comes up, and again after every firewall start and Wi-Fi
  restart. Hand-written scripts lose the isolation when Wi-Fi restarts, because the firmware
  clears every bridge rule then.
* The switch layout is read from the switch at each start, so it follows hardware acceleration's
  port move. If the switch's answer looks wrong, nothing is changed and the page says
  "Not applied".
* It refuses a VLAN number that the ISP settings (LAN → IPTV) already use.
* An existing `firewall-start` isolation script keeps working after the upgrade. Remove it and
  tick the same port on the page to switch over.

### New: modern dark web interface

A dark theme over the whole interface:

* a deep slate page, header and side menu, with ASUS's logo and icons drawn for a dark
  background;
* slightly lighter rounded content cards;
* flat blue buttons and rounded dark inputs, in a clean system font;
* a redesigned sign-in page.

The Network Map, list tables, client list, pop-ups and the live graphs (Traffic Monitor,
temperatures, ping) follow it.

It is styling only: one stylesheet, `lean_theme.css`, loaded last on each page, plus a matching
style block in the two graph files. No page logic depends on it. Add-on pages (Diversion and
others, which write their page into `/www/user` at run time) get it too, added as the web server
serves them; the add-on's files aren't touched. The setup wizard keeps the original look.

### New: ASUS Router app discovery, rewritten

The ASUS Router app finds routers by broadcasting a "get info" request to UDP port 9999. ASUS's
closed `infosvr` answered it. lean has its own replacement (`build-scripts/discovery/lean_infosvr.c`),
written from ASUS's published packet layout:

* It answers only the two "get info" requests, only on the LAN bridge and from LAN addresses,
  at most 20 times a second.
* It contains nothing that can run a command or change a setting, and an image check confirms
  that.
* Its answer matches ASUS's byte for byte (compared in the emulator), except the flags for
  AiCloud and the remote-access tunnel, which lean doesn't have.

`get_webdavInfo.asp`, the web server's copy of the same details for ASUS's apps, is kept. It
now needs sign-in; ASUS's version shows it to any device on the LAN. The app then signs in and
works through the web server as before, on your own network.

### Web interface fixes

The first two faults are present on the original firmware too:

* **Wireless → General lost its side menu and stopped working** whenever the 5 GHz module wasn't
  answering (the first minute or two after every boot). The web server sent an empty 5 GHz
  channel list, which broke the page's script. An empty list now counts as "not ready yet",
  and the saved channel stays selectable, so Apply can't turn a fixed channel into Auto.
* **FAQ links ran a script from www.asus.com inside the admin page** (13 pages). On this build
  the address was malformed, so it never even worked. The links now go straight to ASUS's FAQ,
  and nothing from the internet runs in the admin page.

The other three fix leftovers of the features lean removed:

* **Tools → Other Settings' folder picker** gets its create, delete and rename pop-ups back.
* **USB Application** lists only what the firmware has (3G/4G) and finds that entry by page, not
  position, so its "switch the WAN to the modem first" handling works again.
* **VPN → VPN Client** opens the PPTP/L2TP client page instead of the OpenVPN one.

### Other fixes

* **USB storage and 3G/4G modems:** ASUS's code loaded the USB storage, SCSI disk, `sg` and
  ext4 drivers only when Samba or FTP was built in. They now load whenever USB is built in.
  Without them a stick isn't detected, and a 3G/4G stick can't switch out of its CD-ROM mode.
* **Network Map client list:** `networkmap` (closed, built with AiProtection) shares its client
  table with the web server. The table layout is now kept identical, so the list shows every
  client rather than none.
* **Closed ASUS programs:** `networkmap`, `protect_srv` and the discovery helper still load
  without the Trend Micro and notification libraries, through small stand-in libraries that
  behave as the real ones do with those features off.
* **Startup crashes:** with OpenSSL 1.1, uClibc crashed the web server and `email` at startup
  because of their library load order. Both are now linked so that can't happen.
* **UPnP:** port-range forwarding rules work with MiniUPnPd 2.3.
* **The WPS button handler** (`wps_monitor`, a closed ASUS binary) is installed, as on the
  original.
* **Restarting QoS no longer wipes** the firewall's mangle table: the command now does nothing.
* **Version** `384.13_10-lean6`, shown on the Firmware Upgrade page.

### Size

| | Asuswrt-Merlin 384.13_10 | lean6 |
|---|---|---|
| Firmware file | 38.4 MB | 17.5 MB |
| Root filesystem, unpacked | 96.6 MB | 38.4 MB |
| Web interface files | 19.2 MB | 6.6 MB |
| Programs and libraries | 551 | 405 |
| Processes after boot (emulated) | 101 | 84 |

## Development history (not released)

* **lean2 and lean3:** the first complete builds: features removed, packages updated,
  security fixes, tuning, Port Isolation. lean3 had a light version of the new theme.
* **lean4:** a second review done from scratch, adding:
  * the TFTP server fixes;
  * Port Isolation never on LAN 1, and never on an ISP VLAN;
  * TCP timeouts, `dns-forward-max` and checksum tuning;
  * compiler hardening of the LAN-facing services;
  * no ICMP redirects;
  * the leftover pages removed.

  ASUS's own code was reviewed against every published ASUS router CVE, which added the
  cross-site request, pre-sign-in hang, Feedback archive and format-string fixes, the Quantenna
  telnet switch-off, and the removal of `wsdd2` and `lld2d`. The theme became dark and the DNS
  cache grew to 10,000 names.
* **lean5:** every web page loaded in a browser. This fixed the Wireless page's side menu and the
  FAQ links, restored the folder pop-ups and removed the dead pages. lean5 ran on a real
  RT-AC87U, where Port Isolation was confirmed on the real switch chip.
* **lean6:** fixes for what lean5 showed on the real router:
  * the USB storage drivers;
  * the Network Map client list;
  * the theme on add-on pages;
  * the ASUS Router app discovery.

  It also closes a Port Isolation gap that the new discovery checks found: an isolated port's
  all-ones broadcasts (255.255.255.255) reached the router, so it got the discovery answer.
  They are now dropped, except DHCP. Hand-written `firewall-start` isolation scripts usually
  have the same gap.
