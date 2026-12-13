#!/usr/bin/env bash
# Dependency vulnerability scan and static checks. Writes data/reports/security/*.txt and prints a summary.
#   pip-audit  - known vulnerabilities in the pinned backend dependencies (backend/requirements.lock)
#   npm audit  - known vulnerabilities in the frontend dependency tree (production dependencies)
#   bandit     - Python static security analysis of backend/app
#   secrets    - grep for credential-looking strings in tracked source (excluding .env, which is gitignored)
set -uo pipefail
cd "$(dirname "$0")/.."
OUT=data/reports/security
mkdir -p "$OUT"
PY=${PY:-.venv/bin/python}

echo "== pip-audit (backend/requirements.lock)"
# Audit the exact pinned versions without installing them (the lock targets Linux; CUDA wheels are not used).
grep -vE '^(nvidia-|triton==|cuda-)' backend/requirements.lock > "$OUT/.audit-req.txt"
$PY -m pip_audit -r "$OUT/.audit-req.txt" --no-deps --disable-pip --progress-spinner off > "$OUT/pip-audit.txt" 2>&1
echo "exit $?"; tail -5 "$OUT/pip-audit.txt"; rm -f "$OUT/.audit-req.txt"

echo "== npm audit (frontend, production dependencies)"
( cd frontend && npm audit --omit=dev ) > "$OUT/npm-audit.txt" 2>&1
echo "exit $?"; tail -3 "$OUT/npm-audit.txt"

echo "== bandit (backend/app)"
$PY -m bandit -q -r backend/app -f txt > "$OUT/bandit.txt" 2>&1
echo "exit $?"; grep -E "^(Test results|Total issues|\s+(Low|Medium|High):)" "$OUT/bandit.txt" | head -12

echo "== secret patterns in source"
grep -rnIE "(password|secret|api[_-]?key|token)\s*[:=]\s*['\"][^'\"\$\{]{8,}['\"]" \
  backend/app scripts frontend/src docker docker-compose*.yml .env.example 2>/dev/null \
  | grep -vE "change-me|example|placeholder|test|PASSWORD\s*=\s*\"Test" > "$OUT/secrets-grep.txt"
echo "matches: $(wc -l < "$OUT/secrets-grep.txt" | tr -d ' ')"
