/*
 * lean (45): ASUS device discovery for the RT-AC87U lean firmware.
 *
 * The ASUS Router app and ASUS's Device Discovery utility find a router by broadcasting a
 * 512-byte "get info" request to UDP port 9999, which ASUS's infosvr answered. Lean did not
 * build infosvr: its core is not in the public source, and it used to run any command it was
 * sent (CVE-2014-9583). Without it the app could not find the router. This replacement,
 * written for lean, does only the discovery part:
 *
 *  - It answers NET_CMD_ID_GETINFO (0x1F) and NET_CMD_ID_GETINFO_EX2 (0x35) and nothing else.
 *    It runs no commands, changes no settings, and reads nothing from a request but its 8-byte
 *    header.
 *  - It takes requests only on the LAN bridge (SO_BINDTODEVICE) and only from LAN addresses.
 *    The firewall also drops WAN input.
 *  - It sends at most 20 answers a second.
 *  - Its answers use the layout of shared/iboxcom.h and the values ASUS's infosvr sends for
 *    this router, except the flags for features lean does not have: AiCloud, and the app's
 *    remote-access tunnel (mastiff).
 *
 * Usage: infosvr <LAN interface>      (rc's start_infosvr() runs "infosvr br0")
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <signal.h>
#include <time.h>
#include <sys/types.h>
#include <sys/socket.h>
#include <net/if.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <bcmnvram.h>

#define SVR_PORT	9999
#define PDU_LEN		512		/* INFO_PDU_LENGTH: requests and answers are exactly this */
#define MAX_PER_SEC	20

#define SVC_IBOX_INFO	12		/* NET_SERVICE_ID_IBOX_INFO */
#define TYPE_CMD	21		/* NET_PACKET_TYPE_CMD */
#define TYPE_RES	22		/* NET_PACKET_TYPE_RES */
#define OP_GETINFO	0x1F		/* NET_CMD_ID_GETINFO */
#define OP_GETINFO_EX2	0x35		/* NET_CMD_ID_GETINFO_EX2 */

#define EXTEND_MAGIC	0x8082
#define CAP_SWCTRL	0x0040		/* EXTEND_CAP_SWCTRL; no WEBDAV (AiCloud), no AAE_BASIC (tunnel) */
#define APP_API_LEVEL	2		/* what ASUS's infosvr for this router sends */
#define AIHOME_API	19		/* EXTEND_AIHOME_API_LEVEL (shared.h) */

/* The answer, as in shared/iboxcom.h (packed, little-endian except the two WebDAV ports) */
#pragma pack(1)
struct res_hdr {		/* IBOX_COMM_PKT_RES */
	unsigned char svc, type;
	unsigned short op;
	unsigned int info;
};
struct get_info {		/* PKT_GET_INFO (no WCLIENT) */
	char printer[128], ssid[32], netmask[32], product[32], firmware[16];
	unsigned char opmode, mac[6], sw_mode;
};
struct webdav_info {		/* WEBDAV_INFO_T */
	unsigned char enable, http_type;
	unsigned short http_port;
	unsigned char enable_ddns;
	char hostname[64];
	unsigned int wan_ip;
	unsigned char wan_state, not_default;
	unsigned short https_port;
};
struct storage_info {		/* STORAGE_INFO_T; the union is DEVICE_INFO_T padded to 128 */
	unsigned short magic, cap;
	union {
		struct {
			struct webdav_info wt;
			unsigned char hw[16];			/* HWCTRL_INFO_T */
			unsigned char rog_api, aihome_api, aiprot_api, rsvd[13];	/* SWCTRL_INFO_T */
		} dev;
		unsigned char reserved[128];
	} u;
	unsigned short app_http_port;
	unsigned char app_api, enable_aae;
	char aae_id[64];
	unsigned char label_mac[6];
};
#pragma pack()
#define WS_INFO_LEN	16		/* WS_INFO_T, sent empty as by ASUS's infosvr */

