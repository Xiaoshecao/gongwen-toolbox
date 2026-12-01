# -*- coding: utf-8 -*-
"""#14 可访问性守护：对比度、深浅主题、键盘 Tab 链/快捷键、高 DPI 下布局尺寸。

跑法：cd gongwen-qt && QT_QPA_PLATFORM=offscreen python3 -m pytest tests/test_a11y.py -q
"""
import os
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.dirname(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QAbstractItemView, QLineEdit, QPushButton,
                               QVBoxLayout, QWidget)

from ui import a11y, theme


def _app():
    return QApplication.instance() or QApplication([])


# ---------------------------------------------------------------- 对比度
@pytest.mark.parametrize("palette", [theme.LIGHT, theme.DARK], ids=["light", "dark"])
def test_text_contrast_meets_aa(palette):
    """正文/次要/提示三档文字，对卡片白底和画布底都要 ≥4.5:1（WCAG AA）。"""
    for bg_key in ("surface", "canvas"):
        report = theme.palette_contrast_report(palette, bg_key)
        bad = {k: v for k, v in report.items() if v < 4.5}
        assert not bad, f"{bg_key} 上对比度不足：{bad}（要求 ≥4.5）"


def test_primary_button_text_contrast():
    for palette in (theme.LIGHT, theme.DARK):
        ratio = theme.contrast(palette["on_primary"], palette["primary"])
        assert ratio >= 4.5, f"主按钮文字对比度 {ratio:.2f} < 4.5"


def test_focus_ring_visible_on_primary_button():
    """键盘焦点环必须和主按钮底色拉得开：同一颜色等于看不出焦点。

    浅色主题用近黑 #111827（对主色 3.43:1、对白底 17.74:1），
    深色主题用浅黄 #FDE68A（对深底 13.12:1）。两个主题都要求 ≥2:1。
    """
    for name, palette in (("light", theme.LIGHT), ("dark", theme.DARK)):
        ring = palette["focus_ring"]
        on_primary = theme.contrast(ring, palette["primary"])
        on_surface = theme.contrast(ring, palette["surface"])
        on_canvas = theme.contrast(ring, palette["canvas"])
        assert on_primary >= 2.0, f"{name} 焦点环贴在主按钮上看不清：{on_primary:.2f}"
        assert on_surface >= 4.5, f"{name} 焦点环在白底卡片上太淡：{on_surface:.2f}"
        assert on_canvas >= 4.0, f"{name} 焦点环在画布上太淡：{on_canvas:.2f}"


def test_focus_ring_applied_to_stylesheet():
    """令牌必须真的进样式表，否则改了令牌界面没变化。"""
    _app()
    for name in ("light", "dark"):
        theme.set_theme(name)
        qss = theme.stylesheet()
        assert theme.C["focus_ring"] in qss, f"{name} 样式表里没有焦点环颜色"


# ---------------------------------------------------------------- 主题切换
def test_set_theme_switches_palette_and_stylesheet():
    _app()
    try:
        assert theme.set_theme("dark") == "dark"
        assert theme.C["surface"] == theme.DARK["surface"]
        qss = theme.stylesheet()
        assert theme.DARK["surface"] in qss
        assert theme.LIGHT["surface"] not in qss
        assert theme.set_theme("light") == "light"
        assert theme.C["surface"] == theme.LIGHT["surface"]
    finally:
        theme.set_theme("light")


def test_resolve_theme_pref():
    _app()
    assert theme.resolve_theme("light") == "light"
    assert theme.resolve_theme("dark") == "dark"
    assert theme.resolve_theme("system") in ("light", "dark")


# ---------------------------------------------------------------- 键盘可达
def test_install_page_builds_tab_chain_and_shortcuts():
    _app()
    page = QWidget()
    lay = QVBoxLayout(page)
    edit = QLineEdit(page)
    edit.setPlaceholderText("文件名")
    btn = QPushButton("开始", page)
    btn.setObjectName("Primary")
    lay.addWidget(edit)
    lay.addWidget(btn)
    page.resize(400, 200)
    page.show()

    a11y.install_page(page)
    chain = page._gw_tab_chain
    assert edit in chain and btn in chain
    assert chain.index(edit) < chain.index(btn), "主按钮应排在输入框之后"
    assert a11y.primary_button(page) is btn

    hits = []
    btn.clicked.connect(lambda: hits.append(1))
    from PySide6.QtGui import QShortcut
    go = [s for s in page.findChildren(QShortcut) if s.key().toString() == "Ctrl+Return"]
    assert go, "未安装 Ctrl+Return 快捷键"
    go[0].activated.emit()
    assert hits == [1], "Ctrl+Return 应触发主按钮"
    page.close()


def test_list_tab_navigation_disabled():
    """列表默认 Tab 会在单元格间打转出不去，install_page 必须关掉。"""
    _app()
    from PySide6.QtWidgets import QListWidget
    page = QWidget()
    lay = QVBoxLayout(page)
    lw = QListWidget(page)
    lay.addWidget(lw)
    a11y.install_page(page)
    assert lw.tabKeyNavigation() is False


