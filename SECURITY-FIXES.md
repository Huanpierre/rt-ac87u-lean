# Security fixes

Security changes in RT-AC87U lean (`384.13_10-lean6`), compared with Asuswrt-Merlin 384.13_10.
The emulator's security tests attack the fixes in section 1 the way the published exploits do.
Asuswrt-Merlin 384.13_10 fails 21 of those 40 checks. Most are published attacks that work on
it; the rest find a service running that lean removes or restricts. lean6 passes all 40.

## 1. Fixes in ASUS's and Asuswrt-Merlin's own code

| Problem | Fix |
|---|---|
| Command injection through the bandwidth limiter's settings (**CVE-2023-39780**, on CISA's list of exploited vulnerabilities; used in 2025 to backdoor thousands of ASUS routers) | The bandwidth limiter is removed with QoS, and its rates were made to be checked before that |
| Format string in the system log helper (**CVE-2023-35086**) | Logged text is never used as a format |
| Request and settings values used as `printf` formats in 16 places, one of them a request parameter | Written as plain text; two strings that could lose their terminator fixed |
| Crash on malformed `%` escapes, before sign-in (**CVE-2022-26376**) | Asuswrt-Merlin 386's decoder |
| A huge `Content-Length` hangs the web server before sign-in | Rejected, as in Merlin 386 |
| Before sign-in, a request that promised a body and never sent it hung the web server for days (5 s per promised byte). Still the case in Merlin 386 | It gives up at the first 5 s of silence |
| Cross-site request forgery: while signed in, any web page in the same browser could make the router open its web interface to the internet (one link to `enable_remote_control.cgi`), or replace `/jffs` (a hidden form), where add-ons and custom scripts run as root. Still the case in Merlin 386 | The sign-in cookie is `SameSite=Strict`, so browsers never send it on a request another site starts. The remote-access shortcut is removed (only the removed ASUS app tunnel used it) |
| The Feedback page's archive (system log and settings) could be downloaded without signing in | Sign-in needed, and never served over TFTP |
| The ROG gaming app interface copied request data, unchecked, into a fixed-size buffer (after sign-in) | Removed |
| `get_webdavInfo.asp` (router model, firmware, MAC, Wi-Fi name) shown to any LAN device without sign-in | Sign-in needed |
| TFTP server for the 5 GHz module: any LAN or guest device could upload files (**CVE-2023-47678**) | Uploads only from the module's own subnets; its boot files can't be overwritten; guest Wi-Fi can't reach TFTP at all |
| TFTP served every file in `/tmp` to any LAN device, including the saved configuration that Administration → Save setting leaves there (router password, Wi-Fi keys) and the system log | Any address gets only the module's boot files; everything else only the module's subnets get; the saved configuration and the log no one gets |
| A LAN device posing as the 5 GHz module could replace files the router made in `/tmp` (DNS server list, firewall rules) over TFTP | Only new files, and the module's own uploads, are accepted |
| TFTP uploads followed links in `/tmp` | Only plain files are written |
| One malformed packet stopped the TFTP server for good (the 5 GHz module needs it again after a reset) | Bad packets are dropped and the server carries on |
| Reads of the file holding the 5 GHz Wi-Fi settings went unrecorded | Logged |
| The 5 GHz module's telnet server has no password (**CVE-2025-3461**; the module firmware is closed and unpatched) | Switched off at every start, using the module firmware's own command |
| ASUS's discovery service (`infosvr`, UDP 9999) is a closed program with a history of remote command execution (**CVE-2014-9583**), and on the original also answers its manufacturing-mode request (which switches a factory-test setting on) | Replaced by lean's own responder. It answers only the two "get info" requests, only from the LAN, at most 20 times a second, and contains nothing that can run a command or change a setting (checked in the image) |
| DHCP client (WAN side) read past the end of short packets | Length check |
| L2TP client host-name off-by-one | Fixed |
| Restarting QoS wiped the firewall's mangle table until the next firewall restart | QoS removed; the command does nothing |
| The updated curl and wget, as taken from Asuswrt-Merlin 386 and `main`, logged every call to `/jffs` (ASUS debugging; 384.13_10's versions didn't) | Off |
| avahi published the router to wide-area DNS | Local network only |
| Port Isolation (and hand-written `firewall-start` isolation scripts): an isolated port's all-ones broadcasts (255.255.255.255) reached the router, so it got the discovery answer (model, firmware, Wi-Fi name) | Dropped, except DHCP |

## 2. Hardening

* **Compiler hardening:** httpd, dnsmasq, MiniUPnPd and the TFTP server are built with a stack
  protector and full RELRO. A buffer overflow is then caught instead of exploited, and their
  function tables are read-only. Dropbear is also PIE.
* **Routing:** no ICMP redirects or source routing, sent or obeyed, on any interface.
* **SSH:** no DSS host keys.
* **Hidden pages:** pages of removed features that could still be opened by address after
  sign-in are gone.
