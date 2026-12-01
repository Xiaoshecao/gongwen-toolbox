# -*- coding: utf-8 -*-
"""体检（check）与公文要素检查：把「必改数」钉成回归基线。

- 三份黄金样本的必改数固定为 0 / 0 / 4。
  第 3 份是「有毛病的原件」，这 4 处是已知问题，排完版后应归零
  （归零在 test_apply_roundtrip.py 里验证）。
- 要素检查要能命中「缺主送机关」这类结构缺失。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gwtyper.tests.conftest import (  # noqa: E402
    SAMPLES, SAMPLE_IDS, parse_and_classify, sample_path,
)

from gwtyper.core import rules as rulesmod          # noqa: E402
from gwtyper.core.check import check                # noqa: E402
from gwtyper.core.doc_check import check_elements   # noqa: E402
from gwtyper.core.model import Doc, Fmt, PageSpec, Para, Role  # noqa: E402


def _errors(findings):
    return [f for f in findings if f.level == "error"]


@pytest.mark.parametrize("name,profile,want", SAMPLES, ids=SAMPLE_IDS)
def test_required_change_count(name, profile, want):
    """三份样本排版前的必改数：应分别为 0 / 0 / 4。"""
    doc = parse_and_classify(sample_path(name))
    findings = check(doc, rulesmod.load(profile))
    errs = _errors(findings)
    assert len(errs) == want, (
        f"{name} 必改数应为 {want}，实际 {len(errs)}：\n"
        + "\n".join(f"  [{f.level}] 第{f.index}段 {f.field}: {f.actual} → {f.expected}"
                    for f in errs))


def test_broken_sample_known_issues():
    """第 3 份「有毛病原件」的 4 处问题：2 处字号/行距 + 表题与表注行距。"""
    name = "××镇新时代文明实践项目培育工作机制（试行）.docx"
    doc = parse_and_classify(sample_path(name))
    errs = _errors(check(doc, rulesmod.load("gb9704")))

    assert len(errs) == 4, f"已知必改为 4 处，实际 {len(errs)}"
    fields = [f.field for f in errs]
    assert "字号" in fields, f"应含字号问题，实际 {fields}"
    assert fields.count("行距") >= 1, f"应含行距问题，实际 {fields}"
    # 4 处必须全部是「必改」级别
    assert all(f.level == "error" for f in errs)


def _para(i, text, role):
    return Para(index=i, text=text, fmt=Fmt(), role=role)


def test_elements_missing_addressee():
    """要素检查：标题 + 正文 + 署名 + 日期，但缺主送机关时应报出。"""
    d = Doc(path="x", page=PageSpec(), paras=[
        _para(0, "关于开展某项工作的通知", Role.TITLE),
        _para(1, "为做好相关工作，现将有关事项通知如下。", Role.BODY),
        _para(2, "某某镇人民政府", Role.SIGNATURE),
        _para(3, "2026年11月18日", Role.DATE),
    ])
    fields = [f.field for f in check_elements(d)]
    assert "主送机关" in fields, f"应命中「缺主送机关」，实际字段：{fields}"


def test_elements_addressee_present():
    """有主送机关时，要素检查不应再报「缺主送机关」。"""
    d = Doc(path="x", page=PageSpec(), paras=[
        _para(0, "关于开展某项工作的通知", Role.TITLE),
        _para(1, "各村（居）委会：", Role.BODY),
        _para(2, "为做好相关工作，现将有关事项通知如下。", Role.BODY),
        _para(3, "某某镇人民政府", Role.SIGNATURE),
        _para(4, "2026年11月18日", Role.DATE),
    ])
    fields = [f.field for f in check_elements(d)]
    assert "主送机关" not in fields, f"已写主送机关，不应报缺，实际字段：{fields}"
