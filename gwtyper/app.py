# -*- coding: utf-8 -*-
"""公文排版工具 界面。

两个动作分开：检查（只读）/ 排版（写副本）。中间一栏是段落角色，可手工改。
"""
from __future__ import annotations

import logging
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .core import office, sysenv
from .core import rules as rulesmod
from .core.check import check, check_features, summary
from .core.classify import classify
from .core.model import ROLE_CN, Doc
from .core.parse_docx import parse

from .ui import theme
from .ui import pump
from .ui.app_dialogs import DialogMixin
from .ui.app_export import ExportMixin
from .ui.app_layout import LayoutMixin
from .ui.app_support import (APP_NAME, APP_VER, CONF_TIERS, PROFILE_CN,  # noqa: F401
                             PROFILE_TIP, PREFS_MAX_ENTRIES, PREFS_MAX_FILE_BYTES,
                             PREFS_MAX_RATIO, PREFS_MAX_TOTAL_BYTES, PrefsRestoreError,
                             ROLE_CHOICES, _HAS_DND, TkinterDnD, _backup_prefs_file,  # noqa: F401
                             _center_dialog, _fix_text,
                             _pages_note, _parallel, _prefs_entry_size, conf_text,
                             open_folder, open_path, profile_label, restore_prefs_zip,
                             scan_prefs_zip, work_area)


_log = logging.getLogger("gwtyper.app")











class Base(tk.Tk if not _HAS_DND else TkinterDnD.Tk):  # type: ignore[misc]
    pass


