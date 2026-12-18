#!/usr/bin/env python3
"""Lean build fix: Trend Micro (BWDPI) is removed, but ASUS's precompiled objects still call
into it:
  rc/prebuild/dsl_fb.o     (feedback e-mail)  -> check_bwdpi_nvram_setting(), check_wrs_switch()
  httpd/prebuild/web_hook.o (DPIisSupport)    -> dump_dpi_support()
The first two live in shared/bwdpi_utils.c only under RTCONFIG_BWDPI; the third is in the
closed Trend Micro library. Add an #else branch to bwdpi_utils.c (built into libshared,
which both programs link) that reports Trend Micro as disabled/unsupported - what the real
functions return when its features are off. Idempotent; upgrades an older stub block."""
import re
import sys

path = sys.argv[1] + "/release/src/router/shared/bwdpi_utils.c"
src = open(path).read()
marker = "/* lean: BWDPI stubs */"
stubs = ("#else\n" + marker + "\n"
         "int check_wrs_switch(void) { return 0; }\n"
         "int check_bwdpi_nvram_setting(void) { return 0; }\n"
         "int dump_dpi_support(int index) { (void)index; return 0; }\n"
         "#endif\n")
if marker in src:
    new = re.sub(r"#else\n" + re.escape(marker) + r"\n.*?#endif\n", lambda m: stubs, src,
                 count=1, flags=re.S)
else:
    end = "\tnvram_commit();\n}\n#endif\n"
    if src.count(end) != 1:
        sys.exit("anchor not found exactly once in " + path)
    new = src.replace(end, "\tnvram_commit();\n}\n" + stubs)
if new == src:
    print("already applied")
else:
    open(path, "w").write(new)
    print("patched", path)
