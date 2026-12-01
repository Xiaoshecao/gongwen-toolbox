# 文档漂移核对：手册与 FAQ 对齐修复后界面（C/I/K 批）

- 任务：#24（tsk_01M8QSTF9QD68SV5F7HV2F）
- 分支：`fix/gongwen-20261201`（本地提交，不 push）
- 被测 HEAD：`a09c074`（F2-B2；C/I/K 三批已在分支内）
- 范围：`docs/manual.md`、`docs/faq.md`；本报告 `reports/manual-drift.md`
- 方法：逐条读 Qt 侧源码（`gongwen-qt/ui/a11y.py`、`ui/feedback.py`、`ui/main_window.py`、`ui/theme.py`、`ui/strings.py`、`pages/*.py`），与两份文档现有描述对照；能实跑的用 offscreen selftest 复核。

## 一、逐条漂移与修正

| # | 原描述（文件:行） | 改后 | 依据（源码行/实测） |
|---|---|---|---|
| D1 | `manual.md:45` 表格「自定义格式标准」 | 「自定义排版规范」 | `gongwen-qt/ui/strings.py:19` `TERM_TABLE`：`"格式标准": "排版规范"` |
| D2 | `manual.md:79`「段落角色自动识别偶尔会认错」 | 「段落类型自动识别偶尔会认错」 | `gongwen-qt/ui/strings.py:20`：`"段落角色": "段落类型"` |
| D3 | `manual.md` 1.4 快捷键列表缺 `Ctrl+Return` | 新增「任意页面：`Ctrl+Return` 触发当前页主按钮（行为见 1.5）」 | `gongwen-qt/ui/a11y.py:104-117`：`_go()` 运行时调用 `primary_button(_page)` 再 `click()`；`gongwen-qt/tests/test_a11y.py::test_ctrl_return_follows_primary_after_state_change` |
| D4 | `manual.md` 无暗色主题/高 DPI/非阻塞反馈说明 | 新增「### 1.5 界面显示与反馈」：主题三档、高 DPI 自动缩放、状态栏 3~8 秒非阻塞提示、`Ctrl+Return` | `gongwen-qt/ui/theme.py:65-80`（DARK 对比度注释 ≥4.5:1）、`theme.py:165`（FONT_SCALES 1.0/1.15/1.3）；`gongwen-qt/ui/feedback.py:1-10`（成功/进度走状态栏，不弹模态）；`ui/main_window.py:266-322`（`notify/busy/idle` 写状态栏） |
| D5 | `manual.md:295`「界面右下角会提示缺哪个」 | 原描述删除位置，不承诺状态栏提示；改为「可用 `python -m gwtyper doctor` 自查缺哪款（4.6 界面不常驻缺字体提示）」 | `gongwen-qt` 全仓 grep「缺字体/missing/font」0 命中；缺字体仅在 `gwtyper/core/pdfwrite.py:339` 写 `_log.info`；3.x Tk 曾在 `gwtyper/app.py:443-444 font_hint` |
| D6 | `manual.md` 2.2 未说明空列表不可选格式、进度位置 | 新增：空列表目标格式框不可选，提示「先添加文件（加完才能选要转成什么）」；转换进度显示在窗口底部状态栏 | `gongwen-qt/pages/convert_page.py:237-242/269`（空下拉提示）；`ui/feedback.py:busy()` |
| D7 | `faq.md:242-249` Q16 只讲字号，未提主题/高 DPI/`Ctrl+Return` | Q16 扩为：字号三档、主题三档（暗色对比度 ≥4.5:1）、高 DPI 自动适配、快捷键含 `Ctrl+Return` | `ui/theme.py:65-80/165`；`ui/main_window.py:334-388`（显示菜单：主题/字号）；`ui/a11y.py:104-117` |
| D8 | `faq.md:261` Q18 标题「自定义格式标准」 | 「自定义排版规范」 | `ui/strings.py:19` |
| D9 | FAQ 无 `Ctrl+Return` 行为说明 | 新增 Q23：说明主按钮随页面状态变化（空列表=「添加文件…」→有文件=「开始转换/开始识别」），焦点需在当前页 | `ui/a11y.py:104-117` `_go()`；`pages/convert_page.py`、`pages/ocr_page.py` 主按钮状态 |
| D10 | FAQ 无暗色/高 DPI 独立说明 | 新增 Q24：主题三档、高 DPI 自动适配、异常时切回浅色并反馈页面+缩放比例 | `ui/theme.py:65-80/165`；`ui/main_window.py:334-388` |

## 二、核对为已一致、无需改（避免误改）

| 检查点 | 结论 | 依据 |
|---|---|---|
| OCR 成品 4 种（txt/docx_layout/docx_text/double） | 手册 2.5 与 FAQ Q19 已与源码一致 | `gongwen-qt/pages/ocr_page.py:24-29` MODES |
| 「部分失败」弹窗 | 仍为 `QMessageBox.warning`，手册 2.5/FAQ Q7 描述准确 | `pages/convert_page.py:319`、`pages/batch_pages.py:174/345/416` |
| 排版弹窗（ApplyDialog）与段落类型弹窗（RoleDialog） | 仍需用户选择，属模态对话框，手册 2.1 描述准确 | `pages/format_page.py` 的 ApplyDialog / RoleDialog |
| 术语「排版规范」「段落类型」「可搜索 PDF」「扫描件摆正·裁边」「打印前检查」等 | 手册/FAQ 正文已用新词 | `ui/strings.py:16-29` TERM_TABLE |
| 字号三档 | 手册 1.4 已写「标准/大/特大」，与源码一致 | `ui/theme.py:165` FONT_SCALES；`ui/main_window.py` 字号菜单 |
| 状态栏「就绪」 | 平时显示「就绪」，任务时显示进度/结果；手册 1.5 已写 | `ui/main_window.py:270/322` |

## 三、无法从源码单独确认、需人工 GUI 复核的项

1. 暗色主题在真实显示器上的观感（对比度数值由 `tests/test_a11y.py` 保证，未做人工目视）。
2. 高 DPI 125%/150% 实机缩放后的细微布局（本环境仅 offscreen，未在物理高分屏验证）。

## 四、验证记录

- `python -m pytest`（全仓）：见交付说明的实跑输出。
- `cd gongwen-qt && QT_QPA_PLATFORM=offscreen python main.py --selftest`：页签数 18 / 模板数 12 / 结论 OK。
- `grep -nE '4\\.(2|3|4)' docs/manual.md docs/faq.md` → 无输出。
- `grep -n '^## Q' docs/faq.md | wc -l` → 24（原 22 + Q23/Q24）。
- `git status --short` → 仅 `docs/manual.md`、`docs/faq.md` 为本次修改，`reports/manual-drift.md` 新增；未触碰代码与他人文件。
