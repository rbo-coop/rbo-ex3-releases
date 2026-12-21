#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD/work/cpu"
unset PYTHONOPTIMIZE
unset LAN_RETURN_TITLE
while true; do
 result=0
 work/lanenv/bin/python -u -m online.host || result=$?
 if [[ $result != 73 ]]; then exit "$result"; fi
 export LAN_RETURN_TITLE=1
done
