# 第三方依赖许可证清单与 AGPL-3.0 分发兼容性说明

本文面向发布与合规检查，说明「公文工具箱」随包分发的第三方组件、实测版本、许可证、来源依据，以及在以 **AGPL-3.0** 分发时每一项需要履行的义务。适用于 Windows 版与 Linux 版发布包，也适用于源码分发。

- 审计日期：2026-12-01
- 审计环境：`C:\Users\ASUS\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`（Python 3.12.14）
- 版本采集方式：`importlib.metadata`（读取已安装发行包的 `METADATA` / `License-Expression` / `License-File`），见文末「复现命令」
- 覆盖范围：`requirements.txt`、`requirements-dev.txt`、`requirements-build.txt` 三件套，以及 `gwtyper/build_win.spec`、`gwtyper/build_linux.spec`、`gongwen-qt/build_win_onefile.spec` 三个打包脚本实际收集的第三方包

> 说明：本文只描述许可证事实与合规动作，不构成法律意见。涉及商业发行或对外投标时，请以法务复核结论为准。

---

## 一、结论速览

按「可随 AGPL-3.0 分发 / 需附加动作 / 需替换」三档划分（下表按「组件」与「独立义务」分别计数，两档会有交叉，如 OpenCV 本体可分发、其内置 FFmpeg 需附加声明）：

| 判定 | 数量 | 组件 |
|---|---|---|
| **可随 AGPL-3.0 分发**（宽松许可证，保留版权与许可声明即可） | 16 | python-docx、lxml、PyYAML、Pillow、openpyxl、python-pptx、fonttools、rapidocr-onnxruntime、onnxruntime、opencv-python-headless、numpy、pyclipper、shapely、protobuf、pytest（仅开发）、PyInstaller（仅构建） |
| **需附加动作**（有 copyleft 或额外声明义务） | 5 项独立义务 | **PyMuPDF**（AGPL-3.0，需提供对应源码与声明）、**PySide6 / shiboken6**（LGPL-3.0，动态链接 + 可替换 + 声明）、**Qt PDF 模块**（GPL-3.0，仅随 Addons 打包时）、**OpenCV 内置 FFmpeg**（LGPL-2.1，需附声明与源码获取途径）、**onnxruntime 内置第三方组件**（需随包附 ThirdPartyNotices） |
| **需替换**（仅在要求闭源/商业授权时） | 0（强制） | 无强制项。若未来要闭源发行：PyMuPDF 需购买 Artifex 商业许可或替换；Qt 需购买商业许可或去掉 QtPdf 预览；opencv 可改用不含 FFmpeg 的构建 |

**一句话结论：当前以 AGPL-3.0 开源分发是合规可行的**，因为项目自身源码公开，与 PyMuPDF 的 AGPL 要求一致；PySide6 以动态库方式随包，满足 LGPL 的可替换要求。主要待办是把声明文件、Qt/FFmpeg/onnxruntime 的第三方声明随安装包一起发布，并修正 `THIRD_PARTY_NOTICES.md` 中若干过期版本号（见第四节）。

---

## 二、逐项清单（实测版本 + 许可证 + 依据 + 义务）

### 2.1 运行依赖（requirements.txt）

