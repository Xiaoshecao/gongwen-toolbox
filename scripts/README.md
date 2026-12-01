# scripts/ 说明

本目录是构建、测试与发布辅助脚本。全部脚本不依赖固定用户路径，可用环境变量覆盖。

## run_tests.sh / run_tests.bat
一键回归：先跑 `pytest` 全套用例，再跑旧入口 `gwtyper.tests.test_core`。
- 解释器探测顺序：`PYTHON` 环境变量 → `python3` → `python`；都找不到时报错并提示安装。
- 强制 UTF-8（`PYTHONIOENCODING=utf-8`、`PYTHONUTF8=1`），避免 GBK 控制台下中文/`✓` 崩溃。
- 用法：
  - Linux/macOS/Git-Bash：`./scripts/run_tests.sh`；指定解释器：`PYTHON=/opt/py/bin/python3 ./scripts/run_tests.sh`
  - Windows：`scripts\run_tests.bat`；指定解释器：`set PYTHON=C:\Python312\python.exe` 后运行。

## gen_version_info.py
从 `gongwen-qt/VERSION` 生成 `build/version_info.txt`（PyInstaller 的 Windows 版本资源），让 exe 属性里显示正确版本号。
- 生成：`python scripts/gen_version_info.py`
- 校验（CI/打包前）：`python scripts/gen_version_info.py --check`（不一致返回 1）
- 打包顺序：先生成版本资源，再执行 PyInstaller（spec 里 `version=` 指向该文件）。

## make_sha256.py
为发布产物生成校验和清单，供用户下载后核对。
- 用法：`python scripts/make_sha256.py dist\公文工具箱.exe dist\公文工具箱-x86_64.AppImage -o dist\SHA256SUMS.txt`
- 输出格式：`<sha256>  <文件名>`，与 `sha256sum -c` 兼容；文件缺失返回 2。

## 与 CI 的关系
`.github/workflows/ci.yml` 在 Windows 与 Ubuntu × Python 3.12 上执行：
`pip install -r requirements-dev.txt` → `python -m pytest -q` → `python -m gwtyper.tests.test_core`。
回归样本已脱敏入库到 `gwtyper/tests/fixtures/`，干净克隆即可直接跑通。
