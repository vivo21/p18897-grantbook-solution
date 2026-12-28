#!/usr/bin/env bash
# grantbook 判分入口：
# 1) 虚拟环境（优先离线 vendor/wheels，wheel 不匹配时回退到在线 pip）
# 2) 按固定顺序跑 pytest（迁移组在前，其在干净迁移库上断言绝对数）
set -euo pipefail
cd "$(dirname "$0")/.."

PY="python"
if [ -x ".venv/Scripts/python.exe" ]; then PY=".venv/Scripts/python.exe";
elif [ -x ".venv/bin/python" ]; then PY=".venv/bin/python"; fi

if [ ! -x "$PY" ] || ! "$PY" -c "import django, psycopg, pytest" >/dev/null 2>&1; then
  echo "[run] creating venv + installing dependencies"
  "$PY" -m venv .venv 2>/dev/null || python -m venv .venv
  if [ -x ".venv/Scripts/python.exe" ]; then PY=".venv/Scripts/python.exe";
  elif [ -x ".venv/bin/python" ]; then PY=".venv/bin/python"; fi
  "$PY" -m pip install -q --no-index --find-links vendor/wheels -r requirements.txt \
    || "$PY" -m pip install -q -r requirements.txt
fi

echo "[run] pytest verifier (6 files, 28 cases)"
exec "$PY" -m pytest \
  verifier/test_01_migration.py \
  verifier/test_02_contract.py \
  verifier/test_03_business.py \
  verifier/test_04_concurrency.py \
  verifier/test_05_perf.py \
  verifier/test_06_guards.py \
  -v -p no:cacheprovider
