# -*- coding: utf-8 -*-
"""B 批（Task#7）新增回归：模板自洽、红头要素、黑体标题、PDF 字体失败即报错。"""
from __future__ import annotations

from pathlib import Path

import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

from gwtyper.core import check, classify, doc_check, parse_docx, pdfwrite, rules as rulesmod, templates


def _rules():
    return rulesmod.load("gb9704")


def _find(fs, field):
    return [f for f in fs if f.field == field]


def test_heiti_big_title_is_title_not_h1(tmp_path):
    """黑体、二号、居中、短句：以前累计 8 分被判一级标题（P1-4）。"""
    p = tmp_path / "t.docx"
    d = Document()
    para = d.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = para.add_run("关于做好当前工作的通知")
    run.font.size = Pt(22)
    run.font.name = "黑体"
    from docx.oxml.ns import qn
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "黑体")
    d.save(str(p))

    doc = parse_docx.parse(str(p))
    classify.classify(doc.paras, 0.45)
    assert doc.paras[0].role.value == "title"


def test_template_notice_passes_check(tmp_path):
    """模板生成的通知（含红头三件套）自检必须 0 必改（P0-4）。"""
    out = templates.build("notice", str(tmp_path / "n.docx"), {
        "org_mark": "××市人民政府文件", "doc_no": "×政发〔2026〕5号",
        "signer": "张×", "title": "关于开展安全生产检查的通知",
        "to": "各镇人民政府",
        "body": "为切实做好安全生产工作，经研究决定开展一次全面检查。\n"
                "请各单位于12月10日前完成自查并报送情况。",
        "issuer": "××市人民政府办公室", "day": "2026年12月1日",
    })
    doc = parse_docx.parse(str(out))
    classify.classify(doc.paras, 0.45)
    fs = check.check(doc, _rules()) + check.check_features(doc, _rules())
    errors = [f for f in fs if f.level == "error"]
    assert errors == [], [f.as_row() for f in errors]


def test_template_has_page_number_field(tmp_path):
    """模板要带 PAGE 域，不能是无页码（P0-4）。"""
    out = templates.build("notice", str(tmp_path / "n2.docx"), {
        "title": "关于××的通知", "to": "各科室", "body": "正文内容不少于十个字用于测试。",
        "issuer": "××办公室", "day": "2026年12月1日",
    })
    doc = parse_docx.parse(str(out))
    classify.classify(doc.paras, 0.45)
    feats = check.check_features(doc, _rules())
    assert not _find(feats, "页码"), [f.as_row() for f in feats]


def test_header_check_flags_missing_doc_no(tmp_path):
    """出现版头就该要求发文字号/签发人（P0-7）。"""
    p = tmp_path / "h.docx"
    d = Document()
    for t in ["××局文件", "关于××工作的通知", "各科室：", "这里是正文内容，长度要超过十个字。",
              "××局", "2026年12月1日"]:
        d.add_paragraph(t)
    d.save(str(p))
    doc = parse_docx.parse(str(p))
    classify.classify(doc.paras, 0.45)
    fs = doc_check.check_header(doc, _rules())
    fields = {f.field for f in fs}
    assert "发文字号" in fields
    assert "签发人" in fields


def test_header_check_off_when_rule_disabled():
    rules = {"features": {"header_rule": False}}
    doc = type("D", (), {"paras": []})()
    assert doc_check.check_header(doc, rules) == []


def test_register_font_failure_raises():
    """字体注册失败必须抛 PureError，不许静默生成空白 PDF（P1-1）。"""
    class BadPage:
        def insert_font(self, **kw):
            raise RuntimeError("boom")

    with pytest.raises(pdfwrite.PureError):
        pdfwrite._register(BadPage(), "C:/not/exist.ttf")


def test_docx_to_pdf_aborts_when_font_register_fails(tmp_path, monkeypatch):
    src = tmp_path / "a.docx"
    d = Document()
    d.add_paragraph("这是一段用于测试的中文内容，长度足够。")
    d.save(str(src))

    def boom(page, sub):
        raise pdfwrite.PureError("字体注册失败：测试")

    monkeypatch.setattr(pdfwrite, "_register", boom)
    with pytest.raises(pdfwrite.PureError):
        pdfwrite.docx_to_pdf(str(src), str(tmp_path / "a.pdf"), None)
