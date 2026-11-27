# -*- coding: utf-8 -*-
"""解析 + 识别：三份黄金样本的稳定结构特征。

只断言「结构稳定、不易随环境变化」的客观特征：
- 段落总数
- 页面尺寸与四边页边距（cm）
- 标题角色：首段必须是 TITLE，标题文字含关键字样，TITLE 段恰有 1 个
用参数化把三份样本一次性覆盖，便于一眼看出哪份退化。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# 保证 gwtyper 包可导入（与 test_core.py 同样的自举方式），
# 之后可从同一份 conftest 里取公共样本表与助手函数。
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gwtyper.tests.conftest import (  # noqa: E402
    SAMPLES, SAMPLE_IDS, parse_and_classify, sample_path,
)

from gwtyper.core.model import Role  # noqa: E402

# 每份样本的稳定特征期望值。数值来自重构后内核实测（见回归基线）。
# 关键点：这些是文档自身固有属性，与运行环境、时间无关，适合做回归断言。
EXPECT = {
    "发城镇重阳节前夕走访慰问老年人.docx": {
        "n_paras": 14,
        "page": dict(width_cm=21.0, height_cm=29.7,
                     top_cm=3.7, bottom_cm=3.5, left_cm=2.8, right_cm=2.6),
        "title_keyword": "重阳",
        "h1_count": 3,
    },
    "述职述廉报告-谭钊（最终版）.docx": {
        "n_paras": 36,
        "page": dict(width_cm=21.0, height_cm=29.7,
                     top_cm=3.0, bottom_cm=2.8, left_cm=2.8, right_cm=2.8),
        "title_keyword": "述职述廉报告",
        "h1_count": 5,
    },
    "发城镇新时代文明实践项目培育工作机制（试行）.docx": {
        "n_paras": 68,
        "page": dict(width_cm=21.0, height_cm=29.7,
                     top_cm=3.7, bottom_cm=3.5, left_cm=2.8, right_cm=2.6),
        "title_keyword": "新时代文明实践项目",
        "h1_count": 5,
    },
}


@pytest.mark.parametrize("name,profile,want", SAMPLES, ids=SAMPLE_IDS)
def test_structure(name, profile, want):
    """段数、页边距、标题角色等稳定结构特征（参数化覆盖三份样本）。"""
    path = sample_path(name)
    assert path.exists(), f"黄金样本缺失：{path}"

    doc = parse_and_classify(path)
    exp = EXPECT[name]

    # 1) 段落总数
    assert len(doc.paras) == exp["n_paras"], (
        f"{name} 段数应为 {exp['n_paras']}，实际 {len(doc.paras)}")

    # 2) 页面尺寸与四边页边距（浮点用 pytest.approx 容差）
    page = doc.page
    for key, val in exp["page"].items():
        actual = getattr(page, key)
        assert actual == pytest.approx(val, abs=0.01), (
            f"{name} 页面 {key} 应为 {val}cm，实际 {actual}cm")

    # 3) 标题角色：首段是 TITLE，文字命中关键词
    first = doc.paras[0]
    assert first.role == Role.TITLE, f"{name} 首段角色应为 TITLE，实际 {first.role}"
    assert exp["title_keyword"] in first.text, (
        f"{name} 标题应含「{exp['title_keyword']}」，实际「{first.text}」")

    # 4) TITLE 恰有 1 个；一级标题（H1）数量稳定
    n_title = sum(1 for p in doc.paras if p.role == Role.TITLE)
    assert n_title == 1, f"{name} 大标题应恰有 1 个，实际 {n_title}"
    n_h1 = sum(1 for p in doc.paras if p.role == Role.H1)
    assert n_h1 == exp["h1_count"], (
        f"{name} 一级标题应为 {exp['h1_count']} 个，实际 {n_h1}")


@pytest.mark.parametrize("name,profile,want", SAMPLES, ids=SAMPLE_IDS)
def test_has_signature_and_date(name, profile, want):
    """每份公文都应识别出署名与成文日期（角色识别未退化）。"""
    doc = parse_and_classify(sample_path(name))
    roles = {p.role for p in doc.paras}
    assert Role.SIGNATURE in roles, f"{name} 未识别到署名"
    assert Role.DATE in roles, f"{name} 未识别到成文日期"
