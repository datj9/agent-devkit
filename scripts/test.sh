#!/usr/bin/env bash
# Run the test suite in parallel (pytest-xdist, one worker per CPU core).
# Extra args go to pytest, e.g.:  scripts/test.sh tests/test_install.py -k statusline
# Uses the local pytest + xdist if installed (requirements-dev.txt), else uvx.
set -euo pipefail
cd "$(dirname "$0")/.."
if python3 -c 'import pytest, xdist' 2>/dev/null; then
	exec python3 -m pytest -n auto "$@"
fi
command -v uvx >/dev/null 2>&1 || {
	echo "scripts/test.sh: need pytest + pytest-xdist (pip install -r requirements-dev.txt) or uvx" >&2
	exit 2
}
exec uvx --with pytest-xdist pytest -n auto "$@"
