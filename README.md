# 公文工具箱（Gongwen Toolbox）

面向基层办公的中文公文处理桌面工具：**公文排版体检、格式转换、OCR 识别、办公小工具、PDF 工具、材料台账**。
规则基准为 **GB/T 9704**（党政机关公文格式），所有参数都可自定义替换。

- 运行平台：Windows 10 1809+ / 11，x64；Linux（x86_64、ARM64／麒麟 V10）
- 语言：Python 3（打包版自带运行时，用户无需安装 Python；常规 docx/pdf 转换无需 Office，旧 .doc 等格式需 WPS/Office 或 LibreOffice）
- 界面：**4.0 起为 PySide6（Qt）**；3.x 为 tkinter（源码保留在 `gwtyper/`，核心功能相同；表格排版、文档合并/拆分等为 4.x 新增界面）
- 当前版本：**4.6**（源码版本，见 `gongwen-qt/VERSION`；安装包以 [Releases](https://github.com/Xiaoshecao/gongwen-toolbox/releases) 页为准）

> **4.0 是什么**：界面从 tkinter 重写为 Qt，常用功能沿用 3.5，**启动更快、大文件表格不卡**（实测窗口构建 3149ms → 约 300–600ms，1 万行表格滚动 7.5ms/次）。内核复用 `gwtyper/core`，规则与输出一致。Qt 版源码在 `gongwen-qt/`。

## 功能一览

| 页签 | 能做什么 |
|---|---|
| 公文排版（一键排版 / 表格排版 / 模板库） | 按 GB/T 9704 体检（字体/字号/行距/缩进/页边距/页码/要素），一键排版另存副本、可同时导出 PDF；表格可照 Excel 样表学版式再套用；12 种公文模板（通知／请示／报告／函／会议纪要／情况汇报／证明／批复／意见／通报／公告／述职报告）填表出 Word |
| 格式转换 | Word / Excel / PPT / 图片 / PDF 互转，PDF 由内置引擎生成、不依赖办公软件；多张图片可合并成一个 PDF |
| 文档合并 | 多份材料合并成一册 PDF，可按文件名给每份加书签 |
| 文档拆分 | 按「每 N 页一份 / 每页一份 / 提取指定页码」拆分 PDF |
| OCR 识别 | 扫描件/图片/PDF → 纯文字（.txt）/ Word（版面照原样）/ Word（一段一行）/ 可搜索 PDF（双层）；识别结果可改。表格数据请用「表格排版」 |
| PDF 工具箱 | 加密、去密码、瘦身、按页提取、Word 导 PDF（带书签）、加页码 |
| 批量重命名 | 批量改名：前缀/后缀/查找替换/序号，先预览再改 |
| 图片压缩 | 按长边 + 质量，或按目标体积（KB）压缩图片 |
| 文件查重 | 找出重复文件，可导出 CSV |
| 扫描件摆正 | 自动摆正倾斜、裁掉四周黑边白边 |
| 加水印 | 批量加文字水印（可调透明度） |
| 敏感信息打码 | 对 PDF 文字层做身份证等敏感信息打码 |
| 数据汇总 | 多表汇总，可同时生成柱状图与饼图 |
| 打印前检查 | 检查打印前的常见问题 |
| 字数统计 | 统计字数并导出 CSV |
| 签到表·交接单 | 生成会议签到表 / 材料交接单 Word |
| 材料上交 | 按名单核对各单位交没交、自动归档、生成通报 / 催报通知 |
| 名单比对 | 两份名单比对差异 |

## 界面截图

![公文排版](gongwen-qt/docs/img/01_公文排版.png)
![模板库](gongwen-qt/docs/img/02_模板库.png)
![格式转换](gongwen-qt/docs/img/05_格式转换.png)

## 目录结构

```
gwtyper/            3.x 主程序（Python 包，tkinter 界面；内核仍被 4.0 复用）
  app.py            主窗口（tkinter）
  core/             内核：解析/分类/检查/排版/转换/PDF/OCR/规则
  ui/               各页签界面
  rules/            格式标准（YAML，可自定义）
  scripts/          各平台打包脚本（含 arm64 交叉构建）
  tests/            回归用例
  README.md         详细使用说明（启动方式、规则说明、打包步骤、已知限制）
gongwen-qt/         4.0 主程序（PySide6 界面）
  main.py           入口
  ui/               主题、侧边栏、关于、控件、预览
  pages/            各功能页（公文排版 / 格式转换 / OCR / 小工具 / PDF / 模板库 …）
  build_win.spec    Windows onedir 打包配置
  build_win_onefile.spec  Windows 单文件 exe（含 runtime_tmpdir，避免中文路径问题）
  build_linux.spec  Linux x86_64 打包配置
  PERF.md           与 3.x 的性能对比实测
converter/          早期的「格式转换器」（能力已整合进 gwtyper，保留源码备查）
重构方案-架构建议.md   重构的架构选型与计划（已按方案甲落地为 4.0）
```

## 快速开始（源码运行）

```bash
# Windows：双击 启动公文排版工具.bat，或
python -m gwtyper.main            # 在仓库根目录执行

# 命令行（只读体检，不改原文件）
python -m gwtyper check 某公文.docx -p gb9704
python -m gwtyper format 某公文.docx -p gb9704     # 排版另存副本
python -m gwtyper doctor                            # 自查环境（引擎/字体/OCR）
```

详细说明见 [gwtyper/README.md](gwtyper/README.md)。

## 主要能力（源码 4.6）

- **模板库 12 种**：通知、请示、报告、函、会议纪要、情况汇报、证明、批复、意见、通报、公告、述职报告。
- **检查结果导出**：问题清单可导出 CSV / Excel（表头加粗、冻结首行、自动筛选）。
- **一键处理**：检查 → 按规则排版 → 导 PDF → 生成《体检汇总.docx》，原文件不动。
- **PDF 工具箱加页码**：每页底部居中盖页码，格式可自定义（`— {n} —`、`第 {n} 页 / 共 {total} 页` 等）。
- **数据汇总**：可同时生成柱状图与饼图；材料上交可一键生成通报/催报通知并按单位自动归档。
- **稳定性**：每个页面独立错误隔离，单页出错不影响整窗；Qt 版支持 `--selftest` 自检（检查 → 一键处理 → 加页码 → 导出 Excel → OCR → 合并 全跑一遍）。

## 下载现成版本

编译好的 Windows exe、Linux ARM64 便携版等，见本仓库的 **Releases** 页面（仓库本身只放源码）。

## 规则与数据文件

- 格式标准：`gwtyper/rules/*.yaml`（内置 `gb9704` 国家标准 / `news` 新闻稿 / `report` 述职报告 等；自己在「规则集设置」里另存的标准也放在这里）
- 用户自定义标准存放在 `%LOCALAPPDATA%\公文排版工具\rules`（Linux 为 `~/.local/share/公文排版工具/rules`），与仓库里的默认值互不影响

> **字体提示**：本工具按 GB/T 9704 调用系统字体（方正小标宋简体、仿宋_GB2312、楷体_GB2312、黑体等），**不随软件分发字体文件**。请确保你单位已合法安装并授权相应字体；缺失时代替字体仅用于预览，正式发文请用单位规定字体。详见 [docs/font-license.md](docs/font-license.md)。

本项目以 **GNU Affero 通用公共许可证第 3 版（AGPL-3.0-or-later）** 发布：可自由使用、修改、再分发；分发（含修改版）时须同样以 AGPL-3.0 开源并保留声明。许可证全文见 [LICENSE](LICENSE)，随包第三方组件见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 下载（国内加速）

GitHub 直连慢时，在下面任一前缀后面直接拼上 release 文件地址即可（前缀 + 完整 URL）：

| 代理前缀 | 实测速度 |
|---|---|
| `https://gh-proxy.com/` | 约 2.6 MB/s |
| `https://ghfast.top/` | 约 1.5 MB/s |
| `https://edgeone.gh-proxy.com/` | 约 1.8 MB/s |
| `https://ghproxy.net/` | 可用 |

> **安全提示**：第三方代理不可控，**下载后请用 Release 页提供的 `SHA256SUMS` 校验**（`sha256sum -c SHA256SUMS`；Windows 可用 `certutil -hashfile 文件 SHA256` 对比）。条件允许请走 Gitee 镜像或自有渠道，见 [docs/distribution.md](docs/distribution.md)。

例（Windows 版）：

```
https://gh-proxy.com/https://github.com/Xiaoshecao/gongwen-toolbox/releases/download/v4.1/gongwen-toolbox-4.1-windows-x64.exe
```

当前**已发布**的最新安装包为 **v4.1**（源码已到 4.6，4.6 安装包待发布）。资产命名规则：`gongwen-toolbox-<版本>-<平台>-<架构>.<扩展名>`；具体体积以 [Releases 页](https://github.com/Xiaoshecao/gongwen-toolbox/releases)实际显示为准（构建产物大小随环境变化，不在文档写死）：

| 系统 | 文件 |
|---|---|
| Windows 10/11 x64 | `gongwen-toolbox-4.1-windows-x64.exe` |
| Linux x86_64 | `gongwen-toolbox-4.1-x86_64.AppImage` |
| Linux x86_64 | `gongwen-toolbox-4.1-linux-x86_64.tar.gz` |
| 麒麟 V10 / 统信 UOS（ARM64） | `gongwen-toolbox-4.1-arm64.AppImage` |
| 麒麟 V10 / 统信 UOS（ARM64） | `gongwen-toolbox-4.1-linux-arm64.tar.gz` |

> Windows 版是单文件 exe，**双击运行**，解包目录由系统临时目录提供（不再固定写 `rt` 于当前目录）。Linux 版先 `chmod +x` 再双击；tar.gz 解压后运行 `运行.sh`。

### 4.1 新增了什么

- **表格排版**：给一份排好的 Excel 样表（.xlsx），学出列宽、行高、表头/正文字体字号、对齐、边框和打印页边距，再把别的表格一键套成同样的版式（值不动，只改版式）。
- **从文件学格式标准**：给一份已排好的公文，直接学出页边距、字体字号、行距、缩进，存成自己的格式标准。
- **修复**：模板生成不再需要管理员权限（默认输出目录会自动挑一个能写的位置）；输出目录统一走同样逻辑；打包补齐 `fontTools`。

## 版本说明

- 源码版本号以 `gongwen-qt/VERSION` 为唯一来源，`gwtyper/__init__.py` 的 `__version__` 与之保持一致。
- 安装包按 Release 发布号命名；源码版本领先于已发布安装包时，以 Releases 页为准。
- 版本历史与各版本变更见 [Releases](https://github.com/Xiaoshecao/gongwen-toolbox/releases)。
