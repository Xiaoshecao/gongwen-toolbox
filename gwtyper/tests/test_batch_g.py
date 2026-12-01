# -*- coding: utf-8 -*-
"""第五批 G：输出不覆盖、退出码契约、`-o` 不静默丢弃。

对应白砚在 #5 验收里实测出的 4 条缺陷（G1–G4）。这里的用例都用
`tmp_path` 造文件，不依赖仓库里的样本，也不会写回工作目录。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gwtyper.core import cli, naming, rules as rulesmod   # noqa: E402
from gwtyper.core.apply import apply                     # noqa: E402
from gwtyper.tests.conftest import SAMPLES, sample_path  # noqa: E402


# SAMPLES[0] 是合格稿（0 必改），SAMPLES[2] 是有毛病稿（4 必改），G2 两者都要用。
CLEAN = 0
DIRTY = 2


def _copy_sample(tmp_path: Path, name: str = "s.docx", which: int = CLEAN) -> Path:
    """把黄金样本复制成 tmp_path 下的一份，避免碰原件。"""
    src = tmp_path / name
    src.write_bytes(sample_path(SAMPLES[which][0]).read_bytes())
    return src


# ---------------------------------------------------------------- G1 不覆盖
def test_apply_second_time_goes_to_numbered_file(tmp_path):
    """同一源文件排版两次：第二次必须另存带序号的文件，第一次的产物不动。"""
    src = _copy_sample(tmp_path)
    rules = rulesmod.load(SAMPLES[0][1])
    out = tmp_path / naming.final_docx(src.stem)

    first, _, _ = apply(src, rules, out)
    assert Path(first) == out

    # 模拟用户在第一份产物上手工加了一行
    from docx import Document
    d = Document(str(first))
    d.add_paragraph("——用户手改，不该被覆盖——")
    d.save(str(first))
    snapshot = Path(first).read_bytes()

    second, _, _ = apply(src, rules, out)
    assert Path(second) != out, "第二次排版又写回了同一个文件（静默覆盖）"
    assert Path(second).name == f"{out.stem}(1){out.suffix}"
    assert Path(first).read_bytes() == snapshot, "第一次的产物被改写了"

    third, _, _ = apply(src, rules, out)
    assert Path(third).name == f"{out.stem}(2){out.suffix}"


def test_apply_reports_rename_via_callback(tmp_path):
    """目标已存在时通过 on_rename 通知调用方（GUI 弹提示 / CLI 打一行）。"""
    src = _copy_sample(tmp_path)
    rules = rulesmod.load(SAMPLES[0][1])
    out = tmp_path / naming.final_docx(src.stem)
    apply(src, rules, out)

    seen: list[tuple[Path, Path]] = []
    apply(src, rules, out, on_rename=lambda want, got: seen.append((want, got)))
    assert len(seen) == 1
    want, got = seen[0]
    assert Path(want) == out
    assert Path(got).name == f"{out.stem}(1){out.suffix}"


def test_apply_does_not_call_on_rename_when_fresh(tmp_path):
    """没有重名时不该打扰调用方。"""
    src = _copy_sample(tmp_path)
    seen: list[tuple[Path, Path]] = []
    apply(src, rulesmod.load(SAMPLES[0][1]), tmp_path / "fresh.docx",
          on_rename=lambda w, g: seen.append((w, g)))
    assert seen == []


# -------------------------------------------------- G2 退出码契约 0/1/2
def _run(argv: list[str]) -> int:
    return cli.main(argv)


def test_exit_code_all_good_is_zero(tmp_path):
    """合格稿：check 与 format 都应 0。"""
    src = _copy_sample(tmp_path)
    # 先排版成合格稿：样例原件本身有必改，排完才合规
    out = tmp_path / "ok.docx"
    apply(src, rulesmod.load(SAMPLES[0][1]), out)
    assert _run(["check", str(out), "-p", SAMPLES[0][1]]) == 0
    assert _run(["format", str(out), "-p", SAMPLES[0][1],
                 "-o", str(tmp_path / "outdir")]) == 0


def test_exit_code_has_error_is_one(tmp_path):
    """有必改：1（用带 4 处必改的样例，落款字体/日期）。"""
    src = _copy_sample(tmp_path, which=DIRTY)
    profile = SAMPLES[DIRTY][1]
    assert _run(["check", str(src), "-p", profile]) == 1


def test_exit_code_crash_is_two_and_not_order_dependent(tmp_path):
    """解析失败必须是 2，且不受文件先后顺序影响（旧版 rc=2 会顶掉 1）。"""
    dirty = _copy_sample(tmp_path, "dirty.docx", which=DIRTY)
    profile = SAMPLES[DIRTY][1]
    missing = tmp_path / "缺失.docx"

    # 单跑：「有必改」是 1、「打不开」是 2
    assert _run(["check", str(dirty), "-p", profile]) == 1
    assert _run(["check", str(missing)]) == 2
    # 「有必改 + 缺失」两种顺序都必须是 2（旧版一种 2、一种 3）
    assert _run(["check", str(dirty), str(missing), "-p", profile]) == 2
    assert _run(["check", str(missing), str(dirty), "-p", profile]) == 2


def test_exit_code_bad_profile_is_two_not_one(tmp_path):
    """规则集名写错是运行错误（2），不是「有必改」（1）。"""
    src = _copy_sample(tmp_path)
    assert _run(["check", str(src), "-p", "no_such_profile"]) == 2
    assert _run(["format", str(src), "-p", "no_such_profile"]) == 2


# ------------------------------------------------------- G4 `-o` 不被丢弃
def test_format_multi_file_with_filename_out_is_error(tmp_path, capsys):
    """多文件却给文件名：明确报错 2，不再静默把产物丢回源目录。"""
    a = _copy_sample(tmp_path, "a.docx")
    b = _copy_sample(tmp_path, "b.docx")
    rc = _run(["format", str(a), str(b), "-p", SAMPLES[0][1],
               "-o", str(tmp_path / "mine.docx")])
    out = capsys.readouterr().out
    assert rc == 2
    assert "-o 收到 2 个文件却给了一个文件名" in out
    assert not (tmp_path / "mine.docx").exists()


def test_format_multi_file_with_dir_out(tmp_path):
    """多文件给目录：逐个落进该目录。"""
    a = _copy_sample(tmp_path, "a.docx")
    b = _copy_sample(tmp_path, "b.docx")
    target = tmp_path / "out"
    rc = _run(["format", str(a), str(b), "-p", SAMPLES[0][1], "-o", str(target)])
    assert rc == 0
    names = sorted(p.name for p in target.iterdir())
    assert names == sorted([naming.final_docx("a"), naming.final_docx("b")])


def test_format_single_file_with_dir_out(tmp_path):
    """单文件给目录也支持（-o out/）。"""
    a = _copy_sample(tmp_path, "a.docx")
    target = tmp_path / "out"
    assert _run(["format", str(a), "-p", SAMPLES[0][1], "-o", str(target)]) == 0
    assert (target / naming.final_docx("a")).exists()


def test_failure_message_hides_traceback_by_default(tmp_path, capsys):
    """坏文件默认只打一行提示；要堆栈得加 -v。"""
    bad = tmp_path / "broken.docx"
    bad.write_bytes(b"not a docx")

    assert _run(["format", str(bad), "-p", SAMPLES[0][1]]) == 2
    plain = capsys.readouterr().out
    assert "Traceback" not in plain
    assert "（加 -v 看详细堆栈）" in plain

    assert _run(["format", str(bad), "-p", SAMPLES[0][1], "-v"]) == 2
    verbose = capsys.readouterr()
    assert "Traceback" in (verbose.out + verbose.err)
