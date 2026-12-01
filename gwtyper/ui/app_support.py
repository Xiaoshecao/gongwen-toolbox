# -*- coding: utf-8 -*-
"""主窗口用到的模块级常量与工具函数。

原先是 gwtyper/app.py 的模块级代码，为了让 app.py 只留下业务流程而搬到这里。
对外仍是同一批名字：app.py 从这里 import 回来，main.py / 测试 / gongwen-qt 的
`from gwtyper.app import APP_VER` 等用法因此保持不变。
"""
from __future__ import annotations

import logging
import zipfile
from pathlib import Path

import tkinter as tk

from ..core import sysenv

try:                     # 拖拽组件可选：没装也能用，只是不能往窗口里拖文件
    from tkinterdnd2 import DND_FILES, TkinterDnD

    _HAS_DND = True
except Exception:         # noqa: BLE001
    DND_FILES = None      # type: ignore[assignment]
    TkinterDnD = None     # type: ignore[assignment]
    _HAS_DND = False


from ..core import rules as rulesmod
from ..core.model import Role

_log = logging.getLogger("gwtyper.support")

APP_NAME = "公文工具箱"
APP_VER = "3.5"
ROLE_CHOICES = [r.value for r in Role if r != Role.BLANK]

# ---------------------------------------------------------------- 设置备份的安全闸
# 恢复设置时要把 zip 里的内容写回本机。三个风险在这里收住：
#   1. 压缩炸弹：z.read() 不看解压后大小，一个几百 KB 的 zip 能把内存撑爆；
#   2. 覆盖用户设置：prefs.json 是全部偏好，覆盖前必须先留副本；
#   3. 写到别处去：只认 prefs.json 与 rules/*.yaml，rules 一律取 basename。
PREFS_MAX_FILE_BYTES = 2 * 1024 * 1024      # 单个文件解压上限 2 MB

PREFS_MAX_TOTAL_BYTES = 8 * 1024 * 1024     # 整包解压上限 8 MB

PREFS_MAX_RATIO = 200                       # 压缩比上限，正常 json/yaml 是 3~10 倍

PREFS_MAX_ENTRIES = 200                     # 一个备份最多几个文件

class PrefsRestoreError(Exception):
    """恢复失败。消息直接给用户看，要写清哪一条不对。"""

def _prefs_entry_size(z, info) -> int:
    """校验单个 zip 条目，返回声明的解压后大小。"""
    declared = int(info.file_size or 0)
    compress = int(info.compress_size or 0)
    if declared > PREFS_MAX_FILE_BYTES:
        raise PrefsRestoreError(
            f"{info.filename} 解压后 {declared} 字节，超过单文件上限 "
            f"{PREFS_MAX_FILE_BYTES} 字节，已拒绝恢复。")
    if compress > 0 and declared / compress > PREFS_MAX_RATIO:
        raise PrefsRestoreError(
            f"{info.filename} 压缩比 {declared / compress:.0f}:1 异常"
            f"（上限 {PREFS_MAX_RATIO}:1），疑似压缩炸弹，已拒绝恢复。")
    return declared

def scan_prefs_zip(src) -> dict:
    """只看不写：备份里有什么、解压后多大。越限直接抛 PrefsRestoreError。"""
    src = Path(src)
    out = {"prefs": False, "rules": [], "total": 0, "n": 0}
    try:
        z = zipfile.ZipFile(src)
    except (OSError, zipfile.BadZipFile) as e:
        raise PrefsRestoreError(f"这个文件不是有效的 zip：{e}") from e
    with z:
        infos = z.infolist()
        files = [i for i in infos if not i.is_dir()]
        if len(files) > PREFS_MAX_ENTRIES:
            raise PrefsRestoreError(
                f"备份里有 {len(files)} 个文件，超过上限 "
                f"{PREFS_MAX_ENTRIES} 个，已拒绝恢复。")
        total = 0
        for info in files:
            total += _prefs_entry_size(z, info)
            if total > PREFS_MAX_TOTAL_BYTES:
                raise PrefsRestoreError(
                    f"解压后合计超过 {PREFS_MAX_TOTAL_BYTES} 字节上限，"
                    f"已拒绝恢复。")
            name = info.filename
            if name == "prefs.json":
                out["prefs"] = True
            elif name.startswith("rules/") and name.lower().endswith((".yaml", ".yml")):
                out["rules"].append(Path(name).name)
        out["total"] = total
        out["n"] = len(files)
    return out

def _backup_prefs_file(prefs_path: Path) -> Path | None:
    """覆盖前把现有 prefs.json 复制一份，带时间戳。没有旧文件返回 None。"""
    import time

    if not prefs_path.is_file():
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bak = prefs_path.with_name(f"{prefs_path.name}.bak-{stamp}")
    try:
        bak.write_bytes(prefs_path.read_bytes())
    except OSError as e:  # 备份不了就不能覆盖，否则用户设置回不去
        raise PrefsRestoreError(
            f"备份现有设置失败（{e}），为免丢设置已中止恢复。") from e
    return bak

