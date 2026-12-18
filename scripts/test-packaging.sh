#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
export PYTHONPATH="$PWD/scripts${PYTHONPATH:+:$PYTHONPATH}"

python3 -m unittest discover -s tests -p 'test_*.py'

shopt -s nullglob
for test_file in packages/*/test_*.py; do
    python3 -m unittest discover -s "$(dirname "$test_file")" -p "$(basename "$test_file")"
done
