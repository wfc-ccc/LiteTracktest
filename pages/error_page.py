"""错误页 POM（403、404 等，Playwright）。
包含：错误码展示、提示语断言、返回工作台操作。
"""
from __future__ import annotations

from pages.base_page import BasePage


class ErrorPage(BasePage):
    # ================= 元素定位器 =================
    # 错误码标题 (如 "403" 或 "404")
    ERROR_CODE = ".el-result__title"
    # 副标题/提示语 (如 "抱歉，你没有访问该页面的权限")
    ERROR_SUBTITLE = ".el-result__subtitle"
    # 返回工作台按钮（按钮里包了一层 span，用文本匹配）
    BTN_BACK_DASHBOARD = "xpath=//button[.//span[contains(., '返回工作台')]]"

    # ================= 页面动作与断言 =================
    def get_error_code(self) -> str:
        """获取错误码文案（如 403、404）"""
        return self.text_of(self.ERROR_CODE)

    def get_subtitle(self) -> str:
        """获取错误提示语"""
        return self.text_of(self.ERROR_SUBTITLE)

    def click_back_dashboard(self) -> None:
        """点击返回工作台按钮"""
        self.click(self.BTN_BACK_DASHBOARD)
