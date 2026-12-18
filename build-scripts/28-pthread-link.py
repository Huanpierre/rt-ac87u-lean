#!/usr/bin/env python3
"""Lean fix: link libpthread explicitly into programs that use OpenSSL 1.1.

OpenSSL 1.1's libcrypto uses threads. uClibc only works if libpthread comes before libc in a
program's own library list: when libpthread is loaded later, as a dependency of libcrypto,
libc's pthread stubs call themselves until the stack overflows. In stock, httpd got
-lpthread from the Trend Micro libraries and email from the notification-centre branch of
its rule; with those features removed both crashed at startup (httpd: no web UI).
58-symcheck.py flags any program with this load order.

Usage: python3 28-pthread-link.py /build/merlin-lean      Idempotent.
"""
import sys

lean = sys.argv[1].rstrip("/")
R = f"{lean}/release/src/router"


def patch(path, old, new, label):
    text = open(path).read()
    if new in text and text.count(old) <= new.count(old):
        print(f"{label:<8} already applied")
        return
    if text.count(old) != 1:
        sys.exit(f"{path}: expected 1 match, found {text.count(old)}: {old[:70]!r}")
    open(path, "w").write(text.replace(old, new))
    print(f"{label:<8} -lpthread added")


patch(f"{R}/httpd/Makefile",
      "LIBS += -L$(TOP)/sqlite/.libs -lsqlite3\nLIBS += -lpthread\nendif\n",
      "LIBS += -L$(TOP)/sqlite/.libs -lsqlite3\nLIBS += -lpthread\nendif\n"
      "# lean: OpenSSL 1.1 needs libpthread ahead of libc (see 28-pthread-link.py)\n"
      "ifneq ($(RTCONFIG_BWDPI),y)\nLIBS += -lpthread\nendif\n",
      "httpd")

patch(f"{R}/Makefile",
      '\t\tLIBS="-lcrypto -lssl $(if $(RTCONFIG_QCA), -ldl)"\n',
      '\t\tLIBS="-lcrypto -lssl -lpthread $(if $(RTCONFIG_QCA), -ldl)"\n',
      "email")
