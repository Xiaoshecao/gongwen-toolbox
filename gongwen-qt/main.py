# -*- coding: utf-8 -*-
"""公文工具箱 Qt 预览版入口。

复用 gwtyper/core 的纯 Python 内核（解析/规则/检查/转换/OCR），界面换 PySide6。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if getattr(sys, "frozen", False):          # PyInstaller 打包后
    BASE = Path(getattr(sys, "_MEIPASS", ROOT))
    REPO = BASE
else:
    BASE = ROOT
    REPO = ROOT.parent                     # D:\公文处理
for _p in (str(REPO), str(BASE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)             # 让 `import gwtyper.core` / `import ui.xxx` 可用

from PySide6.QtWidgets import QApplication  # noqa: E402

from ui import theme  # noqa: E402


def _install_error_hook() -> None:
    """把未捕获异常与 Qt 警告都记进 error.log，避免窗口版静默失败。"""
    import logging
    try:
        from gwtyper.core import sysenv
        logfile = Path(sysenv.data_dir()) / "error.log"
    except Exception:  # noqa: BLE001
        logfile = Path.home() / "gongwen_error.log"
    try:
        logging.basicConfig(filename=str(logfile), level=logging.WARNING,
                            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                            encoding="utf-8")
    except Exception:  # noqa: BLE001
        return

    def _hook(exc_type, exc, tb):
        logging.error("未捕获异常", exc_info=(exc_type, exc, tb))
        try:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.critical(None, "公文工具箱",
                                 f"这一步出错了：{exc}\n\n详细信息已写进：\n{logfile}")
        except Exception:  # noqa: BLE001
            pass

    sys.excepthook = _hook
    try:
        from PySide6.QtCore import qInstallMessageHandler

        def _qt_handler(mode, ctx, msg):
            logging.warning("Qt: %s", msg)

        qInstallMessageHandler(_qt_handler)
    except Exception:  # noqa: BLE001
        pass


def _init_high_dpi() -> None:
    """高 DPI（#14）：150%/200% 下布局不裁切、不重叠。

    · PassThrough：允许 125%/150% 等非整数缩放，否则 Windows 取整，px 令牌忽大忽小；
    · 打开 Qt6 的 HighDpiScaling（默认已开，显式置 1 兼容被环境变量关掉的情况）；
    · 像素图高 DPI 缩放在 Qt6 里已是默认行为（AA_UseHighDpiPixmaps 已废弃），不再显式设置，
      否则每次启动都会打一条 DeprecationWarning。
    必须在 QApplication 创建之前调用。
    """
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:  # noqa: BLE001  老版本 PySide6 没有这些枚举，忽略即可
        pass


def _apply_theme_pref(app) -> None:
    """按 prefs.theme（light/dark/system）套用调色板；system 跟随系统深浅色。"""
    pref = "system"
    try:
        from gwtyper.core import sysenv
        pref = (sysenv.load_prefs() or {}).get("theme", "system")
    except Exception:  # noqa: BLE001
        pass
    name = theme.resolve_theme(pref)
    theme.set_theme(name)
    app.setStyleSheet(theme.stylesheet())
    app.setProperty("gw_theme_pref", (pref or "system").lower())
    # 跟随系统时，系统深浅色一切换就重刷样式（Qt 6.5+ 才有 colorSchemeChanged）
    try:
        hints = app.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            def _on_scheme(*_a):
                if (app.property("gw_theme_pref") or "system") == "system":
                    theme.set_theme(theme.resolve_theme("system"))
                    app.setStyleSheet(theme.stylesheet())
            hints.colorSchemeChanged.connect(_on_scheme)
    except Exception:  # noqa: BLE001
        pass


def _load_doc_selftest(path):
    from gwtyper.core import parse_docx
    return parse_docx.parse(path), False


def _selftest(paths) -> int:
    """无界面自检：页签/模板/合并/OCR，结果写 data_dir/selftest.txt。"""
    import tempfile, traceback
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication([])
    out_lines = []
    ok = True
    try:
        from ui.main_window import MainWindow
        w = MainWindow()
        out_lines.append(f"页签数 : {w.stack.count()}")
        from gwtyper.core import templates as T
        out_lines.append(f"模板数 : {len(T.TEMPLATES)}")
        files = [p for p in paths if os.path.isfile(p)]
        from gwtyper.core import convert as cv
        if files:
            dst = os.path.join(tempfile.mkdtemp(), "自检合并.pdf")
            cv.merge_many(files, dst, bookmarks=True, progress=None)
            import pymupdf
            out_lines.append(f"合并   : {len(files)} 份 → {pymupdf.open(dst).page_count} 页")
        img = [p for p in files if p.lower().endswith((".png", ".jpg", ".jpeg", ".bmp"))]
        if img:
            from gwtyper.core import ocr_text as OT
            r = OT.recognize(img[0], dpi=150)
            out_lines.append(f"OCR    : {r['chars']} 字")

        docs = [p for p in files if p.lower().endswith((".docx", ".doc"))]
        if docs:
            from pages.format_page import PipelineWorker
            pdir = os.path.join(tempfile.mkdtemp(), "一键处理")
            pw = PipelineWorker(docs[:2], "gb9704", pdir, True)
            box = {}
            pw.done.connect(lambda ok, bad, d: box.update(ok=ok, bad=bad, dir=d))
            pw.run()
            made = sorted(os.listdir(box.get("dir", pdir)))
            out_lines.append(f"一键处理: {box.get('ok')} 份成功、{box.get('bad')} 失败，"
                             f"产出 {len(made)} 个文件（含汇总）")
            # 页码范围
            pdfs = [f for f in made if f.lower().endswith(".pdf")]
            if pdfs:
                from gwtyper.core import pdf_engine as pe
                src_pdf = os.path.join(box["dir"], pdfs[0])
                dst_pdf = os.path.join(box["dir"], "带页码.pdf")
                _o, npg = pe.stamp_page_numbers(src_pdf, dst_pdf, "— {n} —")
                out_lines.append(f"加页码 : {npg} 页")
            # 导出 Excel 检查结果
            from pages.format_page import FindingsModel  # noqa: F401  (确保模块可载入)
            for i in range(w.stack.count()):
                pg = w.stack.widget(i)
                if type(pg).__name__ == "FormatPage":
                    _d, _c = _load_doc_selftest(docs[0])
                    _auto, _rv = __import__("gwtyper.core.classify", fromlist=["classify"]).classify(_d.paras)
                    from gwtyper.core import check as _chk
                    from gwtyper.core import rules as _rules
                    _fs = _chk.check(_d, _rules.load("gb9704"))
                    pg.groups = [(docs[0], _fs)]
                    xp = os.path.join(tempfile.mkdtemp(), "检查结果.xlsx")
                    pg._export_xlsx(xp)
                    from openpyxl import load_workbook
                    out_lines.append(f"导出Excel: {load_workbook(xp).active.max_row - 1} 行")
                    break
        out_lines.append("结论   : OK")
    except Exception:
        ok = False
        out_lines.append("异常   :\n" + traceback.format_exc())
        out_lines.append("结论   : FAIL")
    text = "\n".join(out_lines)
    candidates = []
    try:
        from gwtyper.core import sysenv
        candidates.append(Path(sysenv.data_dir()) / "selftest.txt")
    except Exception:  # noqa: BLE001
        pass
    candidates.append(Path(tempfile.gettempdir()) / "selftest.txt")
    candidates.append(Path.home() / "gongwen_selftest.txt")
    for f in candidates:
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
            print(text)
            return 0 if ok else 1
        except Exception:  # noqa: BLE001
            continue
    print(text)
    return 0 if ok else 1


def main() -> int:
    _init_high_dpi()
    if "--selftest" in sys.argv:
        idx = sys.argv.index("--selftest")
        return _selftest(sys.argv[idx + 1:])

    _install_error_hook()
    app = QApplication(sys.argv)
    theme.FAMILY = theme.pick_family()
    app.setFont(theme.app_font(10))
    try:                                        # 恢复上次选择的字号倍率（显示 → 字号）
        from gwtyper.core import sysenv
        theme.apply_scale((sysenv.load_prefs() or {}).get("font_scale", 1.0))
    except Exception:                           # noqa: BLE001
        theme.apply_scale(1.0)
    _apply_theme_pref(app)
    theme.install_combo_fix()

    # Windows 任务栏要单独声明 AppUserModelID，否则任务栏显示的是 python 的图标、
    # 而且会和别的 python 程序并成一组。
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "Xiaoshecao.GongwenToolbox.4"
            )
        except Exception:  # noqa: BLE001
            pass

    # 图标：Windows 用 .ico（多尺寸、任务栏/标题栏都认），其他平台优先 .png
    try:
        from PySide6.QtGui import QIcon
        names = ("icon.ico", "icon.png") if sys.platform == "win32" else ("icon.png", "icon.ico")
        icon = QIcon()
        for d in (BASE / "assets", BASE / "gwtyper" / "assets",
                  REPO / "gwtyper" / "assets"):
            for nm in names:
                f = d / nm
                if f.exists():
                    icon = QIcon(str(f))
                    if not icon.isNull():
                        break
            if not icon.isNull():
                break
        if not icon.isNull():
            app.setWindowIcon(icon)
    except Exception:  # noqa: BLE001
        pass

    from ui.main_window import MainWindow
    w = MainWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