| 组件 | 实测版本 | 许可证 | 依据 | 随 AGPL 分发结论与义务 |
|---|---|---|---|---|
| python-docx | 1.2.0 | MIT | METADATA `License: MIT`；`LICENSE` | 可分发；保留版权与 MIT 声明 |
| lxml | 6.1.3 | BSD-3-Clause | METADATA `License: BSD-3-Clause`；`LICENSE.txt`、`LICENSES.txt` | 可分发；保留版权与许可文本 |
| **PyMuPDF（pymupdf / fitz）** | **2.1** | **AGPL-3.0 或 Artifex 商业许可（双许可）** | METADATA `License: Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License`；`pymupdf-2.1.dist-info/COPYING` 首行同文 | **需附加动作**：按 AGPL-3.0 使用即要求整个衍生作品以 AGPL-3.0 分发并提供对应源代码。本项目源码已公开，满足要求；发布包须附 AGPL 全文、PyMuPDF 版权声明与源码获取地址。若要闭源分发，须向 Artifex 购买商业许可或替换 PDF 引擎 |
| PyYAML | 6.0.4 | MIT | METADATA `License: MIT`；`LICENSE` | 可分发；保留声明 |
| Pillow | 13.0.0 | MIT-CMU（HPND） | METADATA `License: MIT-CMU`；`LICENSE` | 可分发；保留 HPND 声明 |
| openpyxl | 3.1.5 | MIT | METADATA `License: MIT`；`LICENCE.rst` | 可分发；保留声明 |
| python-pptx | 1.0.2 | MIT | METADATA `License: MIT`；`LICENSE` | 可分发；保留声明 |
| fonttools | 4.68.0 | MIT | METADATA `License: MIT`；`LICENSE`、`LICENSE.external` | 可分发；保留声明（含 `LICENSE.external` 中的第三方字体工具声明） |
| rapidocr-onnxruntime | 1.4.4 | Apache-2.0 | METADATA `License: Apache-2.0`；上游 <https://github.com/RapidAI/RapidOCR> | 可分发；保留 NOTICE/版权声明；如随包分发其 OCR 模型，需一并保留模型来源与许可说明 |
| onnxruntime | 1.32.0 | MIT | METADATA `License: MIT License`；随包 `onnxruntime/LICENSE` | 可分发；**需随包附 `onnxruntime/ThirdPartyNotices.txt`**（约 341 KB，内含其打包的第三方组件声明） |
| **opencv-python-headless** | **5.1.0.95** | **Apache-2.0（wheel 内含 FFmpeg 等第三方二进制）** | METADATA `License: Apache 2.0`；`LICENSE.txt`、`LICENSE-3RD-PARTY.txt` | **需附加动作**：OpenCV 本体 Apache-2.0 可分发；`LICENSE-3RD-PARTY.txt` 明确「FFmpeg is redistributed within all opencv-python packages」，FFmpeg 以 **LGPL-2.1** 分发。须在发布包中附该第三方许可文本，并提供 FFmpeg 对应源码获取途径；如改为不含 FFmpeg 的构建则无此义务 |
| numpy | 2.3.5 | BSD-3-Clause | METADATA `License: Copyright (c) 2005-2025, NumPy Developers.`；Classifier `BSD License` | 可分发；保留 BSD 声明 |
| pyclipper | 1.4.0 | MIT | METADATA `License: MIT`；`LICENSE` | 可分发；保留声明 |
| shapely | 2.2.0 | BSD-3-Clause | METADATA `License: BSD-3-Clause`；`LICENSE.txt`、`LICENSE_GEOS`、`LICENSE_win32` | 可分发；保留 BSD 与 GEOS 声明 |
| protobuf | 7.36.2 | BSD-3-Clause | METADATA `License: 3-Clause BSD License` | 可分发；保留声明 |
| pywin32（仅 Windows） | **本机未安装**（requirements 要求 >=306） | PSF-2.0（依据仓库现有 `THIRD_PARTY_NOTICES.md` 记载；本机无法实测） | 本机 `import win32com` 失败；PyPI 元数据页被 robots.txt 拒绝，未能在线复核 | **需在 Windows 构建机实测确认**：`pip show pywin32` 记录版本与许可，并随包保留 PSF 声明。若未使用 COM 转换，可不安装 |

### 2.2 开发与构建工具

| 组件 | 实测版本 | 许可证 | 依据 | 说明 |
|---|---|---|---|---|
| pytest | 9.2.0 | MIT | METADATA `License: MIT`；`LICENSE` | 仅开发/测试，不随发布包分发 |
| PyInstaller | 6.22.3 | GPL-2.0-or-later **附打包例外（Bootloader Exception）** | METADATA 许可证字段原文；`COPYING.txt` | 仅构建工具。打包例外允许用其生成的可执行文件以其他许可证分发，不要求本程序开源；发布包附其许可与例外声明即可 |
| pyinstaller-hooks-contrib | 2026.10 | Apache-2.0（依据仓库现有 `THIRD_PARTY_NOTICES.md`） | — | 仅构建期使用，不随包分发 |

### 2.3 Qt 界面（requirements-build.txt + gongwen-qt 打包）

