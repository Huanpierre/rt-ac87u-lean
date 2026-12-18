# Lean RT-AC87U: stand-ins for libraries of features removed from this build (Trend Micro
# engine, notification centre) that ASUS's closed binaries still list as needed libraries.
include ../common.mak

CFLAGS += -Os -Wall -fPIC -I$(TOP)/nt_center/lib
LIBS := libnt.so libbwdpi.so libsqlite3.so.0

all: $(LIBS)

libnt.so: nt_compat.c
	$(CC) $(CFLAGS) -shared -Wl,-soname,$@ -o $@ $<

libbwdpi.so: bwdpi_compat.c
	$(CC) $(CFLAGS) -shared -Wl,-soname,$@ -o $@ $<

libsqlite3.so.0: sqlite_placeholder.c
	$(CC) $(CFLAGS) -shared -Wl,-soname,$@ -o $@ $<

install: all
	install -d $(INSTALLDIR)/usr/lib
	install -m 0755 $(LIBS) $(INSTALLDIR)/usr/lib/
	$(STRIP) $(addprefix $(INSTALLDIR)/usr/lib/,$(LIBS))

clean:
	rm -f $(LIBS)
