#!/bin/bash

set -euo pipefail

# 日志：仅输出到日志文件（不输出在终端）

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

LOGFILE="${SCRIPT_DIR}/log/cwq_1205_depth4_shengyu.log"

mkdir -p "$(dirname "$LOGFILE")"
{
  echo "=== $(date) 开始运行 main_freebase.py ==="
  python -u "${SCRIPT_DIR}/main_freebase.py"
  status=$?
  echo "=== $(date) main_freebase.py 运行结束，退出码: ${status} ==="
  exit "$status"
} >> "$LOGFILE" 2>&1