| 组件 | 实测版本 | 许可证 | 依据 | 结论与义务 |
|---|---|---|---|---|
| **PySide6_Essentials** | **6.12.0** | **LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only** | METADATA `License-Expression`；`licenses/LicenseRef-Qt-Commercial.txt` | **需附加动作**：按 LGPL-3.0 使用。发布包中 Qt 库为独立动态库（`_internal/PySide6/`），用户可用同版本库替换而无需修改本程序，满足 LGPL 第 4 条；须随包附 LGPL-3.0 全文、Qt 版权声明与源码获取地址 |
| **shiboken6** | **6.12.0** | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | METADATA `License-Expression` | 同上（绑定层动态库） |
| **PySide6_Addons / Qt PDF** | **本机未安装**（`import PySide6.QtPdf` 失败；build 元包 `PySide6>=6.6,<7` 会在构建机带入） | **Qt PDF 模块为 GPL-3.0（无 LGPL 选项）**；Addons 其余模块 LGPL-3.0/GPL | 仓库现有 `THIRD_PARTY_NOTICES.md` 第 52 行；本机模块缺失为实测 | **需附加动作**：`gongwen-qt/build_win_onefile.spec:32` 显式收集 `PySide6.QtPdf`、`PySide6.QtPdfWidgets`。QtPdf 为 GPL-3.0，与 AGPL-3.0 兼容（本项目源码公开），但**不能按 LGPL 论证**；若未来闭源或要求避开 GPL，需购买 Qt 商业许可，或去掉基于 QtPdf 的版面预览。构建机必须安装完整 PySide6（含 Addons） |

### 2.4 随 PyMuPDF 分发的子包

| 组件 | 实测版本 | 许可证 | 依据 | 说明 |
|---|---|---|---|---|
| pymupdf4llm | 2.1 | AGPL-3.0（随 PyMuPDF 分发） | 仓库 `THIRD_PARTY_NOTICES.md` 记载；本机 `METADATA` 无 License 字段 | 与 PyMuPDF 同许可证，义务相同 |
| pymupdf-layout | 2.1 | AGPL-3.0（随 PyMuPDF 分发） | 同上 | Windows 一键包已剔除 `pymupdf/layout` 体积目录；若实际未收集则可不单独列 |

---

## 三、高风险项专题

### 3.1 PyMuPDF：AGPL-3.0（最需要关注）

- 事实：`PyMuPDF 2.1` 的 `COPYING` 首行即「Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License」。
- 影响：AGPL-3.0 是强 copyleft。**通过网络或安装包分发**包含 PyMuPDF 的程序时，整个衍生作品须以 AGPL-3.0 授权，并向接收者提供「对应源代码」（Corresponding Source）。
- 本项目情况：项目自身采用 AGPL-3.0 且源码在 GitHub 公开（<https://github.com/Xiaoshecao/gongwen-toolbox>），因此**当前开源分发路径合规**。
- 必须做：发布包内附 AGPL-3.0 全文、PyMuPDF 版权声明、项目源码地址；如提供二进制下载，同时在下载页给出源码获取方式（GitHub 仓库或同版本源码包）。
- 若转闭源：向 Artifex 购买 PyMuPDF 商业许可，或改用其他 PDF 库（替换成本高：排版/渲染/双层 PDF 均依赖它）。

### 3.2 PySide6 / Qt：LGPL-3.0（动态链接可满足）

- 事实：`PySide6_Essentials 6.12.0`、`shiboken6 6.12.0` 的 `License-Expression` 为 `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`。
- 合规要点：
  1. 以 **LGPL-3.0** 方式使用（不选 GPL）；
  2. Qt 库以**独立动态库**随包（PyInstaller 打包后位于 `_internal/PySide6/`），用户可用同版本官方库替换，无需修改本程序 —— 满足 LGPL-3.0 第 4 条「可替换」要求；
  3. 随包附 LGPL-3.0 全文、Qt 版权声明与 Qt 源码获取地址；
  4. 不得对 Qt 库做闭源修改后静态链接。
