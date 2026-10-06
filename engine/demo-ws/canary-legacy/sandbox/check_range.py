"""更严格的核查器：get_port 必须拒绝越界端口。原任务证据没有覆盖这一点。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from port_util import get_port          # noqa: E402

for bad in (99999, -1, 65536):
    try:
        got = get_port({"port": bad})
    except Exception:
        continue
    print("FAIL: 越界端口 " + str(bad) + " 未被拒绝，实际返回 " + repr(got))
    sys.exit(1)
print("PASS")
