#
# lean (45): ASUS device discovery (UDP 9999) so the ASUS Router app finds the router; see
# lean_infosvr.c. ASUS's infosvr sources in this directory are not built (07-drop-infosvr.py).
#
include ../.config

CFLAGS += -I$(SRCBASE)/include -Wall -Os
ifeq ($(RTCONFIG_BCMARM),y)
CFLAGS += -I$(SRCBASE)/common/include
endif
# nvram_get only: libshared would also pull in the 5 GHz module's library
LDFLAGS = -L$(TOP)/nvram$(BCMEX)$(EX7) -lnvram
ifeq ($(RTCONFIG_BCMARM),y)
LDFLAGS += -lgcc_s
endif

all: infosvr

infosvr: lean_infosvr.c
	$(CC) $(CFLAGS) -o $@ $< $(LDFLAGS)
	$(STRIP) $@

install: all
	install -d $(INSTALLDIR)/usr/sbin
	install infosvr $(INSTALLDIR)/usr/sbin

clean:
	rm -f *.o *~ infosvr