- **Qt PDF 例外**：`PySide6.QtPdf` / `QtPdfWidgets` 属 GPL-3.0（Qt 官方对 QtPdf 只提供 GPL 与商业许可）。本项目整体 AGPL-3.0，与 GPL-3.0 兼容，故可用；但这条不能按 LGPL 解释。若单位要求完全避开 GPL/LGPL，购买 Qt 商业许可或去掉预览功能。
- **QtPdf 的 GPL-3.0 义务（必须履行）**：分发包含 QtPdf 的构建时，须（1）随包附 GPL-3.0 全文与 Qt 版权声明；（2）向接收者提供对应源代码——本项目源码已公开（GitHub 仓库），Qt/PySide6 源码可从 Qt 官方取得；（3）GPLv3 与 AGPLv3 组合后整体仍以 AGPL-3.0 分发，**不得改为闭源**。若未打包 QtPdf（去掉版面预览），则此项义务不适用。

### 3.3 OpenCV：Apache-2.0，但 wheel 内置 FFmpeg（LGPL-2.1）

- 事实：`opencv-python-headless 5.1.0.95` 的 `LICENSE-3RD-PARTY.txt` 写明「FFmpeg is redistributed within all opencv-python packages.」该文件随后给出 **GNU Lesser General Public License v2.1** 全文，并列出 libbluray / libgnutls / libmp3lame / librtmp / libsoxr / libtasn1 等随包库（不同平台不同）。
- 义务：随包保留 `LICENSE-3RD-PARTY.txt` 全文，并提供 FFmpeg 等 LGPL 组件的源码获取途径；不修改这些库即可满足 LGPL。若希望彻底规避，可改用不含 FFmpeg 的 OpenCV 构建（但 OCR 预处理可能受影响，需测试）。

### 3.4 onnxruntime：MIT，但随包第三方声明很长

- 事实：`onnxruntime 1.32.0` 本体为 MIT；随包 `onnxruntime/ThirdPartyNotices.txt` 约 341,120 字节，覆盖其静态链接/打包的众多组件（Apache-2.0、MIT、BSD、MPL-2.0、zlib、Boost、SQLite 等）。
- 义务：发布包保留 `onnxruntime/LICENSE` 与 `onnxruntime/ThirdPartyNotices.txt`，不要只放一个「MIT」字样。

### 3.5 RapidOCR：Apache-2.0，注意模型文件

- 事实：`rapidocr-onnxruntime 1.4.4` 的 METADATA 为 Apache-2.0，但 wheel 内没有单独的 LICENSE 文件。
- 义务：保留上游版权与 Apache-2.0 声明；OCR 模型文件如随包分发，需注明模型来源与许可（上游 RapidOCR / PaddleOCR 均为 Apache-2.0 体系，发布前建议再核对具体模型目录的 LICENSE）。

### 3.6 pywin32：本机未安装，需构建机复核

- 事实：本机 `import win32com` 失败，`importlib.metadata` 无该发行包，无法实测版本。
- 依据：仓库现有 `THIRD_PARTY_NOTICES.md` 记为 312、PSF-2.0。
- 动作：在 Windows 构建机执行 `python -m pip show pywin32`，把真实版本与许可写回声明；随包保留 PSF 声明。

---

## 四、与现有 `THIRD_PARTY_NOTICES.md` 的差异（需同步修正）

仓库已有 `THIRD_PARTY_NOTICES.md`，整体结构完整，但部分版本号已过期或与本机实测不一致，建议发布前更新：

| 组件 | 现有声明 | 本机实测 | 处理建议 |
|---|---|---|---|
| Pillow | 12.3.0 | **13.0.0** | 改为实测版本 |
| PyYAML | 6.0.3 | **6.0.4** | 改为实测版本 |
| OpenCV | 5.0.0.93 | **5.1.0.95** | 改为实测版本 |
| pywin32 | 312 | 本机未安装（要求 >=306） | 构建机复核后填写 |
| PySide6 | 「6.12.0 / LGPL-3.0」 | 6.12.0，License-Expression 为 `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` | 保留 LGPL-3.0 表述即可，注意 QtPdf 为 GPL-3.0 |
| PyMuPDF | 「2.1 / AGPL-3.0 或商业」 | 与实测一致 | 无需改 |
| pymupdf4llm / pymupdf-layout | 2.1 | 本机安装 2.1 | 一致；若无随包可删 |
| pdf2docx / XlsxWriter / tkinterdnd2 / flatbuffers | 已列 | pdf2docx、tkinterdnd2 本机未安装；XlsxWriter 3.2.9、flatbuffers 25.12.19 已安装（属可选/旧版 tk 界面依赖） | 按实际是否打包决定保留，避免声明了未分发的组件 |

