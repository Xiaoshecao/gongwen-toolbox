# 更新日志

本文件记录公文工具箱的主要变更，格式参考 Keep a Changelog。
版本号以 `gongwen-qt/VERSION` 为准。

## [4.6] - 2026-12-01

### 新增

- 回归样本脱敏入库 `gwtyper/tests/fixtures/`，`conftest.py` 改为固定 fixtures 目录取样本（`fe34f16`）。
- 新增 CI：`.github/workflows/ci.yml`，Windows + Ubuntu × Python 3.12（`fe34f16`）。
- 新增依赖清单 `requirements.txt` / `requirements-dev.txt` / `requirements-build.txt`（`fe34f16`）。
- 新增 `scripts/make_sha256.py` 生成校验和；exe 补版本资源（`fe34f16`、`36a6d04`）。
- 新增用户文档：`docs/manual.md`、`docs/faq.md`、`docs/distribution.md`、`docs/font-license.md`、`docs/writing-assist-spec.md`、`docs/release-notes.md`。

### 变更

- 模板库与 GB/T 9704 检查器口径统一，模板生成稿可过自家体检（`eff4062`）。
- 补红头要素（版头、发文字号、签发人）检查与模板字段（`eff4062`）。
- PDF 导出字体子集失败即中止并报错，不再产出缺字空白壳；导出日志补字体清单（`eff4062`、`ac4eb7b`）。
- 核心模块静默异常改为记日志，统一落盘 `app.log`（2MB × 3 轮转）（`eee8497`、`4cd0e13`）。
- Qt 界面统一术语、非阻塞反馈、OCR 版式选项、首次引导、空状态与进度（`3036944`）。
- 可访问性：暗色主题、高 DPI 不裁切、键盘全流程可达（`5befe4c`）。
- README 与实现对齐：OCR 成品只列 4 种、功能一览按 18 页、去掉无实现宣传、下载表不写死体积、补 3 张截图（`d555bb0`、`d0a0612`）。

### 修复

- 修复干净克隆测试因缺样本失败（`fe34f16`）。
- 修复黑体标题被误判为一级标题、排版失败仍落盘（`eff4062`）。
- 修复主送机关漏检且顶格反被要求缩进（`eff4062`）。
- 修复模板生成稿无页码域（`eff4062`）。
- 修复单文件 exe 解包目录为相对路径、从只读目录启动失败（`fe34f16`、`36a6d04`）。
- 修复一键排版重复运行时静默覆盖用户手改产物（`ee18d68`）。
- 修复批量 check 退出码被异常覆盖、顺序影响结果（`ee18d68`）。
- 修复 `check_linux.py` 在非 Linux 上伪造环境仍宣称通过（`ee18d68`）。
- 修复多文件排版静默丢弃 `-o`、异常刷整屏堆栈（`ee18d68`）。

### 文档

- 用户手册与 FAQ 按实测校正命令、路径与退出码口径（`318e0a6`、`bc1e0a3`、`b8192e9`、`a0b8b6b`）。
- 新增本更新日志与 `docs/release-notes.md` 发布说明。

### 已知限制

- OCR A4 300dpi 单页约 33.5 秒、峰值内存约 449MB，为性能瓶颈。
- 表格数据不写回 Excel，表格请用「表格排版」页。
- 外部 PDF 引擎（WPS / LibreOffice / COM）未纳入本机验证。
- 代码签名、安装器、CI 实跑、Release 上传尚未执行。
- minutes 模板必改 0（唯一全干净）；其余模板在正文含「一、」等条目标题时会各报 1 项必改（一级标题字体 仿宋→黑体）；certify 必改 0、建议 2。
