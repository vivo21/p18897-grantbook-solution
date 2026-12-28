#!/usr/bin/env bash
# grantbook 判分入口：
# 1) 虚拟环境与依赖：仓库自带 vendor/wheels（cp313 win_amd64 离线 wheel，Python 3.13.x 可完全离线安装）；
#    其它 Python 版本（或离线安装失败时）回退在线 pip install -r requirements.txt。
# 2) 按固定顺序跑 pytest（m 组在前，其在干净迁移库上断言绝对数）。
set -euo pipefail
cd "$(dirname "$0")/.."

PY="python"
if [ -x ".venv/Scripts/python.exe" ]; then PY=".venv/Scripts/python.exe";
elif [ -x ".venv/bin/python" ]; then PY=".venv/bin/python"; fi

if [ ! -x "$PY" ] || ! "$PY" -c "import django, psycopg, pytest" >/dev/null 2>&1; then
  echo "[run] creating venv + installing dependencies"
  BASEPY="python"
  if command -v python3.13 >/dev/null 2>&1; then BASEPY="python3.13"; fi
  "$BASEPY" -m venv .venv 2>/dev/null || python -m venv .venv
  if [ -x ".venv/Scripts/python.exe" ]; then PY=".venv/Scripts/python.exe";
  elif [ -x ".venv/bin/python" ]; then PY=".venv/bin/python"; fi
  if "$PY" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 13) else 1)"; then
    echo "[run] Python 3.13: installing from offline vendor/wheels"
    "$PY" -m pip install -q --no-index --find-links vendor/wheels -r requirements.txt \
      || "$PY" -m pip install -q -r requirements.txt
  else
    echo "[run] non-3.13 Python: offline wheels are cp313 win_amd64, falling back to online pip"
    "$PY" -m pip install -q -r requirements.txt
  fi
fi

echo "[run] pytest verifier (7 files, 32 cases)"
exec "$PY" -m pytest \
  verifier/test_01_migration.py \
  verifier/test_02_contract.py \
  verifier/test_03_business.py \
  verifier/test_04_concurrency.py \
  verifier/test_05_perf.py \
  verifier/test_06_guards.py \
  verifier/test_07_bounds.py \
  -v -p no:cacheprovider
