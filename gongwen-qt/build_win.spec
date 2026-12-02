# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包：公文工具箱 Qt 版（Windows 单文件 exe）。

在 `D:\\公文处理` 下执行：
    python -m PyInstaller --noconfirm --clean --distpath gongwen-qt/dist --workpath .tmp/pyi-qt gongwen-qt/build_win.spec
产物：`gongwen-qt/dist/公文工具箱.exe`

要点：
- 界面是 PySide6，内核仍是 `gwtyper.core`（纯 Python），两个包都要进去；
- rules/ 与 assets/ 是运行期资源，运行时从 sys._MEIPASS 读（dest 必须叫 rules / assets）；
- rapidocr / onnxruntime / cv2 等是运行期才 import 的，整目录收最稳；
- 排除 tkinter 与一堆用不上的重库压体积。
"""
import importlib.util as _ilu
import os
from pathlib import Path

# 一律用相对路径（cwd = D:\公文处理）：绝对中文路径经 argv 传给 PyInstaller 会被
# 按 ANSI 解码成乱码，报 script 'D:\????\main.py' not found。
SCRIPT = "main.py"   # 相对 spec 所在目录（gongwen-qt）
_ICON_DIR = Path(SPECPATH).resolve().parent
ICON = str(_ICON_DIR / "gwtyper" / "assets" / "icon.ico")

hidden = [
    "docx", "lxml", "lxml.etree", "yaml", "fitz", "pymupdf",
    "PIL", "PIL.Image", "openpyxl", "pptx",
    "win32com.client", "pythoncom", "pywintypes",
    "fontTools", "fontTools.subset", "fontTools.ttLib",
    "rapidocr_onnxruntime", "onnxruntime",
    "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "gwtyper.core.sysenv", "gwtyper.core.rules", "gwtyper.core.model",
    "gwtyper.core.parse_docx", "gwtyper.core.classify", "gwtyper.core.check",
    "gwtyper.core.text_check", "gwtyper.core.doc_check", "gwtyper.core.apply",
    "gwtyper.core.report", "gwtyper.core.fonts", "gwtyper.core.fontsizes",
    "gwtyper.core.office", "gwtyper.core.appicon", "gwtyper.core.ocr",
    "gwtyper.core.ocr_text", "gwtyper.core.fontfind", "gwtyper.core.pdfwrite",
    "gwtyper.core.convert", "gwtyper.core.formats", "gwtyper.core.pdf_engine",
    "gwtyper.core.doc_source", "gwtyper.core.wordjump", "gwtyper.core.imgpress",
    "gwtyper.core.dupfind", "gwtyper.core.notice", "gwtyper.core.archive",
    "gwtyper.core.listdiff", "gwtyper.core.watermark", "gwtyper.core.mask",
    "gwtyper.core.merge_tables", "gwtyper.core.printcheck", "gwtyper.core.templates",
    "gwtyper.core.scanim", "gwtyper.core.villages",
    # 不再收 gwtyper.ui._tools_extra：它 import tkinter，而本 spec 的
    # excludes 里明确排掉了 tkinter，收进来只会自相矛盾。
    # 与批次 A 的 gongwen-qt/build_win_onefile.spec 口径一致。
]

datas = [
    ("../gwtyper/rules", "rules"),
    ("../gwtyper/assets", "assets"),
    ("assets", "assets"),
    ("VERSION", "."),
]

# 纯 Python 依赖只在函数内部 import，静态分析走不到；整目录收进来最稳
for _pkg in ("fontTools", "openpyxl", "pptx", "rapidocr_onnxruntime",
             "onnxruntime", "cv2", "numpy", "fitz", "pymupdf",
             "docx", "pyclipper", "shapely"):
    _spec = _ilu.find_spec(_pkg)
    if _spec and _spec.submodule_search_locations:
        datas.append((str(_spec.submodule_search_locations[0]), _pkg))
        print(f"[build_win.spec] 整目录收 {_pkg}")
    else:
        raise SystemExit(
            f"[build_win.spec] 缺少打包依赖 {_pkg}：请先 pip install -r requirements-build.txt"
        )

a = Analysis(
    [SCRIPT],
    pathex=[".", ".."],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter", "_tkinter", "tkinterdnd2", "tkinter.messagebox",
        "tkinter.filedialog", "PIL.ImageTk", "matplotlib", "scipy",
        "pandas", "IPython", "notebook", "pytest", "setuptools",
        "PyQt5", "PyQt6", "PySide2", "wx",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)
# --- 体积优化：pymupdf 的 layout 模型(51MB)与 mupdf-devel 头文件(7MB)用不到，剔掉 ---
def _keep_entry(_e):
    _n = str(_e[0]).replace("\\", "/")
    if _n.startswith("pymupdf/layout") or _n.startswith("pymupdf/mupdf-devel"):
        return False
    # 视频解码用不到（只做图片处理、OCR 走 imdecode），去掉 39MB 的 ffmpeg
    if "opencv_videoio_ffmpeg" in _n:
        return False
    return True
_before = len(a.datas) + len(a.binaries)
a.datas = [d for d in a.datas if _keep_entry(d)]
a.binaries = [b for b in a.binaries if _keep_entry(b)]
print(f"[build_win.spec] 体积优化：剔除 {_before - len(a.datas) - len(a.binaries)} 个 pymupdf layout/devel 条目")


exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="公文工具箱",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=ICON if os.path.exists(ICON) else None,
    # exe 版本资源：由 scripts/gen_version_info.py 从 gongwen-qt/VERSION 生成
    version=str(_ICON_DIR / "build" / "version_info.txt")
    if (_ICON_DIR / "build" / "version_info.txt").exists() else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="公文工具箱",
)

# #35：随包三文件放到分发包根目录（与 exe 同级，不进 _internal）。
# PyInstaller 6 的 datas 会落到 _internal，所以这里用构建后 copy。
import shutil as _sh35


def _copy_bundle35(_dest):
    os.makedirs(_dest, exist_ok=True)
    for _n in ("LICENSE", "THIRD_PARTY_NOTICES.md", "使用说明.txt"):
        _s = os.path.join(SPECPATH, "..", _n)
        if not os.path.isfile(_s):
            raise SystemExit(f"[build_win.spec] 缺少随包文件 {_n}：{_s}")
        _sh35.copy2(_s, os.path.join(_dest, _n))


_copy_bundle35(os.path.join(DISTPATH, "公文工具箱"))

