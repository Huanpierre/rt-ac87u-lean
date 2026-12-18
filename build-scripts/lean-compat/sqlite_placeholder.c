/*
 * Lean RT-AC87U: libsqlite3.so.0 placeholder.
 *
 * SQLite served only the removed notification centre and Trend Micro databases. ASUS's closed
 * networkmap, protect_srv, asusdiscovery, arpstorm and Send_Event2ptcsrv still list it as a
 * needed library, so the loader requires the file, but none of them calls into it
 * (58-symcheck.py verifies that every imported symbol resolves).
 */
int lean_sqlite3_placeholder;
