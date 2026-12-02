"""任务看板 POM（Playwright）。

源码是 src/views/task/TaskBoard.vue。
涵盖了状态流转、筛选、居中详情弹窗与多个操作弹窗。

定位器全部是字符串：CSS 直接写，XPath 用 ``xpath=`` 前缀，
带占位符的模板（``{title}`` / ``{btn_text}`` / ``{label}`` …）在调用处用 ``_tpl`` 替换。
"""
from __future__ import annotations

import time

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage
from utils.table_utils import cell_text_text, column_index_css

DROPDOWN = ".el-select-dropdown"


def _tpl(template: str, **kwargs) -> str:
    """把 ``{title}`` 这类占位符填进定位器模板。"""
    for key, value in kwargs.items():
        template = template.replace("{" + key + "}", str(value))
    return template


class TaskBoardPage(BasePage):
    # ================= 1. 顶部与筛选区 =================
    HEADER_NAME = ".page-title"
    READONLY_TIP = ".board-readonly-tip"

    FILTER_INPUT_KEYWORD = ".filter-form input[placeholder='请输入标题关键字']"
    FILTER_SELECT_STATUS = (
        "xpath=//form[contains(@class,'filter-form')]//div[contains(@class,'el-form-item')]"
        "[.//label[normalize-space()='状态']]//div[contains(@class,'el-select')]"
    )
    FILTER_SELECT_ASSIGNEE = (
        "xpath=//form[contains(@class,'filter-form')]//div[contains(@class,'el-form-item')]"
        "[.//label[normalize-space()='负责人']]//div[contains(@class,'el-select')]"
    )
    OPTION_DROPDOWN = "xpath=//li[contains(@class,'el-select-dropdown__item')]//span[text()='{text}']"

    BTN_SEARCH = "xpath=//form[contains(@class,'filter-form')]//button[contains(., '查询')]"
    BTN_RESET = "xpath=//form[contains(@class,'filter-form')]//button[contains(., '重置')]"
    BTN_CREATE = "xpath=//div[contains(@class,'page-actions')]//button[contains(., '新建任务')]"
    BTN_REFRESH = "xpath=//div[contains(@class,'page-actions')]//button[contains(., '刷新')]"

    # ================= 2. 表格区域 =================
    TABLE_HEADER_TH = ".el-table__header th"
    TASK_ROW_TITLE = "xpath=//span[contains(@class,'task-title-link') and normalize-space(.)='{title}']"
    TASK_ROW_ACTION = (
        "xpath=//tr[.//span[contains(@class,'task-title-link') and normalize-space(.)='{title}']]"
        "//button[contains(., '{btn_text}')]"
    )
    # 状态列：列号由 get_task_status 按表头动态算，模板里的 {index} 由调用处填
    TASK_ROW_STATUS = (
        "xpath=//tr[.//span[contains(@class,'task-title-link') and normalize-space(.)='{title}']]"
        "/td[{index}]//span[contains(@class,'el-tag')]"
    )
    # 整行：按标题定位 tr，供按表头取任意单元格（任务描述、创建时间等）
    TASK_ROW_TR = "xpath=//tr[.//span[contains(@class,'task-title-link') and normalize-space(.)='{title}']]"

    # ================= 3. 新建任务弹窗 =================
    CREATE_DIALOG_TITLE = (
        "xpath=//div[contains(@class,'el-dialog')]"
        "//span[contains(@class,'el-dialog__title') and contains(., '新建任务')]"
    )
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
    DIALOG_FILE_UPLOAD = ".el-dialog input[type='file']"
    DIALOG_BTN_SUBMIT = "xpath=//*[contains(@class,'el-dialog__footer')]//button[contains(., '确定')]"
    DIALOG_BTN_CANCEL = "xpath=//*[contains(@class,'el-dialog__footer')]//button[contains(., '取消')]"

    # 日期选择弹窗 popper
    DATETIME_POPPER = ".el-date-picker__popper"

    # ================= 4. 任务详情弹窗 =================
    # 详情已从右侧抽屉改成居中弹窗（class="task-detail-dialog"），
    # 底部动作按钮全部搬到列表「操作」列，弹窗里只剩内容（无动作时连 footer 都不渲染）。
    DETAIL_DIALOG = ".task-detail-dialog"
    DRAWER_TITLE = ".task-detail__title"
    DRAWER_HINT = ".task-detail-dialog .drawer-footer__hint"
    DRAWER_CLOSE_BTN = ".task-detail-dialog .el-dialog__headerbtn"
    DRAWER_BLOCK_CARD = ".block-card"

    # ================= 5. 全局确认框 (MessageBox) =================
    MSG_BOX = ".el-message-box"
    MSG_BOX_CONFIRM = ".el-message-box__btns .el-button--primary"

    # ================= 6. 全局 el-message 提示 =================
    EL_MESSAGE = ".el-message"
    EL_MESSAGE_TEXT = "xpath=//div[contains(@class,'el-message')]//p[normalize-space()='{msg}']"
    EL_MESSAGE_TEXT_CONTAINS = "xpath=//div[contains(@class,'el-message')]//p[contains(normalize-space(.),'{msg}')]"

    # ================= 7. 各种操作弹窗 =================
    ACTION_DIALOG_TEXTAREA = (
        "xpath=//div[contains(@class,'el-dialog')]//label[contains(., '{label}')]"
        "/following-sibling::div//textarea"
    )
    ACTION_DIALOG_SUBMIT = "xpath=//*[contains(@class,'el-dialog__footer')]//button[contains(., '{btn_text}')]"
    ACTION_DIALOG = (
        "xpath=//div[contains(@class,'el-dialog')]"
        "[.//span[contains(@class,'el-dialog__title') and contains(., '{title}')]]"
    )
    ACTION_DIALOG_ITEM = (
        "xpath=//div[contains(@class,'el-form-item')]"
        "[.//label[contains(normalize-space(.), '{label}')]]"
    )

    # ================= 页面初始化 =================
    def open(self, project_id: int) -> None:
        """通过项目 ID 打开看板"""
        self.open_path(f"/projects/{project_id}/board")
        self.visible(self.HEADER_NAME)

    def is_readonly(self) -> bool:
        """判断项目是否已关闭（只读）"""
        return self.is_visible(self.READONLY_TIP, timeout=2)

    # ================= 内部工具 =================
    def _column_index(self, header_text: str, default: int = 2) -> int:
        """按表头文字找列号（1 起）。表头还没渲染出来时用 default。"""
        return column_index_css(self.page, self.TABLE_HEADER_TH, header_text, default)

    def _pick_option(self, text: str, timeout: float = 10) -> Locator:
        """选下拉项：先精确匹配，失败再退化成包含匹配（容忍全角括号 / 空格）。

        Element Plus 的下拉面板常驻 DOM，每次展开都会新增一个面板、旧的留在 DOM 里
        display:none，所以不能直接取 first，要挑「当前可见」的那一项。
        """
        exact = (
            "xpath=//li[contains(@class,'el-select-dropdown__item')]"
            f"//span[normalize-space(text())='{text}']"
        )
        loose = (
            "xpath=//li[contains(@class,'el-select-dropdown__item')]"
            f"[.//span[contains(normalize-space(.),'{text}')]]"
        )
        locators = [exact, loose]
        for locator_expr in locators:
            end = time.time() + timeout
            while time.time() < end:
                for el in self.locator(locator_expr).all():
                    if el.is_visible():
                        return el
                time.sleep(0.3)
        raise AssertionError(f"下拉里没有可见的选项：{text}")

    def _close_dropdown(self) -> None:
        """下拉选完等面板收起，避免盖住后面的按钮。"""
        expect(self.loc(DROPDOWN).first).to_be_hidden(timeout=5000)

    # ================= 筛选操作 =================
    def search(self, keyword: str = "", status: str = "", assignee: str = ""):
        if keyword:
            self.type_text(self.FILTER_INPUT_KEYWORD, keyword)
        if status:
            self.click(self.FILTER_SELECT_STATUS)
            self._pick_option(status).click()
            self._close_dropdown()
        if assignee:
            self.click(self.FILTER_SELECT_ASSIGNEE)
            self._pick_option(assignee).click()
            self._close_dropdown()
        self.click(self.BTN_SEARCH)

    def reset(self):
        self.click(self.BTN_RESET)

    def refresh(self):
        self.click(self.BTN_REFRESH)

    # ================= 表格与行内操作 =================
    def get_task_status(self, title: str, timeout: float = 10) -> str:
        """获取列表中指定任务的当前状态（列号按表头「状态」动态算）"""
        idx = self._column_index("状态", 2)
        loc = _tpl(self.TASK_ROW_STATUS, title=title, index=idx)
        return self.text_of(loc, timeout=timeout)

    def get_row_title(self, title: str, timeout: float = 10) -> str:
        """等任务行出现并返回标题文本。"""
        return self.text_of(_tpl(self.TASK_ROW_TITLE, title=title), timeout=timeout)

    def wait_task_status(self, title: str, expect_value: str, timeout: float = 15) -> str:
        """轮询等列表状态变成 expect_value（操作后列表是异步刷新的）。

        超时返回最后读到的值，交给用例 assert，报错信息里能带出实际状态。
        """
        deadline = timeout
        try:
            expect(self.loc(_tpl(self.TASK_ROW_STATUS, title=title,
                                 index=self._column_index("状态", 2))).first) \
                .to_have_text(expect_value, timeout=deadline * 1000)
        except Exception:
            pass
        try:
            return self.get_task_status(title, timeout=2)
        except Exception:
            return "<取不到状态>"

    def click_task_title(self, title: str):
        """点击表格中的任务标题，打开任务详情弹窗"""
        self.click(_tpl(self.TASK_ROW_TITLE, title=title))
        self.visible(self.DETAIL_DIALOG)

    def click_row_action(self, title: str, btn_text: str):
        """点击表格某行的操作按钮（详情 / 接受 / 拒绝 / 提交 / 通过 / 驳回 / 阻塞 / 延期 / 恢复 / 删除）

        这些动作已经全部搬到列表「操作」列，详情弹窗里不再有动作按钮。
        """
        self.click(_tpl(self.TASK_ROW_ACTION, title=title, btn_text=btn_text))

    def get_row_action_texts(self, title: str) -> list:
        """取某一行「操作」列里所有按钮的文案，用于断言权限（DEV 不该有删除等）。"""
        row = self.visible(_tpl(self.TASK_ROW_TR, title=title))
        texts = []
        for btn in row.locator("button").all():
            t = " ".join(btn.inner_text().split())
            if t:
                texts.append(t)
        return texts

    # ================= 表头 / 单元格读取 =================
    def get_headers(self) -> list:
        """当前表格的表头文本（顺序即真实列顺序，插列/删列不用改用例）。"""
        headers = []
        for th in self.locator(self.TABLE_HEADER_TH).all():
            text = " ".join(th.inner_text().split())
            if text:
                headers.append(text)
        return headers

    def get_row_cell(self, title: str, header: str) -> str:
        """按表头文字取某行的单元格文本（如 get_row_cell(title, "任务描述")）。"""
        idx = self._column_index(header, 0)
        assert idx, f"表头里找不到「{header}」，当前表头：{self.get_headers()}"
        row = self.visible(_tpl(self.TASK_ROW_TR, title=title))
        return cell_text_text(row, idx)

    # ================= 新建任务 =================
    def open_create_dialog(self):
        self.click(self.BTN_CREATE)
        self.visible(self.CREATE_DIALOG_TITLE)

    def fill_create_form(self, title: str, assignee_name: str, deadline: str = "", desc: str = "",
                         priority: str = "中"):
        """
        填写新建任务表单

        :param title: 任务标题
        :param assignee_name: 下拉展示文本，例如 "张开发 (开发)"
        :param deadline: 截止日期 YYYY-MM-DD
        :param desc: 任务描述
        :param priority: 优先级：高 / 中 / 低
        """
        self.fill_js(_tpl(self.DIALOG_INPUT, label="标题"), title, timeout=8)

        if desc:
            self.fill_js(_tpl(self.DIALOG_TEXTAREA, label="描述"), desc, timeout=8)

        if priority:
            self.click(_tpl(self.DIALOG_SELECT, label="优先级"))
            self._pick_option(priority).click()
            self._close_dropdown()

        self.click(_tpl(self.DIALOG_SELECT, label="指派给"))
        self._pick_option(assignee_name).click()
        self._close_dropdown()

        if deadline:
            self.fill_js(_tpl(self.DIALOG_INPUT, label="截止日期"), deadline, timeout=8)
            self.wait_hidden(self.DATETIME_POPPER, timeout=5)

    def submit_create(self):
        """提交新建任务弹窗"""
        btn = self.visible("xpath=//div[@role='dialog']//span[normalize-space()='确定']/parent::button")
        btn.evaluate("node => node.click()")

    # ================= 详情弹窗交互 =================
    def get_drawer_hint(self, timeout: float = 5) -> str:
        """获取详情弹窗底部的说明文案（如：等待项目经理审核）。

        模板是 `<template v-if="drawerHint" #footer>`，只有确实需要解释
        「为什么没有可用动作」时才渲染；否则拿不到元素，这里返回空串不抛异常。
        """
        try:
            return self.text_of(self.DRAWER_HINT, timeout=timeout)
        except Exception:
            return ""

    def close_drawer(self, timeout: float = 10):
        """关闭任务详情弹窗（点右上角关闭按钮，失败退化成 ESC）"""
        try:
            self.click(self.DRAWER_CLOSE_BTN)
        except Exception:
            self.page.keyboard.press("Escape")
        self.wait_hidden(self.DETAIL_DIALOG, timeout)

    # ================= 弹窗操作 =================
    def submit_action_dialog(self, label: str, reason: str, submit_btn_text: str):
        """通用处理操作类弹窗（如填拒绝原因后确认）"""
        if reason:
            self.type_text(_tpl(self.ACTION_DIALOG_TEXTAREA, label=label), reason)
        self.click(_tpl(self.ACTION_DIALOG_SUBMIT, btn_text=submit_btn_text))

    # ---------- 动作弹窗的通用读写（拒绝 / 提交 / 阻塞 / 审核不通过 / 延期共用） ----------
    def action_dialog(self, title_keyword: str, timeout: float = 10) -> Locator:
        """按标题拿到当前可见的动作弹窗（拒绝任务 / 提交任务 / 标记任务阻塞 …）"""
        return self.visible(_tpl(self.ACTION_DIALOG, title=title_keyword), timeout=timeout)

    def _field_in_item(self, item: Locator, css: str):
        for el in item.locator(css).all():
            if el.is_visible():
                return el
        return None

    def set_dialog_text(self, title_keyword: str, label: str, value: str):
        """在动作弹窗里按字段名填文本：先找 textarea，没有就退到 input。"""
        dialog = self.action_dialog(title_keyword)
        item = dialog.locator(_tpl(self.ACTION_DIALOG_ITEM, label=label)).first
        el = self._field_in_item(item, "textarea") or self._field_in_item(item, "input")
        assert el is not None, f"弹窗「{title_keyword}」里找不到字段「{label}」"
        el.scroll_into_view_if_needed()
        el.evaluate(
            """(node, value) => {
                const proto = node.tagName === 'TEXTAREA'
                    ? window.HTMLTextAreaElement.prototype
                    : window.HTMLInputElement.prototype;
                Object.getOwnPropertyDescriptor(proto, 'value').set.call(node, value);
                node.dispatchEvent(new Event('input', { bubbles: true }));
                node.dispatchEvent(new Event('change', { bubbles: true }));
            }""",
            value,
        )
        return True

    def set_dialog_number(self, title_keyword: str, label: str, value: str):
        """el-input-number 也是 input，复用文本写入即可（v-model 会收到字符串并转换）"""
        return self.set_dialog_text(title_keyword, label, str(value))

    def set_dialog_datetime(self, title_keyword: str, label: str, value: str):
        """el-date-picker（type=datetime）：聚焦 → 全选清空 → 键入 → 回车提交。

        直接改 value 不触发 Vue 的解析、日期面板也不会 commit，
        所以这里模拟真实键入 + Enter。
        """
        dialog = self.action_dialog(title_keyword)
        item = dialog.locator(_tpl(self.ACTION_DIALOG_ITEM, label=label)).first
        inp = self._field_in_item(item, "input")
        assert inp is not None, f"弹窗「{title_keyword}」里找不到日期字段「{label}」"
        inp.click()
        inp.press("Control+a")
        inp.press("Delete")
        inp.type(value, delay=10)
        inp.press("Enter")
        return True

    def click_dialog_button(self, title_keyword: str, btn_text: str):
        """点动作弹窗底部按钮（确认拒绝 / 提交 / 确认阻塞 / 确认不通过 / 确认延期）"""
        dialog = self.action_dialog(title_keyword)
        btn = dialog.locator(
            f"xpath=.//*[contains(@class,'el-dialog__footer')]"
            f"//button[contains(normalize-space(.), '{btn_text}')]"
        ).first
        btn.scroll_into_view_if_needed()
        btn.click()

    def wait_dialog_closed(self, title_keyword: str, timeout: float = 12) -> bool:
        try:
            expect(self.loc(_tpl(self.ACTION_DIALOG, title=title_keyword)).first) \
                .to_be_hidden(timeout=timeout * 1000)
            return True
        except Exception:
            return False

    # ---------- 语义化动作：把「点行内按钮 + 填弹窗 + 确认」收成一步 ----------
    def accept_task(self, title: str):
        self.click_row_action(title, "接受")

    def reject_task(self, title: str, reason: str):
        self.click_row_action(title, "拒绝")
        self.set_dialog_text("拒绝任务", "拒绝原因", reason)
        self.click_dialog_button("拒绝任务", "确认拒绝")

    def submit_task(self, title: str, desc: str, hours: float = 1.0, desc_label: str = "说明"):
        """提交任务。desc_label 随角色变：DEV 是「可测版本说明」，QA 是「质量结论」。"""
        self.click_row_action(title, "提交")
        self.set_dialog_number("提交任务", "消耗工时", hours)
        self.set_dialog_text("提交任务", desc_label, desc)
        self.click_dialog_button("提交任务", "提交")

    def block_task(self, title: str, reason: str, restart_time: str, hours: float = 1.0):
        self.click_row_action(title, "阻塞")
        self.set_dialog_text("标记任务阻塞", "阻塞原因", reason)
        self.set_dialog_datetime("标记任务阻塞", "预计重启时间", restart_time)
        self.set_dialog_number("标记任务阻塞", "消耗工时", hours)
        self.click_dialog_button("标记任务阻塞", "确认阻塞")

    def approve_task(self, title: str):
        """审核通过：行内「通过」→ Element Plus 确认框「是否确认审核通过？」"""
        self.click_row_action(title, "通过")
        self.confirm_message_box()

    def restart_task(self, title: str):
        """恢复（解除阻塞）：行内「恢复」→ 确认框「确认恢复」，任务回到阻塞前状态"""
        self.click_row_action(title, "恢复")
        self.confirm_message_box()

    # ================= 确认框操作 =================
    def confirm_message_box(self):
        """处理全局的确认框（如审核通过确认、恢复任务确认）"""
        self.visible(self.MSG_BOX)
        self.click(self.MSG_BOX_CONFIRM)
        self.wait_hidden(self.MSG_BOX, timeout=5)

    # ================= 补充方法 =================
    def cancel_create_dialog(self):
        """取消新建任务弹窗"""
        self.click(self.DIALOG_BTN_CANCEL)
        self.wait_hidden(self.CREATE_DIALOG_TITLE)

    def task_exists_on_board(self, title: str, timeout: float = 10) -> bool:
        """判断看板上是否存在指定标题任务，断言用"""
        return self.is_visible(_tpl(self.TASK_ROW_TITLE, title=title), timeout=timeout)

    def wait_message(self, msg: str, timeout: float = 10, exact: bool = True) -> Locator:
        """等待 ElementPlus 全局 el-message 提示出现。

        exact=True  → 文本完全相等（推荐，能抓到文案不一致）
        exact=False → 只用包含匹配（文案会带后缀时用，如「已接受任务，开始处理吧」）
        """
        template = self.EL_MESSAGE_TEXT if exact else self.EL_MESSAGE_TEXT_CONTAINS
        return self.visible(_tpl(template, msg=msg), timeout=timeout)

    def wait_message_disappear(self, msg: str, timeout: float = 10):
        """等待全局提示消失"""
        self.wait_hidden(_tpl(self.EL_MESSAGE_TEXT, msg=msg), timeout=timeout)

    def wait_row(self, title: str, timeout: float = 10) -> Locator:
        """等待任务行标题元素可见，返回元素"""
        return self.visible(_tpl(self.TASK_ROW_TITLE, title=title), timeout=timeout)
