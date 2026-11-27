# -*- coding: utf-8 -*-
"""集中管理的界面文案常量 + 交互小工具。

三块内容：
1. TERM_TABLE —— 术语对照表（旧词 → 新词）。页面只引用 term("旧词")，以后改口径只改这里。
2. confirm(parent, title, text) —— 破坏性操作统一二次确认（QMessageBox.question，默认「否」）。
3. friendly(exc, action) —— 把底层异常翻成人话，并尽量把完整信息落到 error.log。

约定：只改显示给用户的字符串，不动变量名 / 对象名 / 信号名；下拉框 data 值一律不碰。
"""
from __future__ import annotations

# --------------------------------------------------------------------------- #
# 术语对照表（中文键值）：key=旧词，value=新词
# --------------------------------------------------------------------------- #
TERM_TABLE: dict[str, str] = {
    "格式标准": "排版规范",
    "段落角色": "段落类型",
    "双层 PDF（能看也能搜）": "可搜索 PDF（文字能复制）",
    "Word（按原版式，不逐句改）": "Word（版面照原样，不能改结构）",
    "识别精度": "识别清晰度（越高越慢）",
    "敏感信息脱敏": "敏感信息打码",
    "扫描件纠偏": "扫描件摆正·裁边",
    "打印体检": "打印前检查（越界/字号/行距）",
    "预设（材料上交）": "常用名单",
    "表格样式": "表格模板（学会的样式）",
    "从样表学习…": "照样表学样式…",
    "按样式排版表格": "套用样式排版",
}


def term(old: str, default: str | None = None) -> str:
    """取新词；对照表里没有就返回 default（默认原样返回）。"""
    return TERM_TABLE.get(old, old if default is None else default)


# --------------------------------------------------------------------------- #
# 二次确认
# --------------------------------------------------------------------------- #
def confirm(parent, title: str, text: str) -> bool:
    """统一的二次确认框：默认停在「否」，防止手滑。

    返回 True = 用户确认执行；False = 取消。
    """
    from PySide6.QtWidgets import QMessageBox

    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle(title)
    box.setText(text)
    box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    box.setDefaultButton(QMessageBox.No)
    box.setEscapeButton(QMessageBox.No)
    return box.exec() == QMessageBox.Yes


# --------------------------------------------------------------------------- #
# 报错人话化
# --------------------------------------------------------------------------- #
# 关键词 → (可能原因, 建议)。按顺序匹配异常文本，命中即用。
_REASONS: list[tuple[tuple[str, ...], str, str]] = [
    (("permission", "access is denied", "拒绝访问", "权限", "winerror 5"),
     "文件被占用或当前账号没有写入权限",
     "先关掉正打开这份文件的软件，或换一个保存位置再试"),
    (("filenotfound", "no such file", "找不到", "cannot find", "路径", "不存在"),
     "文件不在了，或路径写错了",
     "确认文件还在，再重新选一次"),
    (("password", "密码", "decrypt", "encrypted", "已加密"),
     "文件有密码，或密码不对",
     "确认密码是否正确；忘了密码可先到「PDF 工具箱」里去掉密码"),
    (("unsupported", "不支持", "无法识别", "不是有效", "invalid", "格式"),
     "文件格式不支持，或文件本身已损坏",
     "换用原始文件，或先转成常见的 Word / PDF 再试"),
    (("memory", "内存", "too large", "太大", "toolarge", "overflow"),
     "文件太大或内容太复杂，处理时内存不够",
     "拆成几份分别做，或把图片清晰度调低一点"),
    (("locked", "占用", "正在使用", "in use", "busy"),
     "文件正被别的软件打开占用着",
     "关掉打开它的软件（Word / WPS / 看图工具）后重试"),
    (("disk", "磁盘", "no space", "空间不足"),
     "磁盘空间不足，或目标位置不可写",
     "清理一下磁盘，或换一个有空间的保存位置"),
    (("timeout", "超时", "timed out"),
     "处理超时了（文件可能偏大或电脑繁忙）",
     "稍等一会儿再试，或减少一次处理的文件数量"),
]

_DEFAULT_REASON = "文件被占用、格式不对，或内容本身有问题"
_DEFAULT_ADVICE = "关掉占用的软件后重试；换个文件或换个保存位置再试一次"


def _classify(exc) -> tuple[str, str]:
    text = str(exc).lower()
    for keys, reason, advice in _REASONS:
        if any(k.lower() in text for k in keys):
            return reason, advice
    return _DEFAULT_REASON, _DEFAULT_ADVICE


def _log(exc, action: str) -> None:
    """把完整异常信息落到 error.log（尽力而为，失败不影响主流程）。"""
    import datetime
    import traceback

    try:
        try:
            from gwtyper.core import sysenv  # 延迟导入，避免 ui 单独加载时找不到 core
            base = sysenv.data_dir()
        except Exception:  # noqa: BLE001
            from pathlib import Path
            base = Path.cwd()
        from pathlib import Path
        log_path = Path(base) / "error.log"
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"\n[{stamp}] {action}\n")
            if isinstance(exc, BaseException):
                f.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
            else:
                f.write(str(exc) + "\n")
    except Exception:  # noqa: BLE001
        pass


def friendly(exc, action: str) -> str:
    """把异常翻成人话。

    统一格式：{action}没成功：{可能原因}。可以试试：{建议}；详情已记入 error.log
    exc 可以是异常对象，也可以是已经在别处转好的字符串。
    """
    reason, advice = _classify(exc)
    _log(exc, action)
    return f"{action}没成功：{reason}。可以试试：{advice}；详情已记入 error.log"
