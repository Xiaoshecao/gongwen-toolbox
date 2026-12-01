# -*- coding: utf-8 -*-
"""从 gongwen-qt/VERSION 生成 PyInstaller 需要的 build/version_info.txt。

用法：
    python scripts/gen_version_info.py           # 写入 build/version_info.txt
    python scripts/gen_version_info.py --check   # 只校验当前文件是否与 VERSION 一致（CI/打包前用）
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = ROOT / "gongwen-qt" / "VERSION"
OUT = ROOT / "build" / "version_info.txt"

TEMPLATE = """# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={v4}, prodvers={v4},
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)
  ),
  kids=[
    StringFileInfo([StringTable('080404B0', [
      StringStruct('CompanyName', '\u516c\u6587\u5de5\u5177\u7bb1'),
      StringStruct('FileDescription', '\u516c\u6587\u6392\u7248\u4e0e\u683c\u5f0f\u68c0\u67e5\u5de5\u5177'),
      StringStruct('FileVersion', '{v}'),
      StringStruct('InternalName', 'gongwen-toolbox'),
      StringStruct('OriginalFilename', '\u516c\u6587\u5de5\u5177\u7bb1.exe'),
      StringStruct('ProductName', '\u516c\u6587\u5de5\u5177\u7bb1'),
      StringStruct('ProductVersion', '{v}'),
      StringStruct('LegalCopyright', 'AGPL-3.0')])]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])
  ]
)
"""


def read_version() -> str:
    if not VERSION_FILE.exists():
        raise SystemExit(f"找不到版本文件：{VERSION_FILE}")
    return VERSION_FILE.read_text(encoding="utf-8").strip()


def as_v4(version: str) -> tuple[int, int, int, int]:
    parts = []
    for seg in version.split("."):
        digits = "".join(ch for ch in seg if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 4:
        parts.append(0)
    return tuple(parts[:4])


def render() -> str:
    v = read_version()
    return TEMPLATE.format(v=v, v4=as_v4(v))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="生成/校验 Windows exe 版本资源")
    ap.add_argument("--check", action="store_true", help="只校验，不写入")
    args = ap.parse_args(argv)
    text = render()
    if args.check:
        if not OUT.exists():
            print(f"[FAIL] 缺少 {OUT}，请先运行 python scripts/gen_version_info.py")
            return 1
        if OUT.read_text(encoding="utf-8") != text:
            print(f"[FAIL] {OUT} 与 VERSION={read_version()} 不一致，请重新生成")
            return 1
        print(f"[OK] 版本资源与 VERSION={read_version()} 一致")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"[OK] 已写入 {OUT}（VERSION={read_version()}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
