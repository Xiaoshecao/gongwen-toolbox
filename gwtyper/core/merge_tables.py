# -*- coding: utf-8 -*-
"""数据汇总：把各村报上来的同格式 Excel 合成一张总表。"""
from __future__ import annotations

import logging
from pathlib import Path

_log = logging.getLogger("gwtyper.core.merge_tables")


def _rows(path) -> list[list]:
    """读一个文件的前几列/行。支持 .xlsx / .xlsm / .csv。"""
    p = Path(path)
    ext = p.suffix.lower()

    if ext == ".csv":
        return _rows_csv(p)
    if ext == ".xls":
        raise RuntimeError("老 .xls 读不了，请先在 Excel/WPS 里「另存为 .xlsx」")
    if ext not in (".xlsx", ".xlsm"):
        raise RuntimeError(f"不认识的表格格式：{ext or '没有扩展名'}（只认 .xlsx / .xlsm / .csv）")

    from openpyxl import load_workbook

    wb = load_workbook(str(p), read_only=True, data_only=True)
    try:
        out = []
        for ws in wb.worksheets:          # 所有工作表都收，不只第一个
            for row in ws.iter_rows(values_only=True):
                vals = ["" if v is None else v for v in row]
                if any(str(v).strip() for v in vals):
                    out.append(vals)
            if out:
                break                     # 第一个有内容的工作表就够
        return out
    finally:
        wb.close()


def _rows_csv(p: Path) -> list[list]:
    import csv as _csv

    raw = p.read_bytes()
    text = None
    for enc in ("utf-8-sig", "utf-8", "gb18030", "utf-16"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("gb18030", "replace")
    out = []
    for row in _csv.reader(text.splitlines()):
        vals = ["" if v is None else v for v in row]
        if any(str(v).strip() for v in vals):
            out.append(vals)
    return out


def summarize(files, out, source_col: str = "来源文件", progress=None, chart: bool = False) -> dict:
    """每个文件取第一个工作表，表头取第一条非空行，纵向拼接。

    返回 {"files": n, "rows": 数据行数, "cols": 列数, "skipped": [(文件, 原因)]}
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    files = [Path(f) for f in files]
    skipped: list[tuple[str, str]] = []
    headers: list[str] = []
    data: list[list] = []
    total = len(files)

    for i, f in enumerate(files, 1):
        try:
            rows = _rows(f)
        except Exception as exc:  # noqa: BLE001
            skipped.append((f.name, f"读不了：{exc}"))
            continue
        if not rows:
            skipped.append((f.name, "空表"))
            continue
        head = [str(v).strip() for v in rows[0]]
        body = rows[1:]
        for h in head:
            if h and h not in headers:
                headers.append(h)
        for r in body:
            rec = {h: (r[j] if j < len(r) else "") for j, h in enumerate(head) if h}
            rec[source_col] = f.name
            data.append(rec)
        if progress:
            try:
                progress(i, total)
            except Exception as exc:  # noqa: BLE001
                _log.debug("已忽略异常：%s", exc)

    if not data:
        detail = "\n".join(f"· {n}：{why}" for n, why in skipped[:8]) or "· 没有任何文件"
        raise ValueError("没读到可汇总的数据：\n" + detail +
                         "\n\n要求：表格第一行是表头，下面是要汇总的数据行。")

    cols = headers + [source_col]
    wb = Workbook()
    ws = wb.active
    ws.title = "汇总"
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal="center", vertical="center")
    for rec in data:
        ws.append([rec.get(c, "") for c in cols])
    widths: dict[str, int] = {}
    for rec in data:
        for c in cols:
            widths[c] = max(widths.get(c, len(str(c))), len(str(rec.get(c, ""))))
    from openpyxl.utils import get_column_letter

    for j, c in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(j)].width = min(40, max(8, widths.get(c, 8) + 2))
    ws.freeze_panes = "A2"

    chart_info = {}
    if chart:
        try:
            chart_info = _add_charts(wb, ws, cols, data, source_col)
        except Exception as exc:  # noqa: BLE001
            chart_info = {"error": f"图表没生成：{exc}"}

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out))
    res = {"files": total - len(skipped), "rows": len(data), "cols": len(cols), "skipped": skipped}
    if chart_info:
        res["chart"] = chart_info
    return res


def _to_num(v):
    try:
        if isinstance(v, (int, float)):
            return float(v)
        t = str(v).replace(",", "").replace("，", "").strip()
        if t in ("", "-", "—", "/"):
            return None
        return float(t)
    except Exception:  # noqa: BLE001
        return None


def _add_charts(wb, ws, cols, data, source_col):
    """按第一列文字做分类、第一个数值列做数值，生成柱状图与饼图两个页签。"""
    from openpyxl.chart import BarChart, PieChart, Reference

    label_idx = None
    for j, c in enumerate(cols, 1):
        if c == source_col:
            continue
        vals = [str(r.get(c, "")).strip() for r in data]
        nonempty = [v for v in vals if v]
        if nonempty and all(_to_num(v) is None for v in nonempty[:50]):
            label_idx = j
            break
    if label_idx is None:
        return {"error": "没有可当分类的文本列"}

    value_idx = None
    for j, c in enumerate(cols, 1):
        if j in (label_idx,) or c == source_col:
            continue
        vals = [_to_num(r.get(c, "")) for r in data]
        ok = [v for v in vals if v is not None]
        if ok and len(ok) >= max(2, int(len(data) * 0.5)):
            value_idx = j
            break
    if value_idx is None:
        return {"error": "没有可统计的数值列"}

    # 按分类聚合求和（同名的多行合并）
    agg: dict[str, float] = {}
    order: list[str] = []
    for r in data:
        k = str(r.get(cols[label_idx - 1], "")).strip() or "（空）"
        v = _to_num(r.get(cols[value_idx - 1], ""))
        if v is None:
            continue
        if k not in agg:
            agg[k] = 0.0
            order.append(k)
        agg[k] += v
    items = sorted(((k, agg[k]) for k in order), key=lambda x: -x[1])[:15]
    if len(items) < 2:
        return {"error": "分类少于 2 项，画不出图"}
    if len(items) > 15:
        items = items[:15]

    cs = wb.create_sheet("图表数据")
    cs.append(["分类", "数值"])
    for k, v in items:
        cs.append([k, v])
    cs.column_dimensions["A"].width = 28
    cs.column_dimensions["B"].width = 14

    cats = Reference(cs, min_col=1, min_row=2, max_row=1 + len(items))
    vals = Reference(cs, min_col=2, min_row=1, max_row=1 + len(items))

    bar = BarChart()
    bar.type = "col"
    bar.title = f"{cols[value_idx - 1]}（按{cols[label_idx - 1]}）"
    bar.y_axis.title = cols[value_idx - 1]
    bar.x_axis.title = cols[label_idx - 1]
    bar.add_data(vals, titles_from_data=True)
    bar.set_categories(cats)
    bar.height, bar.width = 10, 20
    ws_bar = wb.create_sheet("柱状图")
    ws_bar.add_chart(bar, "B2")

    pie = PieChart()
    pie.title = f"{cols[value_idx - 1]} 占比"
    pie.add_data(vals, titles_from_data=True)
    pie.set_categories(cats)
    pie.height, pie.width = 12, 16
    ws_pie = wb.create_sheet("饼图")
    ws_pie.add_chart(pie, "B2")

    return {"label": cols[label_idx - 1], "value": cols[value_idx - 1], "groups": len(items)}
