/*
 * File-backed replacement for the RT-AC87U's libnvram.so, for running the firmware in QEMU.
 *
 * The real library talks to the Broadcom kernel NVRAM driver (/dev/nvram), which does not
 * exist outside the router. This one keeps the same seven exported functions and stores
 * name=value pairs in NVRAM_FILE, shared between processes:
 *   - readers re-parse the file only when it changes (stat check);
 *   - writers take an flock, re-read, modify, write a temp file and rename() it, so a
 *     reader always sees a complete file;
 *   - nvram_get() returns pointers that stay valid for the life of the process, as callers
 *     expect: unchanged values keep their address, changed values get a new allocation
 *     (old ones are leaked deliberately, which is fine for an emulator run).
 *
 * Build: arm-brcm-linux-uclibcgnueabi-gcc -O2 -fPIC -shared -o libnvram.so nvram_emu.c
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#define NVRAM_FILE  "/nvram_emu/nvram.db"
#define NVRAM_LOCK  "/nvram_emu/nvram.lock"
#define NVRAM_SPACE 0x10000
#define HASH_SIZE   8192            /* power of two, > 2x the ~2500 keys Asuswrt uses */

struct ent { char *name; char *value; };
static struct ent tab[HASH_SIZE];
static struct stat last;            /* stat of the file at last load */
static int loaded;

static unsigned hash(const char *s)
{
	unsigned h = 2166136261u;
	while (*s) h = (h ^ (unsigned char)*s++) * 16777619u;
	return h & (HASH_SIZE - 1);
}

static struct ent *slot(const char *name, int create)
{
	unsigned i = hash(name);
	while (tab[i].name) {
		if (!strcmp(tab[i].name, name)) return &tab[i];
		i = (i + 1) & (HASH_SIZE - 1);
	}
	if (!create) return NULL;
	tab[i].name = strdup(name);
	return &tab[i];
}

/* set value, keeping the old pointer if the text is unchanged */
static void put(const char *name, const char *value)
{
	struct ent *e = slot(name, value != NULL);
	if (!e) return;
	if (!value) { e->value = NULL; return; }
	if (e->value && !strcmp(e->value, value)) return;
	e->value = strdup(value);
}

/* (re)load the file if it changed since the last load */
static void sync_in(int force)
{
	struct stat st;
	if (stat(NVRAM_FILE, &st) < 0) { loaded = 1; return; }
	if (!force && loaded && st.st_mtime == last.st_mtime && st.st_size == last.st_size &&
	    st.st_ino == last.st_ino && st.st_ctime == last.st_ctime)
		return;
	int fd = open(NVRAM_FILE, O_RDONLY);
	if (fd < 0) return;
	char *buf = malloc(st.st_size + 2);
	ssize_t n = 0, r;
	while (buf && n < st.st_size && (r = read(fd, buf + n, st.st_size - n)) > 0) n += r;
	close(fd);
	if (!buf) return;
	buf[n] = buf[n + 1] = 0;
	/* mark everything absent, then re-add what the file holds */
	for (int i = 0; i < HASH_SIZE; i++) if (tab[i].name) tab[i].value = tab[i].value ? tab[i].value : NULL;
	static char present[HASH_SIZE];
	memset(present, 0, sizeof(present));
	for (char *p = buf; p < buf + n && *p; p += strlen(p) + 1) {
		char *eq = strchr(p, '=');
		if (!eq) continue;
		*eq = 0;
		put(p, eq + 1);
		present[slot(p, 0) - tab] = 1;
		*eq = '=';
	}
	for (int i = 0; i < HASH_SIZE; i++) if (tab[i].name && !present[i]) tab[i].value = NULL;
	free(buf);
	last = st;
	loaded = 1;
}

static int sync_out(void)
{
	char tmp[64];
	snprintf(tmp, sizeof(tmp), NVRAM_FILE ".%d", getpid());
	FILE *f = fopen(tmp, "w");
	if (!f) return -errno;
	for (int i = 0; i < HASH_SIZE; i++)
		if (tab[i].name && tab[i].value) {
			fputs(tab[i].name, f); fputc('=', f); fputs(tab[i].value, f); fputc(0, f);
		}
	fputc(0, f);
	/* durable before visible: data, then the rename, then the directory entry */
	if (fflush(f) != 0 || fsync(fileno(f)) != 0) { fclose(f); unlink(tmp); return -EIO; }
	if (fclose(f) != 0) { unlink(tmp); return -EIO; }
	if (rename(tmp, NVRAM_FILE) < 0) { unlink(tmp); return -errno; }
	int dfd = open("/nvram_emu", O_RDONLY);
	if (dfd >= 0) { fsync(dfd); close(dfd); }
	stat(NVRAM_FILE, &last);
	return 0;
}

