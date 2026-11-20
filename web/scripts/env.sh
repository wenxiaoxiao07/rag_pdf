#!/usr/bin/env bash
# 把 Node/Next/npm 的缓存和临时文件限制在项目目录内。
set -euo pipefail

WEB_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT_ROOT="$(cd "$WEB_ROOT/.." && pwd)"

export npm_config_cache="$WEB_ROOT/.npm-cache"
export npm_config_devdir="$WEB_ROOT/.node-gyp"
export npm_config_fund="false"
export npm_config_audit="false"
export PNPM_STORE_DIR="$WEB_ROOT/.pnpm-store"
export YARN_CACHE_FOLDER="$WEB_ROOT/.yarn-cache"
export COREPACK_HOME="$WEB_ROOT/.corepack"
export PLAYWRIGHT_BROWSERS_PATH="$WEB_ROOT/.playwright"
export CYPRESS_CACHE_FOLDER="$WEB_ROOT/.cypress"
export PUPPETEER_CACHE_DIR="$WEB_ROOT/.puppeteer"
export TURBO_CACHE_DIR="$WEB_ROOT/.turbo"
export NEXT_TELEMETRY_DISABLED="1"
export TMPDIR="$PROJECT_ROOT/.tmp"
export XDG_CACHE_HOME="$PROJECT_ROOT/.cache"
