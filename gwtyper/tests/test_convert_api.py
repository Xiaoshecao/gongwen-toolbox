# -*- coding: utf-8 -*-
"""转换子包公开 API 的回归基线。

拆分 convert.py → convert/ 子包后，「对外 API 不变」是硬约束，这里逐项锁住：
- ``from gwtyper.core import convert as cv`` 的 14 个公开名字齐全
- ``cv.Options()`` 默认值（签名/默认值从旧 convert.py 原样保留）
- docx → PDF（纯 Python 引擎）能出文件且 >0 字节
- naming 的四个命名函数行为
- export 能写 xlsx / csv 且表头正确
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gwtyper.core import convert as cv   # noqa: E402
from gwtyper.core import export, naming  # noqa: E402
from gwtyper.tests.conftest import sample_path  # noqa: E402
from gwtyper.core.model import Finding   # noqa: E402

# 旧 convert.py 对外暴露的 14 个公开名字（拆分后必须一个不少）
PUBLIC_NAMES = [
    "ConvertError", "Options",
    "convert", "to_pdf", "to_docx", "to_xlsx", "to_pptx", "to_txt",
    "to_csv", "to_images", "images_to_one_pdf", "merge_to_pdf",
    "merge_many", "reshape",
]


def test_public_names_complete():
    """14 个公开名字必须齐全，且都能从 cv 上取到。"""
    assert len(PUBLIC_NAMES) == 14
    assert set(PUBLIC_NAMES) == set(cv.__all__), (
        f"__all__ 与预期不符：{cv.__all__}")
    for name in PUBLIC_NAMES:
        assert hasattr(cv, name), f"convert 子包缺少公开名：{name}"


def test_options_defaults():
    """Options 的默认值必须与原 convert.py 保持一致。"""
    o = cv.Options()
    assert o.dpi == 150
    assert o.split_every == 1
    assert o.merge is False
    assert o.keep_source is True
    assert o.orientation == "auto"
    assert o.margin_mm == 0.0
    assert o.rotate_content is False


def test_converterror_is_runtimeerror():
    """ConvertError 是 RuntimeError 子类，消息可直接展示给用户。"""
    assert issubclass(cv.ConvertError, RuntimeError)


def test_docx_to_pdf_pure(tmp_path):
    """docx → PDF（纯 Python 引擎）能出文件且 >0 字节。"""
    src = sample_path("××镇重阳节前夕走访慰问老年人.docx")
    assert src.exists(), f"黄金样本缺失：{src}"

    opt = cv.Options()
    opt.pdf_engine = "pure"  # 只用纯 Python 引擎，不依赖 WPS/Office
    outs = cv.convert(str(src), "PDF", str(tmp_path), opt)

    assert outs, "convert 未返回任何产物"
    pdf = Path(outs[0])
    assert pdf.exists(), f"PDF 未生成：{pdf}"
    assert pdf.stat().st_size > 0, "PDF 为空文件"


def test_convert_missing_source_raises(tmp_path):
    """源文件不存在应抛 ConvertError（不会误产生空产物）。"""
    with pytest.raises(cv.ConvertError):
        cv.convert(str(tmp_path / "不存在.docx"), "PDF", str(tmp_path))


def test_naming_final_names():
    """排版产物命名规则稳定。"""
    assert naming.final_docx("公文") == "公文-排版后.docx"
    assert naming.final_pdf("公文") == "公文-排版后.pdf"
    assert naming.table_docx("公文") == "公文-表格排版.docx"


def test_naming_unique(tmp_path):
    """unique：文件不存在原样返回；已存在则加 (1)(2)… 后缀。"""
    p = tmp_path / "a.docx"
    assert naming.unique(p) == str(p)          # 不存在 → 原样

    p.write_text("x", encoding="utf-8")
    u1 = naming.unique(p)
    assert Path(u1).name == "a(1).docx"        # 已存在 → a(1)

    Path(u1).write_text("y", encoding="utf-8")
    u2 = naming.unique(p)
    assert Path(u2).name == "a(2).docx"        # a(1) 也占用了 → a(2)


# 一份用于导出测试的检查结果数据（与界面「检查结果」同形状）
def _sample_groups():
    return [
        ("/tmp/无问题.docx", []),
        ("/tmp/有问题.docx", [
            Finding(index=0, role="body", field="字号",
                    actual="14磅", expected="16磅", level="error"),
        ]),
    ]


def test_export_xlsx(tmp_path):
    """findings_xlsx 能写出，且表头与 HEAD 一致。"""
    from openpyxl import load_workbook

    out = tmp_path / "结果.xlsx"
    ret = export.findings_xlsx(out, _sample_groups())
    assert Path(ret).exists() and Path(ret).stat().st_size > 0

    wb = load_workbook(str(out))
    ws = wb.active
    header = [c.value for c in ws[1]]
    assert header == export.HEAD == ["文件", "等级", "位置", "角色", "检查项", "现在", "应为"]


def test_export_csv(tmp_path):
    """findings_csv 能写出，且首行表头带 BOM 正确。"""
    out = tmp_path / "结果.csv"
    ret = export.findings_csv(out, _sample_groups())
    assert Path(ret).exists() and Path(ret).stat().st_size > 0

    # utf-8-sig 读入应还原为无 BOM 的首行
    first = Path(ret).read_text(encoding="utf-8-sig").splitlines()[0]
    assert first == ",".join(export.HEAD)
    assert first == "文件,等级,位置,角色,检查项,现在,应为"
