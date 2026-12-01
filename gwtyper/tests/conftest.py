# -*- coding: utf-8 -*-
"""pytest 公共装置：定位工作目录、三份黄金样本、解析+识别助手。

设计原则：
- 样本一律用相对定位（``Path(__file__).parents[2]`` 即工作目录 D:\\公文处理），
  不写死任何绝对路径，换机器/换目录都能跑。
- 只调用 gwtyper.core 的公开 API，不修改 core，不对真实 docx 解析做 mock。
- 临时产物全部落在 pytest 的 tmp_path，用完即弃，不污染工作目录。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# test_core.py 是「不依赖 pytest、可 python -m 直接跑」的旧冒烟脚本，
# 其函数签名不是 pytest 用例（无断言、靠内部计数），这里让 pytest 跳过它，
# 避免重复执行与 tkinter 依赖带来的干扰。旧入口由 run_tests 脚本单独跑。
collect_ignore = ["test_core.py"]

# 工作目录：gwtyper/tests/conftest.py → parents[0]=tests, [1]=gwtyper, [2]=工作目录根
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gwtyper.core.classify import classify  # noqa: E402
from gwtyper.core.parse_docx import parse    # noqa: E402

# 三份黄金样本：(文件名, 规则集名, 排版前必改数)
# 第 1、2 份本身合规 → 0；第 3 份是「有毛病的原件」，已知必改 4 处，排完版才是 0。
SAMPLES = [
    ("××镇重阳节前夕走访慰问老年人.docx", "news", 0),
    ("述职述廉报告-张×（最终版）.docx", "report", 0),
    ("××镇新时代文明实践项目培育工作机制（试行）.docx", "gb9704", 4),
]

# 参数化时给每个样本一个短 id，pytest 输出更好认
SAMPLE_IDS = ["news", "report", "gb9704-broken"]


# 样本目录：环境变量 GW_SAMPLES_DIR 优先，否则用随仓库分发的 fixtures/
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def sample_path(name: str) -> Path:
    """按文件名取黄金样本路径（默认 fixtures/，可用 GW_SAMPLES_DIR 覆盖）。"""
    base = Path(os.environ.get("GW_SAMPLES_DIR") or FIXTURES)
    return base / name


def parse_and_classify(path: str | Path, threshold: float = 0.45):
    """解析并识别角色，返回 Doc（与内核调用顺序一致：parse → classify）。"""
    doc = parse(str(path))
    classify(doc.paras, threshold)
    return doc


@pytest.fixture
def root() -> Path:
    """工作目录根路径，供需要拼相对路径的用例使用。"""
    return ROOT


@pytest.fixture
def samples():
    """三份黄金样本的参数表，原样暴露给用例。"""
    return SAMPLES