static int modify(const char *name, const char *value)
{
	if (!name || !*name) return -EINVAL;
	int lk = open(NVRAM_LOCK, O_CREAT | O_RDWR, 0600);
	if (lk >= 0) flock(lk, LOCK_EX);
	sync_in(1);
	put(name, value);
	int ret = sync_out();
	if (lk >= 0) { flock(lk, LOCK_UN); close(lk); }
	return ret;
}

int nvram_init(void *unused) { (void)unused; sync_in(0); return 0; }

char *nvram_get(const char *name)
{
	if (!name) return NULL;
	sync_in(0);
	struct ent *e = slot(name, 0);
	return e ? e->value : NULL;
}

int nvram_set(const char *name, const char *value) { return modify(name, value ? value : ""); }
int nvram_unset(const char *name) { return modify(name, NULL); }
int nvram_commit(void) { sync(); return 0; }

int nvram_getall(char *buf, int count)
{
	if (!buf || count <= 0) return -EINVAL;
	sync_in(0);
	int n = 0;
	for (int i = 0; i < HASH_SIZE; i++) {
		if (!tab[i].name || !tab[i].value) continue;
		int len = strlen(tab[i].name) + 1 + strlen(tab[i].value) + 1;
		if (n + len + 1 > count) return -ENOMEM;
		n += sprintf(buf + n, "%s=%s", tab[i].name, tab[i].value) + 1;
	}
	buf[n] = 0;
	return 0;
}

/* The real call passes a string through the kernel to (de)obfuscate stored passwords.
 * Here the stored and transferred forms are the same. */
char *nvram_xfr(const char *buf)
{
	static char out[1025];
	if (!buf || strlen(buf) * 2 + 1 > 1024) return NULL;
	strcpy(out, buf);
	return out;
}

/*
 * Switch emulation. The firmware reads port link state from the BCM5301x switch through the
 * Broadcom "et" driver's private ioctls (SIOCGETCROBORD = SIOCDEVPRIVATE+14 with
 * {page<<16|reg, 0, value} in ifr_data). There is no switch in QEMU, so the ioctl fails and
 * wanduck treats WAN as "cable unplugged" (DNS hijacked to 10.0.0.1, no NAT). Answer as a
 * switch with every port linked at 1 Gb/s would; everything else goes to the kernel.
 * This library is loaded before libc by every firmware program, so this ioctl() is the one
 * they all resolve.
 */
#include <sys/syscall.h>
#include <stdarg.h>
#include <net/if.h>

#define EMU_SIOCDEVPRIVATE 0x89F0
#define EMU_SIOCGETCROBORD (EMU_SIOCDEVPRIVATE + 14)
#define EMU_SIOCSETCROBOWR (EMU_SIOCDEVPRIVATE + 15)

int ioctl(int fd, unsigned long req, ...)
{
	va_list ap;
	va_start(ap, req);
	void *arg = va_arg(ap, void *);
	va_end(ap);

	if (req == EMU_SIOCGETCROBORD && arg) {
		int *v = (int *)((struct ifreq *)arg)->ifr_data;
		unsigned page = (unsigned)v[0] >> 16, reg = v[0] & 0xffff;
		int val = 0;
		if (page == 0x01 && reg == 0x00) val = 0x1f;   /* link status: ports 0-4 up */
		if (page == 0x01 && reg == 0x04) val = 0x2aa;  /* speed: 2 bits/port, 2 = 1000 */
		if (page == 0x01 && reg == 0x08) val = 0x1f;   /* duplex: full */
		v[1] = v[2] = val;                              /* both driver ABI layouts */
		return 0;
	}
	if (req == EMU_SIOCSETCROBOWR)
		return 0;
	return syscall(SYS_ioctl, fd, req, arg);
}
