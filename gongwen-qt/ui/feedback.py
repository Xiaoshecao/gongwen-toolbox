# -*- coding: utf-8 -*-
"""统一反馈通道：成功/提示走非阻塞状态栏，不再弹模态框。

约定（与 UX 体检报告 P0-3 / P2-UI 对应）：
1. 成功、进度、轻提示 —— notify()/busy()，写到主窗口状态栏，3~8 秒自动消失，
   不打断用户继续操作；带输出目录时状态栏右侧出现「打开文件夹」按钮。
2. 需要用户做决定的（覆盖确认、失败重试）才用 QMessageBox.warning/critical。
3. 页面不在主窗口里（例如单元测试、独立对话框）时退化为鼠标旁的 QToolTip，
   依然不阻塞。
"""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QMainWindow, QToolTip, QWidget


def main_window_of(widget) -> QMainWindow | None:
    """向上找宿主 QMainWindow；找不到就返回 None。"""
    p = widget
    while p is not None:
        if isinstance(p, QMainWindow):
            return p
        p = p.parentWidget() if hasattr(p, "parentWidget") else None
    return None


def notify(widget: QWidget | None, text: str, folder: str | None = None,
           ms: int = 6000) -> None:
    """非阻塞提示：优先主窗口状态栏，其次鼠标旁气泡。"""
    mw = main_window_of(widget) if widget is not None else None
    if mw is not None and hasattr(mw, "notify"):
        mw.notify(text, folder=folder, ms=ms)
        return
    QToolTip.showText(QCursor.pos(), text, widget, msecShowTime=max(1500, ms))


def busy(widget: QWidget | None, text: str, value: int | None = None,
         maximum: int | None = None) -> None:
    """非阻塞进度：写状态栏文字；给 value/maximum 时同时更新进度条。"""
    mw = main_window_of(widget) if widget is not None else None
    if mw is not None and hasattr(mw, "busy"):
        mw.busy(text, value=value, maximum=maximum)


def idle(widget: QWidget | None, text: str = "就绪") -> None:
    """任务结束：状态栏回到就绪、进度条收起。"""
    mw = main_window_of(widget) if widget is not None else None
    if mw is not None and hasattr(mw, "busy"):
        mw.busy(text, value=None, maximum=None)
