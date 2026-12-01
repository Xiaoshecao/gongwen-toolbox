@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

set "PY=%PYTHON%"
if not defined PY (
  where python3 >nul 2>nul && set "PY=python3"
)
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo [FAIL] 没找到 python3/python。请先安装 Python 3.10+，或用 set PYTHON=^<路径^> 指定。
  exit /b 1
)

set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1

echo [使用的是] %PY%
echo.
echo ==== 1/2  pytest 全套用例 ====
"%PY%" -m pytest
set RC1=%ERRORLEVEL%
echo.
echo ==== 2/2  test_core 旧入口冒烟 ====
"%PY%" -m gwtyper.tests.test_core
set RC2=%ERRORLEVEL%
echo.

if not "%RC1%"=="0" (
  echo [FAIL] pytest 未全部通过（返回码 %RC1%）
  exit /b %RC1%
)
if not "%RC2%"=="0" (
  echo [FAIL] test_core 未全部通过（返回码 %RC2%）
  exit /b %RC2%
)
echo [OK] 全部测试通过
exit /b 0
