# -*- coding: utf-8 -*-
"""Qt 版主题：与 tkinter 版同一套设计令牌，集中在这里。

v4.5 视觉评审落地（2026-11-27）：
  · 字号阶梯 H1 22 / H2 15 / 正文 13 / 说明 12 / Hint 11，修掉「H2 < 正文」倒挂
  · 辅助文字、分组标题、成功绿、导航选中四项对比度达 WCAG AA（数值见 C 字典注释）
  · 新增品牌令牌 seal / seal_soft（印章红，仅 ≤5% 面积点缀；错误态仍用 err）
  · 间距 4/8/12/16/20/24/32、圆角 6/8、控件高 28/32/36 统一成令牌（S/R/H/T）
  · Card 内的表格去外框（消双描边），表头保留底色与下边框
只改样式，不动布局与功能；objectName（H1/H2/Muted/Hint/Card/Primary/NavItem/
NavAbout/NavGroup/NavBody/Sidebar/SidebarBottom）全部保持原样。
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase

_ARROW = (Path(__file__).resolve().parent.parent / 'assets' / 'chevron.png').as_posix()
_ARROW_UP = (Path(__file__).resolve().parent.parent / 'assets' / 'chevron_up.png').as_posix()

# ---------------------------------------------------------------- 颜色令牌
# 括号里是对比度（WCAG 2.1，相对白底/标注底色），旧值是改前实测。
C = {
    "canvas": "#EDEFF3",
    "surface": "#FFFFFF",
    "sunken": "#F6F7F9",
    "inset": "#E3E7ED",
    "hover": "#F3F5F9",
    "active": "#E9EDF4",
    "row_even": "#FAFBFC",
    "border": "#E4E8EE",
    "border2": "#C3CBD6",          # CHG 控件描边：1.42 → 1.64:1（白底）
    "border2_hover": "#AEB8C7",    # NEW 控件悬停描边：2.00:1
    "text": "#1B2230",             # 15.93:1
    "text2": "#5A6675",            # 5.85:1
    "text3": "#667180",            # CHG 提示/说明文字：3.07 → 4.95:1（AA）
    "primary": "#2563EB",          # 5.17:1
    "primary_hover": "#1D4ED8",    # 6.70:1
    "primary_press": "#163FA8",    # CHG 按下更深：9.09:1
    "primary_soft": "#E8EFFC",
    "nav_active_fg": "#1D4ED8",    # NEW 导航选中文字：#E8EFFC 上 5.80:1（原 4.48）
    "sel_bg": "#DCE7FB",
    "sel_fg": "#12305F",           # 10.45:1（含选中底）
    "ok": "#0E9F6E",               # 仅填充/圆点，不做小字
    "ok_tx": "#0A7A54",            # 成功文字统一用它：5.35:1（原直上 #0E9F6E 仅 3.39）
    "ok_soft": "#E6F6F0",
    "warn": "#D97706",
    "warn_tx": "#9A5B08",
    "warn_soft": "#FDF3E4",
    "err": "#DC2626",              # 错误态专用，与 seal 语义分开：4.83:1
    "err_tx": "#B01C1C",
    "err_soft": "#FDECEC",
    "seal": "#C82D2D",             # NEW 品牌印章红（取自 icon，5.43:1），≤5% 面积点缀
    "seal_soft": "#FBECEC",        # NEW 印章红浅底
}

# ---------------------------------------------------------------- 尺度令牌
S = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 20, "xxl": 24, "xxxl": 32}  # 4/8 栅格
R = {"sm": 6, "md": 8, "lg": 10}                                            # 圆角
H = {"sm": 28, "md": 32, "lg": 36}                                          # 控件高
T = {"h1": 22, "h2": 15, "body": 13, "caption": 12, "hint": 11}              # 字号（px）
_BASE_T = dict(T)                                                           # 100% 基准，缩放都以它为准
SCALE = 1.0                                                                 # 当前字号缩放倍率
FONT_SCALES = (("标准", 1.0), ("大", 1.15), ("特大", 1.3))
SIDEBAR_W = 208                                                             # 侧栏宽（8 的倍数）


def apply_scale(k: float) -> float:
    """按倍率缩放字号阶梯并写回 T（样式表下次生成时生效）。

    UX 体检 P1-5：原来 11px 的 Hint 写死在样式里，老年用户看不清也没有入口。
    现在「显示 → 字号」可选标准/大/特大，倍率存进 prefs 的 font_scale。
    返回实际生效的倍率（夹在 0.85~1.5 之间，避免挤坏布局）。
    """
    global SCALE
    try:
        k = float(k)
    except (TypeError, ValueError):
        k = 1.0
    SCALE = max(0.85, min(1.5, k))
    for key, base in _BASE_T.items():
        T[key] = max(9, int(round(base * SCALE)))
    return SCALE

FAMILY = "Microsoft YaHei UI"


def pick_family() -> str:
    fams = set(QFontDatabase.families())
    for name in ("Microsoft YaHei UI", "微软雅黑", "Microsoft YaHei", "PingFang SC",
                 "Noto Sans CJK SC", "Noto Sans SC", "WenQuanYi Micro Hei", "SimHei"):
        if name in fams:
            return name
    return "Sans Serif"


def app_font(size: int = 10, bold: bool = False) -> QFont:
    f = QFont(FAMILY, size)
    f.setBold(bold)
    return f


def stylesheet() -> str:
    """返回全量 QSS。字体族取模块级 FAMILY（main.py 先 pick_family() 再调用）。"""
    return f"""
    /* ============ 0. 基础 ============ */
    QWidget {{ background: {C['canvas']}; color: {C['text']}; font-size: {T['body']}px;
               font-family: "{FAMILY}"; }}
    /* 文字类控件不要自己刷底色，否则放在白卡片上会出现一块灰底 */
    QLabel, QCheckBox, QRadioButton {{ background: transparent; }}
    QLabel#H1, QLabel#H2, QLabel#Muted, QLabel#Hint {{ background: transparent; }}
    QMainWindow, QDialog {{ background: {C['canvas']}; }}

    /* ============ 1. 字号阶梯（CHG：修掉 H2 13px < 正文的倒挂） ============ */
    QLabel#H1 {{ font-size: {T['h1']}px; font-weight: 600; }}   /* 22 / 行高约 30 */
    QLabel#H2 {{ font-size: {T['h2']}px; font-weight: 600; min-height: 22px; }}  /* 15 / 行高 22 */
    QLabel#Muted {{ color: {C['text2']}; font-size: {T['caption']}px; }}          /* 说明 12 / 5.85:1 */
    QLabel#Caption {{ color: {C['text3']}; font-size: {T['caption']}px; }}        /* NEW 字段说明 12 */
    QLabel#Hint {{ color: {C['text3']}; font-size: {T['hint']}px; }}               /* 提示 11 / 4.95:1 */

    /* ============ 2. 侧边栏（宽 198 → 208，8 的倍数） ============ */
    /* QSS 的 width 是内容盒，右侧还压着 1px 描边，所以写 207 = 207 内容 + 1 边框 */
    QFrame#Sidebar {{
        background: {C['surface']}; border-right: 1px solid {C['border']};
        min-width: {SIDEBAR_W - 1}px; max-width: {SIDEBAR_W - 1}px;
    }}
    QWidget#NavBody {{ background: transparent; }}
    QLabel#NavGroup {{                                   /* CHG 3.64 → 4.95:1 */
        color: {C['text3']}; font-size: {T['hint']}px; font-weight: 600;
        padding: 12px 14px 4px 14px; background: transparent;
    }}
    QFrame#SidebarBottom {{ background: {C['surface']}; border-top: 1px solid {C['border']}; }}
    QPushButton#NavAbout {{
        text-align: left; padding: 7px 12px; min-height: 18px;
        border: none; border-radius: {R['sm']}px;
        color: {C['text2']}; background: transparent;
    }}
    QPushButton#NavAbout:hover {{ background: {C['hover']}; color: {C['text']}; }}
    QPushButton#NavItem {{
        text-align: left; padding: 7px 12px; min-height: 18px;
        border: none; border-radius: {R['sm']}px;
        color: {C['text']}; background: transparent;
    }}
    QPushButton#NavItem:hover {{ background: {C['hover']}; }}
    QPushButton#NavItem:checked {{                        /* CHG 选中文字 4.48 → 5.80:1 */
        background: {C['primary_soft']}; color: {C['nav_active_fg']}; font-weight: 600;
        border-left: 3px solid {C['primary']}; padding-left: 9px;
    }}

    /* ============ 3. 卡片（圆角 r_md=8） ============ */
    QFrame#Card {{ background: {C['surface']}; border: 1px solid {C['border']};
                   border-radius: {R['md']}px; }}

    /* ============ 4. 按钮（高 32；主按钮定宽 ≥96、三态齐全） ============ */
    QPushButton {{
        background: {C['surface']}; border: 1px solid {C['border2']};
        border-radius: {R['sm']}px; padding: 0 14px; min-height: 30px;
        color: {C['text']};
    }}
    QPushButton:hover {{ background: {C['hover']}; border-color: {C['border2_hover']}; }}
    QPushButton:pressed {{ background: {C['active']}; }}
    QPushButton:focus {{ border-color: {C['primary']}; }}
    QPushButton:disabled {{ color: {C['text3']}; background: {C['sunken']};
                            border-color: {C['border']}; }}
    QPushButton#Primary {{
        background: {C['primary']}; color: #FFFFFF; border: 1px solid {C['primary']};
        font-weight: 600; min-width: 96px; min-height: 30px;
    }}
    QPushButton#Primary:hover {{ background: {C['primary_hover']};
                                border-color: {C['primary_hover']}; }}
    QPushButton#Primary:pressed {{ background: {C['primary_press']};
                                  border-color: {C['primary_press']}; }}
    QPushButton#Primary:disabled {{ background: {C['sunken']}; color: {C['text3']};
                                   border-color: {C['border2']}; }}
    /* NEW：次要动作（“清空/浏览…”）幽灵化，不参与主次竞争 */
    QPushButton#Ghost {{ background: transparent; border: 1px solid transparent;
                         color: {C['text2']}; }}
    QPushButton#Ghost:hover {{ background: {C['hover']}; color: {C['text']}; }}
    QPushButton#Ghost:pressed {{ background: {C['active']}; }}

    /* ============ 5. 输入类（高 32、圆角 6、聚焦主色描边） ============ */
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
        background: {C['surface']}; border: 1px solid {C['border2']};
        border-radius: {R['sm']}px; padding: 4px 10px; min-height: 22px;
        selection-background-color: {C['primary_soft']}; selection-color: {C['nav_active_fg']};
    }}
    QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover,
    QPlainTextEdit:hover, QTextEdit:hover {{ border-color: {C['border2_hover']}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
    QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {C['primary']}; }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
        background: {C['sunken']}; color: {C['text3']}; border-color: {C['border']};
    }}

    /* 下拉框 */
    QComboBox::drop-down {{ width: 24px; border: none; background: transparent; }}
    QComboBox::down-arrow {{ image: url("{_ARROW}"); width: 13px; height: 13px; margin-right: 6px; }}
    QComboBox QAbstractItemView {{
        background: {C['surface']}; border: 1px solid {C['border2']}; border-radius: {R['md']}px;
        padding: 5px; outline: none; min-width: 170px;
        selection-background-color: {C['primary_soft']}; selection-color: {C['nav_active_fg']};
    }}
    QComboBox QAbstractItemView::item {{
        min-height: 28px; padding: 3px 10px; border-radius: {R['sm']}px; color: {C['text']};
    }}
    QComboBox QAbstractItemView::item:hover {{ background: {C['hover']}; }}
    QComboBox QAbstractItemView::item:selected {{
        background: {C['primary_soft']}; color: {C['nav_active_fg']};
    }}

    /* 数字框 */
    /* 右侧留 24px 给上下按钮；内嵌的 qt_spinbox_lineedit 不能再吃输入类的边框/内边距。
       实测：只给 min-height 会被子控件撑到 35-39px，必须同时钉 max-height 才稳在 32px */
    QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit {{
        padding: 0 24px 0 8px; min-height: 30px; max-height: 30px;
    }}
    QSpinBox QLineEdit, QDoubleSpinBox QLineEdit,
    QDateEdit QLineEdit, QTimeEdit QLineEdit, QDateTimeEdit QLineEdit {{
        border: none; background: transparent; padding: 0; min-height: 0; max-height: 22px;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button {{
        subcontrol-origin: border; subcontrol-position: top right;
        width: 20px; border: none; border-left: 1px solid {C['border']};
        border-top-right-radius: {R['sm']}px; background: transparent;
    }}
    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        subcontrol-origin: border; subcontrol-position: bottom right;
        width: 20px; border: none; border-left: 1px solid {C['border']};
        border-bottom-right-radius: {R['sm']}px; background: transparent;
    }}
    QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
    QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{ background: {C['hover']}; }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
        image: url("{_ARROW_UP}"); width: 10px; height: 10px;
    }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
        image: url("{_ARROW}"); width: 10px; height: 10px;
    }}

    /* ============ 6. 表格（Card 内去外框，消双描边） ============ */
    QTableView, QTableWidget {{
        background: {C['surface']}; alternate-background-color: {C['row_even']};
        gridline-color: #EEF1F5; border: 1px solid {C['border']};
        border-radius: {R['sm']}px;
        selection-background-color: {C['sel_bg']}; selection-color: {C['sel_fg']};
    }}
    QTableView::item, QTableWidget::item {{ padding: 4px 8px; }}
    QHeaderView {{ background: {C['sunken']}; border: none; }}
    QHeaderView::section {{
        background: {C['sunken']}; color: {C['text2']}; border: none;
        border-bottom: 1px solid {C['border']}; padding: 6px 8px;
        font-weight: 600; font-size: 12px;
    }}
    QTableCornerButton::section {{ background: {C['sunken']}; border: none;
                                   border-bottom: 1px solid {C['border']}; }}
    /* 卡片里的表格/列表：卡片已经画了框，里面再画一圈就是双描边 */
    QFrame#Card QTableView, QFrame#Card QTableWidget,
    QFrame#Card QListWidget {{ border: none; border-radius: 0; }}

    QListWidget {{
        background: {C['surface']}; border: 1px solid {C['border']};
        border-radius: {R['sm']}px;
        selection-background-color: {C['sel_bg']}; selection-color: {C['sel_fg']};
    }}
    QListWidget::item {{ padding: 6px 8px; }}
    QListWidget::item:hover {{ background: {C['hover']}; }}

    /* ============ 7. 状态芯片（新页可选用；现有页不受影响） ============ */
    QLabel#BadgeOk {{ background: {C['ok_soft']}; color: {C['ok_tx']};
                     border-radius: 10px; padding: 2px 10px; font-size: 12px;
                     font-weight: 600; }}
    QLabel#BadgeErr {{ background: {C['err_soft']}; color: {C['err_tx']};
                      border-radius: 10px; padding: 2px 10px; font-size: 12px;
                      font-weight: 600; }}
    QLabel#BadgeWarn {{ background: {C['warn_soft']}; color: {C['warn_tx']};
                       border-radius: 10px; padding: 2px 10px; font-size: 12px;
                       font-weight: 600; }}
    /* 品牌印章点缀：只给关于页/完成态用，≤5% 面积，不与 err 混淆 */
    QLabel#SealTag {{ background: {C['seal_soft']}; color: {C['seal']};
                     border: 1px solid {C['seal_soft']}; border-radius: 10px;
                     padding: 2px 10px; font-size: 12px; font-weight: 600; }}

    /* ============ 8. 滚动条：细、圆角、悬停加深 ============ */
    QScrollBar:vertical {{
        background: transparent; width: 12px; margin: 2px 1px 2px 1px; border: none;
    }}
    QScrollBar::handle:vertical {{
        background: {C['border2']}; min-height: 32px; border-radius: 5px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {C['border2_hover']}; }}
    QScrollBar::handle:vertical:pressed {{ background: {C['text3']}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0; width: 0; background: transparent; border: none;
    }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}

    QScrollBar:horizontal {{
        background: transparent; height: 12px; margin: 1px 2px 1px 2px; border: none;
    }}
    QScrollBar::handle:horizontal {{
        background: {C['border2']}; min-width: 32px; border-radius: 5px;
    }}
    QScrollBar::handle:horizontal:hover {{ background: {C['border2_hover']}; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        height: 0; width: 0; background: transparent; border: none;
    }}
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}

    /* ============ 9. 其它容器/弹层 ============ */
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollArea > QWidget > QScrollBar {{ background: transparent; }}
    QStatusBar {{ background: {C['surface']}; border-top: 1px solid {C['border']};
                  color: {C['text2']}; font-size: {T['caption']}px; }}
    QStatusBar::item {{ border: none; }}
    QMenuBar {{ background: {C['surface']}; }}
    QMenuBar::item {{ padding: 5px 10px; background: transparent; }}
    QMenuBar::item:selected {{ background: {C['hover']}; }}
    QMenu {{
        background: {C['surface']}; border: 1px solid {C['border2']};
        border-radius: {R['md']}px; padding: 6px;
    }}
    QMenu::item {{ padding: 6px 24px 6px 12px; border-radius: {R['sm']}px;
                   color: {C['text']}; }}
    QMenu::item:selected {{ background: {C['primary_soft']}; color: {C['nav_active_fg']}; }}
    QMenu::separator {{ height: 1px; background: {C['border']}; margin: 5px 8px; }}
    QToolTip {{
        background: {C['surface']}; color: {C['text']};
        border: 1px solid {C['border2']}; padding: 5px 8px; font-size: {T['caption']}px;
    }}

    /* ============ 10. 首次引导条 / 文字按钮 ============ */
    QFrame#IntroBar {{
        background: {C['primary_soft']}; border-bottom: 1px solid {C['border']};
    }}
    QPushButton#Link {{
        color: {C['primary']}; background: transparent; border: none;
        padding: 2px 6px; text-decoration: underline;
    }}
    QPushButton#Link:hover {{ color: {C['primary_hover']}; }}
    """


def install_combo_fix() -> None:
    """全局修下拉列表宽度：Qt 默认按输入框宽度开弹窗，
    条目一长就被省略成「15…PI」。开弹窗前按最长条目重设一次宽度。"""
    from PySide6.QtWidgets import QComboBox

    if getattr(QComboBox, "_gw_fixed", False):
        return
    orig = QComboBox.showPopup

    def _show(self):
        try:
            view = self.view()
            need = view.sizeHintForColumn(0) + 36
            view.setMinimumWidth(max(self.width(), need, 150))
        except Exception:
            pass
        orig(self)

    QComboBox.showPopup = _show
    QComboBox._gw_fixed = True