def restore_prefs_zip(src, prefs_path=None, rules_dir=None) -> dict:
    """把备份 zip 恢复到本机，返回 {"n": 恢复文件数, "backup": 备份文件名或 None}。

    先 scan_prefs_zip 过一遍闸，任何一条不对都在写盘前中止。
    """
    prefs_path = Path(prefs_path) if prefs_path else sysenv.prefs_path()
    rules_dir = Path(rules_dir) if rules_dir else rulesmod.USER_DIR
    src = Path(src)
    scan_prefs_zip(src)                       # 预检，不合规在这里就抛
    backup = _backup_prefs_file(prefs_path)
    n = 0
    with zipfile.ZipFile(src) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            name = info.filename
            data = z.read(name)
            if len(data) > PREFS_MAX_FILE_BYTES:   # 头部声明可能撒谎，按实读复核
                raise PrefsRestoreError(
                    f"{name} 实际解压 {len(data)} 字节，超过上限，已中止。")
            if name == "prefs.json":
                prefs_path.parent.mkdir(parents=True, exist_ok=True)
                prefs_path.write_bytes(data)
                n += 1
            elif name.startswith("rules/") and name.lower().endswith((".yaml", ".yml")):
                rules_dir.mkdir(parents=True, exist_ok=True)
                (rules_dir / Path(name).name).write_bytes(data)
                n += 1
    rulesmod._load_path.cache_clear()
    _log.info("从设置备份恢复 %d 个文件（覆盖前备份：%s）",
              n, backup.name if backup else "无（首次）")
    return {"n": n, "backup": backup.name if backup else None}

def _center_dialog(win: tk.Toplevel) -> None:
    """按内容实际大小定尺寸并居中到父窗口。"""
    win.update_idletasks()
    w = max(360, win.winfo_reqwidth())
    h = max(200, win.winfo_reqheight())
    try:
        px, py = win.master.winfo_rootx(), win.master.winfo_rooty()
        pw, ph = win.master.winfo_width(), win.master.winfo_height()
        x = px + max(0, (pw - w) // 2)
        y = py + max(0, (ph - h) // 3)
    except Exception:  # noqa: BLE001
        x = y = 200
    win.geometry(f"{w}x{h}+{x}+{y}")

def _parallel(items, fn, workers: int | None = None):
    """并行执行 fn(item)，结果由 fn 自己收。数目少时直接串行，省线程开销。"""
    items = list(items)
    if not items:
        return
    if len(items) == 1:
        fn(items[0])
        return
    import os
    from concurrent.futures import ThreadPoolExecutor

    n = workers or min(6, (os.cpu_count() or 2), len(items))
    with ThreadPoolExecutor(max_workers=max(1, n)) as ex:
        list(ex.map(fn, items))

# 规则集的展示名：把 gb9704 这类代号翻成人话
PROFILE_CN = {
    "gb9704": "国家标准 GB/T 9704 公文格式",
    "report": "述职/总结报告",
    "news": "新闻稿/通讯",
}

PROFILE_TIP = {
    "gb9704": "党政机关公文格式，红头文件、通知、请示都用这套",
    "report": "述职述廉、工作总结一类，页边距更宽、无页码",
    "news": "宣传稿、通讯，标题两行、正文夹黑体小标题",
}

CONF_TIERS = ((0.75, "确定"), (0.55, "可能"), (0.0, "拿不准"))

def conf_text(c: float) -> str:
    for floor, name in CONF_TIERS:
        if c >= floor:
            return name
    return "拿不准"

def profile_label(key: str) -> str:
    return PROFILE_CN.get(key, key)

def open_path(path: str) -> None:
    sysenv.open_with_default(path)

def open_folder(path: str) -> None:
    sysenv.open_folder(path)

def _fix_text(f) -> str:
    """把「现在」和「应为」拼成一列。

    窄屏上分成两列时后半截（该改成什么）会被切掉，
    而「该改成什么」恰恰是用户唯一关心的。
    两值相同时只写一次，免得出现「仿宋 → 仿宋」这种看着像没检查的行。
    """
    now = (f.actual or "").strip()
    want = (f.expected or "").strip()
    if not want:
        return now
    if not now or now == want:
        return want
    return f"{now} → {want}"

def _pages_note(shown: list | int, total: int) -> str:
    """预览页数提示。只渲了前几页时说清楚，别让人以为文件只有这么点。"""
    got = len(shown) if isinstance(shown, list) else int(shown)
    if got < total:
        return f"{total} 页（预览前 {got} 页）"
    return f"{total} 页"

def work_area() -> tuple[int, int, int, int]:
    """可用桌面区域（已扣任务栏）。取不到就退回整屏。"""
    try:
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
            w, h = rect.right - rect.left, rect.bottom - rect.top
            if w > 400 and h > 300:
                return rect.left, rect.top, w, h
    except Exception:  # noqa: BLE001
        pass
    return 0, 0, 0, 0