typedef char check_get_info[sizeof(struct get_info) == 248 ? 1 : -1];
typedef char check_webdav[sizeof(struct webdav_info) == 77 ? 1 : -1];
typedef char check_storage[sizeof(struct storage_info) == 206 ? 1 : -1];
typedef char check_fits[sizeof(struct res_hdr) + sizeof(struct get_info) + WS_INFO_LEN +
			sizeof(struct storage_info) <= PDU_LEN ? 1 : -1];

static const char *nv(const char *name)
{
	const char *v = nvram_get(name);
	return v ? v : "";
}

static int nv_int(const char *name)
{
	return atoi(nv(name));
}

static void put_le16(void *p, unsigned int v)
{
	unsigned char *b = p;
	b[0] = v & 0xff; b[1] = (v >> 8) & 0xff;
}

static void put_be16(void *p, unsigned int v)
{
	unsigned char *b = p;
	b[0] = (v >> 8) & 0xff; b[1] = v & 0xff;
}

static void put_le32(void *p, unsigned int v)
{
	unsigned char *b = p;
	b[0] = v & 0xff; b[1] = (v >> 8) & 0xff; b[2] = (v >> 16) & 0xff; b[3] = (v >> 24) & 0xff;
}

/* nul: leave room for a terminating NUL. ASUS fills the SSID field to all 32 bytes. */
static void put_str(char *dst, size_t size, const char *src, int nul)
{
	size_t n = strlen(src), max = nul ? size - 1 : size;

	if (n > max)
		n = max;
	memset(dst, 0, size);
	memcpy(dst, src, n);
}

static void put_mac(unsigned char *dst, const char *s)
{
	unsigned int m[6];
	int i;

	if (sscanf(s, "%x:%x:%x:%x:%x:%x", &m[0], &m[1], &m[2], &m[3], &m[4], &m[5]) == 6)
		for (i = 0; i < 6; i++)
			dst[i] = m[i] & 0xff;
}

static int from_lan(struct in_addr a)
{
	struct in_addr ip, mask;

	if (!inet_aton(nv("lan_ipaddr"), &ip) || !inet_aton(nv("lan_netmask"), &mask) || !mask.s_addr)
		return 0;
	return ((a.s_addr ^ ip.s_addr) & mask.s_addr) == 0;
}

static int under_rate_limit(void)
{
	static time_t second;
	static int count;
	time_t now = time(NULL);

	if (now != second) {
		second = now;
		count = 0;
	}
	return ++count <= MAX_PER_SEC;
}

static void build_answer(unsigned char *res, unsigned int op, const unsigned char *req)
{
	struct res_hdr *h = (struct res_hdr *)res;
	struct get_info *g = (struct get_info *)(res + sizeof(*h));
	struct storage_info *st = (struct storage_info *)(res + sizeof(*h) + sizeof(*g) + WS_INFO_LEN);
	char buf[64];
	const char *product;
	struct in_addr wan;
	int unit;

	memset(res, 0, PDU_LEN);
	h->svc = SVC_IBOX_INFO;
	h->type = TYPE_RES;
	put_le16(&h->op, op);
	if (op == OP_GETINFO_EX2) {
		memcpy(&h->info, req + 4, 4);		/* transaction ID back, as ASUS does */
		put_str(g->printer, sizeof(g->printer), ":-1!$", 1);	/* no disk details */
	}

	put_str(g->ssid, sizeof(g->ssid), nv("wl0_ssid"), 0);
	put_str(g->netmask, sizeof(g->netmask), nv("lan_netmask"), 1);
	product = *nv("odmpid") ? nv("odmpid") : nv("productid");
	put_str(g->product, sizeof(g->product), product, 1);
	snprintf(buf, sizeof(buf), "%s.%s", nv("firmver"), nv("buildno"));
	put_str(g->firmware, sizeof(g->firmware), buf, 1);
	put_mac(g->mac, nv("lan_hwaddr"));
	g->sw_mode = nv_int("sw_mode");

	put_le16(&st->magic, EXTEND_MAGIC);
	put_le16(&st->cap, CAP_SWCTRL);
	st->u.dev.wt.enable = 0;			/* no AiCloud in lean */
	st->u.dev.wt.http_type = nv_int("st_webdav_mode");
	put_be16(&st->u.dev.wt.http_port, nv_int("webdav_http_port"));
	put_be16(&st->u.dev.wt.https_port, nv_int("webdav_https_port"));
	if (nv_int("ddns_enable_x")) {
		st->u.dev.wt.enable_ddns = 1;
		put_str(st->u.dev.wt.hostname, sizeof(st->u.dev.wt.hostname), nv("ddns_hostname_x"), 1);
	}
	unit = nv_int("wan_primary");
	snprintf(buf, sizeof(buf), "wan%d_ipaddr", (unit >= 0 && unit < 10) ? unit : 0);
	if (inet_aton(nv(buf), &wan))
		put_le32(&st->u.dev.wt.wan_ip, ntohl(wan.s_addr));
	st->u.dev.wt.not_default = nv_int("x_Setting");
	st->u.dev.aihome_api = AIHOME_API;
	put_le16(&st->app_http_port, nv_int("dm_http_port"));
	st->app_api = APP_API_LEVEL;
	st->enable_aae = 0;				/* no remote-access tunnel in lean */
	put_mac(st->label_mac, nv("lan_hwaddr"));
}

