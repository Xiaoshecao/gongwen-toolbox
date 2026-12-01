# -*- coding: utf-8 -*-
"""导出与外部打开（从 gwtyper/app.py 原样搬出来，逻辑未改）。

体检报告、问题清单 CSV、PDF 导出，改前改后对比，以及在资源管理器/Word 里打开结果。
"""
from __future__ import annotations

import logging
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from ..core import sysenv
from ..core.parse_docx import parse
from . import theme
from .app_support import APP_NAME, _center_dialog, _parallel, open_folder, open_path

_log = logging.getLogger("gwtyper.export")


class ExportMixin:
    """导出与外部打开：体检报告、问题清单 CSV、PDF、前后对比、打开目录。"""

    def export_report(self) -> None:
        from ..core import report as reportmod

        if not self.files:
            messagebox.showinfo(APP_NAME, "先添加文件")
            return
        types = [("Word 文档", "*.docx"), ("PDF", "*.pdf"), ("纯文本", "*.txt")]
        if len(self.files) > 1:
            dest = filedialog.asksaveasfilename(
                title="保存汇总报告", defaultextension=".docx",
                initialdir=str(sysenv.desktop_dir()),
                initialfile="公文体检汇总.docx", filetypes=types)
        else:
            dest = filedialog.asksaveasfilename(
                title="保存体检报告", defaultextension=".docx",
                initialdir=str(Path(self.files[0]).parent),
                initialfile=f"{Path(self.files[0]).stem}-体检报告.docx",
                filetypes=types)
        if not dest:
            return
        self._busy(True, "正在生成报告…")
        files = list(self.files)
        rules = self._profile_rules()
        text_on = self.do_text.get()

        def job():
            entries, failed, lock = [], [], threading.Lock()

            def one(f):
                try:
                    doc, findings, review = self._collect(f, rules, text_on)
                    with lock:
                        entries.append((f, doc, findings, review))
                except Exception as e:  # noqa: BLE001
                    with lock:
                        failed.append(f"{Path(f).name}: {e}")

            _parallel(files, one)
            entries.sort(key=lambda t: files.index(t[0]))
            try:
                pname = rules.get("name", "")
                if len(entries) > 1:
                    reportmod.save(dest, None, None, None, pname,
                                   entries=[(d, fs, rv) for _f, d, fs, rv in entries])
                else:
                    _f, d, fs, rv = entries[0]
                    reportmod.save(dest, d, fs, rv, pname)
                msg = f"报告已保存：{Path(dest).name}"
                if failed:
                    msg += f"（{len(failed)} 份读取失败）"
                self.msgq.put(("done", msg))
            except Exception as e:  # noqa: BLE001
                self.msgq.put(("error", f"生成报告失败：{e}"))

        threading.Thread(target=job, daemon=True).start()

    def learn_from_ref(self) -> None:
        """选一份已排好的公文，反推一套格式标准存进用户规则目录。"""
        from ..core import learn as learnmod

        p = filedialog.askopenfilename(title="选一份已排好的参照公文",
                                       filetypes=[("Word 文档", "*.docx *.doc *.wps"),
                                                  ("全部", "*.*")])
        if not p:
            return
        try:
            prof = learnmod.learn(p)
            out = rulesmod.save_target(Path(p).stem)
            saved = learnmod.save(prof, out)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"生成格式标准失败：\n{e}")
            return
        rulesmod._load_path.cache_clear()
        self.cb.configure(values=rulesmod.available())
        self.profile.set(saved.stem)
        self._refresh_profile_combo()
        self._sync_profile_tip()
        self.recheck()
        messagebox.showinfo(APP_NAME,
                            f"已生成：{saved.name}\n\n"
                            f"识别到 {len(prof['roles'])} 类段落，已设为当前标准。\n"
                            f"建议打开 yaml 核对数值后再用。")

    def _show_result(self, path: Path) -> None:
        self.last_out = path
        self.res_lbl.configure(text=f"已生成 {path.name}")
        self.res_bar.grid()

    def _open_last(self) -> None:
        if self.last_out and self.last_out.exists():
            open_path(str(self.last_out))
        else:
            self.open_dir()

    def export_last_pdf(self) -> None:
        """把刚排好的那份直接转成 PDF，省得再切到「格式转换」页。"""
        if not self.last_out:
            messagebox.showinfo(APP_NAME, "先排一份，再点这里转 PDF。")
            return
        self.export_pdf(str(self.last_out))

    def export_findings_csv(self) -> None:
        """把检查结果导成 CSV（Excel 直接打开，便于分工改稿）。"""
        from ..core import report as reportmod
        from ..core.model import ROLE_CN

        if not self.files:
            messagebox.showinfo(APP_NAME, "先添加文件")
            return
        dest = filedialog.asksaveasfilename(
            title="导出检查结果", defaultextension=".csv",
            initialdir=str(sysenv.desktop_dir()),
            initialfile="公文检查结果.csv",
            filetypes=[("CSV 表格", "*.csv")])
        if not dest:
            return
        self._busy(True, "正在汇总检查结果…")
        files = list(self.files)
        rules = self._profile_rules()
        text_on = self.do_text.get()

        def job():
            import csv

            entries, failed, lock = [], [], threading.Lock()

            def one(f):
                try:
                    doc, findings, review = self._collect(f, rules, text_on)
                    with lock:
                        entries.append((f, doc, findings, review))
                except Exception as e:  # noqa: BLE001
                    with lock:
                        failed.append(f"{Path(f).name}: {e}")

            _parallel(files, one)
            entries.sort(key=lambda t: files.index(t[0]))
            try:
                with open(dest, "w", newline="", encoding="utf-8-sig") as fh:
                    w = csv.writer(fh)
                    w.writerow(["文件", "健康分", "等级", "位置", "角色",
                                "检查项", "现在", "应为"])
                    for _f, doc, fs, _rv in entries:
                        pts = reportmod.score(fs)[0]
                        if not fs:
                            w.writerow([doc.name, pts, "", "整篇", "",
                                        "未发现问题", "", ""])
                        for x in fs:
                            w.writerow([
                                doc.name, pts,
                                reportmod.LEVEL_CN.get(x.level, x.level),
                                f"第{x.index + 1}段" if x.index is not None else "整篇",
                                ROLE_CN.get(x.role, x.role),
                                x.field, x.actual, x.expected])
                msg = f"检查结果已导出：{Path(dest).name}"
                if failed:
                    msg += f"（{len(failed)} 份读取失败）"
                self.msgq.put(("done", msg))
            except Exception as e:  # noqa: BLE001
                self.msgq.put(("error", f"导出 CSV 失败：{e}"))

        threading.Thread(target=job, daemon=True).start()

    def show_diff(self) -> None:
        """对比「当前文件」与「排版后副本」的段落差异。"""
        if not self.cur:
            messagebox.showinfo(APP_NAME, "先选一份公文")
            return
        src = Path(self.cur)
        cands = []
        if self.last_out:
            cands.append(Path(self.last_out))
        cands.append(src.with_name(f"{src.stem}-排版后.docx"))
        cands.append(src.with_name(f"{src.stem}-排版.docx"))
        target = next((p for p in cands if p.exists()), None)
        if target is None:
            messagebox.showinfo(
                APP_NAME,
                "还没排版过这份文件。\n先点「按规则排版…」生成副本，回来就能对比。")
            return
        try:
            old = parse(str(src))
            new = parse(str(target))
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"读不了文件：\n{e}")
            return

        a = [(p.text.strip(), p.role) for p in old.paras if p.text.strip()]
        b = [(p.text.strip(), p.role) for p in new.paras if p.text.strip()]
        rows = []
        for i in range(max(len(a), len(b))):
            x = a[i] if i < len(a) else None
            y = b[i] if i < len(b) else None
            if x and y and x[0] == y[0] and x[1] == y[1]:
                continue
            rows.append((i + 1, x, y))

        win = tk.Toplevel(self)
        win.title(f"排版前后差异 — {src.name}")
        win.configure(background=theme.CANVAS)
        win.transient(self)
        head = ttk.Label(win, text=f"对比：当前文件 ↔ {target.name}", style="H3.TLabel")
        head.pack(anchor="w", padx=12, pady=(10, 4))
        ttk.Label(win, text=f"共 {len(rows)} 处不同（文字或角色有变化的段落）",
                  style="Muted.TLabel").pack(anchor="w", padx=12)
        wrap = ttk.Frame(win, style="Card.TFrame")
        wrap.pack(fill="both", expand=True, padx=12, pady=(6, 10))
        cols = ("no", "old", "new")
        tv = ttk.Treeview(wrap, columns=cols, show="headings", height=16)
        for c, t, w in (("no", "#", 44), ("old", "当前文件", 320), ("new", "排版后", 320)):
            tv.heading(c, text=t)
            tv.column(c, width=w, anchor="w" if c != "no" else "center")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for no, x, y in rows:
            o = "（无）" if x is None else f"[{ROLE_CN.get(x[1].value, x[1].value)}] {x[0]}"
            n = "（无）" if y is None else f"[{ROLE_CN.get(y[1].value, y[1].value)}] {y[0]}"
            tv.insert("", "end", values=(no, o, n))
        _center_dialog(win)

    def open_dir(self) -> None:
        """打开文件夹：优先选中的公文，其次排版结果，再次列表第一份。"""
        path = ""
        sel = self.tree.selection()
        if sel:
            path = sel[0]
        elif self.last_out:
            path = str(self.last_out)
        elif self.files:
            path = self.files[0]
        elif self.cur:
            path = self.cur

        if not path:
            if messagebox.askyesno(APP_NAME, "还没有公文。要现在挑一个文件夹看看吗？"):
                self.add_folder()
            return

        folder = Path(path).parent
        if not folder.exists():
            messagebox.showwarning(APP_NAME, f"这个文件夹不在了：\n{folder}")
            return
        try:
            open_folder(str(folder))
        except Exception as exc:  # noqa: BLE001
            messagebox.showwarning(APP_NAME, f"打不开文件夹：\n{folder}\n\n{exc}")

    def _goto_para(self, n: int) -> None:
        """界面里跳到第 n 段，并在 Word / WPS 里定位。"""
        target = str(n - 1)
        if self.roles.exists(target):
            self.roles.selection_set(target)
            self.roles.see(target)
        # 同时在 Word / WPS 里定位（打不开就只留在界面跳转）
        self._jump_in_word(n)

    def export_pdf(self, src: str | None) -> None:
        if not src or self.busy:
            if not src:
                messagebox.showinfo(APP_NAME, "先在左边选一份文件。")
            return
        src_p = Path(src)
        if not src_p.exists():
            messagebox.showinfo(APP_NAME, f"文件不在了：{src_p}")
            return
        dst = src_p.with_suffix(".pdf")
        if dst.exists():
            if not messagebox.askyesno(APP_NAME, f"{dst.name} 已经存在，覆盖它吗？"):
                return
        self._busy(True, "正在转 PDF…")

        def job():
            try:
                from ..core import office

                office.word_to_pdf(str(src_p), str(dst))
                self.msgq.put(("pdf_done", str(dst)))
            except Exception as e:  # noqa: BLE001
                self.msgq.put(("error", f"转 PDF 失败：{e}"))
            finally:
                # 单发任务：收尾把实例关掉，别留后台进程
                try:
                    from ..core import office as _of

                    _of.release_apps()
                    _of.kill_zombies()
                except Exception:  # noqa: BLE001
                    pass

        threading.Thread(target=job, daemon=True).start()
