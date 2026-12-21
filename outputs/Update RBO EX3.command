#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
/opt/homebrew/bin/python3 -u 'outputs/Native Source/updater.py' --manual || true
