# -*- coding: utf-8 -*-
"""键盘可达性（#14 可访问性增强）。

做三件事，全部在 ui/pages 层完成、不碰内核：
1. 每个页面装一条明确的 Tab 顺序：按视觉位置（上→下、左→右）串起来，
   并把列表/表格的 tabKeyNavigation 关掉，避免 Tab 在单元格里打转出不去（键盘陷阱）。
2. 给每页挂常用快捷键：Ctrl+Return 触发该页主按钮，Ctrl+O 触发「添加文件…」。
3. 提供 primary_button() 给测试与提示用：找 objectName=Primary 的主按钮，
   找不到时退化为「最宽的那个可见按钮」。

普通按钮默认就能 Tab 到；这里只是保证顺序合理、焦点可见（焦点样式在 theme.py）。
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDoubleSpinBox, QLineEdit,
                               QListWidget, QPlainTextEdit, QPushButton, QSpinBox,
                               QTableView, QTableWidget, QTextEdit, QWidget)

# 能接收键盘输入的控件（按出现顺序参与 Tab 链）
_INPUT_TYPES = (QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit)
_ITEM_TYPES = (QListWidget, QTableView, QTableWidget)
# 这些按钮是辅助动作，排在 Tab 链后面，避免主按钮被「清空/浏览」抢了先
_SECONDARY_WORDS = ("清空", "浏览", "移除", "删除", "取消", "重置", "查看", "关于")


def _visible(w: QWidget) -> bool:
    """可参与 Tab 链的控件。

    只看「有没有被显式隐藏」和「是否可用」，不看祖先是否显示——
    页面在安装时可能还没 show()（自检/无界面场景），用 isVisibleTo 会把整页判成空的。
    """
    try:
        return (not w.isHidden()) and w.isEnabled()
    except Exception:
        return False


def _pos_key(w: QWidget, page: QWidget):
    """视觉位置排序键：先看纵坐标（同一行），再看横坐标。"""
    try:
        p = w.mapTo(page, w.rect().topLeft())
        return (p.y() // 24, p.x())
    except Exception:
        return (999, 999)


def _focusables(page: QWidget) -> list[QWidget]:
    """收集页面里可 Tab 的控件：输入类 → 列表/表格 → 主按钮 → 其它按钮。"""
    inputs, items, primaries, others = [], [], [], []
    for w in page.findChildren(QWidget):
        if not _visible(w):
            continue
        if isinstance(w, _INPUT_TYPES):
            inputs.append(w)
        elif isinstance(w, _ITEM_TYPES):
            items.append(w)
        elif isinstance(w, QPushButton):
            if w.objectName() in ("Ghost", "Link", "NavAbout", "NavItem"):
                continue
            if w.objectName() == "Primary":
                primaries.append(w)
            else:
                others.append(w)
    key = lambda w: _pos_key(w, page)  # noqa: E731
    primaries.sort(key=key)
    others.sort(key=lambda w: (any(s in w.text() for s in _SECONDARY_WORDS), key(w)))
    return sorted(inputs, key=key) + sorted(items, key=key) + primaries + others


def primary_button(page: QWidget) -> QPushButton | None:
    """该页的主动作按钮：优先 objectName=Primary，否则取最宽的可见按钮。"""
    best = None
    for w in page.findChildren(QPushButton):
        if not _visible(w) or w.objectName() in ("Ghost", "Link"):
            continue
        if w.objectName() == "Primary":
            return w
        if best is None or w.width() > best.width():
            best = w
    return best


def install_page(page: QWidget) -> None:
    """给一个页面装 Tab 链与快捷键（可重复调用，幂等）。"""
    if getattr(page, "_gw_a11y", False):
        return
    page._gw_a11y = True

    # 列表/表格：关掉单元格内 Tab 导航，Tab 才能离开控件（否则是键盘陷阱）
    for w in page.findChildren(QAbstractItemView):
        try:
            w.setTabKeyNavigation(False)
            w.setFocusPolicy(Qt.StrongFocus)
        except Exception:  # noqa: BLE001
            pass

    chain = _focusables(page)
    page._gw_tab_chain = chain
    for a, b in zip(chain, chain[1:]):
        try:
            QWidget.setTabOrder(a, b)
        except Exception:  # noqa: BLE001
            pass

    btn = primary_button(page)
    page._gw_primary = btn
    if btn is not None:
        def _go(_page=page, _fallback=btn):
            """运行时再解析主按钮，不固定安装时那一颗。

            转换页 / OCR 页的主按钮会随状态变：空列表时是「添加文件…」，
            有文件后才是「开始转换 / 开始识别」。安装页面通常发生在空态，
            若把 primary_button 的结果缓存下来并永久绑定 Ctrl+Return，
            用户加完文件按快捷键会又弹出「添加文件」，而不是开始干活。
            """
            b = primary_button(_page)
            if b is None:
                b = _fallback
            if b is not None and b.isEnabled():
                b.click()

        sc_go = QShortcut(QKeySequence("Ctrl+Return"), page)
        sc_go.setContext(Qt.WidgetWithChildrenShortcut)
        sc_go.activated.connect(_go)

    # Ctrl+O：添加文件（和文件列表的 Delete 一起构成纯键盘主流程）
    for w in page.findChildren(QPushButton):
        if "添加文件" in w.text() and _visible(w):
            sc_add = QShortcut(QKeySequence("Ctrl+O"), page)
            sc_add.setContext(Qt.WidgetWithChildrenShortcut)
            sc_add.activated.connect(w.click)
            break


def install_nav(sidebar: QWidget) -> None:
    """侧栏：搜索框 → 各导航按钮（按建出来的顺序）→ 关于。

    不用坐标排序：导航项在滚动区里、关于在底部条里，两者父级不同，
    未显示时坐标不可靠，会把「关于」排到导航项前面。
    """
    if getattr(sidebar, "_gw_a11y", False):
        return
    sidebar._gw_a11y = True
    buttons = [sidebar.search_box] if hasattr(sidebar, "search_box") else []
    for _label, group_buttons in getattr(sidebar, "_sections", []):
        buttons += [b for b in group_buttons if not b.isHidden()]
    if hasattr(sidebar, "btn_about") and not sidebar.btn_about.isHidden():
        buttons.append(sidebar.btn_about)
    for a, b in zip(buttons, buttons[1:]):
        try:
            QWidget.setTabOrder(a, b)
        except Exception:  # noqa: BLE001
            pass
    sidebar._gw_tab_chain = buttons
