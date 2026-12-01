#!/usr/bin/env bash
# ============================================================
# 公文工具箱 · 回归测试一键跑（Linux / macOS / Git-Bash）
# 依次执行：pytest 全套用例 → 旧入口 test_core 冒烟
# 解释器可用环境变量 PYTHON 指定；否则自动探测 python3 / python。
# ============================================================
set -u
cd "$(dirname "$0")/.." || exit 1

PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  if command -v python3 >/dev/null 2>&1; then
    PY=python3
  elif command -v python >/dev/null 2>&1; then
    PY=python
  fi
fi
if [ -z "$PY" ]; then
  echo "[FAIL] 没找到 python3/python。请先安装 Python 3.10+，或用 PYTHON=/path/to/python 指定。"
  exit 1
fi

# 统一 UTF-8，避免中文与 ✓ 在 GBK 控制台报 UnicodeEncodeError
export PYTHONIOENCODING=utf-8
export PYTHONUTF8=1

echo "[使用的是] $PY ($("$PY" -c 'import sys;print(sys.version.split()[0])'))"
echo
echo "==== 1/2  pytest 全套用例 ===="
"$PY" -m pytest
RC1=$?
echo
echo "==== 2/2  test_core 旧入口冒烟 ===="
"$PY" -m gwtyper.tests.test_core
RC2=$?
echo

if [ "$RC1" -ne 0 ]; then
  echo "[FAIL] pytest 未全部通过（返回码 $RC1）"
  exit "$RC1"
fi
if [ "$RC2" -ne 0 ]; then
  echo "[FAIL] test_core 未全部通过（返回码 $RC2）"
  exit "$RC2"
fi
echo "[OK] 全部测试通过"
exit 0
