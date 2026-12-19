#!/usr/bin/env python3
"""Single-port launcher for Template E (Commercial FDE Workbench)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SAIG_ROOT = ROOT.parents[1]
for p in (ROOT, SAIG_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import uvicorn


def main() -> None:
    host = os.getenv("FDE_HOST", "127.0.0.1")
    port = int(os.getenv("FDE_PORT", "8811"))
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise SystemExit("未鉴权的虚拟校园演示仅支持本机回环地址。")
    os.environ["TUNTUN_LOCAL_DEMO"] = "1"
    uvicorn.run("backend.app.main:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
