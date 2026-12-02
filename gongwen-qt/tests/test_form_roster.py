# -*- coding: utf-8 -*-
"""#30「签到表 / 材料交接单 从已保存名单选人」的守护测试。

跑法：cd gongwen-qt && QT_QPA_PLATFORM=offscreen python3 -m pytest tests/test_form_roster.py -q
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.dirname(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ui import roster_picker
from ui.roster_picker import (DOC_HEADS, RosterPickerDialog, doc_row, map_entry,
                              preview_text, split_entry)


def _app():
    return QApplication.instance() or QApplication([])


ENTRIES = ["张三、党政办、主任", "李四、财政所、所长", "财政所", "王五、农业办"]


# ---------------------------------------------------------------- 拆分与映射
def test_split_entry_by_dunhao_comma_tab():
    assert split_entry("张三、党政办、主任") == ["张三", "党政办", "主任"]
    assert split_entry("会议记录本，2 份") == ["会议记录本", "2 份"]
    assert split_entry("  A , B\tC ") == ["A", "B", "C"]
    assert split_entry("   ") == []


def test_map_sign_three_parts():
    assert map_entry("sign", "张三、党政办、主任") == {
        "姓名": "张三", "单位": "党政办", "职务": "主任"}


def test_map_sign_no_separator_is_unit():
    """没有分隔符：签到表整条算「单位」，姓名留空（卡面规则）。"""
    m = map_entry("sign", "财政所")
    assert m["姓名"] == "" and m["单位"] == "财政所" and m["职务"] == ""


def test_map_sign_two_parts():
    m = map_entry("sign", "王五、农业办")
    assert (m["姓名"], m["单位"], m["职务"]) == ("王五", "农业办", "")


def test_map_hand_parts_and_single():
    assert map_entry("hand", "会议记录本、2 份、党政办") == {
        "材料名称": "会议记录本", "份数": "2 份", "备注": "党政办"}
    m = map_entry("hand", "打印纸")
    assert m["材料名称"] == "打印纸" and m["份数"] == "" and m["备注"] == ""


def test_doc_row_is_merged_column_text():
    """formdoc 只填合并列，所以回填文本是「姓名 / 单位 / 职务」一条。"""
    assert doc_row("sign", "张三、党政办、主任") == "张三 / 党政办 / 主任"
    assert doc_row("sign", "财政所") == "财政所"          # 姓名空，不留前导分隔符
    assert doc_row("hand", "会议记录本、2 份") == "会议记录本 / 2 份"


def test_preview_matches_formdoc_columns():
    """预览列与 formdoc 产物一致：第二列是合并列，不再假分三栏。"""
    text = preview_text("sign", ["张三、党政办、主任", "财政所"])
    head, row1, row2 = text.splitlines()
    assert "姓名 / 单位" in head and "职务" in head and "签名" in head
    assert "张三 / 党政办 / 主任" in row1
    assert "财政所" in row2 and "1  财政所" not in row2
    assert DOC_HEADS["sign"] == ("序号", "姓名 / 单位", "职务", "签名", "备注")

    text2 = preview_text("hand", ["会议记录本、2 份"])
    assert "材料名称" in text2.splitlines()[0]
    assert "会议记录本 / 2 份" in text2


# ---------------------------------------------------------------- 弹窗
def test_dialog_lists_and_counts_all_by_default():
    _app()
    dlg = RosterPickerDialog(None, ENTRIES, kind="sign", source_label="当前名单")
    assert dlg.list.count() == 4
    assert dlg.selected_count() == 4
    assert dlg.count.text() == "已选 4 / 共 4"
    assert dlg.btn_ok.isEnabled()


def test_dialog_filter_hides_but_keeps_selection():
    _app()
    dlg = RosterPickerDialog(None, ENTRIES, kind="sign")
    assert dlg.set_filter("财政") == 2          # 「李四、财政所、所长」和「财政所」
    assert dlg.filtered_entries() == ["李四、财政所、所长", "财政所"]
    assert dlg.selected_count() == 4           # 过滤只影响显示
    assert dlg.set_filter("没有这个") == 0
    assert dlg.set_filter("") == 4


def test_dialog_check_all_and_none():
    _app()
    dlg = RosterPickerDialog(None, ENTRIES, kind="hand")
    dlg.check_all(False)
    assert dlg.selected_count() == 0
    assert dlg.count.text() == "已选 0 / 共 4"
    assert not dlg.btn_ok.isEnabled()
    dlg.check_all(True)
    assert dlg.selected_entries() == ENTRIES
    assert dlg.btn_ok.isEnabled()


def test_dialog_all_applies_to_visible_only():
    _app()
    dlg = RosterPickerDialog(None, ENTRIES, kind="sign")
    dlg.set_filter("财政")
    dlg.check_all(False)
    assert dlg.selected_count() == 2           # 只取消可见的两条
    dlg.set_filter("")
    assert dlg.selected_count() == 2


def test_dialog_empty_selection_is_not_accepted():
    _app()
    dlg = RosterPickerDialog(None, ENTRIES, kind="sign")
    dlg.check_all(False)
    dlg.accept()
    assert dlg.result() != RosterPickerDialog.Accepted


def test_dialog_tooltip_describes_mapping():
    _app()
    dlg = RosterPickerDialog(None, ENTRIES, kind="sign")
    assert "姓名：张三" in dlg.list.item(0).toolTip()
    assert "单位：财政所" in dlg.list.item(2).toolTip()


# ---------------------------------------------------------------- FormPage 接线
def _page():
    from pages.tools_pages import FormPage
    _app()
    return FormPage(None)


def test_formpage_render_uses_merged_preview():
    page = _page()
    page.names.setPlainText("张三、党政办、主任\n财政所")
    page._render()
    assert "姓名 / 单位" in page.preview.toPlainText()
    assert "张三 / 党政办 / 主任" in page.preview.toPlainText()


def test_formpage_apply_roster_respects_overwrite_confirm(monkeypatch):
    import pages.tools_pages as tp
    page = _page()
    page.names.setPlainText("原来的名单")
    monkeypatch.setattr(tp, "confirm", lambda *a, **k: False)
    assert page.apply_roster(["张三、党政办、主任"]) is False
    assert page.names.toPlainText() == "原来的名单"

    monkeypatch.setattr(tp, "confirm", lambda *a, **k: True)
    assert page.apply_roster(["张三、党政办、主任", "财政所"]) is True
    assert page.names.toPlainText().splitlines() == ["张三、党政办、主任", "财政所"]
    assert "张三 / 党政办 / 主任" in page.preview.toPlainText()


def test_formpage_apply_empty_keeps_original():
    page = _page()
    page.names.setPlainText("原来的名单")
    assert page.apply_roster([]) is False
    assert page.names.toPlainText() == "原来的名单"


def test_formpage_empty_source_hint(monkeypatch):
    """名单为空时提示去「材料上交」页保存，而不是弹一个空框。"""
    import pages.tools_pages as tp
    from gwtyper.core import villages
    page = _page()
    monkeypatch.setattr(villages, "load_names", lambda: [])
    page.source.setCurrentIndex(1)          # 当前名单
    called = {"open": False}
    monkeypatch.setattr(roster_picker, "RosterPickerDialog",
                        lambda *a, **k: called.__setitem__("open", True))
    page.pick_roster()
    assert called["open"] is False
    assert "先去「材料上交」页" in page.status.text()


def test_formpage_refresh_sources_lists_presets(monkeypatch):
    import pages.tools_pages as tp
    from gwtyper.core import villages
    page = _page()
    monkeypatch.setattr(villages, "list_presets", lambda: ["全体职工", "两委班子"])
    page.refresh_sources()
    assert page.source.count() == 4
    assert page.source.itemText(0) == "手动输入"
    assert page.source.itemData(0) is None
    assert page.source.itemData(1) == "current"
    assert page.source.itemData(2) == ("preset", "全体职工")
    assert page.source.itemData(3) == ("preset", "两委班子")


def test_formpage_offscreen_smoke():
    """离屏冒烟：建页、填名单、切两种表、抓一张图不崩。"""
    page = _page()
    page.resize(1100, 720)
    page.names.setPlainText("张三、党政办、主任\n李四、财政所、所长")
    page._render()
    pix = page.grab()
    assert not pix.isNull() and pix.width() > 200
    page.kind.setCurrentIndex(1)            # 切到材料交接单
    page.names.setPlainText("会议记录本、2 份、党政办")
    page._render()
    assert "会议记录本 / 2 份 / 党政办" in page.preview.toPlainText()
    page.deleteLater()
