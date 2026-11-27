#!/usr/bin/env bash
# ============================================================
# 公文工具箱 · 回归测试一键跑（bash / Linux / Git-Bash 等价版）
# 依次执行：pytest 全套用例 → 旧入口 test_core 冒烟
# 两个步骤必须用同一个 Python 解释器。
# 可用环境变量 PYTHON 覆盖解释器路径。
# ============================================================
set -u
cd "$(dirname "$0")/.." || exit 1

# ---- 选 Python：PYTHON 环境变量 > 本机内置运行时 > PATH 里的 python ----
PYTHON="${PYTHON:-C:/Users/ASUS/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe}"
if [ ! -x "$PYTHON" ]; then
  if command -v "$PYTHON" >/dev/null 2>&1; then
    :
  else
    PYTHON=python
  fi
fi

# 控制台按 UTF-8 输出，避免 test_core 打印 ✓ 时编码报错
export PYTHONIOENCODING=utf-8

echo "[使用的是] $PYTHON"
echo
echo "==== 1/2  pytest 全套用例 ===="
"$PYTHON" -m pytest
RC1=$?
echo
echo "==== 2/2  test_core 旧入口冒烟 ===="
"$PYTHON" -m gwtyper.tests.test_core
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
