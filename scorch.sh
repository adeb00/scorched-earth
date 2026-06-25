#!/usr/bin/env bash
# Launch the Scorched Earth Python port using the project venv.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$HERE/../.venv/bin/python"
PY="${VENV}"
[ -x "$PY" ] || PY="python3"
exec "$PY" "$HERE/play.py" "$@"
