#!/usr/bin/env python3
"""Test client for the router's ASUS discovery service (UDP 9999), as the ASUS Router app and
Device Discovery use it. Runs on the test host, in a network namespace.

Usage: asus-discover.py <request> [dest] [wait]
  request: getinfo | ex2 | manu-cmd (the old command request, CVE-2014-9583) | manu-info
           (ASUS's manufacturing request) | setinfo | short | long | wrongsvc | burst
Prints one line per answer, then "<n> replies".
"""
import socket, struct, sys, time

kind = sys.argv[1]
dest = sys.argv[2] if len(sys.argv) > 2 else "255.255.255.255"
wait = float(sys.argv[3]) if len(sys.argv) > 3 else 3


def hdr(op, info=0x12345678):
    return struct.pack("<BBHI", 12, 21, op, info)


def pdu(b):
    return (b + bytes(512))[:512]


ex_hdr = lambda op: hdr(op) + bytes(6) + b"admin".ljust(32, b"\0")   # IBOX_COMM_PKT_HDR_EX
cmd = b"touch /tmp/emu-discovery-pwned; nvram set emu_pwned=1"
reqs = {
    "getinfo": [pdu(hdr(0x1F))],
    "ex2": [pdu(hdr(0x35))],
    "manu-cmd": [pdu(ex_hdr(0x33) + struct.pack("<H", len(cmd)) + cmd)],
    "manu-info": [pdu(ex_hdr(0x34))],
    "setinfo": [pdu(ex_hdr(0x22)), pdu(ex_hdr(0x23))],
    "short": [hdr(0x1F) + bytes(92)],
    "long": [hdr(0x1F) + bytes(592)],
    "wrongsvc": [pdu(struct.pack("<BBHI", 11, 21, 0x1F, 1))],
    "burst": [pdu(hdr(0x1F, i)) for i in range(60)],
}[kind]

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("", 9999))                      # answers are broadcast to the asker's port
for r in reqs:
    s.sendto(r, (dest, 9999))
sent = set(reqs)
z = lambda b: b.split(b"\0")[0].decode("latin1")
s.settimeout(0.3)
end, n = time.time() + wait, 0
while time.time() < end:
    try:
        d, a = s.recvfrom(4096)
    except socket.timeout:
        continue
    if d in sent:                        # our own broadcast
        continue
    n += 1
    sv, pt, op, info = struct.unpack_from("<BBHI", d)
    g = d[8:256]
    st = d[272:478]
    u = st[4:132]
    wan = socket.inet_ntoa(struct.pack(">I", struct.unpack_from("<I", u, 69)[0]))
    print(f"reply from={a[0]} len={len(d)} svc={sv} type={pt} op=0x{op:x} info=0x{info:x}"
          f" product={z(g[192:224])} fw={z(g[224:240])} mac={g[241:247].hex(':')} sw_mode={g[247]}"
          f" mask={z(g[160:192])} ssid={z(g[128:160])!r} printer={z(g[0:128])!r}"
          f" magic=0x{struct.unpack_from('<H', st, 0)[0]:x} cap=0x{struct.unpack_from('<H', st, 2)[0]:x}"
          f" webdav={u[0]} wanip={wan} notdefault={u[74]} aihome={u[94]}"
          f" api={st[134]} aae={st[135]} labelmac={st[200:206].hex(':')} tail={'zero' if not any(d[478:]) else 'nonzero'}")
print(f"{n} replies")
