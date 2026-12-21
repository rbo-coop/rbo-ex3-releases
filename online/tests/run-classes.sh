#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
export PYTHONPATH="$PWD/work/cpu"
unset PYTHONOPTIMIZE
mkdir -p work/lan60/classes
failed=0
for job in {2..13}; do
    log="work/lan60/classes/$job.log"
    if work/lanenv/bin/python -u -m online.tests.classes "$job" >"$log" 2>&1 && grep "^PASS $job " "$log"; then
        continue
    fi
    echo "FAIL $job"
    tail -15 "$log"
    failed=1
done
exit "$failed"
