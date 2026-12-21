#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
bash build-live.sh
cd ../..
unset PYTHONOPTIMIZE
export PYTHONPATH=work/cpu EX3_CLASS_NEXT=11 EX3_LIVE=test EX3_NEXT=1 EX3_AREA=1
/opt/homebrew/bin/python3 -u 'outputs/Native Source/ex3host.py'
