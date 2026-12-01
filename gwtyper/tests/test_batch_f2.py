# -*- coding: utf-8 -*-
"""app.py 拆分后的对外契约：导入、MRO、方法归属、行数上限。

不需要真实屏幕，只做导入与反射检查。
"""
from __future__ import annotations

from pathlib import Path

import pytest

import gwtyper.app as app_mod
from gwtyper.ui.app_dialogs import DialogMixin
from gwtyper.ui.app_export import ExportMixin
from gwtyper.ui.app_layout import LayoutMixin

ROOT = Path(__file__).resolve().parents[2]

# 拆分前 app.py 对外提供的名字；main.py / 测试 / gongwen-qt 都在用
PUBLIC_NAMES = [
    "APP_NAME", "APP_VER", "ROLE_CHOICES", "PROFILE_CN", "PROFILE_TIP", "CONF_TIERS",
    "PrefsRestoreError", "_HAS_DND", "PREFS_MAX_FILE_BYTES", "PREFS_MAX_TOTAL_BYTES",
    "PREFS_MAX_RATIO", "PREFS_MAX_ENTRIES",
    "_prefs_entry_size", "scan_prefs_zip", "_backup_prefs_file", "restore_prefs_zip",
    "_center_dialog", "_parallel", "conf_text", "profile_label", "open_path",
    "open_folder", "_fix_text", "_pages_note", "work_area",
]


def test_public_names_still_importable():
    missing = [n for n in PUBLIC_NAMES if not hasattr(app_mod, n)]
    assert not missing, f"拆分后丢了这些对外名字：{missing}"


def test_app_inherits_three_mixins():
    mro = [c.__name__ for c in app_mod.App.__mro__]
    for name in ("LayoutMixin", "DialogMixin", "ExportMixin"):
        assert name in mro, f"{name} 不在 App 的 MRO 里：{mro}"


@pytest.mark.parametrize("cls,methods", [
    (LayoutMixin, ["_build", "_build_files", "_build_roles", "_build_findings",
                   "_build_preview", "_sync_body_scrollbars", "_setup_dnd"]),
    (DialogMixin, ["_ask_format", "_ask_batch_format", "_ask_pipeline", "_role_dialog"]),
    (ExportMixin, ["export_report", "export_findings_csv", "export_pdf", "show_diff"]),
])
def test_mixin_owns_its_methods(cls, methods):
    for m in methods:
        assert m in cls.__dict__, f"{m} 没在 {cls.__name__} 里定义"


def test_app_no_longer_defines_moved_methods():
    moved = ["_build", "_build_files", "_ask_format", "_ask_batch_format",
             "_ask_pipeline", "export_report", "export_findings_csv", "show_diff"]
    still_there = [m for m in moved if m in app_mod.App.__dict__]
    assert not still_there, f"这些方法应已搬到 mixin，但 App 里还有：{still_there}"


def test_app_py_under_1200_lines():
    n = len((ROOT / "gwtyper" / "app.py").read_text(encoding="utf-8").splitlines())
    assert n <= 1200, f"gwtyper/app.py 还有 {n} 行（目标 ≤1200）"
