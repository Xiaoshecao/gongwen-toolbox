# 发布说明与升级指引（fix/gongwen-20261201）

- 版本口径：**4.6**，唯一来源 `gongwen-qt/VERSION`（README 与打包版本资源均以此为准）。
- 分支：`fix/gongwen-20261201`；本文对应文档提交 `19b8825`（其父为 H 批 `ee18d68`），本地提交，**未 push origin**。
- 日期：2026-12-01。
- 依据：`D:\dsh\reports\` 下 code-review / ux-review / business-review / functional-test / fix-plan / fix-verification / perf-smoke / accessibility / readme-align / fixG 各报告，以及 `git log --oneline main..fix/gongwen-20261201`。本文只做汇总，不新增未经验证的结论。

---

## 一、升级指引

### 1.1 从上一发布版（GitHub Release v4.1）升级

- **安装包方式**：本轮只产出代码与文档，**未重新打安装包、未做代码签名、未上传 Release**（见第五节）。正式对外前需按发布流程重新构建 `gongwen-qt/build_win_onefile.spec`，生成安装器与 `SHA256SUMS.txt` 后再分发。
- **源码方式**：
  ```bash
  git fetch origin
  git checkout fix/gongwen-20261201
  pip install -r requirements.txt
  python -m gwtyper --help      # 验证内核可运行
  cd gongwen-qt && python main.py
  ```
- **数据与配置不用迁移**：用户数据仍在 `%LOCALAPPDATA%\公文排版工具`（Windows）。本次修改的是程序与文档，不改变该目录结构。

### 1.2 版本口径

- 代码内版本：`gongwen-qt/VERSION` = `4.6`；内核 `gwtyper/__init__.py` 的 `__version__` 已统一为 `4.6`。
- 对外宣传、CHANGELOG、本文均以 `4.6` 为准。此前对外文案中出现过尚未发布的版本号，已在批次 D 一并清理。

### 1.3 回滚方式

- 单个提交回滚（保留历史，推荐）：
  ```bash
  git revert <commit>
  ```
- 整批回退到分支起点（会丢弃本分支全部改动，谨慎）：
  ```bash
  git reset --hard ee604b8     # main 上 v4.6 基线
  ```
- 回滚后重新跑第六节验证命令，确认 `pytest` 全绿、`--selftest` 退出码 0。

---

## 二、修复清单（按优先级，逐条带依据）

### P0 · 先修（不修会持续伤用户或挡住后续改动）

| 编号 | 问题 | 修复 | 依据 |
|---|---|---|---|
| P0-1 | 干净克隆跑测试，三份黄金样本被 `.gitignore` 的整类 `*.docx` 挡在仓库外，`conftest.py` 又去仓库根找，导致 15 失败 / 13 通过 | 三份样本脱敏后入库 `gwtyper/tests/fixtures/`；`conftest.py` 改为从固定 fixtures 目录取样本（支持 `GW_SAMPLES_DIR` 覆盖）；`.gitignore` 只保留对 fixtures 的放行例外 | A `fe34f16`；`gwtyper/tests/conftest.py`、`.gitignore` |
| P0-2 | 无任何 CI，改动无人守 | 新增 `.github/workflows/ci.yml`，Windows + Ubuntu × Python 3.12 跑 pytest 与内核自测 | A `fe34f16`；`.github/workflows/ci.yml` |
| P0-3 | 无依赖清单；打包 spec 缺依赖只 print 警告继续出残废 exe | 新增 `requirements.txt` / `requirements-dev.txt` / `requirements-build.txt`；各 PyInstaller spec 缺依赖改为 `raise SystemExit` | A `fe34f16`；`requirements*.txt`、`gongwen-qt/build_win_onefile.spec:63` |
| P0-4 | 模板库生成的稿过不了自家体检（署名/日期用楷体、正文无首行缩进、无页码域） | 统一 `templates.py` 与 `rules/gb9704.yaml` 的字体/缩进/页码口径；`templates.build('notice')` 生成稿复检必改 0（建议 1：印章未标） | B `eff4062`；`gwtyper/core/templates.py:14/210/214/215`、`gwtyper/rules/gb9704.yaml:82-95` |
| P0-5 | OCR「Word（版面照原样、不能改结构）」名不副实：分支判断先把 `docx_layout` 截走，版式分支不可达，最终只存纯文本 Word | 修分支判断，`docx_layout` 真正走版式导出；OCR 成品明确为 4 种 | C `3036944`；`gongwen-qt/pages/ocr_page.py:61/64/340`（MODES 见 `:24-29`） |
| P0-6 | 发布断档/宣传失真：代码版本与 GitHub Release 不一致，README 宣传了没有发布物的版本 | README 版本对齐 `VERSION`，删除无发布物宣传，下载表不再写死体积；README 补 3 张真实截图 | D `d555bb0` + `d0a0612`；`README.md`、`gongwen-qt/VERSION` |
| P0-7 | 缺「红头文件」闭环：无版头/发文字号/签发人/印章/版记 | 补红头要素检查与模板字段（版头、发文字号、签发人纳入校验；印章未标给建议级提示） | B `eff4062`；`gwtyper/core/doc_check.py:46-140`、`gwtyper/core/templates.py` |

### P1 · 下一步（用户直接踩得到）

| 编号 | 问题 | 修复 | 依据 |
|---|---|---|---|
| P1-1 | PDF 导出缺字体时静默丢字：仍显示成功，正文墨迹大幅减少 | 字体子集失败即抛错中止、不产空白壳；导出日志补字体清单与缺失字体，便于定位 | B `eff4062` + `ac4eb7b`；`gwtyper/core/pdfwrite.py` |
| P1-2 | 大量 `except Exception: pass` 吞异常；打包版无控制台，日志无处可去 | 核心模块静默异常改为记日志；统一日志落盘 `app.log`（2MB × 3 轮转），CLI 启动即安装 | B `eee8497` + `4cd0e13`；`gwtyper/core/*` |
| P1-3 | 打包信任缺失：单文件 exe 解包目录用相对路径，从只读目录启动会失败；无版本资源/校验和 | `runtime_tmpdir` 改为绝对可写临时目录（可用 `GONGWEN_RUNTIME_TMPDIR` 覆盖但拒绝相对路径）；补 exe 版本资源；新增 `scripts/make_sha256.py` | A `fe34f16` + G `36a6d04`；`gongwen-qt/build_win_onefile.spec:98-130`、`scripts/make_sha256.py` |
| P1-4 | 黑体标题被判成一级标题，导致「未识别到标题」；一键排版把标题改坏仍照样落盘 | 修分类判断；排版后自检不通过即删除产物、不冒充成品 | B `eff4062`；`gwtyper/core/classify.py:23/120`、`gwtyper/core/cli.py` |
| P1-5 | 术语表已建但未落地，界面仍混用「格式标准/段落角色」旧词 | 全站替换为术语表用词 | C `3036944`；`gongwen-qt/ui/rules_editor.py:108/114`、`gongwen-qt/ui/about.py:87` |
| P1-6 | 成功反馈全是模态弹窗；「打开文件夹」只在少数页面有 | 成功提示改为非阻塞提示条，统一补「打开文件夹」入口 | C `3036944`；`gongwen-qt/ui/*` |
| P1-7 | 无首次引导、无帮助菜单；参数常驻、空状态缺失、命名重复 | 补帮助菜单与首次引导；参数按需显隐；统一空状态与命名 | C `3036944`；`gongwen-qt/ui/main_window.py`、`gongwen-qt/pages/*` |
| P1-8 | 只有格式体检，没有写作辅助（竞品引力在「写/核稿」） | 产出写作辅助规格 `docs/writing-assist-spec.md`（本期只出规格，不实现） | D `d555bb0`；`docs/writing-assist-spec.md` |
| P1-9 | 国内分发几乎为零：无官网/镜像/网盘/校验和，README 无截图 | 产出分发方案 `docs/distribution.md`；README 补 3 张截图 | D `d555bb0`；`docs/distribution.md`、`README.md` |
| P1-10 | 字体授权风险：方正小标宋、仿宋_GB2312 等无安装向导与替代映射说明 | 产出版权与替代说明 `docs/font-license.md` | D `d555bb0`；`docs/font-license.md` |

### P2 · 可维护与收尾

| 问题 | 处理 | 依据 |
|---|---|---|
| 主送机关漏检，顶格写法反被正文规则要求缩进 | 已修识别与误报 | B `eff4062`；`gwtyper/core/doc_check.py:37/69-89` |
| 模板生成稿无页码域 | 模板补页码域生成 | B `eff4062`；`gwtyper/core/templates.py`（`_add_page_number`） |
| 状态栏长期「就绪」、批量流程无取消/进度 | 已补进度与状态反馈 | C `3036944`；`gongwen-qt/ui/main_window.py` |
| 大批量汇总比单文件少 1 条计数（性能冒烟发现） | **未修**，记录待另立卡（见第四节 D3） | `reports/perf-smoke.md` §6 |
| `gwtyper/app.py` 2447 行、单个 App 类 85 方法、11 组跨文件重复、`converter/` 死代码 | **未修**，属 P2 结构重构 | `reports/code-review.md` |
| 恢复备份 zip 无大小上限、直接覆盖设置无备份 | **未修**，记录待排期 | `reports/code-review.md` |

---

## 三、批次索引（A–J）

| 批次 | 内容 | 提交 |
|---|---|---|
| A 工程基座 | 样本入库、CI、依赖清单、脚本去硬编码、打包信任 | `fe34f16` |
| B 核心引擎 | 模板与检查器自洽、红头闭环、PDF 字体失败即报错、静默异常改日志、日志轮转 | `eff4062`、`eee8497`、`4cd0e13`、`ac4eb7b` |
| C Qt 界面 | 术语/反馈/OCR 版式/引导/空态/进度统一 | `3036944` |
| D 发布文档 | README 对齐、发布与文档一致性、写作辅助规格、分发与字体授权说明 | `d555bb0`、`d0a0612` |
| E 回归 | 全量回归验证（只出报告，无代码提交） | `reports/fix-verification.md` |
| F P2 收尾 | 结构收尾 | 本期未完成 |
| G 打包 spec | Qt 两个打包 spec 补缺依赖 raise 与版本资源 | `36a6d04` |
| H 第五批 G | 输出不覆盖、退出码契约、`check_linux` 假绿、`-o` 与 traceback | `ee18d68` |
| I 可访问性 | 暗色主题、高 DPI 不裁切、键盘全流程可达 | `5befe4c` |
| J 手册文档 | 用户手册与 FAQ、退出码口径修正、去团队内部编号 | `318e0a6`、`bc1e0a3`、`b8192e9`、`a0b8b6b` |

---

## 四、验证覆盖与已知未修项

### 4.1 已验证（历史基线，提交 `b8192e91`）

- 回归门禁 31/31 通过：`reports/fix-verification.md` §4（B1–B17 基线 + F1–F14 修复门禁）。
- 干净副本 `pytest`：E 批基线 40 passed，H 批后当前分支 51 passed；`gongwen-qt --selftest`：页签 18 / 模板 12 / 结论 OK，退出码 0。
- 性能（`reports/perf-smoke.md`）：批量 check 60 条约 4.09s / 峰值 109.6MB；大 PDF 合并/加页码均 <1s；200+ 页 docx→PDF 287 页 14.72s、无丢字；3 轮 80 份内存无增长。
- 可访问性（`reports/accessibility.md`）：5 组缩放 × 18 页无越界；对比度最低 4.78:1；Tab 200 次无卡死；18 页均可 Ctrl+Return。

> 注：以上基线在 `b8192e91`；H 批（`ee18d68`）之后需以「最终 HEAD 全量回归」报告为准，本文不替代发布门禁。

### 4-B 已知未修项与限制

1. **OCR 性能**：A4 300dpi 单页约 33.5 秒、峰值内存约 449MB，是当前最重的路径（`perf-smoke.md`）。
2. **表格数据不写回 Excel**：OCR 只出文字/Word/双层 PDF；表格数据请走「表格排版」页。
3. **external PDF 引擎未覆盖**：本机无 WPS / LibreOffice / COM，只验证了纯 Python 引擎；旧 `.doc` 等格式转换仍需外部引擎。
4. **发布链路未执行**：代码签名、Windows 安装器、CI 在 GitHub 实跑、Release/tag/镜像上传均未做（本机无证书与发布权限），发布前须补齐。
5. **GUI 与打包未纳入自动化**：仅 offscreen 自检与 18 页截图基线，未做可见界面人工逐项点按、未跑真实 PyInstaller 构建。
6. **模板体检口径（12 种）**：minutes 必改 0、问题 0（唯一全干净）；其余 10 种在正文含「一、」等条目标题时各报 1 项必改（第 N 段一级标题字体 仿宋_GB2312 → 黑体，属标题识别与模板字体口径不一致）；certify 必改 0、建议 2（2026-12-01 实测）。
7. **静默 `except Exception: pass` 仍余 77 处**（`gwtyper/core` 24 处；`gwtyper/app.py` 20 处归 F 批、`gongwen-qt` 归 C 批）：P1-2 只治理了核心 Top 路径，未逐处清零。
8. **大批量汇总少 1 条计数**：批量 check 汇总的计数与单文件体检存在 1 条差异（`perf-smoke.md` D3），未修。
9. **结构类问题**：`gwtyper/app.py` 2447 行、85 方法、11 组重复、`converter/` 死代码，属 P2，未修。
10. **UX 终检报告**：`reports/ux-final-check.md` 尚在产出中，最终界面一致性结论以其为准；本文未引用其未定稿数字。

---

## 五、复跑与自查命令

```bash
cd D:/gongwen-toolbox

# 1) 全仓测试（应全绿）
PYTHONIOENCODING=utf-8 python3 -m pytest -q

# 2) 界面自检（应 EXIT=0，页签 18 / 模板 12）
cd gongwen-qt && QT_QPA_PLATFORM=offscreen PYTHONIOENCODING=utf-8 python3 main.py --selftest

# 3) 模板生成稿复检（应 0 问题）
cd .. && PYTHONIOENCODING=utf-8 python3 -m gwtyper check <某模板生成稿> -p gb9704

# 4) 文档口径自查
grep -nE '4\.(2|3|4)' docs/release-notes.md CHANGELOG.md   # 应无输出
git log --oneline main..fix/gongwen-20261201               # 核对提交清单
```

---

## 六、依据来源清单

| 主题 | 报告 |
|---|---|
| 代码与工程问题 | `reports/code-review.md` |
| 界面与交互 | `reports/ux-review.md`、`reports/accessibility.md` |
| 业务与分发 | `reports/business-review.md` |
| 功能实测 | `reports/functional-test.md` |
| 修复方案与批次 | `reports/fix-plan.md` |
| 回归验证 | `reports/fix-verification.md` |
| 性能与内存 | `reports/perf-smoke.md` |
| README 对齐 | `reports/readme-align.md` |
| 第五批 G 修复明细 | `reports/fixG.md` |