static int open_socket(const char *ifname)
{
	struct sockaddr_in a;
	struct ifreq ifr;
	int s, on = 1;

	if ((s = socket(AF_INET, SOCK_DGRAM, 0)) < 0)
		return -1;
	memset(&ifr, 0, sizeof(ifr));
	strncpy(ifr.ifr_name, ifname, IFNAMSIZ - 1);
	memset(&a, 0, sizeof(a));
	a.sin_family = AF_INET;
	a.sin_port = htons(SVR_PORT);
	a.sin_addr.s_addr = htonl(INADDR_ANY);
	if (setsockopt(s, SOL_SOCKET, SO_BROADCAST, &on, sizeof(on)) < 0 ||
	    setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &on, sizeof(on)) < 0 ||
	    setsockopt(s, SOL_SOCKET, SO_BINDTODEVICE, &ifr, sizeof(ifr)) < 0 ||
	    bind(s, (struct sockaddr *)&a, sizeof(a)) < 0) {
		close(s);
		return -1;
	}
	return s;
}

int main(int argc, char **argv)
{
	unsigned char req[PDU_LEN + 1], res[PDU_LEN];
	struct sockaddr_in from, to;
	socklen_t fromlen;
	ssize_t n;
	unsigned int op;
	int s;

	if (argc != 2 || !argv[1][0] || strlen(argv[1]) >= IFNAMSIZ) {
		fprintf(stderr, "usage: infosvr <LAN interface>  (lean: ASUS device discovery only)\n");
		return 1;
	}
	signal(SIGPIPE, SIG_IGN);
	while ((s = open_socket(argv[1])) < 0)		/* the bridge may not be up yet */
		sleep(5);

	for (;;) {
		fromlen = sizeof(from);
		n = recvfrom(s, req, sizeof(req), 0, (struct sockaddr *)&from, &fromlen);
		if (n < 0) {
			if (errno != EINTR)
				sleep(1);
			continue;
		}
		if (n != PDU_LEN || fromlen < sizeof(from) || from.sin_family != AF_INET || !from.sin_port)
			continue;
		op = req[2] | (req[3] << 8);
		if (req[0] != SVC_IBOX_INFO || req[1] != TYPE_CMD || (op != OP_GETINFO && op != OP_GETINFO_EX2))
			continue;
		if (!from_lan(from.sin_addr) || !under_rate_limit())
			continue;

		build_answer(res, op, req);
		/* broadcast to the asker's port on the LAN, as ASUS's infosvr does */
		memset(&to, 0, sizeof(to));
		to.sin_family = AF_INET;
		to.sin_addr.s_addr = htonl(INADDR_BROADCAST);
		to.sin_port = from.sin_port;
		sendto(s, res, PDU_LEN, 0, (struct sockaddr *)&to, sizeof(to));
	}
}
