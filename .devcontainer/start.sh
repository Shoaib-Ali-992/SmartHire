#!/bin/bash
set -euo pipefail
umask 077
mkdir -p instance
if curl -fsS --max-time 3 http://127.0.0.1:3000/healthz >/dev/null 2>&1; then exit 0; fi
nohup .venv/bin/python pilot.py start >instance/run.log 2>&1 </dev/null &
pid=$!
for i in {1..60}; do
    if curl -fsS --max-time 3 http://127.0.0.1:3000/healthz >/dev/null 2>&1; then
        echo "SmartHire is running. In the private terminal, run python pilot.py info for your setup link and access codes."
        exit 0
    fi
    if ! kill -0 "$pid" 2>/dev/null; then break; fi
    sleep 1
done
echo "Start failed. Check instance/run.log in your private terminal."
exit 1