* **Removed attack surface:** Samba, FTP, AiCloud's WebDAV server, the media servers,
  Download Master, SNMP, Tor, the PPTP and OpenVPN servers, the printer server, `lld2d`, `wsdd2`
  and the ASUS app's remote-access tunnel no longer exist on the router. Nothing listens on the
  internet side, and the emulator checks that.

## 3. Updated components and the published vulnerabilities fixed

The CVE numbers come from each project's own changelog in the source tree, for the releases
between the old and new version. Where a changelog describes a fix without its CVE number, the
row says so.

| Component | From → to | Published vulnerabilities fixed (selection where marked) |
|---|---|---|
| OpenSSL | 1.0.2u and 1.1.1g → 1.1.1w | Fixed in 1.1.1h–w: CVE-2020-1971, CVE-2021-23839, CVE-2021-23840, CVE-2021-23841, CVE-2021-3449, CVE-2021-3450, CVE-2021-3711, CVE-2021-3712, CVE-2022-0778, CVE-2022-1292, CVE-2022-2068, CVE-2022-2097, CVE-2022-4304, CVE-2022-4450, CVE-2023-0215, CVE-2023-0286, CVE-2023-0464, CVE-2023-0465, CVE-2023-0466, CVE-2023-2650, CVE-2023-3446, CVE-2023-3817, CVE-2023-4807. After 1.1.1 reached end of life, Asuswrt-Merlin backported further fixes, including CVE-2024-5535, CVE-2024-9143 and CVE-2025-9230 (each checked in the source). OpenSSL 1.0.2 is gone entirely |
| dnsmasq | 2.81 → 2.93 | CVE-2020-25681 to CVE-2020-25687 ("DNSpooq"), CVE-2021-3448, CVE-2022-0934, CVE-2023-28450 (the default EDNS packet size; described without its number), CVE-2023-50387 and CVE-2023-50868 ("KeyTrap", DNSSEC), CVE-2026-2291 (heap overwrite with long domain names) |
| Dropbear | 2020.80 → 2026.95 | CVE-2019-6111, CVE-2021-36369, CVE-2023-48795 ("Terrapin"), CVE-2025-14282, CVE-2025-47203, CVE-2026-35385, CVE-2026-146431 |
| curl | 7.67.0 → 8.17.0 | Every curl advisory published up to 8.17.0 that affected 7.67.0; curl lists them at https://curl.se/docs/vuln-7.67.0.html |
| wget | 1.20 → 1.25.0 | CVE-2024-10524, plus unnumbered fixes |
| MiniUPnPd | 2.1 → 2.3.13 | CVE-2026-107159, plus unnumbered fixes |
| zlib | 1.2.5 → 1.3.2 | CVE-2016-9840, CVE-2016-9841, CVE-2016-9842, CVE-2016-9843, CVE-2018-25032, CVE-2022-37434 (zlib's changelog describes these without numbers) |
| BusyBox | 1.25.1 → 1.25.1 + fixes | Asuswrt-Merlin's later fixes for the DHCP client and server, awk, ash, the unpackers and wget, plus a DHCP client length check |
| CA certificates | 2020 → December 2026 | Distrusted and expired certificate authorities removed (Mozilla's list) |

## 4. Not fixed

These remain open:

* **Closed ASUS components can't be patched:**
  * The Wi-Fi drivers. The 2021 "FragAttacks" Wi-Fi flaws are unfixed for this model, so use
    WPA2 (AES) on both radios.
  * The Quantenna 5 GHz module's firmware. It has unpatched 2025 flaws (CVE-2025-3459 to 3461,
    CVE-2025-32455 to 32459): a passwordless telnet server, which lean switches off, and command
    injection in its control scripts. A device on the main LAN can reach those scripts through
    the module's unauthenticated control interface. Guest Wi-Fi and ports isolated with Port
    Isolation can't reach the module, so keep untrusted devices there.
  * `networkmap`, the Network Map's client scanner.
* **Kernel:** Linux 2.6.36, the only version the closed drivers support. It has the fixes for the
  remote TCP crash bugs of 2019 ("SACK Panic", CVE-2019-11477, 11478 and 11479; checked in the
  source). Most other kernel flaws need local access, and nothing on the router listens on the
  internet side.
* **curl 8.17.0:** later releases need OpenSSL 3. Of the advisories published since, the one
  rated High needs HTTP/2, which this build doesn't include. Most others are in parts that aren't
  built, and the firmware's own scripts use none of the rest.
* **dnsmasq's DNSSEC validation:** it has open advisories in 2.93, and it is off by default.
  Leave it off.
* **TFTP reads:** any LAN device can read the 5 GHz module's boot files, including the file with
  its Wi-Fi settings, because the module's boot loader needs them. Reads of that file are logged.
  Guest Wi-Fi and isolated ports can't reach TFTP.
* **The web server handles one request at a time:** a device on the main LAN can slow the web
  page down by sending a request a byte at a time. Routing, Wi-Fi and DNS aren't affected.

## Reporting a security problem

Use this repository's private vulnerability reporting (the Security tab → "Report a
vulnerability"), so the details aren't public. This is a hobby project without support; fixes
aren't promised.
