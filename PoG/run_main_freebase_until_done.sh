#!/bin/bash

set -euo pipefail

LOGFILE="/root/autodl-tmp/pog/PoG-main/LLM-KG/TheFina/PoG/log/webqsp0.7.log"
TIME_LIMIT="3h"
SLEEP_SECS=5
MAX_RETRIES=100

log_dir="$(dirname "$LOGFILE")"
mkdir -p "$log_dir"

run_counter=0
while true; do
    run_counter=$((run_counter + 1))
    echo "=== $(date) 第 ${run_counter} 轮运行 main_freebase.py（限时 ${TIME_LIMIT}） ===" | tee -a "$LOGFILE"

    set +e
    timeout "$TIME_LIMIT" python -u main_freebase.py >> "$LOGFILE" 2>&1
    status=$?
    set -e

    case $status in
        0)
            echo "=== $(date) 所有问题处理完成，退出脚本（Exit 0） ===" | tee -a "$LOGFILE"
            break
            ;;
        124)
            echo "=== $(date) 运行达到 ${TIME_LIMIT} 限制，${SLEEP_SECS} 秒后重试 ===" | tee -a "$LOGFILE"
            ;;
        *)
            echo "=== $(date) main_freebase.py 异常退出，状态码 ${status}，${SLEEP_SECS} 秒后重试 ===" | tee -a "$LOGFILE"
            ;;
    esac

    if [[ $status -eq 0 ]]; then
        break
    fi

    if (( run_counter >= MAX_RETRIES )); then
        echo "=== $(date) 达到最大重试次数 ${MAX_RETRIES}，停止脚本 ===" | tee -a "$LOGFILE"
        break
    fi

    if command -v logrotate >/dev/null 2>&1; then
        sudo logrotate -f /etc/logrotate.conf >/dev/null 2>&1 || true
    fi

    sleep "$SLEEP_SECS"
done