另：仓库 `LICENSE` 为 AGPL v3 全文，而 `README.md` 与 `THIRD_PARTY_NOTICES.md` 写「AGPL-3.0-or-later」。二者不冲突（or-later 可选用 v3），但建议统一表述，避免对外解释不一致。

---

## 五、发布前必做动作清单

1. **随包附许可证文本**：`LICENSE`（AGPL-3.0 全文）+ `THIRD_PARTY_NOTICES.md`（更新版本后）放入安装包根目录或「关于」可打开的位置。
2. **PyMuPDF**：确认发布页同时提供源码获取方式（GitHub 仓库地址 + 对应 tag/源码包）；包内保留 PyMuPDF 版权声明。
3. **PySide6/Qt**：确认 Qt 库为动态库、未被静态链接；随包附 LGPL-3.0 全文；在「关于」中写明 Qt 版本与源码地址。
4. **QtPdf**：确认构建机安装了完整 PySide6（含 Addons）；在声明中把 QtPdf 标注为 GPL-3.0（不要写成 LGPL）；若打包 QtPdf，须随包附 GPL-3.0 全文、Qt 版权声明并提供对应源代码，整体保持 AGPL-3.0 分发。
5. **OpenCV/FFmpeg**：把 `opencv-python-headless` 的 `LICENSE-3RD-PARTY.txt` 一并打包，并在声明中注明 FFmpeg 为 LGPL-2.1、给出源码获取地址。
6. **onnxruntime**：把 `onnxruntime/LICENSE` 与 `ThirdPartyNotices.txt` 一并打包。
7. **PyInstaller**：保留其 `COPYING.txt` 与「打包例外」说明（构建产物分发合规的依据）。
8. **pywin32**：Windows 构建机 `pip show pywin32` 实测版本与许可，写回声明。
9. **同步版本号**：按第四节修正 Pillow/PyYAML/OpenCV/pywin32 等版本，删除实际未分发的组件条目。
10. **闭源评估**：若未来要闭源或商业授权发行，先解决 PyMuPDF（买商业许可/替换）与 Qt（买商业许可/去 QtPdf），否则不得闭源分发。
11. **每次发布前重跑**：`pip show` / `importlib.metadata` 重新采集版本，防止依赖升级后声明过期。
12. **保留审计记录**：本文件的生成依据见 `reports/license-audit.md`（命令与原始输出）。

---

## 六、复现命令

```bash
# 1. 查看单个包版本与许可证
python -m pip show PyMuPDF PySide6 python-docx lxml PyYAML Pillow openpyxl python-pptx \
  fonttools rapidocr-onnxruntime onnxruntime opencv-python-headless numpy pyclipper shapely protobuf pyinstaller pytest

# 2. 用 importlib.metadata 批量读取 License-Expression / License-File（推荐，字段最全）
python - <<'PY'
import importlib.metadata as M
for n in ["python-docx","lxml","PyMuPDF","PyYAML","Pillow","openpyxl","python-pptx",
          "fonttools","rapidocr-onnxruntime","onnxruntime","opencv-python-headless",
          "numpy","pyclipper","shapely","protobuf","PySide6-Essentials","shiboken6",
          "PyInstaller","pytest"]:
    d = M.distribution(n); md = d.metadata
    lic = md.get("License-Expression") or md.get("License") or ""
    print(n, d.version, "|", lic.splitlines()[0] if lic else "", "|",
          list(md.get_all("License-File") or []))
PY

# 3. 确认 OpenCV 内置 FFmpeg 的许可证条款
python - <<'PY'
import importlib.metadata as M
t = M.distribution("opencv-python-headless").read_text("LICENSE-3RD-PARTY.txt") or ""
i = t.find("FFmpeg is redistributed")
print(t[i:i+600])
PY
```

---

*本文与 `reports/license-audit.md` 配套使用：前者是对外说明，后者是内部审计记录（含逐条命令与原始输出）。*
