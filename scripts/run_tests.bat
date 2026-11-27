@echo off
REM ============================================================
REM 公文工具箱 · 回归测试一键跑（Windows）
REM 依次执行：pytest 全套用例 -> 旧入口 test_core 冒烟
REM 两个步骤必须用同一个 Python 解释器。
REM 可用环境变量 PYTHON 覆盖解释器路径。
REM ============================================================
setlocal
cd /d "%~dp0.."

REM ---- 选 Python：PYTHON 环境变量 > 本机内置运行时 > PATH 里的 python ----
if not "%PYTHON%"=="" goto havepy
set "PYTHON=C:\Users\ASUS\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if exist "%PYTHON%" goto havepy
set "PYTHON=python"
:havepy

REM 控制台按 UTF-8 输出，避免 test_core 打印对勾符号时 GBK 编码报错
set PYTHONIOENCODING=utf-8

echo [使用的是] %PYTHON%
echo.
echo ==== 1/2  pytest 全套用例 ====
"%PYTHON%" -m pytest
set RC1=%ERRORLEVEL%
echo.
echo ==== 2/2  test_core 旧入口冒烟 ====
"%PYTHON%" -m gwtyper.tests.test_core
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
