# -*- coding: utf-8 -*-
"""红头（套红）生成：给一份已有正文的 docx 补上 GB/T 9704 的版头区。

之前只有「读」红头的能力（doc_check.check_header 判该有的有没有），
这里补上「写」：发文机关标志（红色小标宋居中）、发文字号（仿宋居中）、
红色分隔横线；可选再补成文日期与印章位置（版记区尾部）。

设计要点：
- 字号/字体/颜色/线宽全部来自规则集（rules/gb9704.yaml 的 header 段），
  不在代码里写死；换一份 YAML 就换一套外观。
- 输出 <原名>-套红.docx，绝不覆盖原文件。
- 幂等：已含红头（版头「…文件」/发文字号/红色横线）时只提示不重复插入，
  要强制重画得显式给 force=True。
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from . import naming

# 缺省外观：规则集没写 header 段时用这套，保证「不配也能跑」
DEFAULTS: dict = {
    "org_mark": {
        "text": "",
        "font": "方正小标宋简体",
        "size_pt": 22,
        "color": "FF0000",
        "align": "center",
        "line_pt": 36,
        "space_before_pt": 0,
        "space_after_pt": 0,
    },
    "doc_no": {
        "text": "",
        "font": "仿宋_GB2312",
        "size_pt": 16,
        "color": "000000",
        "align": "center",
        "line_pt": 28,
        "space_before_pt": 0,
        "space_after_pt": 0,
    },
    "rule": {
        "enabled": True,
        "color": "FF0000",
        "width_eighths_pt": 12,   # w:sz 单位是 1/8 磅，12 ≈ 1.5 磅
        "space_before_pt": 6,
        "space_after_pt": 12,
    },
    "tail": {
        "enabled": True,
        "issuer_font": "仿宋_GB2312",
        "date_font": "仿宋_GB2312",
        "date_size_pt": 16,
        "seal_text": "（印）",
        "seal_color": "808080",
        "seal_size_pt": 12,
    },
}

RE_DOC_NO = re.compile(r"〔\s*\d{4}\s*〕\s*\d+\s*号")
# 整段就是成文日期，用于「文末已有落款就不重复追加」。
# 允许只写到年月：述职报告、总结一类常写「2026年10月」，也算已有落款。
RE_DATE_EXACT = re.compile(
    r"^((19|20)\d{2}年\d{1,2}月(\d{1,2}日)?"
    r"|[〇零○一二三四五六七八九十]{4}年[一二三四五六七八九十]{1,2}月"
    r"([一二三四五六七八九十]{1,3}日)?)$")


def _cfg(rules: dict | None) -> dict:
    """把规则集的 header 段与缺省值逐键合并（缺哪个补哪个，不整段替换）。"""
    got = ((rules or {}).get("header") or {})
    out: dict = {}
    for sec, defaults in DEFAULTS.items():
        merged = dict(defaults)
        part = got.get(sec)
        if isinstance(part, dict):
            merged.update({k: v for k, v in part.items() if v is not None})
        out[sec] = merged
    return out


def _today() -> str:
    d = date.today()
    return f"{d.year}年{d.month}月{d.day}日"


def _align(name: str):
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    return {"center": WD_ALIGN_PARAGRAPH.CENTER,
            "right": WD_ALIGN_PARAGRAPH.RIGHT,
            "left": WD_ALIGN_PARAGRAPH.LEFT}.get(
                str(name or "").lower(), WD_ALIGN_PARAGRAPH.JUSTIFY)


def _set_run(run, font: str, size: float, color: str | None = None) -> None:
    """设字体/字号/颜色。中文必须写 w:eastAsia，否则 Word 用默认宋体。"""
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    run.font.name = font
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor.from_string(str(color).lstrip("#").upper())
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    for attr in ("w:eastAsia", "w:ascii", "w:hAnsi"):
        rfonts.set(qn(attr), font)


def _para(doc, text: str, *, font: str, size: float, color: str | None = None,
          align: str = "center", line_pt: float = 28,
          before: float = 0, after: float = 0):
    """加一个排在文末的段落（稍后由调用方挪到开头）。"""
    from docx.shared import Pt

    p = doc.add_paragraph()
    p.alignment = _align(align)
    pf = p.paragraph_format
    pf.line_spacing = Pt(line_pt) if line_pt else None
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.first_line_indent = Pt(0)
    if text:
        _set_run(p.add_run(text), font, size, color)
    return p


def _red_line(doc, color: str, width_eighths_pt: int,
              before: float, after: float):
    """红色分隔横线：用段落底边框实现，横跨版心，导出的 Word/PDF 都是矢量线。"""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt

    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = Pt(1)
    pf.first_line_indent = Pt(0)
    # 段落本身要有个极小的 run，否则某些 Word 版本不画边框
    run = p.add_run("")
    run.font.size = Pt(1)
    ppr = p._p.get_or_add_pPr()
    pbdr = ppr.find(qn("w:pBdr"))
    if pbdr is None:
        pbdr = OxmlElement("w:pBdr")
        ppr.append(pbdr)
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(int(width_eighths_pt)))
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), str(color).lstrip("#").upper())
    pbdr.append(bottom)
    return p


def _move_to_top(doc, elements: list) -> None:
    """把刚 append 到文末的段落按顺序挪到 body 开头（sectPr 之前）。"""
    body = doc.element.body
    for i, el in enumerate(elements):
        body.remove(el)
        body.insert(i, el)


def _has_red_run(par, color: str) -> bool:
    """段落里有没有指定颜色的文字（默认红头色，可随规则集变）。"""
    want = str(color).lstrip("#").upper()
    for r in par.runs:
        try:
            c = r.font.color
            if c is not None and c.rgb is not None and str(c.rgb).upper() == want:
                return True
        except (AttributeError, ValueError):
            continue
    return False


def _has_red_border(par, color: str) -> bool:
    """段落底部有没有指定颜色的边框（红头分隔线）。"""
    from docx.oxml.ns import qn

    want = str(color).lstrip("#").upper()
    ppr = par._p.find(qn("w:pPr"))
    if ppr is None:
        return False
    pbdr = ppr.find(qn("w:pBdr"))
    if pbdr is None:
        return False
    for edge in pbdr:
        got = str(edge.get(qn("w:color")) or "").upper()
        if got == want:
            return True
    return False


def detect(doc, cfg: dict | None = None) -> str:
    """判断文档是否已经有红头。返回命中的依据（空串表示没有）。

    判据取「一眼能看见的特征」：版头「…文件」、发文字号、红色横线、红字。
    颜色不是写死的 FF0000，而是取规则集里的实际颜色——否则用户按
    单位习惯改成深红（C00000）后，第二次运行就认不出自己画的版头，
    会静默插出两套。cfg 缺省时退回 FF0000。
    """
    cfg = cfg or {}
    org_color = ((cfg.get("org_mark") or {}).get("color")) or "FF0000"
    rule_color = ((cfg.get("rule") or {}).get("color")) or "FF0000"
    colors = {str(org_color).lstrip("#").upper(),
              str(rule_color).lstrip("#").upper()}

    paras = list(doc.paragraphs)[:10]
    for p in paras:
        t = (p.text or "").strip()
        if t.endswith("文件") and len(t) <= 30:
            return f"已有版头「{t}」"
        if RE_DOC_NO.search(t):
            return f"已有发文字号「{t}」"
        if any(_has_red_border(p, c) for c in colors):
            return "已有红色分隔线"
        if any(_has_red_run(p, c) for c in colors):
            return "已有红色文字"
    return ""



def has_tail_date(doc) -> bool:
    """文末是否已经有成文日期（有就不重复追加）。

    要求「整段就是日期」，不是正文里提到日期就算——否则
    「检查时间为2026年12月1日至12月20日」这种正文会被误判。
    只写到年月（如述职报告结尾的「2026年10月」）也算已有落款。
    """
    for p in reversed(list(doc.paragraphs)[-6:]):
        t = re.sub(r"\s+", "", (p.text or ""))
        if t and RE_DATE_EXACT.match(t):
            return True
    return False


def has_tail_issuer(doc, issuer: str) -> bool:
    """文末是否已经署了同一个单位（有就不重复加）。"""
    if not issuer:
        return False
    want = re.sub(r"\s+", "", issuer)
    for p in reversed(list(doc.paragraphs)[-6:]):
        if re.sub(r"\s+", "", (p.text or "")) == want:
            return True
    return False


def apply(src: str | Path, out: str | Path | None = None, rules: dict | None = None,
          *, org: str | None = None, doc_no: str | None = None,
          issuer: str | None = None, day: str | None = None,
          line: bool | None = None, tail: bool | None = None,
          force: bool = False, org_size: float | None = None) -> dict:
    """给 src 套红，另存 out（缺省 <原名>-套红.docx）。

    返回 dict：
      path     实际产物路径（跳过时为 None）
      skipped  是否因为「已有红头」而跳过
      reason   跳过/失败原因
      elements 实际生成的元素名列表
    """
    from docx import Document

    src = Path(src)
    if not src.exists():
        return {"path": None, "skipped": False,
                "reason": f"找不到文件：{src}", "elements": []}

    cfg = _cfg(rules)
    try:
        doc = Document(str(src))
    except Exception as exc:  # noqa: BLE001
        return {"path": None, "skipped": False,
                "reason": f"这个文件打不开（{type(exc).__name__}），可能已损坏：{src.name}",
                "elements": []}

    if not force:
        hit = detect(doc, cfg)
        if hit:
            return {"path": None, "skipped": True,
                    "reason": f"{hit}，跳过（要重画用 --force）", "elements": []}

    # 目标路径先定下来：指回原稿就直接拒绝，别等改完才发现不能写
    target = Path(out) if out else src.with_name(f"{src.stem}-套红.docx")
    if target.resolve() == src.resolve():
        return {"path": None, "skipped": False,
                "reason": "输出路径与原文件相同，会覆盖原稿，已拒绝", "elements": []}

    if not any((p.text or "").strip() for p in doc.paragraphs):
        return {"path": None, "skipped": False,
                "reason": "这份稿子是空的（没有任何文字），没什么可套红的", "elements": []}

    # ── 版头区 ──
    mark = (org if org is not None else cfg["org_mark"].get("text") or "").strip()
    no = (doc_no if doc_no is not None else cfg["doc_no"].get("text") or "").strip()
    if not mark and not no:
        return {"path": None, "skipped": False,
                "reason": "没给发文机关标志也没给发文字号，红头没有内容可写（用 --org / --doc-no）",
                "elements": []}

    top = []
    elements = []
    if mark:
        oc = cfg["org_mark"]
        top.append(_para(doc, mark,
                         font=oc["font"],
                         size=float(org_size if org_size else oc["size_pt"]),
                         color=oc["color"], align=oc["align"],
                         line_pt=oc["line_pt"],
                         before=oc.get("space_before_pt", 0),
                         after=oc.get("space_after_pt", 0)))
        elements.append("发文机关标志")
    if no:
        dc = cfg["doc_no"]
        top.append(_para(doc, no, font=dc["font"], size=dc["size_pt"],
                         color=dc["color"], align=dc["align"],
                         line_pt=dc["line_pt"],
                         before=dc.get("space_before_pt", 0),
                         after=dc.get("space_after_pt", 0)))
        elements.append("发文字号")

    want_line = cfg["rule"].get("enabled", True) if line is None else line
    if want_line:
        rc = cfg["rule"]
        top.append(_red_line(doc, rc["color"], rc["width_eighths_pt"],
                             rc.get("space_before_pt", 6),
                             rc.get("space_after_pt", 12)))
        elements.append("红色分隔线")

    _move_to_top(doc, [p._element for p in top])

    # ── 尾部：成文日期 + 印章位置 ──
    # 文末已经有落款日期（哪怕是「2026年10月」这种只到年月的）就认为
    # 这篇稿子自己带落款，不再画第二套，免得出现两个单位两行日期。
    want_tail = cfg["tail"].get("enabled", True) if tail is None else tail
    if want_tail and has_tail_date(doc):
        want_tail = False
        tail_skipped = "文末已有落款日期，未重复添加"
    else:
        tail_skipped = ""
    if want_tail:
        tc = cfg["tail"]
        issuer_txt = (issuer or "").strip()
        if issuer_txt and not has_tail_issuer(doc, issuer_txt):
            _para(doc, issuer_txt, font=tc["issuer_font"], size=tc["date_size_pt"],
                  align="right", line_pt=28)
            elements.append("落款单位")
        if tc.get("seal_text"):
            _para(doc, str(tc["seal_text"]), font=tc["date_font"],
                  size=tc["seal_size_pt"], color=tc.get("seal_color"),
                  align="right", line_pt=20)
            elements.append("印章位置")
        _para(doc, (day or "").strip() or _today(), font=tc["date_font"],
              size=tc["date_size_pt"], align="right", line_pt=28)
        elements.append("成文日期")

    # ── 落盘：绝不覆盖原文件（目标路径上面已经核过）──
    target = Path(naming.unique(target))
    target.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(target))
    return {"path": target, "skipped": False, "reason": "",
            "elements": elements, "tail_skipped": tail_skipped}
