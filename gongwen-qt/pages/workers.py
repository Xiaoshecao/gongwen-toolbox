# -*- coding: utf-8 -*-
"""通用后台工作线程：跑一个函数，回报进度/结果/错误。"""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal


class FuncWorker(QThread):
    progress = Signal(int, int, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            self.done.emit(self._fn(self.progress.emit))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class BatchWorker(QThread):
    """逐份处理：fn(src) -> 说明；out_dir 由调用方在 fn 里决定。"""

    progress = Signal(int, int, str)
    done = Signal(int, list)
    failed = Signal(str)

    def __init__(self, files, fn, parent=None):
        super().__init__(parent)
        self.files, self._fn = list(files), fn
        self._cancel = False

    def cancel(self):
        """请求取消：做完当前这份就停，已完成的不回滚。"""
        self._cancel = True

    def run(self):
        ok, bad = 0, []
        n = len(self.files)
        for i, f in enumerate(self.files, 1):
            if self._cancel:
                break
            self.progress.emit(i, n, str(f).rsplit("\\", 1)[-1])
            try:
                self._fn(f)
                ok += 1
            except Exception as exc:  # noqa: BLE001
                bad.append(f"{str(f).rsplit(chr(92), 1)[-1]}：{exc}")
        self.done.emit(ok, bad)


class CancelableTask(QThread):
    """可取消的后台任务。

    fn(item, emit) 逐项执行；emit(i, n, msg) 回报进度。
    items 为 None 时退化为单次调用 fn(emit)。
    """

    progress = Signal(int, int, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, items=None, parent=None):
        super().__init__(parent)
        self._fn = fn
        self._items = list(items) if items is not None else None
        self._cancel = False

    def cancel(self):
        """请求取消：置标志位并中断线程。"""
        self._cancel = True
        self.requestInterruption()

    def _cancelled(self) -> bool:
        return self._cancel or self.isInterruptionRequested()

    def run(self):
        try:
            if self._items is None:
                result = self._fn(self.progress.emit)
            else:
                result = []
                n = len(self._items)
                for i, item in enumerate(self._items, 1):
                    if self._cancelled():      # 每项执行前检查，已取消则收尾
                        break
                    result.append(self._fn(item, self.progress.emit))
            if not self._cancelled():
                self.done.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
