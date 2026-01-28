#!/bin/bash

# 日志文件路径
LOGFILE="/root/autodl-tmp/pog/PoG-main/LLM-KG/TheFina/PoG/log/webqsp0.5.log"

# 循环运行
while true; do
    echo "=== $(date) 开始运行 main_freebase.py（2 小时自动重启） ===" | tee -a "$LOGFILE"

    # 限时运行 2 小时
    timeout 2h python -u main_freebase.py >> "$LOGFILE" 2>&1

    echo "=== $(date) 本轮结束，5 秒后自动重启 ===" | tee -a "$LOGFILE"

    # 手动触发 logrotate
    sudo logrotate -f /etc/logrotate.conf

    sleep 5
done