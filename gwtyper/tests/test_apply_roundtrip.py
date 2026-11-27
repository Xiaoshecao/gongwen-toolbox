# -*- coding: utf-8 -*-
"""apply 往返：排版后回检必须 0 问题（回归「排完版就合规」这条底线）。

流程：原件 → apply 到 tmp_path 的副本 → 重新 parse + classify + check
→ 三份都必须 0 必改。第 3 份是「有毛病原件」，apply 前 4 处、
apply 后应为 0，正好验证整套排版闭环。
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

from gwtyper.core import rules as rulesmod   # noqa: E402
from gwtyper.core.apply import apply         # noqa: E402
from gwtyper.core.check import check         # noqa: E402


@pytest.mark.parametrize("name,profile,want", SAMPLES, ids=SAMPLE_IDS)
def test_apply_then_check_zero(tmp_path, name, profile, want):
    """apply 到 tmp_path 副本后再体检，必改数必须为 0。"""
    src = sample_path(name)
    assert src.exists(), f"黄金样本缺失：{src}"
    out = tmp_path / name  # tmp_path 内另存一份，绝不碰原件

    applied, doc, review = apply(src, rulesmod.load(profile), out)

    # 产物存在且非空
    assert Path(applied).exists(), "apply 未生成文件"
    assert Path(applied).stat().st_size > 0, "apply 产物为空"

    # 回检：重新解析排版后的文件
    doc2 = parse_and_classify(applied)
    errs = [f for f in check(doc2, rulesmod.load(profile)) if f.level == "error"]
    assert len(errs) == 0, (
        f"{name} 排版后仍有 {len(errs)} 处必改：\n"
        + "\n".join(f"  [{f.level}] 第{f.index}段 {f.field}: {f.actual} → {f.expected}"
                    for f in errs))


def test_apply_refuses_overwrite_source(tmp_path):
    """apply 输出路径等于源文件时必须拒绝（保护原件，不许就地覆盖）。"""
    src = sample_path(SAMPLES[0][0])
    with pytest.raises(ValueError):
        apply(src, rulesmod.load(SAMPLES[0][1]), src)


def test_apply_default_out_name(tmp_path):
    """不传 out 时，默认产物名按 naming.final_docx 规则生成（-排版后.docx）。

    这里把源文件复制到 tmp_path 再 apply，避免把产物写回工作目录。
    """
    import shutil

    from gwtyper.core import naming

    name, profile, _ = SAMPLES[0]
    local_src = tmp_path / name
    shutil.copy2(sample_path(name), local_src)

    applied, _, _ = apply(local_src, rulesmod.load(profile))
    assert Path(applied).name == naming.final_docx(local_src.stem)
    assert Path(applied).name.endswith("-排版后.docx")
