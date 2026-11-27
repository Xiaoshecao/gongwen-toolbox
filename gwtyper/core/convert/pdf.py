# -*- coding: utf-8 -*-
"""转 PDF：单文件、多图合一、多文件合并、改版面。

引擎选择交给 engines/registry，这里只负责「拿到 PDF 之后要不要 reshape」。
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from .. import office, pdf_engine, pdfmod
from ..engines.base import Unsupported
from ..formats import IMAGE_EXT, PDF_EXT, suffix
from .base import ConvertError, Options, _cleanup, _need, _tmpdir
from .engine import external_pdf

log = logging.getLogger(__name__)


def _reshape_if_needed(raw: str, out: str, opt: Options) -> str:
    """需要改方向/留白时，把 raw 重排成 out；不需要就原样返回 raw。"""
    if not opt.wants_reshape():
        return raw
    pdf_engine.reshape_pdf(raw, out, opt.orientation, opt.margin_mm,
                           opt.rotate_content)
    _need(out)
    return out


def _to_pdf_with(eng, src: str, out: str, opt: Options) -> list[str]:
    """用指定引擎转 PDF；需要改版面时先落临时文件再 reshape。"""
    if not opt.wants_reshape():
        eng.to_pdf(src, out)
        _need(out)
        return [out]
    tmpdir = _tmpdir("gwtyper_pdf_")
    try:
        raw = os.path.join(tmpdir, "a.pdf")
        eng.to_pdf(src, raw)
        _need(raw)
        return [_reshape_if_needed(raw, out, opt)]
    finally:
        _cleanup(tmpdir)


def to_pdf(src: str, out: str, opt: Options) -> list[str]:
    s = suffix(src)
    if s in IMAGE_EXT:
        if not opt.wants_reshape():
            pdf_engine.images_to_pdf([src], out)
            _need(out)
            return [out]
        tmpdir = _tmpdir("gwtyper_pdf_")
        try:
            raw = os.path.join(tmpdir, "a.pdf")
            pdf_engine.images_to_pdf([src], raw)
            return [_reshape_if_needed(raw, out, opt)]
        finally:
            _cleanup(tmpdir)
    if s in PDF_EXT:
        if not opt.wants_reshape():
            raise ConvertError("源文件已经是 PDF")
        return [_reshape_if_needed(src, out, opt)]

    # auto：先外部引擎（Windows COM / LibreOffice），转不了再用纯 Python；
    # pure：只走纯 Python；external：只走外部引擎。顺序由 registry 决定。
    from ..engines import registry

    engines = registry.candidates("pdf", opt.pdf_engine)
    if not engines:
        raise ConvertError(
            "没有可用的 PDF 转换引擎。\n"
            f"当前转换引擎：{office.engine_hint()}。装一个 WPS 或 LibreOffice 就能转。")

    errors: list[str] = []
    for eng in engines:
        try:
            return _to_pdf_with(eng, src, out, opt)
        except Unsupported as exc:
            # 纯 Python 明确说不支持的格式：pure 模式直接给原文，其余模式记一笔
            if opt.pdf_engine == "pure":
                raise ConvertError(str(exc)) from exc
            errors.append(f"{eng.name}：{exc}")
        except Exception as exc:  # noqa: BLE001
            if opt.pdf_engine == "pure":
                raise ConvertError(f"纯 Python 排版失败：{exc}") from exc
            errors.append(f"{eng.name}：{exc}")

    raise ConvertError(
        "转 PDF 失败：" + "；".join(errors) + "\n"
        f"当前转换引擎：{office.engine_hint()}。装一个 WPS 或 LibreOffice 就能转。")


def images_to_one_pdf(paths: list[str], out: str, opt: Options) -> list[str]:
    if not opt.wants_reshape():
        pdf_engine.images_to_pdf(paths, out)
        _need(out)
        return [out]
    tmpdir = _tmpdir("gwtyper_ipdf_")
    try:
        raw = os.path.join(tmpdir, "a.pdf")
        pdf_engine.images_to_pdf(paths, raw)
        return [_reshape_if_needed(raw, out, opt)]
    finally:
        _cleanup(tmpdir)


def _merge_raw(paths: list[str], out: str) -> None:
    """只做拼接，不做版面调整。"""
    tmpdir = _tmpdir("gwtyper_merge_")
    parts: list[str] = []
    try:
        for p in paths:
            s = suffix(p)
            if s in PDF_EXT:
                parts.append(p)
            elif s in IMAGE_EXT:
                tmp = os.path.join(tmpdir, f"{len(parts)}.pdf")
                pdf_engine.images_to_pdf([p], tmp)
                parts.append(tmp)
            else:
                tmp = os.path.join(tmpdir, f"{len(parts)}.pdf")
                try:
                    external_pdf(p, tmp)
                except Exception as exc:  # noqa: BLE001
                    raise ConvertError(f"{Path(p).name} 转 PDF 失败：{exc}") from exc
                parts.append(tmp)
        pdf_engine.merge_pdfs(parts, out)
        _need(out)
    finally:
        for f in parts:
            if f.startswith(tmpdir):
                try:
                    os.remove(f)
                except OSError:
                    pass
        try:
            os.rmdir(tmpdir)
        except OSError:
            pass


def merge_to_pdf(paths: list[str], out: str, opt: Options) -> list[str]:
    """多个文件合并成一个 PDF：Office 先各自转 PDF，再拼接。"""
    if not opt.wants_reshape():
        _merge_raw(paths, out)
        return [out]
    tmpdir = _tmpdir("gwtyper_merge_r_")
    try:
        raw = os.path.join(tmpdir, "a.pdf")
        _merge_raw(paths, raw)
        return [_reshape_if_needed(raw, out, opt)]
    finally:
        _cleanup(tmpdir)


def _doc_like_to_pdf(p: str, tmp: str) -> None:
    """Word/Excel/文本 优先用内置纯 Python 引擎（不依赖 Office），失败再退回系统转换。"""
    from .. import pdfwrite

    s = suffix(p)
    try:
        if s in {".docx"}:
            pdfwrite.docx_to_pdf(p, tmp)
            return
        if s in {".doc", ".wps", ".rtf"}:
            from .. import doc_source

            pdfwrite.docx_to_pdf(str(doc_source.to_docx(p)), tmp)
            return
        if s in {".xlsx", ".xlsm", ".csv"}:
            pdfwrite.xlsx_to_pdf(p, tmp)
            return
        if s in {".txt", ".md"}:
            pdfwrite.text_to_pdf(p, tmp)
            return
    except Exception:  # noqa: BLE001
        log.debug("内置引擎转 PDF 失败，改用系统转换: %s", p, exc_info=True)
    external_pdf(p, tmp)


def merge_many(paths: list[str], out: str, bookmarks: bool = True,
               progress=None) -> list[str]:
    """把一摞材料（Word/PDF/图片混着也行）按顺序合成一个 PDF。

    bookmarks=True 时给每个源文件加一个书签（标题就是文件名），
    长材料翻起来能直接跳。
    """
    if not paths:
        raise ConvertError("没有要合并的文件。")
    tmpdir = _tmpdir("gwtyper_merge_many_")
    parts: list[tuple[str, str]] = []   # (pdf 路径, 显示名)
    try:
        for i, p in enumerate(paths, start=1):
            if progress:
                progress(f"第 {i}/{len(paths)} 份：{Path(p).name}")
            s = suffix(p)
            if s in PDF_EXT:
                parts.append((p, Path(p).stem))
                continue
            tmp = os.path.join(tmpdir, f"{i}.pdf")
            if s in IMAGE_EXT:
                pdf_engine.images_to_pdf([p], tmp)
            else:
                _doc_like_to_pdf(p, tmp)
            if not os.path.exists(tmp) or os.path.getsize(tmp) == 0:
                raise ConvertError(f"{Path(p).name} 转 PDF 失败")
            parts.append((tmp, Path(p).stem))
        pdf_engine.merge_pdfs([p for p, _ in parts], out)
        _need(out)
        if bookmarks:
            _add_merge_bookmarks(out, parts)
    finally:
        _cleanup(tmpdir)
    return [out]


def _add_merge_bookmarks(out: str, parts: list[tuple[str, str]]) -> None:
    """给合并后的 PDF 按源文件加一级书签。页码算不出来就跳过。"""
    try:
        fitz = pdfmod.load()
        starts, cur = [], 1
        for p, name in parts:
            starts.append((name, cur))
            with fitz.open(str(p)) as d:
                cur += d.page_count
        doc = fitz.open(str(out))
        try:
            toc = [[1, name, page] for name, page in starts]
            doc.set_toc(toc)
            doc.saveIncr()
        finally:
            doc.close()
    except Exception:  # noqa: BLE001
        log.debug("加书签失败（不影响合并结果）", exc_info=True)


def reshape(src: str, out: str, opt: Options) -> list[str]:
    """把已有 PDF（或 Office/图片）改成指定方向和留白，另存一份。"""
    s = suffix(src)
    if s in PDF_EXT:
        if opt.orientation == "auto" and opt.margin_mm <= 0:
            raise ConvertError("方向和留白都没改，不用转。")
        pdf_engine.reshape_pdf(src, out, opt.orientation, opt.margin_mm,
                               opt.rotate_content)
        _need(out)
        return [out]

    tmpdir = _tmpdir("gwtyper_resh_")
    try:
        raw = os.path.join(tmpdir, "a.pdf")
        if s in IMAGE_EXT:
            pdf_engine.images_to_pdf([src], raw)
        else:
            try:
                external_pdf(src, raw)
            except Exception as exc:  # noqa: BLE001
                raise ConvertError(f"Office 文档转 PDF 失败：{exc}") from exc
        pdf_engine.reshape_pdf(raw, out, opt.orientation or "auto",
                               opt.margin_mm, opt.rotate_content)
        _need(out)
        return [out]
    finally:
        _cleanup(tmpdir)
