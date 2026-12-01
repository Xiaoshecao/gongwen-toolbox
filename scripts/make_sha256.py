# -*- coding: utf-8 -*-
"""为发布产物生成 SHA256SUMS.txt。

用法：
    python scripts/make_sha256.py dist/公文工具箱.exe dist/公文工具箱.AppImage
    python scripts/make_sha256.py dist/* --out dist/SHA256SUMS.txt
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="生成发布产物校验和")
    ap.add_argument("files", nargs="+", help="要计算的文件")
    ap.add_argument("-o", "--out", default="SHA256SUMS.txt", help="输出文件名")
    args = ap.parse_args(argv)

    lines, missing = [], []
    for item in args.files:
        p = Path(item)
        if not p.is_file():
            missing.append(item)
            continue
        lines.append(f"{sha256(p)}  {p.name}")
        print(f"{sha256(p)}  {p.name}")
    if missing:
        print(f"[FAIL] 以下文件不存在，未写入校验和：{missing}", file=sys.stderr)
        return 2
    if not lines:
        print("[FAIL] 没有可计算的文件", file=sys.stderr)
        return 2
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"[OK] 已写入 {args.out}（{len(lines)} 个文件）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