def test_every_page_installed_and_fits_content_area():
    """18 页都装上了 Tab 链；页面最小尺寸放得进 1360×860 窗口的内容区。

    （高 DPI 只缩放设备像素、不改逻辑坐标，所以逻辑尺寸检查覆盖 150%/200% 场景；
    真实缩放渲染截图见 reports/accessibility.md 的证据文件。）
    """
    _app()
    from ui.main_window import MainWindow
    w = MainWindow()
    assert w.stack.count() == 18
    for i in range(w.stack.count()):
        page = w.stack.widget(i)
        assert getattr(page, "_gw_a11y", False), f"{type(page).__name__} 未装 a11y"
        chain = getattr(page, "_gw_tab_chain", [])
        assert chain, f"{type(page).__name__} Tab 链为空"
        hint = page.minimumSizeHint()
        assert hint.width() <= 1120, f"{type(page).__name__} 最小宽 {hint.width()} 超出内容区"
        assert hint.height() <= 800, f"{type(page).__name__} 最小高 {hint.height()} 超出内容区"
    for view in w.findChildren(QAbstractItemView):
        assert view.tabKeyNavigation() is False
    w.close()


# ---------------------------------------------------------------- 高 DPI
@pytest.mark.parametrize("scale", ["1.5", "2.0"])
def test_selftest_under_high_dpi(scale):
    """150%/200% 缩放（QT_SCALE_FACTOR）下无界面自检仍能起 18 页并跑通。"""
    env = dict(os.environ)
    env.update({"QT_QPA_PLATFORM": "offscreen", "QT_SCALE_FACTOR": scale,
                "QT_ENABLE_HIGHDPI_SCALING": "1", "PYTHONIOENCODING": "utf-8"})
    r = subprocess.run([sys.executable, os.path.join(ROOT, "main.py"), "--selftest"],
                       cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    assert r.returncode == 0, f"缩放 {scale} 下 selftest 失败：{r.stdout}\n{r.stderr}"
    assert "页签数 : 18" in r.stdout
    assert "结论   : OK" in r.stdout


# ------------------------------------------------ F2：Ctrl+Return 跟当前主按钮
@pytest.mark.parametrize("page_cls,runner_name,empty_hint,after_hint", [
    ("ConvertPage", "run_convert", "添加文件夹", "开始转换"),
    ("OcrPage", "run_ocr", "添加文件", "开始识别"),
])
def test_ctrl_return_follows_primary_after_state_change(page_cls, runner_name,
                                                        empty_hint, after_hint):
    """#23 F2：装页面时主按钮是「添加文件…」，加完文件后主按钮变成「开始 X」。

    旧实现把安装时那颗按钮缓存进 page._gw_primary 并永久绑定 Ctrl+Return，
    加完文件按快捷键只会再弹一次「添加文件…」。桩掉真正的任务函数，
    只验证「快捷键打到了运行时的主按钮」。
    """
    _app()
    from pathlib import Path
    import importlib
    from PySide6.QtGui import QShortcut

    mod = importlib.import_module("pages.convert_page" if page_cls == "ConvertPage"
                                  else "pages.ocr_page")
    page = getattr(mod, page_cls)()
    page.resize(1100, 700)
    page.show()
    a11y.install_page(page)

    before = a11y.primary_button(page)
    assert before is not None and empty_hint in before.text(), \
        f"空态主按钮应含「{empty_hint}」，实际 {before.text() if before else None}"

    calls = []
    setattr(page, runner_name, lambda *a, **k: calls.append(1))

    root = Path(__file__).resolve().parent.parent.parent          # 仓库根
    fixtures = root / "gwtyper" / "tests" / "fixtures"
    files = [f for f in fixtures.glob("*.docx")][:1]
    assert files, "缺少测试夹具 docx"
    page.files.extend([f for f in files if f not in page.files])
    if hasattr(page, "_refresh"):
        page._refresh()
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()

    after = a11y.primary_button(page)
    assert after is not None and after_hint in after.text(), \
        f"加文件后主按钮应含「{after_hint}」，实际 {after.text() if after else None}"
    assert after is not before, "主按钮应随状态变化"

    go = [s for s in page.findChildren(QShortcut) if s.key().toString() == "Ctrl+Return"]
    assert go, "未安装 Ctrl+Return"
    go[0].activated.emit()
    assert calls == [1], "Ctrl+Return 应触发「%s」而不是安装时的「%s」" % (after_hint, empty_hint)
    page.close()


# ------------------------------------------------ F1：状态栏不被隐藏按钮撑高
def test_statusbar_not_inflated_by_hidden_button():
    """#23 F1：状态栏里那个默认隐藏的「打开文件夹」按钮曾把 22px 撑到 37px。"""
    _app()
    from PySide6.QtWidgets import QMainWindow, QStatusBar, QLabel, QProgressBar
    win = QMainWindow()
    sb = QStatusBar(win)
    win.setStatusBar(sb)
    label = QLabel("就绪")
    label.setObjectName("Muted")
    sb.addWidget(label, 1)
    pb = QProgressBar()
    pb.setFixedWidth(160)
    pb.setVisible(False)
    sb.addPermanentWidget(pb)
    btn = QPushButton("打开文件夹")
    btn.setVisible(False)
    sb.addPermanentWidget(btn)
    win.setStyleSheet(theme.stylesheet())
    win.resize(1360, 860)
    win.show()
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()

    h = sb.sizeHint().height()
    assert h <= 26, f"状态栏被撑高：{h}px（要求 ≈22，上限 26）"
    win.close()
