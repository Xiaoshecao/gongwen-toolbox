# -*- coding: utf-8 -*-
"""F 片①：设置备份恢复的安全闸（P2/F 第一条）。

被测对象是 gwtyper/app.py 里的四个模块级函数/常量：
    PREFS_MAX_FILE_BYTES / PREFS_MAX_TOTAL_BYTES / PREFS_MAX_RATIO / PREFS_MAX_ENTRIES
    scan_prefs_zip(src)             —— 只读预检
    restore_prefs_zip(src, prefs_path, rules_dir) —— 预检 + 备份 + 写盘
    PrefsRestoreError               —— 统一的拒绝原因

不启动 Tk，只测纯逻辑，所以在无显示器的 CI 上也能跑。
"""
from __future__ import annotations

import os
import zipfile
from pathlib import Path

import pytest

from gwtyper.app import (PREFS_MAX_ENTRIES, PREFS_MAX_FILE_BYTES, PREFS_MAX_RATIO,
                         PREFS_MAX_TOTAL_BYTES, PrefsRestoreError, restore_prefs_zip,
                         scan_prefs_zip)


def _zip(path: Path, entries: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return path


def _zip_sizes(path: Path, entries: list[tuple[str, bytes]]) -> Path:
    """同名条目可能出现多次，用 list 保序。"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            z.writestr(name, data)
    return path


# ---------------------------------------------------------------- 正常路径
def test_scan_normal_backup(tmp_path):
    src = _zip(tmp_path / "s.zip", {
        "prefs.json": b'{"theme": "light"}',
        "rules/mine.yaml": b"name: mine\n",
        "rules/other.yml": b"name: other\n",
        "readme.txt": b"ignore me",
    })
    info = scan_prefs_zip(src)
    assert info["prefs"] is True
    assert info["rules"] == ["mine.yaml", "other.yml"]
    assert info["n"] == 4
    assert info["total"] > 0


def test_scan_rejects_non_zip(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip at all")
    with pytest.raises(PrefsRestoreError, match="不是有效的 zip"):
        scan_prefs_zip(bad)


# ---------------------------------------------------------------- 三道闸
def test_rejects_oversized_single_file(tmp_path):
    """单文件解压后超过 2MB 要拒绝（不是等写盘才炸）。"""
    big = b"\0" * (PREFS_MAX_FILE_BYTES + 1)
    src = _zip(tmp_path / "big.zip", {"prefs.json": big})
    with pytest.raises(PrefsRestoreError, match="超过单文件上限"):
        scan_prefs_zip(src)


def test_rejects_compression_bomb(tmp_path):
    """1MB 全零压成几百字节，压缩比远超上限 → 按压缩炸弹拒绝。"""
    bomb = b"\0" * (1024 * 1024)
    src = _zip(tmp_path / "bomb.zip", {"rules/bomb.yaml": bomb})
    # 先确认这确实是「高压缩比」样本，否则用例本身失效
    with zipfile.ZipFile(src) as z:
        info = z.infolist()[0]
        ratio = info.file_size / max(info.compress_size, 1)
    assert ratio > PREFS_MAX_RATIO, f"样本压缩比只有 {ratio:.0f}:1，用例失效"
    with pytest.raises(PrefsRestoreError, match="压缩比"):
        scan_prefs_zip(src)


def test_rejects_too_many_entries(tmp_path):
    entries = {f"rules/r{i}.yaml": b"name: x\n" for i in range(PREFS_MAX_ENTRIES + 1)}
    src = _zip(tmp_path / "many.zip", entries)
    with pytest.raises(PrefsRestoreError, match="超过上限"):
        scan_prefs_zip(src)


def test_rejects_total_too_large(tmp_path):
    """每个文件都在单文件上限内，但合计超过总上限，也要拒绝。"""
    chunk = os.urandom(1900 * 1024)          # 随机数据压不动，压缩比≈1
    src = _zip_sizes(tmp_path / "total.zip",
                     [(f"rules/r{i}.yaml", chunk) for i in range(6)])
    with zipfile.ZipFile(src) as z:
        fam = [i for i in z.infolist()]
        assert all(i.file_size <= PREFS_MAX_FILE_BYTES for i in fam)
        assert sum(i.file_size for i in fam) > PREFS_MAX_TOTAL_BYTES
    with pytest.raises(PrefsRestoreError, match="合计超过"):
        scan_prefs_zip(src)


# ---------------------------------------------------------------- 写盘与备份
def test_restore_writes_files(tmp_path):
    src = _zip(tmp_path / "ok.zip", {
        "prefs.json": b'{"theme": "dark"}',
        "rules/mine.yaml": b"name: mine\n",
        "readme.txt": b"skip",
    })
    prefs = tmp_path / "data" / "prefs.json"
    rules = tmp_path / "data" / "rules"
    res = restore_prefs_zip(src, prefs_path=prefs, rules_dir=rules)
    assert res["n"] == 2
    assert res["backup"] is None             # 首次恢复没有旧文件
    assert prefs.read_bytes() == b'{"theme": "dark"}'
    assert (rules / "mine.yaml").read_bytes() == b"name: mine\n"
    assert not (rules / "readme.txt").exists()


def test_restore_backs_up_existing_prefs(tmp_path):
    src = _zip(tmp_path / "ok.zip", {"prefs.json": b'{"theme": "dark"}'})
    prefs = tmp_path / "prefs.json"
    prefs.write_bytes(b'{"theme": "light"}')          # 用户现有设置
    res = restore_prefs_zip(src, prefs_path=prefs, rules_dir=tmp_path / "rules")
    assert res["backup"], "覆盖前必须留备份"
    bak = tmp_path / res["backup"]
    assert bak.is_file()
    assert bak.read_bytes() == b'{"theme": "light"}'   # 备份的是旧内容
    assert prefs.read_bytes() == b'{"theme": "dark"}'  # 新内容已生效


def test_restore_never_escapes_rules_dir(tmp_path):
    """rules/../x.yaml 这种名字，只能落到 rules 目录里，不能逃出去。"""
    src = _zip(tmp_path / "evil.zip", {"rules/../x.yaml": b"name: evil\n"})
    rules = tmp_path / "data" / "rules"
    restore_prefs_zip(src, prefs_path=tmp_path / "data/prefs.json", rules_dir=rules)
    assert (rules / "x.yaml").is_file()
    assert not (tmp_path / "x.yaml").exists()          # 没写出一层


def test_restore_aborts_before_writing_when_rejected(tmp_path):
    """被闸挡下时，绝不能已经写了一半。"""
    big = b"\0" * (PREFS_MAX_FILE_BYTES + 1)
    src = _zip(tmp_path / "big.zip", {"prefs.json": b'{"a":1}',
                                      "rules/huge.yaml": big})
    prefs = tmp_path / "prefs.json"
    prefs.write_bytes(b'{"keep": true}')
    with pytest.raises(PrefsRestoreError):
        restore_prefs_zip(src, prefs_path=prefs, rules_dir=tmp_path / "rules")
    assert prefs.read_bytes() == b'{"keep": true}'      # 原文件没动
    assert not (tmp_path / "rules").exists()            # 一个文件都没写
    assert not list(tmp_path.glob("prefs.json.bak-*"))  # 备份也是预检之后才做
