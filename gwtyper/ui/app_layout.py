# -*- coding: utf-8 -*-
"""界面构建与布局（从 gwtyper/app.py 原样搬出来，逻辑未改）。

主窗口的部件树、左右栏滚动区、拖拽落点、窗口尺寸与位置的记忆都在这。
业务流程（读文件、跑检查/排版、消息泵）仍留在 App 里。
"""
from __future__ import annotations

import logging
import tkinter as tk
from tkinter import ttk

from ..core import office, sysenv
from ..core import rules as rulesmod
from . import dnd, theme
from .app_support import (APP_NAME, APP_VER, _HAS_DND, profile_label, work_area)
from .batch_panes import (ListDiffPane, MaskPane, MergeTablePane,
                          PrintCheckPane, WatermarkPane)
from .check import CheckRow
from .checklist_pane import ChecklistPane
from .convert_pane import ConvertPane
from .ocr_pane import OcrPane
from .pdf_tools_pane import PdfToolsPane
from .quick_panes import DupPane, ImageCompressPane
from .sidenav import NavShim, SideNav
from .template_pane import TemplatePane
from .tools_pane import ToolsPane

_log = logging.getLogger("gwtyper.layout")


class LayoutMixin:
    """界面构建与布局：主窗口部件树、滚动区、拖拽落点、窗口尺寸记忆。"""

    def _sync_body_scrollbars(self) -> None:
        """让内容宽度跟着画布走，并按需显示滚动条。

        宽度上**强制** body 等于画布宽：四栏各自有内容需求宽度（表格列宽之和），
        如果放任它们撑开，body 就会比窗口还宽、出现横向滚动条——四栏一起横滚
        体验很差。强制等于画布宽之后，表格内部的 stretch 列会被压缩到可用宽度，
        这才是用户想看到的（宁可列窄一点，也不要整屏横着滚）。
        高度方向相反：内容多高就是多高，装不下再出纵向滚动条。
        """
        try:
            self.update_idletasks()
            cw = self.body_canvas.winfo_width()
            ch = self.body_canvas.winfo_height()
            # 宽度策略：画布够宽就把 body 铺满；不够就保留内容自然宽度并出横向
            # 滚动条。以前无条件锁死到画布宽，结果四栏需要 1780px 而画布只有
            # 1197px 时，栏被硬压、右侧内容直接被裁掉（预览栏只剩一条边）。
            need_w = self._body_content_width()
            if cw > 10:
                if need_w and need_w > cw:
                    self.body_canvas.itemconfigure(
                        self._body_win, width=need_w)
                else:
                    self.body_canvas.itemconfigure(self._body_win, width=cw - 1)
            if cw > 10 and ch > 10:
                # 高度也要撑满：只锁宽度的话，body 会停在内容需求高度
                # （实测 655px），最大化后下面留一大片空白，四栏挤在上半屏。
                # 但内容比画布高时不能压——那样会把内容切掉，
                # 所以取 max(画布高, 内容需求高)。
                need = self._body_content_height()
                self.body_canvas.itemconfigure(
                    self._body_win, height=max(ch - 1, need))
                self.update_idletasks()
            bbox = self.body_canvas.bbox("all")
            if not bbox:
                return
            need_h = bbox[3] - bbox[1]
            if need_h > ch + 2:
                self._body_vsb.grid()
            else:
                self._body_vsb.grid_remove()
                self.body_canvas.yview_moveto(0)
            # 宽度超出时才显示横向滚动条（保证所有栏都能看到）
            if bbox[2] - bbox[0] > cw + 2:
                self._body_hsb.grid()
            else:
                self._body_hsb.grid_remove()
                self.body_canvas.xview_moveto(0)
        except Exception:  # noqa: BLE001
            pass

    def _body_content_width(self) -> int:
        """四栏内容真正需要的宽度（含栏间距）。"""
        try:
            if not hasattr(self, "_body_frame"):
                return 0
            self._body_frame.update_idletasks()
            total = 0
            for col in self._body_frame.winfo_children():
                total += col.winfo_reqwidth()
                gi = col.grid_info()
                pad = gi.get("padx", 0)
                if isinstance(pad, tuple):
                    total += sum(int(x) for x in pad)
                elif pad:
                    total += int(pad) * 2
            return max(total, 1)
        except Exception:  # noqa: BLE001
            return 0

    def _body_content_height(self) -> int:
        """四栏内容真正需要的高度（不撑满时的高度）。"""
        try:
            if not hasattr(self, "_body_frame"):
                return 0
            self._body_frame.update_idletasks()
            return max(self._body_frame.winfo_reqheight(), 1)
        except Exception:  # noqa: BLE001
            return 0

    def _bind_body_wheel(self, _e=None) -> None:
        def on_wheel(event):
            # Shift+滚轮 = 横滚，跟浏览器一致
            if event.state & 0x1:
                self.body_canvas.xview_scroll(
                    -1 if event.delta > 0 else 1, "units")
            else:
                self.body_canvas.yview_scroll(
                    -1 if event.delta > 0 else 1, "units")
        self._wheel_cb = on_wheel
        self.body_canvas.bind_all("<MouseWheel>", on_wheel)

    def _unbind_body_wheel(self, _e=None) -> None:
        try:
            self.body_canvas.unbind_all("<MouseWheel>")
        except Exception:  # noqa: BLE001
            pass

    def _fit_to_screen(self) -> None:
        """按界面实际需要的尺寸开窗，不超出可用桌面。

        窗口的 reqwidth 会受 Canvas 初始值影响（它只报自己的 width 选项，
        不报里面四栏的内容宽度）。所以这里显式把「四栏真实需求」算进来，
        否则默认窗口会开成 1229px 宽，而四栏要 1688px——右边的预览栏会被裁掉。
        """
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        l, t, w, h = work_area()
        if not w or not h:
            l, t, w, h = 0, 0, sw, sh

        # 内容真实需求：头部/页脚等固定部分 + 四栏所需宽度
        base_w = self.winfo_reqwidth() - self.body_canvas.winfo_reqwidth()
        body_need_w = self._body_content_width() or 1180
        body_need_h = self._body_content_height() or 660
        canvas_chrome = self.body_canvas.winfo_reqwidth() - 1180   # 滚动条等
        need_w = max(self.winfo_reqwidth(), base_w + body_need_w + max(0, canvas_chrome))
        need_h = self.winfo_reqheight()
        if body_need_h > 660:
            need_h += body_need_h - 660

        win_w = min(max(need_w, 900), int(w * 0.96), sw)
        win_h = min(max(need_h, 560), int(h * 0.94), sh)
        x = l + max(0, (w - win_w) // 2)
        y = t + max(0, (h - win_h) // 3)
        self.geometry(f"{win_w}x{win_h}+{x}+{y}")

    def _reapply_icon(self) -> None:
        try:
            from ..core import appicon

            self._has_icon = appicon.apply_to(self, APP_NAME)
        except Exception:  # noqa: BLE001
            pass

    def _icon_for(self, win: tk.Misc) -> None:
        """子窗口也带上同一个图标，免得对话框顶着 Tk 的默认羽毛。"""
        try:
            from ..core import appicon

            appicon.apply_to(win, APP_NAME)
        except Exception:  # noqa: BLE001
            pass

    def _card(self, parent, column: int, minsize: int = 0, weight: int = 1,
              padx=(0, 12)):
        """一张卡片：白底 + 1px 描边（ttk 没阴影，靠描边和底色差分层）。"""
        outer = tk.Frame(parent, background=theme.BORDER_SUBTLE, bd=0,
                         highlightthickness=0)
        outer.grid(row=0, column=column, sticky="nsew", padx=padx, pady=(0, 0))
        inner = ttk.Frame(outer, style="Card.TFrame", padding=12)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        inner.columnconfigure(0, weight=1)
        if minsize:
            parent.columnconfigure(column, minsize=minsize, weight=weight)
        else:
            parent.columnconfigure(column, weight=weight)
        return inner

    def _placeholder_for(self, host: tk.Widget, key: str, text: str) -> None:
        lbl = ttk.Label(host, text=text, style="Mic.TLabel", justify="center",
                        background=theme.SURFACE)
        lbl.place(relx=0.5, rely=0.42, anchor="center")
        self._placeholder[key] = lbl

    def _toggle_placeholder(self, key: str, show: bool) -> None:
        lbl = self._placeholder.get(key)
        if not lbl:
            return
        if show:
            lbl.place(relx=0.5, rely=0.42, anchor="center")
        else:
            lbl.place_forget()

    def _on_nav(self, text: str) -> None:
        self._nav_page = text

    def _build(self) -> None:
        head = ttk.Frame(self, padding=(14, 12, 14, 8))
        head.pack(fill="x")
        ttk.Label(head, text=APP_NAME, style="H1.TLabel").pack(side="left")
        ttk.Label(head, text=f"v{APP_VER}", style="Mic.TLabel").pack(
            side="left", padx=(8, 0), pady=(6, 0))
        ttk.Label(head, text="公文排版 · 格式转换 · OCR 识别 · 办公小工具 · 材料上交", style="Status.TLabel").pack(
            side="left", padx=(12, 0), pady=(5, 0))
        ttk.Label(head, text=f"{sysenv.platform_note()} · 转换引擎：{office.engine_hint()}",
                  style="Status.TLabel").pack(side="right", pady=(5, 0))

        body_nav = tk.Frame(self, background=theme.CANVAS)
        body_nav.pack(fill="both", expand=True, padx=14, pady=(0, 0))
        self.nav = SideNav(body_nav, on_select=self._on_nav, width=196)
        self.nav.pack(side="left", fill="y", padx=(0, 12))
        self.nb = NavShim(body_nav, nav=self.nav)
        self.nb.pack(side="left", fill="both", expand=True)

        self.tab_fmt = ttk.Frame(self.nb, padding=(0, 8, 0, 0),
                                 style="Canvas.TFrame")
        self.nb.add(self.tab_fmt, text="公文排版", group="公文处理")

        self.tpl_pane = TemplatePane(self.nb)
        self.nb.add(self.tpl_pane, text="公文模板库", group="公文处理")

        # 四栏内容在 1366×768 上装不下（实测需要 1948×1211），
        # 以前窗口被压小之后多出来的部分直接消失、也没有滚动条，
        # 文件列表只剩 69px、检查结果的「应为」列看不见。
        # 这里套一层可滚动的 Canvas：屏幕够大时完全看不出区别，
        # 屏幕小时至少能滚到想看的地方。
        scroll_host = ttk.Frame(self.tab_fmt, style="Canvas.TFrame")
        scroll_host.pack(fill="both", expand=True)
        scroll_host.rowconfigure(0, weight=1)
        scroll_host.columnconfigure(0, weight=1)

        # Canvas 会向父级报告自己 width/height 选项的值（默认 378x265），
        # 不会报告里面 window 的大小。不给它设初始尺寸，_fit_to_screen 就会
        # 以为"内容只要 566x396"，按最小尺寸开一个很小的窗口——
        # 正是「最大化前窗口很小、内容显示不全」的原因。
        self.body_canvas = tk.Canvas(scroll_host, background=theme.CANVAS,
                                     highlightthickness=0, bd=0,
                                     width=1180, height=660)
        self.body_canvas.grid(row=0, column=0, sticky="nsew")
        vsb = ttk.Scrollbar(scroll_host, orient="vertical",
                            command=self.body_canvas.yview)
        vsb.grid(row=0, column=1, sticky="ns")
        hsb = ttk.Scrollbar(scroll_host, orient="horizontal",
                            command=self.body_canvas.xview)
        hsb.grid(row=1, column=0, sticky="ew")
        self.body_canvas.configure(yscrollcommand=vsb.set,
                                   xscrollcommand=hsb.set)
        self._body_vsb, self._body_hsb = vsb, hsb

        body = ttk.Frame(self.body_canvas)
        self._body_frame = body
        self._body_win = self.body_canvas.create_window(
            (0, 0), window=body, anchor="nw")
        body.rowconfigure(0, weight=1)

        def _on_body_configure(_e=None):
            # 内容尺寸变了就更新滚动范围；同时让滚动条在不需要时自动隐藏
            self.body_canvas.configure(scrollregion=self.body_canvas.bbox("all"))
            self._sync_body_scrollbars()

        body.bind("<Configure>", _on_body_configure)
        self.body_canvas.bind("<Configure>", lambda _e: self._sync_body_scrollbars())

        # 鼠标在四栏区域里时可滚（Windows 上 <MouseWheel> 只在有焦点的控件上触发，
        # 这里改成进入区域就 bind_all，离开再解绑）
        self.body_canvas.bind("<Enter>", self._bind_body_wheel)
        self.body_canvas.bind("<Leave>", self._unbind_body_wheel)

        self._build_files(body)
        self._build_roles(body)
        self._build_findings(body)
        self._build_preview(body)

        # 四栏内容自然宽度合计约 1650，1366 屏幕放不下时会出横向滚动条。
        # 关键是让 body 的宽度**跟着画布走**（见下面的 _sync_body_width），
        # 这样表格会被压缩到可用宽度内，而不是把 body 撑开。

        self.conv = ConvertPane(self.nb, default_dir=str(sysenv.desktop_dir()),
                                prefs=self._prefs)
        self.nb.add(self.conv, text="格式转换", group="文档处理")

        # OCR 单独一页：它和「格式转换」解决的是不同问题——
        # 那页管格式互转，这页专门把「图上的字」认出来。
        self.ocr_pane = OcrPane(self.nb, default_dir=str(sysenv.desktop_dir()),
                                   prefs=self._prefs)
        self.nb.add(self.ocr_pane, text="OCR 识别", group="文档处理")

        # 办公小工具：批量重命名、批量字数统计
        self.rename_pane = ToolsPane(self.nb, which="rename")
        self.nb.add(self.rename_pane, text="批量重命名", group="办公小工具")
        self.stat_pane = ToolsPane(self.nb, which="stat")
        self.nb.add(self.stat_pane, text="字数统计", group="办公小工具")
        self.scan_pane = ToolsPane(self.nb, which="deskew")
        self.nb.add(self.scan_pane, text="扫描件纠偏", group="办公小工具")
        self.form_pane = ToolsPane(self.nb, which="form")
        self.nb.add(self.form_pane, text="签到表·交接单", group="办公小工具")

        # 材料上交：按村名单核对谁交了、谁没交
        self.img_pane = ImageCompressPane(self.nb)
        self.nb.add(self.img_pane, text="图片压缩", group="办公小工具")
        self.dup_pane = DupPane(self.nb)
        self.nb.add(self.dup_pane, text="文件查重", group="办公小工具")

        self.pdf_pane = PdfToolsPane(self.nb)
        self.nb.add(self.pdf_pane, text="PDF 工具箱", group="PDF 工具")

        self.wm_pane = WatermarkPane(self.nb)
        self.nb.add(self.wm_pane, text="批量加水印", group="批量处理")
        self.mask_pane = MaskPane(self.nb)
        self.nb.add(self.mask_pane, text="敏感信息脱敏", group="批量处理")
        self.sum_pane = MergeTablePane(self.nb)
        self.nb.add(self.sum_pane, text="数据汇总", group="批量处理")
        self.pc_pane = PrintCheckPane(self.nb)
        self.nb.add(self.pc_pane, text="打印体检", group="批量处理")

        self.checklist_pane = ChecklistPane(self.nb)
        self.nb.add(self.checklist_pane, text="材料上交", group="材料管理")
        self.diff_pane = ListDiffPane(self.nb)
        self.nb.add(self.diff_pane, text="名单比对", group="材料管理")

        foot = ttk.Frame(self, padding=(14, 4, 14, 8))
        foot.pack(fill="x")
        self.pb = ttk.Progressbar(foot, mode="determinate")
        self.pb.pack(fill="x", pady=(0, 5))
        ttk.Label(foot, textvariable=self.status, style="Status.TLabel").pack(side="left")
        ttk.Label(foot, textvariable=self.font_hint, style="Err.TLabel").pack(side="right")

    def _build_files(self, body) -> None:
        col = ttk.Frame(body, style="Canvas.TFrame")
        col.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        # 左栏要有明确的比例和下限：之前它没设 columnconfigure，
        # 宽度纯由内容决定（498px），「添加文件…」这类按钮被压得很窄。
        body.columnconfigure(0, minsize=300, weight=0)
        col.columnconfigure(0, weight=1)
        col.rowconfigure(0, weight=1)
        col.rowconfigure(1, weight=0)

        card = ttk.Frame(col, style="Card.TFrame", padding=12)
        card.grid(row=0, column=0, sticky="nsew")
        card.columnconfigure(0, weight=1)
        card.rowconfigure(2, weight=1)

        top = ttk.Frame(card, style="Card.TFrame")
        top.grid(row=0, column=0, sticky="ew")
        ttk.Label(top, text="公文", style="H2.TLabel").pack(side="left")

        btns = ttk.Frame(card, style="Card.TFrame")
        btns.grid(row=1, column=0, sticky="ew", pady=(8, 8))
        ttk.Button(btns, text="添加文件…", style="Secondary.TButton",
                   command=self.add_files).pack(side="left")
        ttk.Button(btns, text="添加文件夹…", style="Ghost.TButton",
                   command=self.add_folder).pack(side="left", padx=(4, 0))

        wrap = ttk.Frame(card, style="Card.TFrame")
        wrap.grid(row=2, column=0, sticky="nsew")
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(wrap, columns=("name", "hint"), show="headings",
                                 selectmode="browse", height=6)
        self.tree.heading("name", text="文件")
        self.tree.heading("hint", text="")
        self.tree.column("name", width=180, anchor="w", stretch=True)
        self.tree.column("hint", width=56, anchor="e", stretch=False)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", self._on_pick)
        theme.stripe(self.tree)
        self._placeholder_for(wrap, "files", "把公文拖到这里\n或点上面的「添加文件…」")

        ttk.Label(card, text="格式标准", style="H3.TLabel").grid(
            row=3, column=0, sticky="w", pady=(10, 3))
        # 下拉里显示中文名（「国家标准 GB/T 9704 公文格式」），
        # 不直接暴露 gb9704 这种 yaml 文件名——排版确认弹窗里早就是中文了，
        # 主界面没同步，用户看到「gb9704」会不知道是什么。
        self.cb = ttk.Combobox(
            card, textvariable=self.profile_show,
            values=[profile_label(k) for k in rulesmod.available()],
            state="readonly")
        self.cb.grid(row=4, column=0, sticky="ew")
        self.cb.bind("<<ComboboxSelected>>", self._on_profile_pick)
        self.cb.bind("<<ComboboxSelected>>", lambda _e: self._sync_profile_tip(), add="+")

        self.prof_tip = ttk.Label(card, text="", style="Mic.TLabel", wraplength=230,
                                  justify="left")
        self.prof_tip.grid(row=5, column=0, sticky="w", pady=(3, 0))

        chk = ttk.Frame(card, style="Card.TFrame")
        chk.grid(row=6, column=0, sticky="w", pady=(6, 0))
        CheckRow(chk, "校对文字（标点、错词、序号）", self.do_text,
                 command=self.recheck, font=self.fonts["body"]).grid(row=0, column=0, sticky="w")
        # 勾上就立刻重算（以前没有 command，勾了没反应，用户以为已经查过了）
        CheckRow(chk, "检查版面（转 PDF，较慢）", self.do_layout,
                 command=self.recheck,
                 font=self.fonts["body"]).grid(row=1, column=0, sticky="w", pady=(3, 0))

        # 排版结果条：平时不占位
        self.res_bar = ttk.Frame(card, style="Card.TFrame")
        self.res_bar.grid(row=7, column=0, sticky="ew", pady=(8, 0))
        self.res_bar.columnconfigure(0, weight=1)
        self.res_lbl = ttk.Label(self.res_bar, text="", style="Ok.TLabel")
        self.res_lbl.grid(row=0, column=0, sticky="w")
        res_btns = ttk.Frame(self.res_bar, style="Card.TFrame")
        res_btns.grid(row=1, column=0, sticky="w", pady=(2, 0))
        ttk.Button(res_btns, text="打开", style="Ghost.TButton", width=6,
                   command=self._open_last).pack(side="left")
        # 报材料基本都要 PDF，排完就地出一份，不必再切到「格式转换」页
        ttk.Button(res_btns, text="转成 PDF", style="Ghost.TButton", width=9,
                   command=self.export_last_pdf).pack(side="left", padx=(6, 0))
        ttk.Button(res_btns, text="所在文件夹", style="Ghost.TButton", width=10,
                   command=self.open_dir).pack(side="left", padx=(6, 0))
        self.res_bar.grid_remove()

        # 动作区：只留两个主要按钮，其余收进「更多 ▾」。
        # 以前这里纵向堆了 4 排按钮（约 246px 高），把左栏顶到 856px，
        # 1366×768 的笔记本上整页装不下、上下都得滚。
        act = ttk.Frame(col, style="Card.TFrame", padding=12)
        act.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        act.columnconfigure(0, weight=1)
        act.columnconfigure(1, weight=1)
        self.btn_fmt = ttk.Button(act, text="按规则排版…", style="Primary.TButton",
                                  command=self.run_format)
        self.btn_fmt.grid(row=0, column=0, sticky="ew")
        self.btn_check = ttk.Button(act, text="检查（只读）", style="Secondary.TButton",
                                    command=self.run_check)
        self.btn_check.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        row = ttk.Frame(act, style="Card.TFrame")
        row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        row.columnconfigure(0, weight=1)
        self.btn_all = ttk.Button(row, text="检查全部", style="Ghost.TButton",
                                  command=self.run_batch)
        self.btn_all.grid(row=0, column=0, sticky="ew")
        self.btn_exp = ttk.Button(row, text="导出报告", style="Ghost.TButton",
                                  command=self.export_report)
        self.btn_exp.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        more = ttk.Button(row, text="更多 ▾", style="Ghost.TButton",
                          width=8, command=self._more_menu)
        more.grid(row=0, column=2, sticky="e", padx=(6, 0))

        self._refresh_profile_combo()
        self._sync_profile_tip()

    def _more_menu(self) -> None:
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="一键处理（体检 + 排版 + 导 PDF + 报告）…",
                      command=self.run_pipeline)
        m.add_separator()
        m.add_command(label="按规则排版全部文件…", command=self.run_batch_format)
        m.add_command(label="把当前文件转成 PDF…", command=lambda: self.export_pdf(self.cur))
        m.add_command(label="导出检查结果（CSV）…", command=self.export_findings_csv)
        m.add_command(label="对比排版前后差异…", command=self.show_diff)
        m.add_separator()
        m.add_command(label="备份设置…", command=self.backup_prefs)
        m.add_command(label="恢复设置…", command=self.restore_prefs)
        m.add_separator()
        m.add_command(label="格式标准设置…", command=self.edit_profile)
        m.add_command(label="从参照件学一套标准…", command=self.learn_from_ref)
        m.add_separator()
        # 布局密度：1920×1080 用常规，1366×768 换紧凑能一屏放下
        dens = tk.Menu(m, tearoff=0)
        self._density_var.set(self.ui_density)
        dens.add_radiobutton(label="常规（适合 1920×1080 及以上）", value="normal",
                             variable=self._density_var,
                             command=lambda: self.set_density("normal"))
        dens.add_radiobutton(label="紧凑（适合 1366×768 老机器）", value="compact",
                             variable=self._density_var,
                             command=lambda: self.set_density("compact"))
        m.add_cascade(label=f"界面密度：{self._density_cn()}", menu=dens)
        m.add_separator()
        m.add_command(label="打开公文所在文件夹", command=self.open_dir)
        m.add_command(label="打开我的规则目录", command=self.open_rules_dir)
        m.add_command(label="清理后台 WPS 残留进程", command=self.clean_zombies)
        m.add_separator()
        m.add_command(label="关于 / 许可证…", command=self.show_about)
        m.add_command(label="清空列表", command=self.clear_files)
        try:
            x = self.winfo_pointerx()
            y = self.winfo_pointery()
            m.tk_popup(x, y)
        finally:
            m.grab_release()

    def _build_roles(self, body) -> None:
        card = self._card(body, 1, minsize=250, weight=4)
        card.rowconfigure(1, weight=1)

        top = ttk.Frame(card, style="Card.TFrame")
        top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(top, text="段落角色", style="H2.TLabel").pack(side="left")
        ttk.Label(top, textvariable=self.role_count, style="Mic.TLabel").pack(
            side="left", padx=(8, 0), pady=(2, 0))

        wrap = ttk.Frame(card, style="Card.TFrame")
        wrap.grid(row=1, column=0, sticky="nsew")
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)
        cols = ("no", "role", "conf", "text")
        self.roles = ttk.Treeview(wrap, columns=cols, show="headings",
                                  selectmode="browse")
        for c, t, w, a in (("no", "#", 30, "center"), ("role", "角色", 88, "w"),
                           ("conf", "确定度", 84, "center"),
                           ("text", "内容", 110, "w")):
            self.roles.heading(c, text=t)
            self.roles.column(c, width=w, anchor=a, stretch=(c == "text"))
        self.roles.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.roles.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.roles.configure(yscrollcommand=sb.set)
        self.roles.tag_configure("low", foreground=theme.WARN_TX)
        self.roles.tag_configure("manual", foreground=theme.PRIMARY)
        theme.stripe(self.roles)
        self.roles.bind("<Double-1>", self._edit_role)
        self.roles.bind("<Button-3>", self._role_menu)
        self._placeholder_for(wrap, "roles", "导入文件后，这里列出每一段\n被认成了什么")

        ttk.Label(card, text="双击改角色 · 右键可撤销 · 确定度低的行排版会跳过",
                  style="Mic.TLabel", wraplength=240).grid(
            row=2, column=0, sticky="w", pady=(6, 0))

    def _build_findings(self, body) -> None:
        card = self._card(body, 2, minsize=290, weight=4)
        card.rowconfigure(1, weight=1)

        top = ttk.Frame(card, style="Card.TFrame")
        top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(top, text="检查结果", style="H2.TLabel").pack(side="left")
        ttk.Label(top, textvariable=self.sum_text, style="Mic.TLabel").pack(
            side="left", padx=(8, 0), pady=(2, 0))

        wrap = ttk.Frame(card, style="Card.TFrame")
        wrap.grid(row=1, column=0, sticky="nsew")
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)
        # 列压到 400 以内：1366 屏幕上四栏加起来才装得下。
        # 「现在→应为」合成一列，因为用户真正要看的就是「该改成什么」，
        # 分成两列在窄屏上会被切掉后半截（"30磅"看得见、"32磅固定值"看不见）。
        cols = ("where", "field", "fix")
        self.finds = ttk.Treeview(wrap, columns=cols, show="tree headings",
                                  selectmode="browse")
        self.finds.column("#0", width=22, stretch=False, anchor="center")
        self.finds.heading("#0", text="")
        for c, t, w, a in (("where", "位置", 66, "w"), ("field", "检查项", 82, "w"),
                           ("fix", "现在 → 应为", 160, "w")):
            self.finds.heading(c, text=t)
            self.finds.column(c, width=w, anchor=a, stretch=(c == "fix"))
        self.finds.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.finds.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.finds.configure(yscrollcommand=sb.set)
        self.finds.tag_configure("error", foreground=theme.ERR_TX)
        self.finds.tag_configure("warn", foreground=theme.WARN_TX)
        self.finds.tag_configure("info", foreground=theme.TEXT2)
        self.finds.tag_configure("file", background=theme.SUNKEN, foreground=theme.TEXT)
        theme.stripe(self.finds)
        self.finds.bind("<Double-1>", self._jump_to_para)
        self._placeholder_for(wrap, "finds", "还没有检查结果\n选一份公文点「检查」")

        ttk.Label(card, text="双击某条可跳到对应段落", style="Mic.TLabel",
                  wraplength=260).grid(row=2, column=0, sticky="w", pady=(6, 0))

    def _build_preview(self, body) -> None:
        from ..ui.preview_pane import PreviewPane

        card = self._card(body, 3, minsize=260, weight=4, padx=(0, 0))
        card.rowconfigure(1, weight=1)

        bar = ttk.Frame(card, style="Card.TFrame")
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(bar, text="版面", style="H2.TLabel").pack(side="left", padx=(0, 10))
        ttk.Radiobutton(bar, text="排版效果", value="rule", variable=self.prev_mode,
                        style="Card.TRadiobutton", command=self.refresh_preview).pack(side="left")
        ttk.Radiobutton(bar, text="当前原件", value="src", variable=self.prev_mode,
                        style="Card.TRadiobutton", command=self.refresh_preview).pack(
            side="left", padx=(8, 0))
        ttk.Button(bar, text="重绘", style="Ghost.TButton",
                   command=lambda: self.refresh_preview(force=True)).pack(side="right")

        holder = ttk.Frame(card, style="Card.TFrame")
        holder.grid(row=1, column=0, sticky="nsew")
        holder.columnconfigure(0, weight=1)
        holder.rowconfigure(0, weight=1)
        self.preview = PreviewPane(holder, width_hint=200)
        self.preview.grid(row=0, column=0, sticky="nsew")
        self.preview.hide_head()
        # 预览栏的占位文字由 PreviewPane 自己画在画布上；
        # 这里再放一个 Label 会和它叠在一起（两个"导入文件后"重影）。

        foot = ttk.Frame(card, style="Card.TFrame")
        foot.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        ttk.Label(foot, textvariable=self.prev_text, style="Mic.TLabel").pack(side="left")

    def _setup_dnd(self) -> None:
        if not _HAS_DND:
            self.status.set("拖拽组件没装上（tkinterdnd2），请用「添加文件…」")
            return
        targets = [self.tree, self, self._placeholder.get("files")]
        if not dnd.bind_targets(targets, self._on_drop):
            self.status.set("拖拽注册失败，请用「添加文件…」")

    def _on_drop(self, event) -> None:  # pragma: no cover
        from ..core.doc_source import is_supported

        paths = dnd.paths_from_event(self, event, accept=is_supported)
        if paths:
            self._add_paths([str(p) for p in paths])

    def _restore_geometry(self) -> bool:
        """按上次的窗口大小位置开窗；越界就夹回可用桌面。"""
        raw = str(self._prefs.get("geometry") or "").strip()
        if not raw:
            return False
        try:
            size, _, pos = raw.partition("+")
            w, h = (int(x) for x in size.split("x"))
            x, y = (int(v) for v in pos.split("+")) if pos else (0, 0)
            _l, _t, aw, ah = work_area()
            if not aw or not ah:
                aw, ah = self.winfo_screenwidth(), self.winfo_screenheight()
            if w < 700 or h < 500 or w > aw or h > ah:
                return False
            # 上次的窗口比四栏的最低需求还窄时，别照抄——否则打开就是断栏
            self.update_idletasks()
            # 四栏并排是这个软件的基本盘，窗口再窄就没法看了。
            # 取「内容需求」和「桌面宽度的 62%」里大的那个作为下限。
            need_w = max(self.winfo_reqwidth(), int(aw * 0.62))
            if w < need_w <= int(aw * 0.98):
                w = need_w
            x = max(0, min(x, aw - 200))
            y = max(0, min(y, ah - 200))
            self.geometry(f"{w}x{h}+{x}+{y}")
            if str(self._prefs.get("window_state") or "") == "zoomed":
                self.state("zoomed")
            return True
        except Exception:  # noqa: BLE001
            return False
