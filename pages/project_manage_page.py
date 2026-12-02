"""项目管理页 POM（Playwright）。

源码是 src/views/project/ProjectList.vue。
覆盖：列表搜索、行内权限操作、新建/编辑项目（含多选成员）、成员管理弹窗及二次确认。
"""

from __future__ import annotations

import time

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage, Loc
from utils.table_utils import column_index_css, HEADER_TH


class ProjectManagePage(BasePage):
    # ================= 1. 顶部搜索区 =================
    INPUT_NAME = ".filter-form input[placeholder='请输入项目名称']"
    SELECT_STATUS = (
        "xpath=//form[contains(@class,'filter-form')]//label[contains(., '状态')]"
        "/following-sibling::div//div[contains(@class,'el-select')]"
    )
    OPTION_DROPDOWN = "xpath=//li[contains(@class,'el-select-dropdown__item')]//span[text()='{text}']"

    BTN_SEARCH = "xpath=//button[.//span[contains(., '查询')]]"
    BTN_RESET = "xpath=//button[.//span[contains(., '重置')]]"
    BTN_CREATE = "xpath=//div[contains(@class,'page-actions')]//button[contains(., '新建项目')]"

    # ================= 2. 表格区域 =================
    # 根据项目名称定位行
    ROW_TITLE = "xpath=//tr[.//td[normalize-space(.)='{project_name}']]"
    # 定位行内的特定按钮（如：任务、缺陷、编辑、关闭、删除等）
    ROW_ACTION_BTN = "xpath=//tr[.//td[normalize-space(.)='{project_name}']]//button[contains(., '{btn_text}')]"
    # 获取行的状态标签：列号按表头「状态」动态取（项目列表已去掉 ID 列，
    # 现在是 名称 / 描述 / 负责人 / 状态 / 创建时间 / 操作，写死 td[5] 会拿到创建时间）
    ROW_STATUS = (
        "xpath=//tr[.//td[normalize-space(.)='{project_name}']]/td[{index}]"
        "//span[contains(@class,'el-tag')]"
    )

    # ================= 3. 新建/编辑项目弹窗 =================
    DIALOG_TITLE = "xpath=//div[contains(@class,'el-dialog')]//span[contains(@class,'el-dialog__title')]"
    # 通用表单输入（根据 label 定位）
    DIALOG_INPUT = (
        "xpath=//div[contains(@class,'el-dialog')]//label[contains(., '{label}')]"
        "/following-sibling::div//input"
    )
    DIALOG_TEXTAREA = (
        "xpath=//div[contains(@class,'el-dialog')]//label[contains(., '{label}')]"
        "/following-sibling::div//textarea"
    )
    DIALOG_SELECT = (
        "xpath=//div[contains(@class,'el-dialog')]//label[contains(., '{label}')]"
        "/following-sibling::div//div[contains(@class,'el-select')]"
    )

    # 注意：Element Plus 的弹窗底部是 <footer class="el-dialog__footer">，
    # 不是 div。写成 //div[...] 一条都匹配不到（这是「确定」按钮超时的真因）。
    DIALOG_BTN_SUBMIT = (
        "xpath=//*[contains(@class,'el-dialog__footer')]//button[contains(normalize-space(.), '确定')]"
    )
    DIALOG_BTN_CANCEL = (
        "xpath=//*[contains(@class,'el-dialog__footer')]//button[contains(normalize-space(.), '取消')]"
    )

    # ================= 4. 成员管理弹窗 =================
    MEMBER_DIALOG_LABEL = ".member-dialog__label"
    MEMBER_TAGS = ".member-dialog__tags .el-tag"
    MEMBER_TAG_BY_NAME = "xpath=//div[contains(@class,'member-dialog__tags')]//span[contains(., '{name}')]"
    # 成员添加下拉框
    MEMBER_ADD_SELECT = ".member-dialog__add .el-select"
    BTN_MEMBER_ADD = "xpath=//div[contains(@class,'member-dialog__add')]//button[.//span[contains(., '添加')]]"
    # 只读提示
    MEMBER_READONLY_TIP = (
        "xpath=//div[contains(@class,'el-alert')]"
        "//span[contains(text(), '项目已关闭，成员信息仅供查看')]"
    )

    # ================= 5. 全局 MessageBox =================
    MSG_BOX = ".el-message-box"
    MSG_BOX_CONFIRM = ".el-message-box__btns .el-button--primary"

    # ================= 页面动作 =================

    def open(self) -> None:
        """打开项目管理页"""
        self.open_path("/projects")
        # 不能等 BTN_CREATE，QA 没权限看这个按钮；换成所有角色可见的搜索输入框
        self.visible(self.INPUT_NAME)

    # ---------- 搜索与表格 ----------

    def _pick_option(self, text: str, timeout: float = 10) -> Locator:
        """下拉项：Element Plus 的下拉面板常驻 DOM，挑当前可见的那一项。"""
        expr = self.OPTION_DROPDOWN.replace("{text}", text)
        end = time.time() + timeout
        while time.time() < end:
            for el in self.locator(expr).all():
                if el.is_visible():
                    return el
            time.sleep(0.3)
        raise AssertionError(f"下拉里没有可见的选项：{text}")

    def search(self, name: str = "", status_text: str = ""):
        if name:
            self.type_text(self.INPUT_NAME, name)
        if status_text:
            self.click(self.SELECT_STATUS)
            self._pick_option(status_text).click()
            self.wait_hidden(".el-select-dropdown", timeout=5)
        self.click(self.BTN_SEARCH)

    def get_project_status(self, project_name: str) -> str:
        """获取指定项目的状态标签文字（按表头「状态」定位列，不再写死列号）"""
        idx = column_index_css(self.page, HEADER_TH, "状态", 4) or 4
        loc = self.ROW_STATUS.replace("{project_name}", project_name).replace("{index}", str(idx))
        return self.text_of(loc)

    def click_row_action(self, project_name: str, btn_text: str):
        """点击表格行内的操作按钮（如：任务、缺陷、编辑、成员、关闭）"""
        loc = self.ROW_ACTION_BTN.replace("{project_name}", project_name).replace("{btn_text}", btn_text)
        self.click(loc)

    def is_row_action_exist(self, project_name: str, btn_text: str) -> bool:
        """判断某行是否存在特定的操作按钮（用于测试权限隔离）"""
        loc = self.ROW_ACTION_BTN.replace("{project_name}", project_name).replace("{btn_text}", btn_text)
        return self.is_visible(loc, timeout=2)

    # ---------- 新建/编辑项目弹窗 ----------

    def fill_project_form(self, name: str = None, desc: str = None, owner: str = None, members: list[str] = None):
        """填写项目表单。owner 仅 ADMIN 可见；members 是列表"""
        if name is not None:
            self.type_text(self.DIALOG_INPUT.replace("{label}", "项目名称"), name)
        if desc is not None:
            self.type_text(self.DIALOG_TEXTAREA.replace("{label}", "描述"), desc)

        if owner:
            self.click(self.DIALOG_SELECT.replace("{label}", "负责人"))
            self._pick_option(owner).click()
            self.wait_hidden(".el-select-dropdown", timeout=5)

        if members:
            self.click(self.DIALOG_SELECT.replace("{label}", "项目成员"))
            for member in members:
                self._pick_option(member).click()
                print(f"[PROJECT-FORM] 已选中成员 {member}")
            # 多选下拉选完仍是展开的，会盖住底部「确定」按钮：先按 ESC 收起，再等面板消失
            self.page.keyboard.press("Escape")
            try:
                self.wait_hidden(".el-select-dropdown", timeout=3)
            except Exception:
                print("[PROJECT-FORM] ⚠️ 成员下拉未在 3 秒内收起，继续")

    def submit_project_dialog(self):
        """点「确定」。用 DOM 里的 click() 触发，避免残留的下拉气泡挡住按钮。"""
        btn = self.visible(self.DIALOG_BTN_SUBMIT, timeout=10)
        btn.scroll_into_view_if_needed()
        btn.evaluate("node => node.click()")

    # ---------- 成员管理弹窗 ----------

    def get_member_count(self) -> int:
        """获取现有成员标签的数量"""
        self.visible(self.MEMBER_DIALOG_LABEL)
        return self.count(self.MEMBER_TAGS)

    def is_member_exist(self, name: str) -> bool:
        """判断成员弹窗中是否存在特定名字的标签"""
        return self.is_visible(self.MEMBER_TAG_BY_NAME.replace("{name}", name), timeout=2)

    def add_members(self, members: list[str]):
        """在成员弹窗中添加新成员"""
        self.click(self.MEMBER_ADD_SELECT)
        for member in members:
            self._pick_option(member).click()
        # 点击空白处收起下拉框
        self.visible(self.MEMBER_DIALOG_LABEL).click()
        self.click(self.BTN_MEMBER_ADD)

    def remove_member(self, name: str):
        """点击成员标签上的 x 号移除成员"""
        # Element Plus 的关闭图标在 el-tag 内部的 .el-tag__close
        self.click(
            "xpath=//div[contains(@class,'member-dialog__tags')]"
            f"//span[contains(., '{name}')]/i[contains(@class,'el-tag__close')]"
        )

    def is_member_readonly(self) -> bool:
        """判断成员弹窗是否为只读模式（项目已关闭）"""
        return self.is_visible(self.MEMBER_READONLY_TIP, timeout=2)

    # ---------- 确认框 ----------

    def wait_dialogs_closed(self, timeout: float = 15) -> bool:
        """等所有项目弹窗（新建 / 编辑 / 成员）都关掉，供用例在提交后断言。

        弹窗是 destroy-on-close：刚查到元素它就被销毁了，这里只统计「可见」的弹窗。
        """
        try:
            expect(self.page.locator(".el-dialog:visible")).to_have_count(0, timeout=timeout * 1000)
            return True
        except Exception:
            raise AssertionError(f"{timeout}s 内项目弹窗仍未关闭")

    def confirm_message_box(self):
        self.visible(self.MSG_BOX)
        self.click(self.MSG_BOX_CONFIRM)
        self.wait_hidden(self.MSG_BOX, timeout=5)
