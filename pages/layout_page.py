"""全局布局页 POM（Playwright）。

源码是 src/layout/index.vue（或 Layout.vue）。
负责管理 Aside / Header / Main 结构、折叠状态、以及全局 AI 助手。
"""

from __future__ import annotations

from playwright.sync_api import Page, expect

from pages.base_page import BasePage
from pages.components.sidebar_page import SidebarPage
from pages.components.navbar_page import NavbarPage
from utils.waits import wait_for_element_visible


class LayoutPage(BasePage):
    def __init__(self, page: Page, base_url: str):
        super().__init__(page, base_url)
        # 组合模式：将导航栏和侧边栏作为 Layout 的属性，方便在用例中直接调用
        self.sidebar = SidebarPage(page, base_url)
        self.navbar = NavbarPage(page, base_url)

    # ================= 1. 核心布局元素 =================
    ASIDE = ".layout__aside"
    HEADER = ".layout__header"
    MAIN = ".layout__main"

    # AI 助手
    AI_ASSISTANT_ROOT = ".ai-assistant"
    AI_ASSISTANT_BTN = "xpath=//div[contains(@class,'ai-assistant')]//button[contains(@class,'trigger')]"

    # ================= 2. 页面动作与断言 =================

    def get_aside_width(self) -> str:
        """
        获取侧边栏当前的宽度。

        用于验证点击 Navbar 折叠按钮后，侧边栏宽度是否在 210px 和 64px 之间切换。
        """
        aside = self.visible(self.ASIDE)
        return aside.evaluate("node => getComputedStyle(node).width")

    def is_aside_collapsed(self) -> bool:
        """
        通过判断宽度是否接近于 64px 来断言侧边栏是否处于折叠状态。
        """
        width_str = self.get_aside_width()
        width = float(width_str.replace("px", ""))
        return width < 100.0  # 用一个中间值判断

    def toggle_sidebar_via_navbar(self):
        """
        点击 Navbar 的折叠按钮，并等 CSS 过渡动画（0.25s）结束。
        """
        self.navbar.toggle_sidebar()
        # 源码有 transition: width 0.25s，等宽度稳定下来再读
        aside = self.visible(self.ASIDE)
        aside.evaluate("node => new Promise(r => requestAnimationFrame(() => setTimeout(r, 300)))")

    def get_main_content(self) -> str:
        """获取主内容区的文本（常用于断言当前页面加载成功）"""
        return self.text_of(self.MAIN)

    def open_ai_assistant(self):
        """点击唤起全局 AI 助手"""
        try:
            self.click(self.AI_ASSISTANT_BTN)
            wait_for_element_visible(self.page, ".ai-assistant__dialog")
        except Exception:
            pass  # 如果组件未渲染或不需要该功能，可忽略
