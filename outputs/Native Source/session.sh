#!/bin/bash
# A fresh process resets EX3 and AppKit after Return to Title.
host=ex3host.py
if [[ "$1" == test ]]; then
 host=test-window.py
 export EX3_SAVE_TEST=1 EX3_SWORD=1
 unset EX3_SECOND
fi
while true; do
 /opt/homebrew/bin/python3 -u "$(dirname "$0")/$host"
 result=$?
 if [[ $result != 73 ]]; then exit "$result"; fi
 if [[ "$host" == test-window.py ]]; then
  [[ -z "$EX3_SECOND" ]] || exit 1
  export EX3_SECOND=1
 fi
done
