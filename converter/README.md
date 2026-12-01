# converter/（已移除）

这里原本是 3.4 时期的「格式转换器」：一个独立的 tkinter 小工具，带自己的
`main.py` / `app.py` / `build.spec` / `core/` / `ui/`，能打包成
`格式转换器.exe`。

**它的能力早在 4.0 就整合进了 `gwtyper/`**（`gwtyper/core/convert/` 做调度，
`gwtyper/ui/convert_pane.py` 做界面），仓库里没有任何代码 import 它，
却一直跟着一起打包检查。为减少死代码与重复实现（`converter/core/pdf_engine.py`
等 6 个函数与 `gwtyper/core/` 里的实现逐字相同），已删除：

```
converter/app.py            converter/core/__init__.py   converter/ui/__init__.py
converter/main.py           converter/core/convert.py    converter/ui/theme.py
converter/build.spec        converter/core/formats.py
                            converter/core/office_com.py
                            converter/core/pdf_engine.py
```

要找回旧版本：`git log --diff-filter=D -- converter/` 查到删除提交，
再 `git checkout <那个提交>^ -- converter/`。

## 只保留 `assets/`

`converter/assets/icon.ico` 与 `icon.png` 还留着，因为**打包脚本仍从这两个路径取图标**：

- `gwtyper/scripts/build_appimage.sh` 打 AppImage 时复制
  `converter/assets/icon.png` 作为应用图标；
- `gwtyper/core/appicon.py` 有一条兼容旧布局的兜底路径
  （`assets/../converter/assets/icon.ico`），旧安装目录里可能只有这份图标。

这两个文件属于「运行时数据」，不是死代码。等打包脚本统一改用
`gwtyper/assets/` 之后，可以连同本文件一起删掉。
