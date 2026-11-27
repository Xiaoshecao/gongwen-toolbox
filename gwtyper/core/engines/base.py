# -*- coding: utf-8 -*-
"""转换引擎接口。

convert 层只认这一套接口：`availability` 判断能不能用，`to_pdf` /
`to_docx` 做实际转换。平台差异全部留给具体引擎，convert 里不再出现
「Windows 走 COM、Linux 走 soffice」这类分支。
"""
from __future__ import annotations


class EngineError(RuntimeError):
    """引擎不可用或转换失败；消息直接给上层拼进用户提示。"""


class Unsupported(EngineError):
    """当前引擎不支持这个源格式（例如纯 Python 引擎遇到 pptx）。"""


class Engine:
    """一个转换引擎。子类至少实现 name / available / to_pdf。"""

    name: str = ""
    label: str = ""

    def available(self) -> bool:
        """本机是否真的能用（只做探测，不产生文件、不弹窗口）。"""
        return False

    def to_pdf(self, src: str, dst: str) -> None:
        raise Unsupported(f"{self.label or self.name} 不支持转 PDF")

    def to_docx(self, src: str, dst: str) -> None:
        """把老格式另存为现代格式（doc→docx / xls→xlsx / ppt→pptx）。"""
        raise Unsupported(f"{self.label or self.name} 不支持另存新格式")

    def __repr__(self) -> str:
        return f"<Engine {self.name or type(self).__name__}>"
