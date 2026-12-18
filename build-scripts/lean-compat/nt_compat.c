/*
 * Lean RT-AC87U: libnt.so stand-in.
 *
 * The notification centre (nt_center, nt_actMail and their SQLite database) is not built,
 * but ASUS's closed networkmap and protect_srv binaries still link libnt.so. Events are
 * accepted and dropped, as they are when no nt_center is listening; the small file and
 * console helpers protect_srv borrows from libnt behave as libnt's own.
 *
 * Imported symbols (from the RT-AC87U 384.13 prebuilt binaries):
 *   networkmap:  initial_nt_event nt_event_free send_trigger_event
 *   protect_srv: SEND_NT_EVENT Debug2Console GetDebugValue isFileExist
 * networkmap writes into the event without a NULL check, so initial_nt_event must return
 * a zeroed NOTIFY_EVENT_T of the real size (taken from ASUS's own header).
 */
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/stat.h>
#include "nt_common.h"

NOTIFY_EVENT_T *initial_nt_event(void)
{
	return calloc(1, sizeof(NOTIFY_EVENT_T));
}

void nt_event_free(NOTIFY_EVENT_T *e)
{
	free(e);
}

int send_trigger_event(NOTIFY_EVENT_T *event)
{
	(void)event;
	return 0;
}

int send_notify_event(void *data, char *socketpath)
{
	(void)data;
	(void)socketpath;
	return 0;
}

void SEND_NT_EVENT(int event, const char *msg)
{
	(void)event;
	(void)msg;
}

int isFileExist(char *fname)
{
	struct stat st;
	return (fname && stat(fname, &st) == 0) ? 1 : 0;
}

/* Debug switch files hold a number; absent or unreadable means 0 (off) */
int GetDebugValue(char *path)
{
	FILE *fp;
	int v = 0;

	if (!path || !(fp = fopen(path, "r")))
		return 0;
	if (fscanf(fp, "%d", &v) != 1)
		v = 0;
	fclose(fp);
	return v;
}

static void vappend(const char *file, const char *mode, const char *format, va_list ap)
{
	FILE *fp = fopen(file, mode);

	if (!fp)
		return;
	vfprintf(fp, format, ap);
	fclose(fp);
}

void Debug2Console(const char *format, ...)
{
	va_list ap;

	va_start(ap, format);
	vappend("/dev/console", "w", format, ap);
	va_end(ap);
}

void Debug2File(const char *FilePath, const char *format, ...)
{
	va_list ap;

	va_start(ap, format);
	vappend(FilePath, "a", format, ap);
	va_end(ap);
}
