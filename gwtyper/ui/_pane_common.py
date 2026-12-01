# -*- coding: utf-8 -*-
"""格式转换页与 OCR 页共用的一批小方法。

这两个面板当初照着一个模子写，`_build`/`_refresh_count`/`_set_busy` 三处
函数体一字不差。抽到这里由两个面板共同继承，改一处两边都跟着变。

这里的方法只依赖 self 上约定好的几个属性（树控件、计数标签、按钮组），
新增面板若要复用，照着现有面板的字段命名即可。
"""
from __future__ import annotations

import logging

_log = logging.getLogger("gwtyper.pane_common")


class PaneCommonMixin:
    """两个上传类面板共用的构建 / 计数 / 忙碌态。"""

    def _build(self) -> None:
        # 三栏的 minsize 之和要能塞进 1366 的笔记本：
        # 以前是 340+400+300 + 两侧 padding，实际需要 1749 宽，
        # 在 1366 上第三栏被压到几乎看不见、"自动"单选框宽度只剩 1px。
        self.columnconfigure(0, weight=3, minsize=260)
        self.columnconfigure(1, weight=4, minsize=330)
        self.columnconfigure(2, weight=3, minsize=240)
        self.rowconfigure(0, weight=1)

        self._build_files()
        self._build_options()
        self._build_preview()

    def _refresh_count(self) -> None:
        n = len(self.files)
        self.count.set(f"{n} 个文件")
        if n:
            self.ph.place_forget()
        else:
            self.ph.place(relx=0.5, rely=0.45, anchor="center")
        self.btn_go.configure(state="normal" if n and not self.busy else "disabled")

    def _set_busy(self, on: bool, text: str) -> None:
        self.busy = on
        if text:
            self.status.set(text)
        self.btn_go.configure(state="disabled" if on else
                              ("normal" if self.files else "disabled"))
