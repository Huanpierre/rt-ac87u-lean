/*
 * Lean RT-AC87U: libbwdpi.so stand-in.
 *
 * The Trend Micro engine (AiProtection, Adaptive QoS, Traffic Analyzer) is not built. ASUS's
 * closed networkmap still links libbwdpi.so for client device names. It only asks after
 * check_bwdpi_nvram_setting() allows it (that returns 0 in this build), and treats a return
 * of 0 as "no information" without reading the structure.
 *
 * The arguments are deliberately not touched: networkmap passes two (MAC, result structure),
 * not the three of some ASUS headers, so writing through a third would hit a stale register.
 */
int bwdpi_client_info(const char *mac, void *device)
{
	(void)mac;
	(void)device;
	return 0;
}
