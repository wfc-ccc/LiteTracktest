"""侧边栏导航组件 POM（Playwright）。

源码是 src/layout/Sidebar.vue。
该组件不依赖特定路由，随主布局常驻，用于验证基于角色的菜单渲染与页面跳转。
"""

from __future__ import annotations

from pages.base_page import BasePage


class SidebarPage(BasePage):
    # ================= 元素定位器 =================
    LOGO_MARK = ".sidebar__logo-mark"

    # 所有的菜单项
    MENU_ITEMS = ".sidebar__menu .el-menu-item"
    # 根据菜单名称定位菜单项
    MENU_ITEM_BY_TEXT = "xpath=//li[contains(@class,'el-menu-item')][.//span[text()='{title}']]"
    # 当前高亮的菜单项
    ACTIVE_MENU = ".sidebar__menu .el-menu-item.is-active"

    # ================= 页面动作 =================

    def click_menu(self, title: str) -> None:
        """
        点击侧边栏菜单。

        :param title: 菜单的文本（如：工作台、项目管理、缺陷列表、知识库）
        """
        self.click(self.MENU_ITEM_BY_TEXT.replace("{title}", title))

    def get_menu_texts(self) -> list[str]:
        """获取当前用户可见的所有菜单名称列表（用于权限断言）"""
        return [t.strip() for t in self.locator(self.MENU_ITEMS).all_inner_texts() if t.strip()]

    def get_active_menu(self) -> str:
        """获取当前处于高亮激活状态的菜单名称"""
        return self.text_of(self.ACTIVE_MENU)
