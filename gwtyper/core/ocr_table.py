# -*- coding: utf-8 -*-
"""OCR 表格转 Excel：图片 / 扫描件 / PDF → .xlsx。

两条路，先准的、后兜底的：

1. **PDF 里真有表格线**（电子版另存、带框线的扫描件）
   → PyMuPDF 的 `find_tables`，行列与合并单元格直接来自 PDF 结构，最准。

2. **没有表格线**（拍照、截图、无框线表格）
   → OCR 框坐标纯几何还原：
     行聚类（同一水平带的框算一行）
     → 列左边界聚类（同一列的框左边对齐得很好）
     → 一个框横跨多列时按宽度算 colspan，落成 Excel 的合并单元格
     → 细边框 + 按列宽估的列宽，打开就像张表。

认不准的（手写、斜线表头、纵向合并、跨页表格）不硬造，如实写进报告。
"""
from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from . import ocr as ocrmod
from . import ocr_text as ocrtext
from . import pdfmod

log = logging.getLogger("gwtyper.core.ocr_table")


class TableError(RuntimeError):
    """表格识别失败，消息直接给用户看。"""


# ------------------------------------------------------------------ 几何工具
def _detect_lines(png: str | Path) -> dict | None:
    """从图片里检测表格线，还原出真实网格（含合并单元格）。

    这是认合并单元格的关键：文字框只能告诉你「字在哪」，告诉不了
    「这一格横跨几列」——那要看线。第 2、3 列之间没有竖线，就是
    表头横跨两列。

    返回 {"xs": [竖线x...], "ys": [横线y...], "segs_h": [...], "segs_v": [...]}
    没有足够多的线（不是规则表格）时返回 None，交由调用方退回几何聚类。
    """
    try:
        import cv2
        import numpy as np
    except Exception as exc:  # noqa: BLE001
        log.debug("没有 cv2，跳过表格线检测：%s", exc)
        return None

    # Windows 下 cv2.imread 走 GBK 文件名接口，中文路径/中文文件名会直接返回 None，
    # 于是整个「表格线」通路静默失效、退化成几何聚类（行列和合并单元格都会失真）。
    # 用 imdecode + np.fromfile 读字节，绕开 OpenCV 的文件名编码问题。
    try:
        img = cv2.imdecode(np.fromfile(str(png), dtype=np.uint8), cv2.IMREAD_COLOR)
    except (OSError, ValueError) as exc:
        log.debug("读图失败，跳过表格线检测：%s（%s）", png, exc)
        return None
    if img is None:
        log.debug("读图失败（imdecode 返回空），跳过表格线检测：%s", png)
        return None
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # 二值化：线是黑的，文字也是黑的，靠「细长」把线和字分开
    bw = cv2.adaptiveThreshold(~gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                               cv2.THRESH_BINARY, 15, -2)
    h, w = bw.shape

    # 横向线：腐蚀掉竖条，膨胀回来
    hk = cv2.getStructuringElement(cv2.MORPH_RECT, (max(20, w // 20), 1))
    horizontal = cv2.erode(bw, hk, iterations=1)
    horizontal = cv2.dilate(horizontal, hk, iterations=1)
    # 竖向线
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, h // 20)))
    vertical = cv2.erode(bw, vk, iterations=1)
    vertical = cv2.dilate(vertical, vk, iterations=1)

    def _spans(mat, axis):
        """把线图还原成「线的位置区间」。axis=0 取竖线 x 区间，1 取横线 y 区间。"""
        proj = (mat > 0).sum(axis=axis)
        thresh = (h if axis == 0 else w) * 0.25
        idx = np.where(proj >= thresh)[0]
        if len(idx) == 0:
            return []
        out = []
        start = prev = int(idx[0])
        for i in idx[1:]:
            i = int(i)
            if i - prev > 2:
                out.append((start, prev))
                start = i
            prev = i
        out.append((start, prev))
        return out

    xs_spans = _spans(vertical.transpose(), 0)   # 竖线的 x 区间
    ys_spans = _spans(horizontal, 0)             # 横线的 y 区间（转置后按行投影）

    # axis 语义容易绕，直接各算一次更稳
    def _lines_1d(mat, want_vertical: bool, frac: float) -> list[float]:
        proj = (mat > 0).sum(axis=0 if want_vertical else 1)
        lim = max(20.0, (h if want_vertical else w) * frac)
        idx = np.where(proj >= lim)[0]
        res, run = [], []
        for i in idx:
            i = int(i)
            if run and i - run[-1] > 2:
                res.append(float(sum(run)) / len(run))
                run = []
            run.append(i)
        if run:
            res.append(float(sum(run)) / len(run))
        return res

    def _enough(xs_, ys_) -> bool:
        return len(xs_) >= 2 and len(ys_) >= 2

    # 先按「线几乎贯穿整页」的严阈值找（正文里的长横线、表格外框不会被误当成表格）；
    # 找不到再放宽——A4 上的表格常常只占页面上半截，竖线本来就不可能过半页高。
    xs, ys = [], []
    for frac in (0.25, 0.12):
        xs = _lines_1d(vertical, True, frac)
        ys = _lines_1d(horizontal, False, frac)
        if _enough(xs, ys):
            break
        xs, ys = [], []

    # 太稀疏说明不是规则表格（或有线极少）：不硬用
    if not _enough(xs, ys):
        return None

    return {
        "xs": xs, "ys": ys,
        "vertical": vertical, "horizontal": horizontal,
        "size": (w, h),
    }


def _has_segment(mat, x0: float, x1: float, y0: float, y1: float,
                 vertical: bool) -> bool:
    """检查某段区间上是否真的有线（用于判断合并）。"""
    import numpy as np

    h, w = mat.shape[:2]
    xa, xb = int(max(0, min(x0, x1))), int(min(w, max(x0, x1)))
    ya, yb = int(max(0, min(y0, y1))), int(min(h, max(y0, y1)))
    if xb - xa < 1 or yb - ya < 1:
        return False
    sub = (mat[ya:yb, xa:xb] > 0)
    if sub.size == 0:
        return False
    # 取「最像线的那一列/那一行」的贯穿比例，而不是「窗口里有没有任何暗像素」。
    # 后者会被窗口上下边界的横线带偏：只要边界线扫过，每一列都算 True，
    # 于是所有内部竖线都被判成「存在」，合并单元格永远认不出来。
    if vertical:
        cover = sub.mean(axis=0).max()
    else:
        cover = sub.mean(axis=1).max()
    return bool(cover > 0.5)


def _grid_from_lines(line_info: dict, items: list[tuple],
                     scale: float = 1.0) -> dict:
    """有了真实网格，把 OCR 文字按中心点填进格子，并算出合并区。

    表格线是在渲染出来的 PNG 上找的（像素坐标），而 OCR 框的单位跟图源有关：
    图片是像素，PDF 是点（页面宽高）。scale 把「线坐标」换算到「文字坐标」，
    否则扫描件 PDF 会整体错位（实测过：所有字挤进最后一行）。
    """
    xs = line_info["xs"]
    ys = line_info["ys"]
    vertical = line_info["vertical"]
    horizontal = line_info["horizontal"]
    xis = [v * scale for v in xs]
    yis = [v * scale for v in ys]

    ncol = max(1, len(xs) - 1)
    nrow = max(1, len(ys) - 1)

    # 每个格子：(行, 列) -> 文字列表
    cells: dict[tuple[int, int], list[str]] = {}
    outside: list[str] = []
    x0, x1 = xis[0], xis[-1]
    y0, y1 = yis[0], yis[-1]
    for it in items:
        cx = (it[0] + it[2]) / 2
        cy = (it[1] + it[3]) / 2
        # 表格框外的字（标题、页脚）不能硬塞进第一格，单独收着
        if not (x0 <= cx <= x1 and y0 <= cy <= y1):
            outside.append(it[4])
            continue
        ci = ncol - 1
        for i in range(len(xis) - 1):
            if xis[i] <= cx <= xis[i + 1]:
                ci = i
                break
        ri = nrow - 1
        for j in range(len(yis) - 1):
            if yis[j] <= cy <= yis[j + 1]:
                ri = j
                break
        cells.setdefault((ri, ci), []).append(it[4])

    # 合并：某条内部线在整段上没有 → 那两个格子是合并的
    rowspan: dict[tuple[int, int], int] = {}
    colspan: dict[tuple[int, int], int] = {}

    # 横向合并：第 ri 行、第 ci 与 ci+1 列之间的竖线是否存在
    for ri in range(nrow):
        ci = 0
        while ci < ncol:
            span = 1
            while ci + span < ncol:
                xline = xs[ci + span]
                if _has_segment(vertical, xline - 1, xline + 2,
                                ys[ri], ys[ri + 1], vertical=True):
                    break
                span += 1
            if span > 1:
                colspan[(ri, ci)] = span
            ci += span

    # 纵向合并：第 ci 列、第 ri 与 ri+1 行之间的横线是否存在
    for ci in range(ncol):
        ri = 0
        while ri < nrow:
            span = 1
            while ri + span < nrow:
                yline = ys[ri + span]
                if _has_segment(horizontal, xs[ci], xs[ci + 1],
                                yline - 1, yline + 2, vertical=False):
                    break
                span += 1
            if span > 1:
                rowspan[(ri, ci)] = span
            ri += span

    # 组装成行（跳开被合并盖住的格子）
    covered: set[tuple[int, int]] = set()
    for (ri, ci), sp in colspan.items():
        for k in range(1, sp):
            covered.add((ri, ci + k))
    for (ri, ci), sp in rowspan.items():
        for k in range(1, sp):
            covered.add((ri + k, ci))

    grid: list[list[dict]] = []
    merged_n = 0
    for ri in range(nrow):
        row: list[dict] = []
        ci = 0
        while ci < ncol:
            if (ri, ci) in covered:
                ci += 1
                continue
            span = colspan.get((ri, ci), 1)
            rspan = rowspan.get((ri, ci), 1)
            # 合并格里 OCR 可能把字落在任一子格，全部收进来
            parts: list[str] = []
            for dr in range(rspan):
                for dc in range(span):
                    parts.extend(cells.get((ri + dr, ci + dc), []))
            text = " ".join(parts)
            if span > 1 or rspan > 1:
                merged_n += 1
            cell = {
                "text": text,
                "col": ci,
                "span": span,
                "rowspan": rspan,
            }
            row.append(cell)
            ci += span
        grid.append(row)


    widths = [max(1.0, xs[i + 1] - xs[i]) for i in range(len(xs) - 1)]
    heights = [max(1.0, ys[i + 1] - ys[i]) for i in range(len(ys) - 1)]
    return {"rows": grid, "widths": widths, "heights": heights, "ncols": ncol,
            "nrows": nrow, "via": "表格线", "merged": merged_n,
            "outside": outside}


def _cluster(values: list[float], tol: float) -> list[float]:

    """把一串坐标按容差聚成若干「边界」（取均值回落）。"""
    vals = sorted(values)
    out: list[float] = []
    for v in vals:
        if out and v - out[-1] <= tol:
            out[-1] = (out[-1] + v) / 2
        else:
            out.append(v)
    return out


def _median(nums: list[float], default: float) -> float:
    if not nums:
        return default
    s = sorted(nums)
    return s[len(s) // 2] or default


def _column_starts(rows: list[list[tuple]], med_h: float) -> list[float]:
    """按各框左边界聚出列起点。

    只有「出现在足够多行里」的左边才算一列的起点——一行里偶然落在
    别处的框（比如表头跨列居中）不该凭空多出一列。
    """
    if not rows:
        return []
    tol = max(4.0, med_h * 0.9)
    scores: list[tuple[float, int]] = []
    for c in _cluster([it[0] for row in rows for it in row], tol):
        n = sum(1 for row in rows if any(abs(it[0] - c) <= tol for it in row))
        scores.append((c, n))
    need = max(2, int(len(rows) * 0.4))
    starts = [c for c, n in scores if n >= need]
    if not starts:
        starts = sorted(c for c, _ in scores)
    return starts


def _bounds(starts: list[float], rows: list[list[tuple]]) -> list[float]:
    """列右边界：下一列起点，最后一列取整页最右。"""
    if not starts:
        return []
    right = max((it[2] for row in rows for it in row), default=starts[0])
    return list(starts[1:]) + [max(right, starts[-1] + 1.0)]


def _place(starts: list[float], ends: list[float], it: tuple,
           mean_w: float) -> tuple[int, int]:
    """判断一个框落在第几列、横跨几列（返回 (起始列, colspan)，0 基）。"""
    n = len(starts)
    if n == 0:
        return 0, 1
    x0, x1 = it[0], it[2]
    width = max(1.0, x1 - x0)

    # 明显比一列宽：按宽度估跨几列，再按中心点找起点
    if mean_w > 0 and width > mean_w * 1.3:
        k = max(1, min(n, int(round(width / mean_w))))
        center = (x0 + x1) / 2
        ci = min(range(n), key=lambda i: abs((starts[i] + ends[i]) / 2 - center))
        start = max(0, min(n - k, ci - (k - 1) // 2))
        return start, k

    # 普通一格：看左边界落在哪一列（左对齐最稳）
    start = 0
    for i, s in enumerate(starts):
        if x0 + max(2.0, mean_w * 0.15) >= s:
            start = i
    return start, 1


def page_grid(items: list[tuple]) -> dict:
    """把一页的 OCR 框还原成表格网格。

    返回 {"rows": [[{"text":..,"span":..}, ...], ...], "widths": [列宽pt, ...],
          "ncols": int}
    """
    rows = ocrtext._group_lines(items or [])
    if not rows:
        return {"rows": [], "widths": [], "ncols": 0}

    heights = [it[3] - it[1] for row in rows for it in row]
    med_h = _median(heights, 12.0)
    starts = _column_starts(rows, med_h)
    ends = _bounds(starts, rows)
    widths = [max(1.0, b - a) for a, b in zip(starts, ends)]
    mean_w = sum(widths) / len(widths) if widths else 0.0

    grid: list[list[dict]] = []
    for row in rows:
        cells = [{"text": "", "span": 1} for _ in starts]
        taken: set[int] = set()
        for it in row:
            start, span = _place(starts, ends, it, mean_w)
            # 该格已被合并占住就往后挪，避免文字互相覆盖
            while start < len(cells) and start in taken and span == 1:
                start += 1
            if start >= len(cells):
                cells.append({"text": it[4], "span": 1})
                starts.append(starts[-1] + mean_w if starts else 0.0)
                ends.append(ends[-1] + mean_w if ends else 0.0)
                widths.append(mean_w or 1.0)
                for c in grid:
                    c.append({"text": "", "span": 1})
                start = len(cells) - 1
                span = 1
            span = min(span, len(cells) - start)
            cells[start] = {"text": it[4], "span": span}
            for k in range(start, start + span):
                taken.add(k)
        cells = [c for i, c in enumerate(cells) if c["span"] > 1 or i not in taken
                 or c["text"]]
        # 上面这步会把被合并盖住的空格去掉，保证行长度与列数对齐
        grid.append(cells)

    return {"rows": grid, "widths": widths, "ncols": len(starts)}


def _row_texts(rows: list[list[tuple]]) -> list[str]:
    """降级用：一行一条文字。"""
    return [" ".join(it[4] for it in row) for row in rows]


# ------------------------------------------------------------------ 写 xlsx
def _write_sheet(ws, rows: list[list[dict]], widths: list[float], ncols: int,
                 dpi: int, top: list[str] | None = None) -> tuple[int, int]:
    """把网格写进一个工作表，返回 (行数, 字符数)。

    cell 里若有 "col"（表格线路径给的绝对列号）就用它，否则按顺序排。
    "span" 是横向合并列数，"rowspan" 是纵向合并行数。
    top 是表格框外面的文字（标题之类），写在表格上方，不丢。
    """
    from openpyxl.styles import Alignment, Border, Font, Side
    from openpyxl.utils import get_column_letter

    thin = Side(style="thin", color="808080")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)

    chars = 0
    offset = 0
    for t in (top or []):
        if not t:
            continue
        offset += 1
        c = ws.cell(row=offset, column=1, value=t)
        c.font = Font(bold=True)
        chars += len(t)
    loops = range(offset + 1, offset + 1 + len(rows))
    for ri, cells in zip(loops, rows):
        ci = 1
        for cell in cells:
            col = cell.get("col")
            if col is not None:
                ci = int(col) + 1
            text = cell.get("text") or ""
            span = max(1, int(cell.get("span", 1)))
            rspan = max(1, int(cell.get("rowspan", 1)))
            if text or span > 1 or rspan > 1:
                c = ws.cell(row=ri, column=ci, value=text or None)
                c.alignment = Alignment(horizontal="center", vertical="center",
                                        wrap_text=True)
                if span > 1 or rspan > 1:
                    ws.merge_cells(start_row=ri, start_column=ci,
                                   end_row=ri + rspan - 1,
                                   end_column=ci + span - 1)
                chars += len(text)
            ci += span

    # 边框只画在表格区域：表格外的标题行不该带表格线
    t_start = offset + 1
    used_rows = max(ws.max_row, t_start + len(rows) - 1)
    used_cols = max(ncols, ws.max_column)
    for r in range(t_start, used_rows + 1):
        for c in range(1, used_cols + 1):
            ws.cell(row=r, column=c).border = box

    for c in ws[offset + 1]:      # offset 是表格外标题占的行数，表头紧接其后
        if c.value:
            c.font = Font(bold=True)

    # 列宽：按点数折算成字符宽度（1 字符 ≈ 7pt）
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = max(
            8.0, min(40.0, w / 7.0))
    return used_rows, chars



def _strip_lone_punct(text: str) -> str:
    """把「、」「，」这类单独成串的标点去掉（OCR 把表格线的断口认成顿号）。"""
    import re as _re

    parts = [p for p in _re.split(r"\s+", text) if p]
    kept = [p for p in parts if not (len(p) <= 2 and all(
        ch in "、，,。·．" for ch in p))]
    return " ".join(kept)


def _from_pdf_tables(src: str | Path, out: str | Path, dpi: int,
                     progress=None) -> dict | None:
    """PDF 自带表格线时走这条路；没有表就返回 None。"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, Side
    from openpyxl.utils import get_column_letter

    tmpdir = Path(tempfile.mkdtemp(prefix="gwxlsx_"))
    try:
        if progress:
            progress("找表格线…")
        try:
            pdf = ocrtext._mid_pdf(src, tmpdir, progress)
        except Exception as exc:  # noqa: BLE001
            log.debug("转 PDF 失败，改走 OCR：%s", exc)
            return None

        fitz = pdfmod.load()
        try:
            doc = fitz.open(str(pdf))
        except Exception as exc:  # noqa: BLE001
            log.debug("打开 PDF 失败，改走 OCR：%s", exc)
            return None

        try:
            found = []
            for i, pg in enumerate(doc):
                try:
                    ts = pg.find_tables().tables
                except Exception as exc:  # noqa: BLE001
                    log.debug("第 %d 页找表失败：%s", i + 1, exc)
                    ts = []
                if ts:
                    found.append((i, ts))
            if not found:
                return None

            def _outside_rows(page, table_boxes: list[tuple]) -> list[str]:
                """表格框外面的文字（标题/单位/日期/落款），按行聚起来。

                这些字 PyMuPDF 的 find_tables 不会给，但打印出来是要用的，
                丢了就等于把「会议签到表」这个标题吞掉。
                """
                try:
                    words = page.get_text("words")
                except Exception as exc:  # noqa: BLE001
                    log.debug("取页内文字失败：%s", exc)
                    return []
                keep = []
                for w in words:
                    try:
                        x0, y0, x1, y1, txt = w[0], w[1], w[2], w[3], w[4]
                    except (IndexError, TypeError):
                        continue
                    inside = any(bx0 - 1 <= x0 and x1 <= bx1 + 1
                                 and by0 - 1 <= y0 and y1 <= by1 + 1
                                 for bx0, by0, bx1, by1 in table_boxes)
                    if not inside and str(txt).strip():
                        keep.append((y0, x0, str(txt).strip()))
                keep.sort()
                rows: list[list[str]] = []
                last_y = None
                for y0, _x0, txt in keep:
                    if last_y is None or abs(y0 - last_y) > 6:
                        rows.append([])
                        last_y = y0
                    rows[-1].append(txt)
                return [" ".join(r) for r in rows if r]

            thin = Side(style="thin", color="808080")
            box = Border(left=thin, right=thin, top=thin, bottom=thin)
            wb = Workbook()
            wb.remove(wb.active)
            chars = 0
            nrow = 0
            ncol = 0
            nmerged = 0
            for pi, ts in found:
                ws = wb.create_sheet(title=f"第{pi + 1}页"[:31])
                tops = _outside_rows(doc[pi], [t.bbox for t in ts])
                ri = 0
                for line in tops:
                    ri += 1
                    c = ws.cell(row=ri, column=1, value=line)
                    c.alignment = Alignment(horizontal="center")
                    chars += len(line)
                for t in ts:
                    data = t.extract() or []
                    for row in data:
                        ri += 1
                        nrow += 1
                        for ci, val in enumerate(row, start=1):
                            txt = (val or "").replace("\n", " ").strip()
                            # 表里的顿号常被单独认成一个框，孤零零塞在格子里很脏
                            txt = _strip_lone_punct(txt)
                            if not txt:
                                continue
                            c = ws.cell(row=ri, column=ci, value=txt)
                            c.alignment = Alignment(horizontal="center",
                                                    vertical="center",
                                                    wrap_text=True)
                            chars += len(txt)
                        ncol = max(ncol, len(row))
                        for ci in range(1, len(row) + 1):
                            ws.cell(row=ri, column=ci).border = box
                    ri += 1      # 多个表之间空一行
                head_row = len(tops) + 1
                for c in ws[head_row]:
                    if c.value:
                        c.font = Font(bold=True)
                widths: dict[int, float] = {}
                for row in ws.iter_rows():
                    for c in row:
                        if c.value:
                            widths[c.column] = max(
                                widths.get(c.column, 8.0),
                                min(40.0, len(str(c.value)) * 2.0))
                for ci, w in widths.items():
                    ws.column_dimensions[get_column_letter(ci)].width = w

            if not wb.sheetnames:
                return None
            out = Path(out)
            out.parent.mkdir(parents=True, exist_ok=True)
            wb.save(str(out))
            return {"pages": doc.page_count, "rows": nrow, "chars": chars,
                    "cols": ncol, "out": str(out), "via": "表格线",
                    "line_pages": doc.page_count, "merged": nmerged,
                    "degraded": False, "degraded_pages": 0}
        finally:
            doc.close()
    finally:
        ocrmod._cleanup(tmpdir)


def to_xlsx(src: str | Path, out: str | Path, dpi: int = 200,
            progress=None) -> dict:
    """表格（图片/扫描件/PDF）→ Excel。逐页一个工作表。"""
    from openpyxl import Workbook

    src = Path(src)
    if not src.is_file():
        raise TableError(f"找不到文件：{src}")
    if not ocrmod.ocr_available() and src.suffix.lower() not in (".pdf",):
        raise TableError(
            "表格识别需要 OCR 引擎。\n装一下：pip install rapidocr_onnxruntime")

    # ① 有表格线的 PDF 先走精确路径
    try:
        hit = _from_pdf_tables(src, out, dpi, progress)
    except Exception as exc:  # noqa: BLE001
        log.debug("表格线路径不可用，改走 OCR：%s", exc)
        hit = None
    if hit:
        return hit

    # ② OCR + 纯几何
    from openpyxl.styles import Alignment

    tmpdir = Path(tempfile.mkdtemp(prefix="gwoct_"))
    try:
        pages = ocrtext._pages_of(src, dpi=dpi, progress=progress, tmpdir=tmpdir)

        wb = Workbook()
        wb.remove(wb.active)
        total_chars = 0
        total_rows = 0
        ncols_max = 0
        degraded_pages = 0
        merged_total = 0
        line_pages = 0
        estimated_pages = 0

        for pi, pg in enumerate(pages, start=1):
            rows = ocrtext._group_lines(pg.get("items") or [])
            ws = wb.create_sheet(title=f"第{pi}页"[:31])
            if not rows:
                ws["A1"] = "（这一页没识别到文字）"
                continue

            # ③ 有线先走真实网格：只有这样才认得出合并单元格
            grid = None
            png = pg.get("png")
            if png:
                try:
                    li = _detect_lines(png)
                except Exception as exc:  # noqa: BLE001
                    log.debug("第 %d 页表格线检测失败：%s", pi, exc)
                    li = None
                if li:
                    try:
                        # 线是像素坐标，OCR 框可能是点（PDF），按宽度比换算
                        w_img = (li.get("size") or (0, 0))[0]
                        w_doc = float(pg.get("width") or 0) or 0.0
                        scale = (w_doc / w_img) if (w_img and w_doc) else 1.0
                        grid = _grid_from_lines(li, pg.get("items") or [], scale)
                        if grid["ncols"] <= 1 and grid["nrows"] <= 1:
                            grid = None
                    except Exception as exc:  # noqa: BLE001
                        log.debug("第 %d 页网格还原失败，退回几何：%s", pi, exc)
                        grid = None

            # ④ 没线（扫描件/拍照/无线框表）退回 OCR 框几何聚类
            if grid is None:
                grid = page_grid(pg.get("items") or [])
                estimated_pages += 1
                # 没有表格线时「这一格横跨几列」只能按字宽猜，写进 Excel 就是假合并
                # （实测一张无线框的单据会被猜出 A4:B4 这种不存在的合并）。宁可
                # 老老实实一格一字，也不凭空造合并，所以这里把跨列全部抹平。
                for _row in grid["rows"]:
                    for _cell in _row:
                        _cell["span"] = 1
                        _cell["rowspan"] = 1
            elif grid.get("via") == "表格线":
                line_pages += 1
            merged_total += int(grid.get("merged") or 0)
            pros = grid["rows"]

            # 只认出一列 ⇒ 多半不是表格（正文/单据），别硬拆成多列
            if grid["ncols"] <= 1:
                degraded_pages += 1
                for ri, line in enumerate(_row_texts(rows), start=1):
                    c = ws.cell(row=ri, column=1, value=line)
                    c.alignment = Alignment(vertical="center", wrap_text=True)
                    total_chars += len(line)
                total_rows += len(rows)
                ws.column_dimensions["A"].width = 60.0
                continue

            r, ch = _write_sheet(ws, pros, grid["widths"], grid["ncols"], dpi,
                                 top=grid.get("outside"))
            total_rows += r
            total_chars += ch
            ncols_max = max(ncols_max, grid["ncols"])

        if not wb.sheetnames:
            wb.create_sheet(title="第1页")

        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        wb.save(str(out))
        via = "表格线+OCR 文字" if line_pages else "OCR 几何"
        return {"pages": len(pages), "rows": total_rows, "chars": total_chars,
                "cols": ncols_max, "out": str(out), "via": via,
                "line_pages": line_pages, "merged": merged_total,
                "degraded": degraded_pages > 0,
                "degraded_pages": degraded_pages,
                "estimated_pages": estimated_pages}
    finally:
        ocrmod._cleanup(tmpdir)
