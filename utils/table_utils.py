"""Element Plus 表格的通用读取工具（Playwright 版）。

为什么要单独抽：直接写 td[0]/td[5] 在列顺序一变就静默读错值
（项目列表去掉 ID 列之后，写死 td[5] 会把「创建时间」当成「状态」读出来）。
这里统一按表头文字定位列，再按 td 上的 `el-table_N_column_M` 精确取单元格。
"""
from __future__ import annotations

import re

from playwright.sync_api import Locator, Page

from pages.base_page import Loc

# td/th 的 class 形如 el-table_1_column_3，用它精确定位第 3 列
COLUMN_CLASS_RE = re.compile(r"el-table_\d+_column_(\d+)")

HEADER_TH = ".el-table__header th"
BODY_TR = ".el-table__body tr"


def headers(page: Page, header_css: str = HEADER_TH) -> list[str]:
    """表头文本列表（空白已归一）。"""
    return [" ".join(t.split()) for t in page.locator(header_css).all_inner_texts()]


def column_index_css(page: Page, header_css: str, keyword: str, fallback: int | None = None) -> int | None:
    """按表头文本找列序号（1-based），找不到返回 fallback。"""
    texts = headers(page, header_css)
    for i, text in enumerate(texts, start=1):
        if keyword in text:
            return i
    return fallback


def column_index(page: Page, keywords, fallback: int | None = None) -> int | None:
    """按表头文本（可传多个关键词，命中任一即可）找列序号（1-based）。"""
    texts = headers(page)
    for i, text in enumerate(texts, start=1):
        if any(k in text for k in keywords):
            return i
    return fallback


def cell_element(tr: Locator, idx: int):
    """按列序号取单元格（td class 带列号），失败退化成按下标取。

    返回 ``Loc``，这样老页面里 ``td.find_element(...)`` / ``td.text`` 这类写法还能用。
    """
    tds = tr.locator("td").all()
    for td in tds:
        cls = td.get_attribute("class") or ""
        m = COLUMN_CLASS_RE.search(cls)
        if m and int(m.group(1)) == idx:
            return Loc(td)
    if 0 < idx <= len(tds):
        return Loc(tds[idx - 1])
    return None


def cell_text(tr: Locator, idx: int) -> str:
    el = cell_element(tr, idx)
    return " ".join(el.inner_text().split()) if el else ""


# 供页面对象直接调用的两个薄封装（名字保持一眼能看出用的是文本而不是元素）
def cell_text_text(tr: Locator, idx: int) -> str:
    return cell_text(tr, idx)


def body_rows(page: Page) -> list[Locator]:
    """表体数据行（过滤掉展开行 / 空行）。"""
    return [tr for tr in page.locator(BODY_TR).all() if tr.locator("td").count() > 0]


def column_values(page: Page, keywords, fallback: int = 2, exclude=()) -> list[str]:
    """取某一列的所有值（按表头关键词定位列），用于项目名 / 用户名这类列表扫描。"""
    idx = column_index(page, keywords, fallback)
    values: list[str] = []
    for tr in body_rows(page):
        text = cell_text(tr, idx)
        if text and text not in exclude and text not in values:
            values.append(text)
    return values
