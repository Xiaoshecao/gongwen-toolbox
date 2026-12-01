# -*- coding: utf-8 -*-
"""交互对话框（从 gwtyper/app.py 原样搬出来，逻辑未改）。

排版确认、批量排版确认、一键流水线确认、段落角色选择，以及"定位到第几段"的跳转。
"""
from __future__ import annotations

import logging
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from ..core import sysenv
from ..core.model import ROLE_CN
from . import theme
from .app_support import APP_NAME, ROLE_CHOICES, _center_dialog, profile_label
from .check import CheckRow

_log = logging.getLogger("gwtyper.dialogs")


class DialogMixin:
    """交互对话框：排版确认、批量排版确认、流水线确认、段落角色选择、定位跳转。"""

    def _role_dialog(self, idx: int) -> None:
        para = self.doc.paras[idx]
        win = tk.Toplevel(self)
        win.title(f"第 {idx + 1} 段")
        self._icon_for(win)
        win.transient(self)
        win.resizable(False, False)
        win.configure(background=theme.SURFACE)
        pad = ttk.Frame(win, padding=16, style="Card.TFrame")
        pad.pack(fill="both", expand=True)
        ttk.Label(pad, text=para.text[:90] + ("…" if len(para.text) > 90 else ""),
                  wraplength=400, style="Body.TLabel").pack(anchor="w", pady=(0, 12))
        var = tk.StringVar(value=ROLE_CN.get(para.role.value, para.role.value))
        cb = ttk.Combobox(pad, textvariable=var, state="readonly", width=22,
                          values=[ROLE_CN[r] for r in ROLE_CHOICES])
        cb.pack(anchor="w")
        # 判断依据只保留人话，去掉「(+2.0)」这种打分公式——
        # 基层文书看不懂，只会觉得界面在报错
        ev = [e.split("(")[0].strip() for e in (para.evidence or [])][:3]
        ttk.Label(pad, text="依据：" + ("、".join(ev) or "看不清，请手工选"),
                  style="Mic.TLabel", wraplength=400).pack(anchor="w", pady=(8, 0))

        def ok(_e=None):
            # 下拉里是中文，存回 overrides 要转成英文 key
            picked = var.get()
            key = next((k for k, v in ROLE_CN.items() if v == picked), picked)
            self.overrides[idx] = key
            win.destroy()
            self.recheck()

        row = ttk.Frame(pad, style="Card.TFrame")
        row.pack(fill="x", pady=(14, 0))
        ttk.Button(row, text="确定", style="Primary.TButton", command=ok).pack(side="right")
        ttk.Button(row, text="取消", style="Ghost.TButton",
                   command=win.destroy).pack(side="right", padx=(0, 8))
        cb.focus_set()
        _center_dialog(win)
        win.grab_set()

    def _jump_to_para(self, event) -> None:
        iid = self.finds.identify_row(event.y)
        if not iid:
            return
        vals = self.finds.item(iid, "values")
        if len(vals) < 1 or not str(vals[0]).startswith("第"):
            return
        try:
            n = int(str(vals[0]).lstrip("第").rstrip("段"))
        except ValueError:
            return
        owner = self._batch_owner.get(iid)
        if owner and owner != self.cur:
            # 批量结果里点的是别的文件：先切过去并载入，再跳段
            if not self.tree.exists(owner):
                return
            self.tree.selection_set(owner)
            self.tree.see(owner)
            self.load_doc(owner)
            self.after(260, lambda: self._goto_para(n))
            return
        self._goto_para(n)

    def _jump_in_word(self, para_no: int, quiet: bool = True) -> None:
        """在 Word/WPS 里打开当前文档并选中第 para_no 段（1 起）。"""
        from ..core import wordjump

        if not self.doc:
            return
        src = self.doc.source or self.doc.path
        if Path(src).suffix.lower() not in (".docx", ".doc"):
            if not quiet:
                messagebox.showinfo(APP_NAME, "只有 Word 文档能在 Word 里定位。")
            return
        if not wordjump.available():
            if not quiet:
                messagebox.showinfo(APP_NAME, "这台电脑上没找到 Word / WPS。")
            return

        def job():
            try:
                wordjump.jump(src, para_no - 1)
            except Exception as exc:  # noqa: BLE001
                if not quiet:
                    self.msgq.put(("error", f"在 Word 里定位失败：{exc}"))

        threading.Thread(target=job, daemon=True).start()

    def _pick_out_path(self, var) -> None:
        """选一个保存位置：默认还是原文件旁边的名字。"""
        cur = Path(var.get().strip())
        chosen = filedialog.asksaveasfilename(
            title="排好的文件存到哪",
            defaultextension=".docx",
            initialdir=str(cur.parent if cur.parent.is_dir() else sysenv.desktop_dir()),
            initialfile=cur.name,
            filetypes=[("Word 文档", "*.docx"), ("全部文件", "*.*")],
        )
        if chosen:
            var.set(chosen)

    def _target_of(self, src: str) -> Path:
        stem = Path(src).stem
        for tail in ("-排版后", "-排版", "-体检报告"):
            if stem.endswith(tail):
                stem = stem[: -len(tail)]
        return Path(src).with_name(f"{stem}-排版后.docx")

    def _ask_format(self, target: Path, review_n: int) -> dict | None:
        """排版前先说清楚：用哪套标准、写到哪、跳过几段。

        「写到」这一行可以改：默认放原文件旁边，但允许换目录或改名字。
        用户经常要把排好的稿子集中放一处（比如统一交到某个文件夹），
        不让改就得先排完再一个个搬。
        """
        win = tk.Toplevel(self)
        win.title("按规则排版")
        self._icon_for(win)
        win.transient(self)
        win.resizable(False, False)
        win.configure(background=theme.SURFACE)
        pad = ttk.Frame(win, padding=18, style="Card.TFrame")
        pad.pack(fill="both", expand=True)

        ttk.Label(pad, text="按这套标准重排一份副本", style="H2.TLabel").pack(anchor="w")
        info = ttk.Frame(pad, style="Card.TFrame")
        info.pack(fill="x", pady=(12, 0))
        info.columnconfigure(1, weight=1)
        rows = [("格式标准", profile_label(self.profile.get())),
                ("原文件", Path(self.cur).name)]
        for i, (k, v) in enumerate(rows):
            ttk.Label(info, text=k, style="Mic.TLabel").grid(row=i, column=0, sticky="w", pady=3)
            ttk.Label(info, text=v, style="Body.TLabel", wraplength=330).grid(
                row=i, column=1, sticky="w", padx=(12, 0), pady=3)

        # ---- 输出位置：可以改 ----
        ttk.Label(info, text="写到", style="Mic.TLabel").grid(
            row=2, column=0, sticky="nw", pady=3)
        out_row = ttk.Frame(info, style="Card.TFrame")
        out_row.grid(row=2, column=1, sticky="ew", padx=(12, 0), pady=3)
        out_row.columnconfigure(0, weight=1)
        target_var = tk.StringVar(value=str(target))
        ttk.Entry(out_row, textvariable=target_var, width=34).grid(
            row=0, column=0, sticky="ew")
        ttk.Button(out_row, text="浏览…", style="Ghost.TButton",
                   command=lambda: self._pick_out_path(target_var)).grid(
            row=0, column=1, padx=(6, 0))

        # 这几行随输入实时更新（覆盖提示、目录是否有效）
        notes_lbl = ttk.Label(pad, text="", style="Warn.TLabel",
                              wraplength=400, justify="left")
        notes_lbl.pack(anchor="w", pady=(10, 0))

        def refresh_notes(*_a) -> None:
            p = Path(target_var.get().strip() or str(target))
            notes = []
            if review_n:
                notes.append(f"· {review_n} 段确定度不足，会跳过不改"
                             f"（可先在中间栏确认）")
            if not p.parent.is_dir():
                notes.append(f"· 这个文件夹不存在：{p.parent}")
            elif p.exists():
                notes.append(f"· {p.name} 已存在，将被覆盖")
            notes_lbl.configure(
                text="\n".join(notes),
                style="Warn.TLabel" if notes else "Mic.TLabel")

        target_var.trace_add("write", refresh_notes)
        refresh_notes()

        ttk.Label(pad, text="原件不动，改动只写进新文件。", style="Mic.TLabel").pack(
            anchor="w", pady=(8, 0))

        open_var = tk.BooleanVar(value=True)
        CheckRow(pad, "完成后打开这份文件", open_var, font=self.fonts["body"]).pack(
            anchor="w", pady=(10, 0))

        res = {"go": False, "open": True, "target": target}

        def go():
            p = Path(target_var.get().strip() or str(target))
            if p.suffix.lower() != ".docx":
                p = p.with_suffix(".docx")
            if not p.parent.is_dir():
                messagebox.showwarning("按规则排版",
                                       f"这个文件夹不存在：\n{p.parent}", parent=win)
                return
            if p.resolve() == Path(self.cur).resolve():
                messagebox.showwarning(
                    "按规则排版",
                    "输出路径不能和原文件相同——那样会覆盖原件。\n换个名字或换个文件夹。",
                    parent=win)
                return
            res.update(go=True, open=open_var.get(), target=p)
            win.destroy()

        row = ttk.Frame(pad, style="Card.TFrame")
        row.pack(fill="x", pady=(14, 0))
        ttk.Button(row, text="开始排版", style="Primary.TButton", command=go).pack(side="right")
        ttk.Button(row, text="取消", style="Ghost.TButton",
                   command=win.destroy).pack(side="right", padx=(0, 8))
        _center_dialog(win)
        win.grab_set()
        self.wait_window(win)
        return res if res["go"] else None

    def _ask_pipeline(self, count: int, profile_name: str) -> dict | None:
        win = tk.Toplevel(self)
        win.title("一键处理")
        win.configure(background=theme.CANVAS)
        win.resizable(False, False)
        win.transient(self)
        pad = ttk.Frame(win, style="Card.TFrame", padding=18)
        pad.pack(fill="both", expand=True)

        ttk.Label(pad, text=f"把左边 {count} 份文件走一遍：体检 → 排版 → 导 PDF → 报告",
                  style="H2.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(pad, text=f"格式标准：{profile_name}", style="Muted.TLabel").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(4, 10))

        ttk.Label(pad, text="结果放到：", style="Card.TLabel").grid(
            row=2, column=0, sticky="w")
        out_var = tk.StringVar(value=str(sysenv.desktop_dir() / "公文处理结果"))
        ttk.Entry(pad, textvariable=out_var, width=38).grid(
            row=3, column=0, sticky="ew", pady=(2, 0))

        def pick():
            d = filedialog.askdirectory(title="结果放到哪", initialdir=out_var.get())
            if d:
                out_var.set(d)

        ttk.Button(pad, text="浏览…", style="Ghost.TButton", command=pick).grid(
            row=3, column=1, sticky="w", padx=(6, 0))

        pdf_var = tk.BooleanVar(value=True)
        rpt_var = tk.BooleanVar(value=True)
        CheckRow(pad, "同时导出 PDF", variable=pdf_var, bg=theme.SURFACE).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(10, 0))
        CheckRow(pad, "生成一份体检汇总报告（Word）", variable=rpt_var,
                 bg=theme.SURFACE).grid(row=5, column=0, columnspan=2, sticky="w",
                                        pady=(4, 0))
        ttk.Label(pad, text="每份文件输出「原名-排版后.docx」，原件一律不动。",
                  style="Mic.TLabel").grid(row=6, column=0, columnspan=2,
                                           sticky="w", pady=(8, 0))

        res: dict = {}

        def go():
            res.update(out_dir=out_var.get().strip(), pdf=pdf_var.get(),
                       report=rpt_var.get())
            win.destroy()

        bar = ttk.Frame(pad, style="Card.TFrame")
        bar.grid(row=7, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(bar, text="取消", style="Ghost.TButton", command=win.destroy).pack(
            side="right")
        ttk.Button(bar, text="开始", style="Primary.TButton", command=go).pack(
            side="right", padx=(0, 8))

        _center_dialog(win)
        win.grab_set()
        win.wait_window()
        return res or None

    def _ask_batch_format(self, count: int, profile_name: str) -> dict | None:
        """批量排版的确认框：排到哪、排成什么。"""
        win = tk.Toplevel(self)
        win.title("排版全部文件")
        win.configure(background=theme.CANVAS)
        win.resizable(False, False)
        win.transient(self)
        pad = ttk.Frame(win, style="Card.TFrame", padding=18)
        pad.pack(fill="both", expand=True)

        ttk.Label(pad, text=f"把左边 {count} 份文件各排一份",
                  style="H2.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(pad, text=f"格式标准：{profile_name}",
                  style="Muted.TLabel").grid(row=1, column=0, columnspan=2,
                                             sticky="w", pady=(4, 10))

        where = tk.StringVar(value="same")
        ttk.Radiobutton(pad, text="每份文件旁边（原名-排版后.docx）", value="same",
                        variable=where, style="Card.TRadiobutton").grid(
            row=2, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(pad, text="统一放到一个文件夹：", value="dir",
                        variable=where, style="Card.TRadiobutton").grid(
            row=3, column=0, sticky="w", pady=(4, 0))

        out_var = tk.StringVar(value=str(sysenv.desktop_dir() / "排版结果"))
        ent = ttk.Entry(pad, textvariable=out_var, width=38)
        ent.grid(row=4, column=0, sticky="ew", pady=(2, 0))

        def pick():
            d = filedialog.askdirectory(title="排好的文件放到哪", initialdir=out_var.get())
            if d:
                out_var.set(d)

        ttk.Button(pad, text="浏览…", style="Ghost.TButton",
                   command=pick).grid(row=4, column=1, sticky="w", padx=(6, 0))
        ttk.Label(pad, text="已存在的同名文件会被覆盖。原件一律不动。",
                  style="Mic.TLabel").grid(row=5, column=0, columnspan=2,
                                           sticky="w", pady=(8, 0))

        res: dict = {}

        def go():
            same = where.get() == "same"
            target = out_var.get().strip()
            if not same and not target:
                messagebox.showwarning(APP_NAME, "选个文件夹，或者改成「每份文件旁边」。",
                                       parent=win)
                return
            res.update(go=True, same_dir=same, out_dir=target)
            win.destroy()

        row = ttk.Frame(pad, style="Card.TFrame")
        row.grid(row=6, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(row, text="开始排版", style="Primary.TButton",
                   command=go).pack(side="right")
        ttk.Button(row, text="取消", style="Ghost.TButton",
                   command=win.destroy).pack(side="right", padx=(0, 8))
        _center_dialog(win)
        win.grab_set()
        self.wait_window(win)
        return res if res.get("go") else None
