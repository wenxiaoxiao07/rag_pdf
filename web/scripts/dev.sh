#!/usr/bin/env bash
set -euo pipefail
WEB_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$WEB_ROOT/scripts/env.sh"
cd "$WEB_ROOT"
exec npm run dev
