# -*- coding: utf-8 -*-
"""OCR 表格转 Excel（#32）：行列、合并单元格、降级、Qt 模式可见。

样张全部用 PIL 现场画，不依赖外部图片。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FONT = r"C:\Windows\Fonts\simhei.ttf"


def _font(size: int):
    from PIL import ImageFont

    try:
        return ImageFont.truetype(FONT, size)
    except OSError:  # 非 Windows / 没有该字体
        return ImageFont.load_default()


def _draw_table(path: Path, rows, colw, rowh=64, m=40, merge_header=None) -> Path:
    """画一张规整表格；merge_header=(行, 起列, 跨列数) 表示该格横向合并。"""
    from PIL import Image, ImageDraw

    f = _font(30)
    fh = _font(32)
    nrow, ncol = len(rows), len(colw)
    w = m * 2 + sum(colw)
    h = m * 2 + rowh * nrow
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)

    xs = [m]
    for cw in colw:
        xs.append(xs[-1] + cw)
    ys = [m + rowh * i for i in range(nrow + 1)]

    d.rectangle([xs[0], ys[0], xs[-1], ys[-1]], outline="black", width=3)
    for i in range(1, nrow):
        d.line([xs[0], ys[i], xs[-1], ys[i]], fill="black", width=2)
    for c in range(1, ncol):
        y0 = ys[0]
        if merge_header and c == merge_header[1] + 1:
            y0 = ys[merge_header[0] + 1]     # 合并格中间不画竖线
        d.line([xs[c], y0, xs[c], ys[-1]], fill="black", width=2)

    for ri in range(nrow):
        for ci in range(ncol):
            txt = rows[ri][ci]
            if not txt:
                continue
            cw = colw[ci]
            if merge_header and (ri, ci) == (merge_header[0], merge_header[1]):
                cw = sum(colw[ci:ci + merge_header[2]])
            bb = d.textbbox((0, 0), txt, font=fh if ri == 0 else f)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            d.text((xs[ci] + (cw - tw) / 2, ys[ri] + (rowh - th) / 2 - 4),
                   txt, font=fh if ri == 0 else f, fill="black")
    img.save(path)
    return path


def _read(path: Path):
    from openpyxl import load_workbook

    wb = load_workbook(path)
    ws = wb[wb.sheetnames[0]]
    grid = [list(r) for r in ws.iter_rows(values_only=True)]
    merged = [str(r) for r in ws.merged_cells.ranges]
    return grid, merged


@pytest.fixture(scope="module")
def plain_table(tmp_path_factory):
    d = tmp_path_factory.mktemp("tbl")
    rows = [["姓名", "单位", "职务"],
            ["张三", "党政办", "主任"],
            ["李四", "财政所", "所长"]]
    return _draw_table(d / "plain.png", rows, [160, 220, 200])


@pytest.fixture(scope="module")
def merged_table(tmp_path_factory):
    d = tmp_path_factory.mktemp("tblm")
    rows = [["序号", "项目", "", "金额"],
            ["1", "差旅费", "交通", "1200"],
            ["2", "差旅费", "住宿", "3400"]]
    return _draw_table(d / "merged.png", rows, [150, 200, 200, 190],
                       merge_header=(0, 1, 2))


def test_plain_table_rows_and_cells(plain_table, tmp_path):
    """规整表格：行列数对，每个单元格的字都能落到格子里。"""
    from gwtyper.core import ocr_table

    out = tmp_path / "plain.xlsx"
    st = ocr_table.to_xlsx(plain_table, out)
    assert out.is_file()
    assert st["rows"] == 3
    assert st["cols"] == 3
    grid, _ = _read(out)
    assert grid[0][:3] == ["姓名", "单位", "职务"]
    assert grid[1][:3] == ["张三", "党政办", "主任"]
    assert grid[2][:3] == ["李四", "财政所", "所长"]


def test_merged_header_is_merged(merged_table, tmp_path):
    """表头「项目」横跨两列：必须写成合并单元格 B1:C1，而不是把字塞进一格。"""
    from gwtyper.core import ocr_table

    out = tmp_path / "merged.xlsx"
    st = ocr_table.to_xlsx(merged_table, out)
    assert st["merged"] >= 1
    grid, merged = _read(out)
    assert "B1:C1" in merged
    assert grid[0][1] == "项目"
    assert grid[1][:4] == ["1", "差旅费", "交通", "1200"]


def test_pure_text_degrades_to_one_column(tmp_path):
    """没有表格线的正文不能硬编成表格：降级成单列，文字不丢。"""
    from PIL import Image, ImageDraw

    from gwtyper.core import ocr_table

    img = Image.new("RGB", (900, 260), "white")
    d = ImageDraw.Draw(img)
    f = _font(28)
    lines = ["各村（居）委会、镇直各部门：",
             "为做好走访慰问工作，现将有关事项通知如下。",
             "请结合实际认真贯彻落实。"]
    for i, ln in enumerate(lines):
        d.text((40, 40 + i * 70), ln, font=f, fill="black")
    src = tmp_path / "para.png"
    img.save(src)

    out = tmp_path / "para.xlsx"
    st = ocr_table.to_xlsx(src, out)
    assert st["degraded"] is True
    assert st["cols"] in (0, 1)
    grid, _ = _read(out)
    assert len(grid) >= 3
    joined = "".join(str(c) for row in grid for c in row if c)
    assert "各村" in joined and "走访慰问" in joined


def test_outer_title_not_squeezed_into_first_cell(tmp_path):
    """表格上方的标题是表格外的字：单独成行写在上方，不能并进第一格。"""
    from PIL import Image, ImageDraw

    from gwtyper.core import ocr_table

    colw, rowh, m = [180, 220, 200], 64, 40
    nrow, ncol = 3, 3
    w = m * 2 + sum(colw)
    h = m * 2 + 80 + rowh * nrow          # 顶部留 80 给标题
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    f = _font(30)
    d.text((40, 20), "签到表", font=_font(34), fill="black")

    xs = [m]
    for cw in colw:
        xs.append(xs[-1] + cw)
    top = m + 80
    ys = [top + rowh * i for i in range(nrow + 1)]
    d.rectangle([xs[0], ys[0], xs[-1], ys[-1]], outline="black", width=3)
    for i in range(1, nrow):
        d.line([xs[0], ys[i], xs[-1], ys[i]], fill="black", width=2)
    for c in range(1, ncol):
        d.line([xs[c], ys[0], xs[c], ys[-1]], fill="black", width=2)

    rows = [["姓名", "单位", "职务"], ["张三", "党政办", "主任"], ["李四", "财政所", "所长"]]
    for ri in range(nrow):
        for ci in range(ncol):
            bb = d.textbbox((0, 0), rows[ri][ci], font=f)
            d.text((xs[ci] + (colw[ci] - (bb[2] - bb[0])) / 2,
                    ys[ri] + (rowh - (bb[3] - bb[1])) / 2 - 4),
                   rows[ri][ci], font=f, fill="black")
    src = tmp_path / "title.png"
    img.save(src)

    out = tmp_path / "title.xlsx"
    ocr_table.to_xlsx(src, out)
    grid, _ = _read(out)
    first = "".join(str(c) for c in grid[0] if c)
    assert "签到表" in first
    assert "姓名" not in first, f"标题和表头被并进一格了：{grid[0]}"


def test_has_segment_ignores_boundary_horizontal_line():
    """判据级回归：窗口里只有上边界那条横线时，不能把「内部竖线」判成存在。

    旧实现用 (sub>0).any(axis=0).mean() —— 先把每一列压成布尔（有没有暗像素），
    再对列求平均。窗口上边界那条横线扫过所有列，于是每一列都 True、平均 1.0，
    合并单元格因此永远认不出来（青岚在 #33 取证时踩到：merged 恒为 0）。
    """
    import numpy as np

    from gwtyper.core.ocr_table import _has_segment

    win = np.zeros((79, 3), dtype=np.uint8)
    win[0, :] = 255                      # 只有顶边那一行是线
    assert _has_segment(win, 0, 3, 0, 79, vertical=True) is False


def test_has_segment_detects_real_line():
    """真有竖线时要能认出来（避免修完过严、合并全判成没有）。"""
    import numpy as np

    from gwtyper.core.ocr_table import _has_segment

    win = np.zeros((79, 3), dtype=np.uint8)
    win[:, 1] = 255                      # 中间一列是竖线
    assert _has_segment(win, 0, 3, 0, 79, vertical=True) is True


def test_merged_title_spanning_columns(tmp_path):
    """表头「人员信息」横跨两列（第 2、3 列之间不画竖线）：要落成 A1:B1 合并。"""
    from PIL import Image, ImageDraw

    from gwtyper.core import ocr_table

    colw, rowh, m = [200, 200, 200], 74, 40
    nrow = 4
    w = m * 2 + sum(colw)
    h = m * 2 + rowh * nrow
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    f, fh = _font(30), _font(32)

    xs = [m]
    for cw in colw:
        xs.append(xs[-1] + cw)
    ys = [m + rowh * i for i in range(nrow + 1)]
    d.rectangle([xs[0], ys[0], xs[-1], ys[-1]], outline="black", width=3)
    for i in range(1, nrow):
        d.line([xs[0], ys[i], xs[-1], ys[i]], fill="black", width=2)
    for c in range(1, 3):
        y0 = ys[1] if c == 1 else ys[0]   # 表头合并：第 1、2 列之间不画竖线
        d.line([xs[c], y0, xs[c], ys[-1]], fill="black", width=2)

    rows = [["人员信息", "", ""], ["姓名", "单位", "职务"],
            ["张三", "党政办", "主任"], ["李四", "财政所", "所长"]]
    for ri in range(nrow):
        for ci in range(3):
            t = rows[ri][ci]
            if not t:
                continue
            cw = sum(colw[ci:3]) if (ri == 0 and ci == 0) else colw[ci]
            bb = d.textbbox((0, 0), t, font=fh if ri < 2 else f)
            d.text((xs[ci] + (cw - (bb[2] - bb[0])) / 2,
                    ys[ri] + (rowh - (bb[3] - bb[1])) / 2 - 4),
                   t, font=fh if ri < 2 else f, fill="black")
    src = tmp_path / "merge3.png"
    img.save(src)

    out = tmp_path / "merge3.xlsx"
    st = ocr_table.to_xlsx(src, out)
    assert st["merged"] >= 1, "合并单元格没认出来"
    grid, merged = _read(out)
    assert "A1:B1" in merged, f"合并区不对：{merged}"
    assert grid[0][0] == "人员信息"
    assert grid[2][:3] == ["张三", "党政办", "主任"]


def test_chinese_path_keeps_table_lines(merged_table, tmp_path):
    """中文目录 + 中文文件名下表格线通路必须仍然有效（Windows cv2.imread 会读不到）。

    OpenCV 在 Windows 上走 GBK 文件名接口，`cv2.imread("中文目录/合并表.png")`
    直接返回 None：表格线检测静默失效、退回几何聚类，行列数和合并单元格全丢，
    而且不报警。要在字节层读图（np.fromfile + cv2.imdecode）才不受路径编码影响。
    """
    import shutil

    from gwtyper.core import ocr_table

    cn_dir = tmp_path / "含中文 的目录"
    cn_dir.mkdir()
    cn_src = cn_dir / "合并表_中文名.png"
    shutil.copyfile(merged_table, cn_src)

    out = tmp_path / "cn.xlsx"
    st = ocr_table.to_xlsx(cn_src, out)
    assert st["line_pages"] >= 1, "中文路径下表格线通路失效了（退回了几何聚类）"
    assert st["via"].startswith("表格线"), st["via"]
    assert st["merged"] >= 1, "中文路径下合并单元格丢了"
    grid, merged = _read(out)
    assert "B1:C1" in merged, f"合并区不对：{merged}"
    assert grid[0][1] == "项目"
    assert grid[1][:4] == ["1", "差旅费", "交通", "1200"]


def test_qt_mode_xlsx_is_offered():
    """Qt 版 OCR 页必须有「Excel 表格」这一项，否则用户用不上这个能力。"""
    pytest.importorskip("PySide6")
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    qt_root = ROOT / "gongwen-qt"
    if str(qt_root) not in sys.path:
        sys.path.insert(0, str(qt_root))
    try:
        from pages.ocr_page import MODES
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Qt 页导入失败（可能缺 Qt 依赖）：{exc}")
    ids = [m[0] for m in MODES]
    assert "xlsx" in ids
    label = dict((m[0], m[1]) for m in MODES)["xlsx"]
    assert "Excel" in label


def test_cli_ocr_xlsx(plain_table, tmp_path):
    """命令行 `python -m gwtyper ocr -m xlsx` 要能出文件。"""
    from gwtyper.core import cli

    out_dir = tmp_path / "cliout"
    rc = cli.main(["ocr", str(plain_table), "-o", str(out_dir), "-m", "xlsx"])
    assert rc == 0
    made = list(out_dir.glob("*.xlsx"))
    assert made, "命令行没有生成 xlsx"
