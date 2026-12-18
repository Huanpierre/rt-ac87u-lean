#!/usr/bin/env python3
"""Will the router take this image? Checks a .trx exactly as the stock 384.13_10 firmware does
when it is uploaded on Administration > Firmware Upgrade, then as rc does before writing flash.

Re-implemented from the code that runs on the router at upload time (second review):
  httpd do_upgrade_post  reads the body in 4096-byte chunks and keeps trx.len bytes, so an image
                         that isn't 4 KB aligned would keep part of the form's closing boundary
  check_imageheader      "HDR0" and the length (first 8 bytes)
  check_imagefile        (closed private.o, disassembled) CRC over the image, ASUS's key byte
                         (tail byte 36, computed from two bytes of the image), the version (only
                         checked on cpurev c0 boards: at least 380.738), product ID RT-AC87U
  rc mtd_write           magic, size within the 62 MB "linux" partition, CRC before erasing
Plus the boot side: LZMA kernel that decompresses, squashfs 4.0 xz root filesystem.
Finally it damages copies of the image (a flipped byte, another product ID, a wrong key, cut
short, bad magic) and checks each is rejected, so a pass means the checks really ran.

Usage: 60-trx-check.py <image.trx>      exit status 0 = the router will accept it
"""
import lzma, struct, sys, zlib

LINUX_MTD = 0x4000000 - 0x200000      # "linux" partition: 64 MB minus the 2 MB boot area
PRODUCT = "RT-AC87U"
passed = failed = 0


def ok(m):
    global passed; passed += 1; print("PASS  " + m)


def bad(m):
    global failed; failed += 1; print("FAIL  " + m)


def crc32(data):                       # Broadcom hndcrc32: reflected CRC-32, no final xor
    return zlib.crc32(data) ^ 0xffffffff


def upload(img):
    """What /tmp/linux.trx holds after the upload, or None if the header check refuses it."""
    body = img + b"\r\n------WebKitFormBoundaryABCDEFGHIJKLMNOP--\r\n"
    if img[:4] != b"HDR0":
        return None
    left = struct.unpack_from("<i", img, 4)[0]
    out = bytearray(); pos = 0
    while pos < len(body) and left > 0:
        chunk = body[pos:pos + 4096]; pos += len(chunk); left -= len(chunk); out += chunk
    return bytes(out)


def key_ok(f):
    ln = struct.unpack_from("<I", f, 4)[0]
    p1 = ((0x935 if ln > 0x24e4 else 0) + 4) * 4
    if ln > 0x8fdc30:
        off2 = 0x23f708
    elif ln > 0x24e4:
        off2 = (((ln - 16) & 0xffffffff) >> 2) - 2352 - 5
    else:
        off2 = 0
    p2 = ((off2 + 4) * 4) & 0xffffffff
    b1 = f[p1] if p1 < len(f) else 0
    b2 = f[p2] if p2 < len(f) else 0
    r = (((~b2) + b1) & 0xff) if b2 else (((b1 % 3) - 3) & 0xff)
    return r == f[-64:][36]


def accepted(img, cpurev=None):
    """0 = accepted; otherwise the reason."""
    f = upload(img)
    if f is None:
        return "header"
    if len(f) < 28:
        return "short"
    ln, crc = struct.unpack_from("<II", f, 4)
    if len(f[12:ln]) != ln - 12 or crc32(f[12:ln]) != crc:
        return "CRC"
    if not key_ok(f):
        return "key"
    tail = f[-64:]
    sn, en = struct.unpack_from("<HH", tail, 32)
    if cpurev == "c0" and (sn == 0 or en == 0 or sn < 380 or (sn == 380 and en <= 737)):
        return "version"
    if tail[4:16].split(b"\0")[0].rstrip(b" ").decode("latin1")[:12] != PRODUCT:
        return "product"
    if ln > LINUX_MTD:
        return "size"
    return 0


img = open(sys.argv[1], "rb").read()
magic, ln, crc, fv = struct.unpack_from("<4sIII", img, 0)
offs = struct.unpack_from("<III", img, 16)
tail = img[ln - 64:ln]
sn, en = struct.unpack_from("<HH", tail, 32)
print(f"INFO  {sys.argv[1]}: {len(img)} bytes; product {tail[4:16].split(bytes(1))[0].decode('latin1')}, "
      f"version {sn}.{en}, TRX v{fv >> 16}")

(ok if magic == b"HDR0" and ln == len(img) else bad)("TRX magic, and its length is the file's")
(ok if len(img) % 4096 == 0 else bad)("4 KB aligned (the upload keeps whole 4 KB chunks)")
(ok if crc32(img[12:ln]) == crc else bad)(f"CRC 0x{crc:08x}")
(ok if key_ok(img) else bad)("ASUS key byte")
(ok if ln <= LINUX_MTD else bad)(f"fits the firmware partition ({100 * ln // LINUX_MTD}% of 62 MB)")
(ok if sn >= 380 and en > 0 else bad)("version accepted on every board revision")
for rev in (None, "c0"):
    r = accepted(img, rev)
    (ok if r == 0 else bad)(f"stock upload check, board revision {rev or 'any'}: " + ("accepted" if r == 0 else f"refused ({r})"))
try:
    k = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(img[offs[0]:offs[1]])
    ok(f"kernel decompresses ({len(k)} bytes)")
except Exception as e:
    bad(f"kernel doesn't decompress: {e}")
sq = img[offs[1]:]
if sq[:4] == b"hsqs":
    comp, vmaj, vmin = struct.unpack_from("<H", sq, 20)[0], *struct.unpack_from("<HH", sq, 28)
    used = struct.unpack_from("<Q", sq, 40)[0]
    (ok if (vmaj, vmin, comp) == (4, 0, 4) and offs[1] + used <= ln - 64 else bad)(
        f"root filesystem squashfs {vmaj}.{vmin}, xz, ends before the ASUS tail")
else:
    bad("no squashfs root filesystem")


def fixcrc(b):
    b = bytearray(b); struct.pack_into("<I", b, 8, crc32(bytes(b[12:ln]))); return bytes(b)


def damaged(what, b):
    r = accepted(b)
    (ok if r else bad)(f"a copy with {what} is refused" + (f" ({r})" if r else " - NOT refused"))


b = bytearray(img); b[offs[1] + 0x100000] ^= 0xff; damaged("one byte flipped", bytes(b))
b = bytearray(img); b[ln - 64 + 4:ln - 64 + 12] = b"RT-AC68U"; damaged("another product ID", fixcrc(b))
b = bytearray(img); b[ln - 64 + 36] ^= 1; damaged("a wrong key byte", fixcrc(b))
damaged("the last 4 KB missing", img[:-4096])
b = bytearray(img); b[0:4] = b"HDR1"; damaged("bad magic", bytes(b))
print(f"RESULT trx-check: {passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
