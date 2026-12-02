"""通用表格组件 POM（Playwright）。

源码是 src/components/PageTable.vue。
用于处理所有复用该组件的页面中的分页操作、空状态断言以及行选择。
"""

from __future__ import annotations

import re

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage


class PageTableComponent(BasePage):
    # ================= 元素定位器 =================
    # 源码 src/components/PageTable.vue 的分页容器是 .data-table__pagination
    PAGINATION = ".data-table__pagination .el-pagination"
    # 分页器上的总条数文本（如：共 100 条）
    TOTAL_TEXT = ".el-pagination__total"

    # 下一页 / 上一页
    BTN_NEXT_PAGE = ".el-pagination button.btn-next"
    BTN_PREV_PAGE = ".el-pagination button.btn-prev"

    # 表格的 DOM 结构
    TABLE = ".el-table"
    TABLE_HEADERS = ".el-table__header-wrapper th .cell"
    TABLE_ROWS = ".el-table__body-wrapper tr"
    EMPTY_TEXT = ".el-table__empty-text"

    # ================= 页面动作与断言 =================

    def get_total_count(self) -> int:
        """提取分页器上的总条数（例如从 '共 42 条' 中提取 42）"""
        text = self.text_of(self.TOTAL_TEXT)
        match = re.search(r"\d+", text)
        return int(match.group()) if match else 0

    def get_current_page(self) -> int:
        """获取当前处于第几页（通过 active 的页码按钮）"""
        return int(self.text_of(".el-pager li.is-active"))

    def click_next_page(self) -> None:
        """点击下一页（如果按钮可用的话）"""
        btn = self.loc(self.BTN_NEXT_PAGE).first
        if not btn.is_enabled():
            raise ValueError("下一页按钮不可点击（可能已经是最后一页）")
        btn.click()
        self.wait_list_loaded()

    def click_prev_page(self) -> None:
        """点击上一页"""
        btn = self.loc(self.BTN_PREV_PAGE).first
        if not btn.is_enabled():
            raise ValueError("上一页按钮不可点击（可能已经是第一页）")
        btn.click()
        self.wait_list_loaded()

    def wait_list_loaded(self, timeout: float = 10) -> None:
        """等表格 loading 遮罩消失（替代旧代码里的 time.sleep(0.5)）。"""
        try:
            expect(self.loc(".el-loading-mask").first).to_be_hidden(timeout=timeout * 1000)
        except Exception:
            pass

    def get_empty_text(self) -> str:
        """获取空数据时的提示文本"""
        return self.text_of(self.EMPTY_TEXT)

    def get_table_headers(self) -> list[str]:
        """获取当前表格的所有列头文本，用于验证列是否根据权限正确渲染"""
        return [t.strip() for t in self.locator(self.TABLE_HEADERS).all_inner_texts() if t.strip()]

    def get_row_by_text(self, text: str) -> Locator:
        """根据行内的某个文本（如用户名、项目名）定位到整行 <tr> 元素"""
        return self.visible(f"xpath=//tr[.//td[contains(normalize-space(.), '{text}')]]")

    def get_column_text(self, row_text: str, col_index: int) -> str:
        """
        获取指定行、指定列（从 1 开始算）的文本。

        可以用于验证列的数据。
        """
        row = self.get_row_by_text(row_text)
        tds = row.locator("td").all()
        if 0 < col_index <= len(tds):
            return tds[col_index - 1].inner_text().strip()
        return ""
