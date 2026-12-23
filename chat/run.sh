#!/bin/sh
# アプリの対話を動かす（cron の @reboot と 10 分おき。動いていれば何もしない）
cd "$(dirname "$0")/.." || exit 1
PATH="$HOME/bin:/usr/local/bin:/usr/bin:/bin" exec flock -n /tmp/study-chat.lock python3 chat/server.py >>"$HOME/log/study-chat.out" 2>&1