class App(LayoutMixin, DialogMixin, ExportMixin, Base):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME} {APP_VER}")
        # 任何界面回调里抛出的异常都要看得见：Tk 默认只往 stderr 打，
        # 而窗口版 exe 根本没有 stderr，结果就是「点了按钮毫无反应」。
        self.report_callback_exception = self._on_callback_error
        # 布局密度：政府电脑现在多是 1920×1080，默认就用常规密度；
        # 老机器 1366×768 可以在「更多 ▾」里切成紧凑。
        # 标题栏和任务栏的图标（统一用 gwtyper/assets 那份）
        try:
            from .core import appicon

            self._has_icon = appicon.apply_to(self, APP_NAME)
        except Exception:  # noqa: BLE001
            self._has_icon = False
        self._prefs = sysenv.load_prefs()
        self.ui_density = self._prefs.get("ui_density", "normal")
        self._density_var = tk.StringVar(value=self.ui_density)
        self.fonts = theme.apply(self, density=self.ui_density)

        self.files: list[str] = []
        self.busy = False
        self.msgq: "queue.Queue[tuple]" = queue.Queue()
        self.doc: Doc | None = None
        self.cur: str | None = None
        self.overrides: dict[int, str] = {}
        self.last_out: Path | None = None
        self._batch_owner: dict[str, str] = {}
        self._layout_rows: list[str] = []      # 版面问题行 iid
        self._last_findings: list = []        # 最近一次检查结果，状态栏要用
        self._placeholder: dict[str, ttk.Label] = {}

        # 上次用的格式标准（存的是 yaml 的 stem）；文件没了就退回国标
        _pkey = str(self._prefs.get("profile") or "gb9704")
        try:
            if _pkey not in rulesmod.available():
                _pkey = "gb9704"
        except Exception:  # noqa: BLE001
            _pkey = "gb9704"
        self.profile = tk.StringVar(value=_pkey)
        self.profile_show = tk.StringVar(value="")   # 下拉里显示的名字
        self.status = tk.StringVar(value="把公文拖进左边，或点「添加文件…」")
        self.font_hint = tk.StringVar(value="")
        self.do_layout = tk.BooleanVar(value=False)
        self.do_text = tk.BooleanVar(value=True)
        self.prev_mode = tk.StringVar(value="rule")   # src=当前原件  rule=排版效果
        self.prev_text = tk.StringVar(value="")
        self.sum_text = tk.StringVar(value="")
        self.role_count = tk.StringVar(value="")
        self._prev_tok = 0
        self._prev_job = None

        self._build()
        # 有上次的窗口大小位置就照原样开，没有才按内容需求算
        if not self._restore_geometry():
            self._fit_to_screen()
        self.minsize(980, 620)
        self._setup_dnd()
        self._update_actions()
        # 图标要等窗口真正建好再挂一次：__init__ 早期窗口还没映射，
        # 那时候调 iconbitmap 有的环境不生效（实测 WM_GETICON 取回来是 0）。
        self.after(60, self._reapply_icon)
        self.after(80, self._poll)
        self.after(1500, self._prune_cache)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_callback_error(self, exc_type, exc, tb) -> None:
        """界面回调里抛出的异常，改写成「写日志 + 弹窗」。

        Tk 默认走 report_callback_exception 只往 stderr 打一行，
        而 exe 是窗口程序、根本没有 stderr——于是用户看到的就是
        「点了按钮毫无反应」。OCR 页签那次就是栽在这上面（_mode_info
        少返回一个值，run_ocr 一解包就 ValueError，被静默吞掉）。
        """
        import logging
        import traceback

        detail = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            logging.error("界面回调异常\n%s", detail)
        except Exception:  # noqa: BLE001
            pass
        try:
            from tkinter import messagebox

            log = ""
            try:
                from .core import sysenv

                log = str(sysenv.data_dir() / "error.log")
            except Exception:  # noqa: BLE001
                pass
            tip = f"这一步出错了：\n\n{exc}\n\n"
            if log:
                tip += f"详细信息已写进：\n{log}"
            messagebox.showerror(f"{APP_NAME} {APP_VER}", tip)
        except Exception:  # noqa: BLE001
            pass

    def _prune_cache(self) -> None:
        """顺手清理老格式转换缓存，免得越堆越多。"""
        def job():
            try:
                from .core.doc_source import prune

                prune()
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=job, daemon=True).start()

    # ---------------------------------------------------------------- 小工具
    # ---------------------------------------------------------------- 布局
    def show_about(self) -> None:
        """关于 / 许可证。"""
        messagebox.showinfo(
            f"关于 {APP_NAME}",
            f"{APP_NAME} {APP_VER}\n"
            "面向基层办公的公文处理工具\n\n"
            "许可证：GNU AGPL-3.0（GNU Affero 通用公共许可证第 3 版）\n"
            "  · 可自由使用、修改、再分发\n"
            "  · 分发（含修改后的版本）须同样以 AGPL-3.0 开源并保留本声明\n\n"
            "源代码：https://github.com/Xiaoshecao/gongwen-toolbox\n"
            "第三方组件：见仓库 THIRD_PARTY_NOTICES.md\n"
            "  · PyMuPDF —— AGPL-3.0 / Artifex 商业双许可\n"
            "  · LibreOffice（Linux 版内置）—— MPL-2.0\n"
            "  · 文泉驿正黑/微米黑 —— GPL-2.0 附字体嵌入例外\n"
            "  · 其余组件 —— MIT / BSD / Apache-2.0\n\n"
            "Copyright © 2026",
        )

    def _density_cn(self) -> str:
        return "紧凑" if self.ui_density == "compact" else "常规"

    def set_density(self, mode: str) -> None:
        """切换界面密度。表格行高和 tree 高度变更后要重建窗口才生效。"""
        if mode == self.ui_density:
            return
        self.ui_density = mode
        self._prefs["ui_density"] = mode
        sysenv.save_prefs(self._prefs)
        messagebox.showinfo(
            APP_NAME,
            f"已切换到「{self._density_cn()}」布局。\n\n"
            "重新打开程序后生效（表格行高会变，需要重建窗口）。")

    def _profile_key(self) -> str:
        """当前生效的规则集 key（yaml 的 stem）。

        注意有两个变量：
          - self.profile      存 key（gb9704），给 rules.load 用
          - self.profile_show 存中文名，只做下拉显示
        **不能只读 self.profile**：用户改的是下拉（profile_show），
        读 profile 永远拿到旧值，切换就失效了（这个 bug 真出现过）。
        所以这里优先看 profile_show，解析不出再退回 profile。
        """
        for raw in (self.profile_show.get().strip(), self.profile.get().strip()):
            if not raw:
                continue
            # 已经是 key
            try:
                if raw in rulesmod.available():
                    return raw
            except Exception:  # noqa: BLE001
                pass
            # 是中文名
            for k in PROFILE_CN:
                if raw == profile_label(k):
                    return k
            for k in PROFILE_CN:
                if raw == PROFILE_CN[k]:
                    return k
            # 是路径
            if raw.lower().endswith((".yaml", ".yml")):
                return raw
        return Path(self.profile.get() or "gb9704").stem

    def _on_profile_pick(self, _e=None) -> None:
        """用户在下拉里选了格式标准：换回 key 再重算。"""
        key = self._profile_key()
        self.profile.set(key)
        self.profile_show.set(profile_label(key))
        self._sync_profile_tip()
        self.recheck()

    def _refresh_profile_combo(self) -> None:
        """候选列表和当前显示都跟 rules 目录保持一致。

        这里的显示值要按 **self.profile（内部 key）** 来算，不能再用
        _profile_key()——那个函数为了支持「用户改了下拉」而优先读
        profile_show，代码里直接设置 profile 时会把刚设的 key 又冲掉，
        形成循环依赖。
        """
        try:
            keys = rulesmod.available()
            self.cb.configure(values=[profile_label(k) for k in keys])
            key = Path(self.profile.get() or "gb9704").stem
            if key not in keys:
                key = keys[0] if keys else "gb9704"
                self.profile.set(key)
            self.profile_show.set(profile_label(key))
        except Exception:  # noqa: BLE001
            pass

    def _sync_profile_tip(self) -> None:
        key = self._profile_key()
        tip = PROFILE_TIP.get(key, "这套标准由你自己生成，随时可以在「格式标准设置」里调")
        self.prof_tip.configure(text=tip)

    # ---------------------------------------------------------------- 拖拽
    # ---------------------------------------------------------------- 状态
    def _update_actions(self) -> None:
        has = self.doc is not None and not self.busy
        state = "normal" if has else "disabled"
        for b in (self.btn_check, self.btn_fmt):
            b.configure(state=state)
        self.btn_all.configure(state="normal" if self.files and not self.busy else "disabled")
        self.btn_exp.configure(state="normal" if self.files and not self.busy else "disabled")
        self._toggle_placeholder("files", not self.files)
        self._toggle_placeholder("roles", self.doc is None)
        self._toggle_placeholder("finds", not self.finds.get_children())
        self._toggle_placeholder("preview", not self.preview._pages)

    # ---------------------------------------------------------------- 文件
    def add_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="选择公文",
            filetypes=[("Word 文档", "*.docx *.doc *.wps *.rtf"), ("全部", "*.*")])
        self._add_paths(list(paths))

    def add_folder(self) -> None:
        d = filedialog.askdirectory(title="选择文件夹")
        if d:
            self._add_paths([d])

    def _add_paths(self, paths: list[str]) -> None:
        from .core.doc_source import is_supported

        added = 0
        rejected: list[str] = []      # 格式不收
        missing: list[str] = []       # 文件不存在
        for p in paths:
            p = Path(p)
            if p.is_dir():
                found = sorted(x for x in p.rglob("*")
                               if x.is_file() and is_supported(x))
                if not found:
                    rejected.append(p.name)
            else:
                found = [p]
            for f in found:
                s = str(f)
                if f.name.startswith("~$"):
                    continue
                if not is_supported(f):
                    rejected.append(f.name)
                    continue
                if not f.exists():
                    missing.append(f.name)
                    continue
                if s not in self.files:
                    self.files.append(s)
                    self.tree.insert("", "end", iid=s, values=(f.name, ""))
                    added += 1
        self._update_actions()
        if self.files and not self.tree.selection():
            self.tree.selection_set(self.files[0])
        if added:
            self.status.set(f"已添加 {added} 份，共 {len(self.files)} 份")
        # 拖错格式以前是完全静默的——拖一次没反应、拖两次还没有，
        # 用户就会认定「这软件坏了」。必须说清楚为什么不收。
        if not added and (rejected or missing):
            if missing:
                self.status.set(f"找不到文件：{missing[0]}"
                                + ("…" if len(missing) > 1 else ""))
            else:
                self.status.set(
                    f"这个格式不支持：{rejected[0]}"
                    f"（只收 Word/WPS/RTF 文档）"
                    + ("…" if len(rejected) > 1 else ""))

    def clear_files(self) -> None:
        self.files.clear()
        self.tree.delete(*self.tree.get_children())
        self.roles.delete(*self.roles.get_children())
        self.finds.delete(*self.finds.get_children())
        self.doc = None
        self.cur = None
        self.overrides.clear()
        self._batch_owner.clear()
        self.preview.clear("")
        self.prev_text.set("")
        self.sum_text.set("")
        self.role_count.set("")
        self.res_bar.grid_remove()
        self.status.set("把公文拖进左边，或点「添加文件…」")
        self._update_actions()

    def _on_pick(self, _e=None) -> None:
        sel = self.tree.selection()
        if sel and sel[0] != self.cur:
            self.load_doc(sel[0])

    def load_doc(self, path: str) -> None:
        from .core.doc_source import DocSourceError

        if self.busy:
            return
        try:
            self.doc = parse(path)
        except DocSourceError as e:
            messagebox.showerror(APP_NAME, str(e))
            return
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"打不开这个文件：\n{e}")
            return
        # 换了文件才清手工指定；同一个文件重新载入要保留
        if self.cur and Path(self.cur) != Path(path):
            self.overrides.clear()
        self.cur = path
        self.recheck()
        if self._prev_job:
            self.after_cancel(self._prev_job)
            self._prev_job = None
        self.preview.clear("正在生成预览，请稍候…")
        self.after(30, lambda: self.refresh_preview(force=True))
        if Path(path).suffix.lower() != ".docx":
            self.status.set(f"{Path(path).name} 已转换后读取（原件不动）")
        self._update_actions()

    def _profile_rules(self) -> dict:
        return rulesmod.load(self._profile_key())

    def recheck(self) -> None:
        if not self.doc:
            return
        rules = self._profile_rules()
        auto, review = classify(self.doc.paras, 0.45, self.overrides)
        for p in auto + review:
            self.doc.paras[p.index].role = p.role
            self.doc.paras[p.index].confidence = p.confidence
        findings = check(self.doc, rules, text=self.do_text.get())
        findings.extend(check_features(self.doc, rules))
        self._last_findings = findings      # run_check 要用它在状态栏报数量
        self._fill_roles(review)
        self._fill_findings(findings)
        self._check_fonts(rules)
        self._update_actions()
        self.schedule_preview()

    # ---------------------------------------------------------------- 预览
    def schedule_preview(self, delay: int = 900) -> None:
        """改规则/改角色后稍等一下再重渲染，免得连点按钮时反复转 PDF。"""
        if self._prev_job:
            try:
                self.after_cancel(self._prev_job)
            except Exception:  # noqa: BLE001
                pass
        self._prev_job = self.after(delay, self.refresh_preview)

    def refresh_preview(self, force: bool = False) -> None:
        if self.busy or not self.doc:
            return
        self._prev_job = None
        self._prev_tok += 1
        tok = self._prev_tok
        mode = self.prev_mode.get()
        rules = self._profile_rules() if mode == "rule" else None
        overrides = dict(self.overrides) if mode == "rule" else None
        path = self.cur
        width = max(300, self.preview.canvas.winfo_width() - 28)

        self.prev_text.set("渲染中…")
        if not self.preview._pages:
            self.preview.clear("正在生成预览，请稍候…")
            self._toggle_placeholder("preview", False)

        def job():
            from .core import preview as prevmod

            try:
                src = prevmod.make_docx(path, rules, overrides)
                pdf = prevmod.pdf_of(src, force=force or mode == "rule")
                pages, n = prevmod.render(pdf, max_width=width)
                self.msgq.put(("prev", tok, pages, n, mode, None))
            except Exception as exc:  # noqa: BLE001
                self.msgq.put(("prev", tok, [], 0, mode, str(exc)))

        threading.Thread(target=job, daemon=True).start()

    def _check_fonts(self, rules: dict) -> None:
        from .core.fonts import check_fonts

        want = {s.get("font") for s in rules.get("roles", {}).values() if s.get("font")}
        info = check_fonts(want)
        if not info["checked"]:
            self.font_hint.set("")
        elif info["missing"]:
            self.font_hint.set("缺字体：" + "、".join(info["missing"]) + "（会用别的字替代，版面会走形）")
        else:
            self.font_hint.set(f"字体齐备（{info['total']} 个可用）")

    # ---------------------------------------------------------------- 填表
    def _fill_roles(self, review) -> None:
        self.roles.delete(*self.roles.get_children())
        low = {p.index for p in review}
        self.role_count.set(f"{len(self.doc.paras)} 段 · 需要你确认 {len(low)} 段")
        for p in self.doc.paras:
            if not p.text.strip():
                continue
            tags = []
            if p.index in self.overrides:
                tags.append("manual")
            elif p.index in low:
                tags.append("low")
            self.roles.insert("", "end", iid=str(p.index), tags=tags,
                              values=(p.index + 1, ROLE_CN[p.role.value],
                                      conf_text(p.confidence),
                                      p.text[:60].replace("\n", " ")))
        self._toggle_placeholder("roles", False)

    def _fill_batch(self, out, failed) -> None:
        """批量结果：右侧按文件分组列问题，左侧文件行显示计数。"""
        self.finds.delete(*self.finds.get_children())
        self._batch_owner.clear()
        tot_e = tot_w = 0
        for path, doc, findings, review in out:
            e = sum(1 for f in findings if f.level == "error")
            w = sum(1 for f in findings if f.level == "warn")
            tot_e += e
            tot_w += w
            if self.tree.exists(path):
                hint = f"必改 {e}" if e else (f"建议 {w}" if w else "通过")
                self.tree.item(path, values=(Path(path).name, hint))
            head = self.finds.insert("", "end", open=True,
                                     values=(Path(path).name, f"{len(findings)} 项",
                                             "",
                                             f"必改 {e}／建议 {w}／待确认 {len(review)}"))
            self.finds.item(head, tags=("file",))
            self._batch_owner[head] = path
            for f in sorted(findings, key=lambda x: (x.level != "error", x.index or 0)):
                loc = f"第{f.index + 1}段" if f.index is not None else "整篇"
                iid = self.finds.insert(head, "end", tags=(f.level,),
                                        values=(loc, f.field, _fix_text(f)))
                self._batch_owner[iid] = path
            for r in review:
                iid = self.finds.insert(head, "end", tags=("info",),
                                        values=(f"第{r.index + 1}段", "需要确认",
                                                r.text[:40], ROLE_CN[r.role.value]))
                self._batch_owner[iid] = path

        for path, err in failed:
            self.finds.insert("", "end", tags=("error",),
                              values=(Path(path).name, "读取失败", err, ""))
        self.sum_text.set(f"{len(out)} 份｜必改 {tot_e}／建议 {tot_w}")
        self.status.set(f"检查完成：{len(out)} 份，必改 {tot_e}／建议 {tot_w}"
                        + (f"，{len(failed)} 份读取失败" if failed else ""))
        self._toggle_placeholder("finds", not self.finds.get_children())

    def _fill_findings(self, findings) -> None:
        self.finds.delete(*self.finds.get_children())
        self._batch_owner.clear()
        self._layout_rows.clear()
        s = summary(findings)
        from .core import report as _rm
        _pts = _rm.score(findings)[0]
        self.sum_text.set(f"必改 {s['error']}／建议 {s['warn']}"
                          f"　健康分 {_pts}（{_rm.score_cn(_pts)}）")
        order = {"error": 0, "warn": 1, "info": 2}
        for f in sorted(findings, key=lambda x: (order.get(x.level, 3),
                                                 x.index if x.index is not None else -1)):
            loc = f"第{f.index + 1}段" if f.index is not None else "整篇"
            mark = "●" if f.level == "error" else ("▲" if f.level == "warn" else "·")
            self.finds.insert("", "end", text=mark, tags=(f.level,),
                              values=(loc, f.field, _fix_text(f)))
        if findings:
            self._toggle_placeholder("finds", False)
            return
        # 零问题是好事，但以前这里会把占位文字换回「还没有检查结果」，
        # 用户刚点过检查、界面却说没检查，分不清是「通过」还是「没跑」。
        # 插一行明确的通过标记，让人一眼看到结果。
        self.finds.insert("", "end", text="✓", tags=("ok",),
                          values=("整篇", "未发现问题", "符合当前格式标准"))
        self.finds.tag_configure("ok", foreground=theme.OK_TX)
        self._toggle_placeholder("finds", False)

    # ---------------------------------------------------------------- 交互
    def _edit_role(self, event) -> None:
        iid = self.roles.identify_row(event.y)
        if not iid or not self.doc:
            return
        self._role_dialog(int(iid))

    def _role_menu(self, event) -> None:
        iid = self.roles.identify_row(event.y)
        if not iid:
            return
        idx = int(iid)
        self.roles.selection_set(iid)
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="改角色…", command=lambda: self._role_dialog(idx))
        if idx in self.overrides:
            m.add_command(label="撤销这个指定",
                          command=lambda: self._undo_role(idx))
        m.add_separator()
        m.add_command(label="撤销全部指定", command=self._undo_all_roles)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def _undo_role(self, idx: int) -> None:
        self.overrides.pop(idx, None)
        self.recheck()

    def _undo_all_roles(self) -> None:
        if not self.overrides:
            return
        n = len(self.overrides)
        self.overrides.clear()
        self.recheck()
        self.status.set(f"已撤销 {n} 段的手工指定")

    def open_rules_dir(self) -> None:
        d = rulesmod.USER_DIR
        d.mkdir(parents=True, exist_ok=True)
        open_folder(str(d))

    def load_profile(self) -> None:
        p = filedialog.askopenfilename(title="选择格式标准",
                                       filetypes=[("规则集", "*.yaml"), ("全部", "*.*")])
        if not p:
            return
        self.profile.set(p)
        self._refresh_profile_combo()
        self._sync_profile_tip()
        self.recheck()

    # ---------------------------------------------------------------- 执行
    def _busy(self, on: bool, text: str = "") -> None:
        self.busy = on
        self.pb.configure(mode="indeterminate" if on else "determinate")
        if on:
            self.pb.start(12)
            self.status.set(text or "处理中…")
        else:
            self.pb.stop()
            self.pb["value"] = 0
        self._update_actions()

    def run_check(self) -> None:
        if not self.doc or self.busy:
            return
        if not self.do_layout.get():
            self.recheck()
            s = summary(self._last_findings) if getattr(self, "_last_findings", None) else None
            tail = f"：必改 {s['error']}／建议 {s['warn']}" if s else ""
            from .core import report as _rm
            pts = _rm.score(self._last_findings or [])[0]
            self.status.set(f"{Path(self.cur).name} 检查完成{tail}"
                            f"　健康分 {pts}（{_rm.score_cn(pts)}）"
                            f"　（勾上「检查版面」还能查越界和孤行）")
            return
        self._busy(True, "正在转 PDF 检查版面…")
        path, page, n_tables = self.doc.path, dict(
            top_cm=self.doc.page.top_cm, bottom_cm=self.doc.page.bottom_cm,
            left_cm=self.doc.page.left_cm, right_cm=self.doc.page.right_cm), self.doc.n_tables

        def job():
            from .core import layout_check
            try:
                rep = layout_check.check(path, page, n_tables)
                self.msgq.put(("layout", rep))
            except Exception as e:  # noqa: BLE001
                self.msgq.put(("error", f"版面检查失败：{e}"))

        threading.Thread(target=job, daemon=True).start()

    def _collect(self, path: str, rules: dict | None = None, text: bool | None = None,
                 overrides: dict | None = None):
        """解析 + 识别 + 体检，返回 (doc, findings, review)。不碰界面。

        规则与开关必须在主线程先取好传进来：tkinter 变量不能在后台线程读
        （会报 ``main thread is not in main loop``）。
        """
        if rules is None:
            rules = self._profile_rules()
        if text is None:
            text = self.do_text.get()
        if overrides is None:
            overrides = self.overrides if path == self.cur else None
        doc = parse(path)
        _auto, review = classify(doc.paras, 0.45, overrides)
        findings = check(doc, rules, text=text)
        findings.extend(check_features(doc, rules))
        return doc, findings, review

    def run_batch(self) -> None:
        """把左侧所有文件跑一遍，结果替换右侧清单（多线程并行）。"""
        if not self.files or self.busy:
            return
        files = list(self.files)
        self._busy(True, f"正在检查 {len(files)} 份…")
        rules = self._profile_rules()
        text = self.do_text.get()

        def job():
            out, failed = [], []
            lock = threading.Lock()
            done = [0]

            def one(f):
                try:
                    doc, findings, review = self._collect(f, rules, text)
                    with lock:
                        out.append((f, doc, findings, review))
                except Exception as e:  # noqa: BLE001
                    with lock:
                        failed.append((f, str(e)))
                with lock:
                    done[0] += 1
                    self.msgq.put(("batch_fmt_progress", done[0], len(files)))

            _parallel(files, one)
            out.sort(key=lambda t: files.index(t[0]))
            self.msgq.put(("batch", out, failed))

        threading.Thread(target=job, daemon=True).start()

    def edit_profile(self) -> None:
        from .ui.rules_editor import RulesEditor

        try:
            rules = self._profile_rules()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"格式标准打不开：\n{e}")
            return

        def saved(path: Path) -> None:
            rulesmod._load_path.cache_clear()
            self.cb.configure(values=rulesmod.available())
            self.profile.set(path.stem)
            self._refresh_profile_combo()
            self._sync_profile_tip()
            self.recheck()
            self.status.set(f"格式标准已保存：{path.name}")

        RulesEditor(self, rules, saved)

    # ---------------------------------------------------------------- 排版
    def run_format(self) -> None:
        if not self.doc or self.busy:
            return
        from .core.apply import apply

        src = self.cur
        target = self._target_of(src)
        _auto, review = classify(self.doc.paras, 0.45, self.overrides)
        plan = self._ask_format(target, len(review))
        if not plan:
            return
        target = plan["target"]      # 用户在对话框里可能改过输出位置

        self._busy(True, "正在排版…")
        rules = self._profile_rules()
        ov = dict(self.overrides)
        do_layout = self.do_layout.get()
        page = dict(top_cm=self.doc.page.top_cm, bottom_cm=self.doc.page.bottom_cm,
                    left_cm=self.doc.page.left_cm, right_cm=self.doc.page.right_cm)
        n_tables = self.doc.n_tables

        def job():
            try:
                path, _doc, skipped = apply(src, rules, target, 0.45, ov)
                self.msgq.put(("format", str(path), len(skipped), plan["open"]))
                if do_layout:
                    from .core import layout_check
                    rep = layout_check.check(str(path), page, n_tables)
                    self.msgq.put(("layout", rep))
            except Exception as e:  # noqa: BLE001
                self.msgq.put(("error", f"排版失败：{e}"))

        threading.Thread(target=job, daemon=True).start()

    # ------------------------------------------------------------ 导出 PDF
    def backup_prefs(self) -> None:
        """把设置和自建的格式标准打成一个 zip。"""
        import zipfile

        dest = filedialog.asksaveasfilename(
            title="备份设置", defaultextension=".zip",
            initialdir=str(sysenv.desktop_dir()),
            initialfile="公文工具箱设置备份.zip",
            filetypes=[("压缩包", "*.zip")])
        if not dest:
            return
        try:
            n = 0
            with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
                pp = sysenv.prefs_path()
                if pp.exists():
                    z.write(pp, "prefs.json")
                    n += 1
                rd = rulesmod.USER_DIR
                if rd.exists():
                    for f in sorted(rd.glob("*.y*ml")):
                        z.write(f, f"rules/{f.name}")
                        n += 1
            messagebox.showinfo(APP_NAME, f"已备份 {n} 个文件到：\n{dest}")
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"备份失败：\n{e}")

    def restore_prefs(self) -> None:
        """从备份 zip 恢复设置和格式标准。"""
        import zipfile

        src = filedialog.askopenfilename(
            title="恢复设置", filetypes=[("压缩包", "*.zip")])
        if not src:
            return
        if not messagebox.askyesno(
                APP_NAME,
                "会用备份里的格式标准和设置覆盖当前的。\n"
                "同名格式标准会被替换，其它文件不动。继续？"):
            return
        try:
            # 先预检：文件太大、压缩比异常、条目太多都在写盘前挡下
            info = scan_prefs_zip(src)
            if not info["prefs"] and not info["rules"]:
                messagebox.showinfo(APP_NAME, "这个备份里没有设置或格式标准，无需恢复。")
                return
            res = restore_prefs_zip(src)
            self._prefs = sysenv.load_prefs()
            self._refresh_profile_combo()
            tip = f"已恢复 {res['n']} 个文件。\n格式标准列表已刷新。"
            if res["backup"]:
                tip += f"\n覆盖前的设置已备份为：\n{res['backup']}"
            messagebox.showinfo(APP_NAME, tip)
        except PrefsRestoreError as e:
            messagebox.showerror(APP_NAME, f"恢复失败：\n{e}")
        except Exception as e:  # noqa: BLE001 其余异常仍要弹窗，但记日志
            _log.exception("恢复设置时出错")
            messagebox.showerror(APP_NAME, f"恢复失败：\n{e}")

    def clean_zombies(self) -> None:
        """手动清理没有窗口的 WPS/ET 残留进程。"""
        try:
            killed = office.kill_zombies()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"清理失败：\n{e}")
            return
        if killed:
            names = "、".join(f"{n}({p})" for p, n in killed[:12])
            messagebox.showinfo(APP_NAME, f"已结束 {len(killed)} 个残留进程：\n{names}")
        else:
            messagebox.showinfo(APP_NAME, "没有发现需要清理的残留进程。")

    # ------------------------------------------------------------ 批量排版
    def run_batch_format(self) -> None:
        """左侧所有文件按当前格式标准各排一份。"""
        if not self.files or self.busy:
            if not self.files:
                messagebox.showinfo(APP_NAME, "左边还没有文件。")
            return
        from .core.apply import apply

        files = list(self.files)
        rules = self._profile_rules()
        name = rules.get("name", "") or self._profile_key()
        plan = self._ask_batch_format(len(files), name)
        if not plan:
            return
        same_dir, out_dir = plan["same_dir"], plan["out_dir"]

        self._busy(True, f"正在排版 1/{len(files)}…")
        n = len(files)

        def job():
            ok, failed = [], []
            lock = threading.Lock()
            done = [0]
            if not same_dir:
                try:
                    Path(out_dir).mkdir(parents=True, exist_ok=True)
                except OSError as e:
                    self.msgq.put(("error", f"建不了输出文件夹：{e}"))
                    return

            def one(f):
                try:
                    src = Path(f)
                    dst = (src.with_name(f"{src.stem}-排版后.docx") if same_dir
                           else Path(out_dir) / f"{src.stem}-排版后.docx")
                    path, _doc, _skipped = apply(str(src), rules, str(dst), 0.45)
                    with lock:
                        ok.append(str(path))
                except Exception as e:  # noqa: BLE001
                    with lock:
                        failed.append(f"{Path(f).name}：{e}")
                with lock:
                    done[0] += 1
                    self.msgq.put(("batch_fmt_progress", done[0], n))

            _parallel(files, one)
            self.msgq.put(("batch_fmt_done", ok, failed, "" if same_dir else out_dir))

        threading.Thread(target=job, daemon=True).start()

    # ------------------------------------------------------------ 一键流水线
    def run_pipeline(self) -> None:
        """体检 → 按规则排版 → 导出 PDF → 汇总报告，一条龙。"""
        if not self.files or self.busy:
            if not self.files:
                messagebox.showinfo(APP_NAME, "左边还没有文件。")
            return
        from .core import report as reportmod
        from .core.apply import apply

        files = list(self.files)
        rules = self._profile_rules()
        name = rules.get("name", "") or self._profile_key()
        plan = self._ask_pipeline(len(files), name)
        if not plan:
            return
        out_dir, want_pdf, want_report = plan["out_dir"], plan["pdf"], plan["report"]
        text_on = self.do_text.get()

        self._busy(True, f"正在处理 1/{len(files)}…")
        n = len(files)

        def job():
            ok, failed, lock = [], [], threading.Lock()
            done = [0]
            try:
                Path(out_dir).mkdir(parents=True, exist_ok=True)
            except OSError as e:
                self.msgq.put(("error", f"建不了输出文件夹：{e}"))
                return

            def one(f):
                try:
                    src = Path(f)
                    dst = Path(out_dir) / f"{src.stem}-排版后.docx"
                    doc, findings, review = self._collect(f, rules, text_on)
                    apply(str(src), rules, str(dst), 0.45)
                    with lock:
                        ok.append((str(src), str(dst), doc, findings, review))
                except Exception as e:  # noqa: BLE001
                    with lock:
                        failed.append(f"{Path(f).name}：{e}")
                with lock:
                    done[0] += 1
                    self.msgq.put(("batch_fmt_progress", done[0], n))

            _parallel(files, one)
            ok.sort(key=lambda t: files.index(t[0]))

            pdf_n = 0
            if want_pdf and ok:
                from .core import office

                for i, (_src, dst, _d, _fs, _rv) in enumerate(ok, 1):
                    try:
                        office.word_to_pdf(dst, str(Path(dst).with_suffix(".pdf")))
                        pdf_n += 1
                    except Exception as e:  # noqa: BLE001
                        failed.append(f"{Path(dst).name} 转 PDF：{e}")
                    self.msgq.put(("pipeline_pdf", i, len(ok)))
                try:
                    office.release_apps()
                    office.kill_zombies()
                except Exception:  # noqa: BLE001
                    pass

            rpt = ""
            if want_report and ok:
                try:
                    rpt = str(Path(out_dir) / "体检汇总.docx")
                    reportmod.save(rpt, None, None, None, name,
                                   entries=[(d, fs, rv) for _s, _dst, d, fs, rv in ok])
                except Exception as e:  # noqa: BLE001
                    failed.append(f"生成报告：{e}")
                    rpt = ""

            self.msgq.put(("pipeline_done", len(ok), failed, out_dir, pdf_n, rpt))

        threading.Thread(target=job, daemon=True).start()

    # ------------------------------------------------------- 关闭与记忆设置
    def _save_prefs(self) -> None:
        p = self._prefs
        p["ui_density"] = self.ui_density
        try:
            p["profile"] = self._profile_key()
        except Exception:  # noqa: BLE001
            pass
        try:
            st = self.state()
            p["window_state"] = st
            if st in ("normal", "zoomed"):
                p["geometry"] = self.geometry()
        except Exception:  # noqa: BLE001
            pass
        for key, getter in (
            ("conv_target", lambda: self.conv._target_key()),
            ("conv_out", lambda: self.conv.out_dir.get()),
            ("ocr_mode", lambda: self.ocr_pane.mode.get()),
            ("ocr_out", lambda: self.ocr_pane.out_dir.get()),
            ("ocr_edit", lambda: bool(self.ocr_pane.editable.get())),
            ("nav_page", lambda: self.nav.current_text()),
        ):
            try:
                p[key] = getter()
            except Exception:  # noqa: BLE001
                pass
        sysenv.save_prefs(p)

    def _on_close(self) -> None:
        try:
            self._save_prefs()
        finally:
            # 退出前把自动化用过的办公软件实例关掉，别在后台攒进程
            try:
                office.release_apps()
            except Exception:  # noqa: BLE001
                pass
            self.destroy()

    # ---------------------------------------------------------------- 轮询
    def _poll(self) -> None:
        # 逐条处理：一条坏消息不会把消息泵打死，处理完再注册下一次。
        pump.drain(self.msgq, self._handle_msg)
        self.after(120, self._poll)

    def _handle_msg(self, msg: tuple) -> None:
        kind = msg[0]
        if kind == "format":
            _, path, n, want_open = msg
            self._busy(False)
            skip = f"，跳过 {n} 段" if n else ""
            self.status.set(f"已排版：{Path(path).name}{skip}　原件没动")
            self._show_result(Path(path))
            if want_open:
                open_path(path)
        elif kind == "layout":
            rep = msg[1]
            self._busy(False)
            # 重复检查时先清掉上一次的版面问题，否则会堆出重复行
            if self._layout_rows:
                for iid in self._layout_rows:
                    try:
                        self.finds.delete(iid)
                    except Exception:  # noqa: BLE001
                        pass
                self._layout_rows.clear()
            if rep.skipped:
                self.status.set(self.finds and (self.status.get() + f"　（{rep.skipped}）"))
            elif not rep.issues:
                self.status.set(self.status.get() + f"　版面正常，共 {rep.pages} 页")
            else:
                self.status.set(self.status.get() + f"　版面问题 {len(rep.issues)} 处")
                for i in rep.issues:
                    mark = "●" if i.level == "error" else "▲"
                    iid = self.finds.insert("", "end", text=mark, tags=(i.level,),
                                            values=(f"第{i.page}页", i.kind,
                                                    i.detail))
                    self._layout_rows.append(iid)
                self._toggle_placeholder("finds", False)
        elif kind == "prev":
            _, tok, pages, n, mode, err = msg
            if tok != self._prev_tok:
                return
            if err:
                self.prev_text.set("预览失败")
                self.preview.clear(err)
            else:
                self.prev_text.set(_pages_note(pages, n))
                self.preview.set_pages(pages, f"{n} 页")
                self._toggle_placeholder("preview", False)
        elif kind == "batch":
            _, out, failed = msg
            self._busy(False)
            self._fill_batch(out, failed)
        elif kind == "done":
            self._busy(False)
            self.status.set(msg[1])
        elif kind == "pdf_done":
            self._busy(False)
            path = Path(msg[1])
            size = ""
            try:
                size = f"（{path.stat().st_size / 1024:.0f} KB）"
            except Exception:  # noqa: BLE001
                pass
            self.status.set(f"已转成 PDF：{path.name}{size}")
            messagebox.showinfo(APP_NAME, f"PDF 已生成：\n{path}")
        elif kind == "batch_fmt_progress":
            _, i, n = msg
            self.status.set(f"正在排版 {i}/{n}…")
        elif kind == "batch_fmt_done":
            _, ok, failed, out_dir = msg
            self._busy(False)
            msg_txt = f"排版完成 {len(ok)} 份"
            if failed:
                msg_txt += f"，失败 {len(failed)} 份"
            self.status.set(msg_txt)
            lines = [msg_txt]
            if out_dir:
                lines.append(f"输出到：{out_dir}")
            else:
                lines.append("输出到每份原件旁边")
            if failed:
                lines.append("\n失败明细：")
                lines.extend(f"· {x}" for x in failed[:12])
                if len(failed) > 12:
                    lines.append(f"… 还有 {len(failed) - 12} 份")
            messagebox.showinfo(APP_NAME, "\n".join(lines))
            if out_dir and Path(out_dir).exists():
                sysenv.open_folder(out_dir)
        elif kind == "pipeline_pdf":
            _, i, n = msg
            self.status.set(f"正在导出 PDF {i}/{n}…")
        elif kind == "pipeline_done":
            _, ok_n, failed, out_dir, pdf_n, rpt = msg
            self._busy(False)
            head = f"一键处理完成 {ok_n} 份"
            if pdf_n:
                head += f"，导出 PDF {pdf_n} 份"
            if failed:
                head += f"，{len(failed)} 项失败"
            self.status.set(head)
            lines = [head, f"输出到：{out_dir}"]
            if rpt:
                lines.append(f"体检汇总：{Path(rpt).name}")
            if failed:
                lines.append("")
                lines.append("失败明细：")
                lines.extend(f"· {x}" for x in failed[:10])
                if len(failed) > 10:
                    lines.append(f"… 还有 {len(failed) - 10} 项")
            messagebox.showinfo(APP_NAME, "\n".join(lines))
            if Path(out_dir).exists():
                sysenv.open_folder(out_dir)
        elif kind == "error":
            self._busy(False)
            self.status.set(msg[1])
            messagebox.showerror(APP_NAME, msg[1])


def main() -> None:
    App().mainloop()


if __name__ == "__main__":
    main()
