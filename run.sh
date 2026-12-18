#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 templates/E_fde_workbench/serve.py
