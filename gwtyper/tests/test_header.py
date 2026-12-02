# -*- coding: utf-8 -*-
"""任务 #31：公文红头自动套红（`python -m gwtyper header`）。

覆盖四类行为：
- 生成：五件套都落在文档里，红色与字号能在解包 XML 里验到；
- 规则集：字号/颜色/线宽来自 rules/<名>.yaml 的 header 段，不是写死的；
- 幂等：已有红头默认跳过，--force 才重画；
- 出错：空稿、不给内容、文件不存在、文件打不开，都返回可读原因而非崩溃。
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import pytest
from docx import Document

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gwtyper.core import cli, header, rules as rulesmod   # noqa: E402

RED = "FF0000"


def _body_docx(path: Path, extra: str | None = None) -> Path:
    """造一份只有正文、没有红头的稿子。"""
    doc = Document()
    doc.add_paragraph("关于开展冬季安全生产大检查的通知")
    doc.add_paragraph("各镇人民政府、街道办事处：")
    doc.add_paragraph("为切实做好冬季安全生产工作，现将有关事项通知如下。")
    doc.add_paragraph("一、检查时间")
    doc.add_paragraph("2026年12月1日至12月20日。")
    if extra:
        doc.add_paragraph(extra)
    doc.save(str(path))
    return path


def _xml(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        return z.read("word/document.xml").decode("utf-8")


def _texts(path: Path) -> list[str]:
    return [p.text for p in Document(str(path)).paragraphs]


# ------------------------------------------------------------------ 生成
def test_generate_writes_all_elements(tmp_path):
    """给 org/doc-no/issuer/date，五件套都要出现，且红头在正文之前。"""
    src = _body_docx(tmp_path / "稿.docx")
    st = header.apply(src, rules=rulesmod.load("gb9704"),
                      org="××市人民政府文件", doc_no="×政发〔2026〕5号",
                      issuer="××市人民政府办公室", day="2026年12月1日")

    assert st["skipped"] is False
    out = Path(st["path"])
    assert out.exists() and out.name == "稿-套红.docx"
    assert set(st["elements"]) == {"发文机关标志", "发文字号", "红色分隔线",
                                   "落款单位", "印章位置", "成文日期"}

    texts = _texts(out)
    assert texts[0] == "××市人民政府文件"
    assert texts[1] == "×政发〔2026〕5号"
    assert "关于开展冬季安全生产大检查的通知" in texts
    assert "××市人民政府办公室" in texts
    assert "2026年12月1日" in texts

    xml = _xml(out)
    assert RED in xml                      # 红色确实落进 XML
    assert "方正小标宋简体" in xml          # 机关标志用规则集字体
    assert "w:pBdr" in xml                 # 分隔线是段落底边框


def test_keeps_source_untouched(tmp_path):
    """源稿一个字都不能动（另存副本，不做原地改）。"""
    src = _body_docx(tmp_path / "稿.docx")
    before = src.read_bytes()
    header.apply(src, rules=rulesmod.load("gb9704"), org="××局文件")
    assert src.read_bytes() == before
    assert _texts(src)[0] == "关于开展冬季安全生产大检查的通知"


def test_refuses_to_write_over_source(tmp_path):
    """-o 指回源文件时必须拒绝，不给覆盖原稿的机会。"""
    src = _body_docx(tmp_path / "稿.docx")
    before = src.read_bytes()
    st = header.apply(src, out=src, rules=rulesmod.load("gb9704"),
                      org="××局文件")
    assert st["path"] is None
    assert "相同" in st["reason"]
    assert src.read_bytes() == before      # 原稿一动没动


# ---------------------------------------------------------------- 规则集
def test_profile_drives_size_color_and_line(tmp_path):
    """换规则文件：字号、颜色、线宽都要跟着变（证明没写死）。"""
    prof = rulesmod.load("gb9704")
    prof = {k: (dict(v) if isinstance(v, dict) else v) for k, v in prof.items()}
    prof["header"] = {k: dict(v) for k, v in prof["header"].items()}
    prof["header"]["org_mark"]["size_pt"] = 30
    prof["header"]["org_mark"]["color"] = "C00000"
    prof["header"]["rule"]["color"] = "C00000"
    prof["header"]["rule"]["width_eighths_pt"] = 24

    src = _body_docx(tmp_path / "稿.docx")
    st = header.apply(src, rules=prof, org="××局文件", doc_no="×政发〔2026〕9号",
                      tail=False)
    xml = _xml(Path(st["path"]))
    assert "C00000" in xml and RED not in xml
    assert 'w:sz w:val="24"' in xml or 'w:sz="24"' in xml
    first = Document(st["path"]).paragraphs[0]
    assert first.runs[0].font.size.pt == 30.0
    assert str(first.runs[0].font.color.rgb) == "C00000"


def test_skip_is_color_aware_under_custom_profile(tmp_path):
    """自定义颜色（C00000）下也要认出自己的版头，第二次不能重复插。

    回归用例：detect() 曾把颜色写死成 FF0000，用户按单位习惯改用深红后，
    第二次运行认不出自己画的版头，会静默插出两套红头。
    """
    prof = rulesmod.load("gb9704")
    prof = {k: (dict(v) if isinstance(v, dict) else v) for k, v in prof.items()}
    prof["header"] = {k: dict(v) for k, v in prof["header"].items()}
    prof["header"]["org_mark"]["color"] = "C00000"
    prof["header"]["rule"]["color"] = "C00000"

    src = _body_docx(tmp_path / "稿.docx")
    first = header.apply(src, rules=prof, org="××市人民政府")
    assert first["skipped"] is False and first["path"]
    n_first = len(_texts(Path(first["path"])))
    assert _texts(Path(first["path"])).count("××市人民政府") == 1

    again = header.apply(Path(first["path"]), rules=prof, org="××市人民政府")
    assert again["skipped"] is True
    assert again["path"] is None
    assert "跳过" in again["reason"] and "--force" in again["reason"]
    # 产物没有被改写：段落数与机关标志次数都不变
    assert len(_texts(Path(first["path"]))) == n_first
    assert _texts(Path(first["path"])).count("××市人民政府") == 1
    # 也没有多出「第二次」产物
    assert sorted(p.name for p in tmp_path.glob("稿-套红*.docx")) == ["稿-套红.docx"]


def test_line_can_be_switched_off(tmp_path):
    """规则集关掉分隔线，文档里就不该有 w:pBdr。"""
    prof = rulesmod.load("gb9704")
    prof = {k: (dict(v) if isinstance(v, dict) else v) for k, v in prof.items()}
    prof["header"] = {k: dict(v) for k, v in prof["header"].items()}
    prof["header"]["rule"]["enabled"] = False

    src = _body_docx(tmp_path / "稿.docx")
    st = header.apply(src, rules=prof, org="××局文件")
    assert "w:pBdr" not in _xml(Path(st["path"]))
    assert "红色分隔线" not in st["elements"]


# ------------------------------------------------------------------ 幂等
def test_skip_when_header_already_present(tmp_path):
    """已经有红头：默认跳过、不产生新文件。"""
    src = _body_docx(tmp_path / "稿.docx")
    rules = rulesmod.load("gb9704")
    first = header.apply(src, rules=rules, org="××市人民政府文件")
    assert first["skipped"] is False

    again = header.apply(Path(first["path"]), rules=rules, org="××市人民政府文件")
    assert again["skipped"] is True
    assert "跳过" in again["reason"] and "--force" in again["reason"]


def test_existing_tail_is_not_duplicated(tmp_path):
    """文末已经署了自己名字和日期（哪怕只到年月），不再画第二套落款。"""
    src = tmp_path / "述职.docx"
    doc = Document()
    doc.add_paragraph("述职述廉报告")
    doc.add_paragraph("正文若干。")
    doc.add_paragraph("张×")
    doc.add_paragraph("2026年10月")
    doc.save(str(src))

    st = header.apply(src, rules=rulesmod.load("gb9704"), org="××市××局文件",
                      issuer="××市××局办公室", day="2026年12月2日")
    texts = _texts(Path(st["path"]))
    assert texts.count("张×") == 1
    assert "2026年10月" in texts
    assert "××市××局办公室" not in texts          # 没有重复落款单位
    assert "2026年12月2日" not in texts            # 没有重复成文日期
    assert "落款日期" in st.get("tail_skipped", "")
    assert st["elements"] == ["发文机关标志", "红色分隔线"]


def test_body_date_sentence_is_not_taken_as_tail(tmp_path):
    """正文里提到日期不算已有落款，该补的成文日期还要补。"""
    src = _body_docx(tmp_path / "通知.docx")   # 正文含「2026年12月1日至12月20日」
    st = header.apply(src, rules=rulesmod.load("gb9704"), org="××局文件",
                      day="2026年12月2日")
    texts = _texts(Path(st["path"]))
    assert texts.count("2026年12月2日") == 1
    assert "成文日期" in st["elements"]
    assert not st.get("tail_skipped")


def test_force_redraws_into_numbered_copy(tmp_path):
    """--force 重画，并且仍走 naming.unique，不覆盖前一份。"""
    src = _body_docx(tmp_path / "稿.docx")
    rules = rulesmod.load("gb9704")
    first = header.apply(src, rules=rules, org="××市人民政府文件")
    forced = header.apply(Path(first["path"]), rules=rules,
                          org="××市人民政府文件", force=True)
    assert forced["skipped"] is False
    assert Path(forced["path"]).exists()
    assert Path(forced["path"]) != Path(first["path"])


# ------------------------------------------------------------------ 出错
def test_empty_doc_is_reported_not_crash(tmp_path):
    src = tmp_path / "空.docx"
    Document().save(str(src))
    st = header.apply(src, rules=rulesmod.load("gb9704"), org="××局文件")
    assert st["path"] is None
    assert "空" in st["reason"]


def test_no_content_is_reported(tmp_path):
    """既没 org 也没 doc_no：不写空红头，返回原因。"""
    src = _body_docx(tmp_path / "稿.docx")
    st = header.apply(src, rules=rulesmod.load("gb9704"))
    assert st["path"] is None
    assert "--org" in st["reason"] and "--doc-no" in st["reason"]


def test_missing_and_broken_file(tmp_path):
    miss = tmp_path / "没有.docx"
    st = header.apply(miss, rules=rulesmod.load("gb9704"), org="××局文件")
    assert st["path"] is None and "找不到文件" in st["reason"]

    bad = tmp_path / "坏.docx"
    bad.write_text("not a docx", encoding="utf-8")
    st = header.apply(bad, rules=rulesmod.load("gb9704"), org="××局文件")
    assert st["path"] is None and "打不开" in st["reason"]


# ------------------------------------------------------------------ CLI
def test_cli_exit_codes(tmp_path, capsys):
    """CLI 退出码：成功 0、跳过 0、可读错误 1、规则集/崩溃 2。"""
    src = _body_docx(tmp_path / "稿.docx")
    rc = cli.main(["header", str(src), "-p", "gb9704", "--org", "××市人民政府文件"])
    assert rc == 0
    assert "已套红" in capsys.readouterr().out

    rc = cli.main(["header", str(src), "-p", "gb9704"])
    assert rc == 1

    rc = cli.main(["header", str(src), "-p", "没有这个规则集"])
    assert rc == 2


def test_cli_no_tail_and_no_line(tmp_path, capsys):
    """--no-tail / --no-line 落到产物上。"""
    src = _body_docx(tmp_path / "稿.docx")
    out = tmp_path / "只版头.docx"
    rc = cli.main(["header", str(src), "-p", "gb9704", "-o", str(out),
                   "--org", "××局文件", "--no-line", "--no-tail"])
    assert rc == 0
    xml = _xml(out)
    assert "w:pBdr" not in xml
    texts = _texts(out)
    assert "××局文件" in texts
    assert "（印）" not in "".join(texts)
