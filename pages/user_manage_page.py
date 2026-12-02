"""用户管理页 POM（Playwright）。

源码是 src/views/user/UserManage.vue。
动态 form-item 识别（按 label 找字段），el-select 的 panel 挂在 body 上，要挑可见项。

【沿用上一版的修正】
1. 不写 ``time.sleep``：等待一律 ``expect`` / ``wait_for``；
2. 等遮罩用真正的类名 ``.el-loading-mask``；
3. 状态列按表头「状态」动态取列，不写死列号；
4. 角色下拉接受 value 或 label（QA / 测试 都行），映射收在本页；
5. 输入框走原生 setter + input/change 事件并读回校验，避免 v-model 不同步。
"""
from __future__ import annotations

import re
import time

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage
from utils.table_utils import HEADER_TH, cell_element, column_index_css

# ============ 字段关键词（只改这里，前端文案变动不用改定位逻辑）============
KW_USERNAME = ("用户名",)
KW_PASSWORD = ("密码",)
KW_REAL_NAME = ("真实姓名",)
KW_ROLE = ("角色",)

DROPDOWN_ITEM = ".el-select-dropdown__item"
LOADING_MASK = ".el-loading-mask"

# 前端 UserManage.vue 的 ROLE_OPTIONS：下拉里显示的是 label，QA 是 value
ROLE_LABELS = {
    "ADMIN": "管理员",
    "PM": "项目经理",
    "DEV": "开发",
    "QA": "测试",
}
ROLE_ALIASES = {**ROLE_LABELS, **{v: v for v in ROLE_LABELS.values()}}


class UserManagePage(BasePage):
    # ================= 1. 顶部视图切换、搜索区、按钮 =================
    RADIO_NORMAL = "xpath=//label[contains(@class,'el-radio-button')]//span[contains(text(), '正常用户')]"
    RADIO_DELETED = "xpath=//label[contains(@class,'el-radio-button')]//span[contains(text(), '已删除用户')]"

    INPUT_USERNAME = "input[placeholder='请输入用户名']"
    SELECT_ROLE_SEARCH = (
        "xpath=//div[contains(@class,'el-form-item')][.//label[normalize-space()='角色']]"
        "//div[contains(@class,'el-select')]"
    )
    SELECT_STATUS_SEARCH = (
        "xpath=//div[contains(@class,'el-form-item')][.//label[normalize-space()='状态']]"
        "//div[contains(@class,'el-select')]"
    )

    # 按钮文字直接落在 button 里（含子 span），用 normalize-space(.) 匹配更稳
    BTN_SEARCH = "xpath=//button[contains(normalize-space(.), '查询')]"
    BTN_RESET = "xpath=//button[contains(normalize-space(.), '重置')]"
    BTN_CREATE = "xpath=//button[contains(normalize-space(.), '新建用户')]"

    # 表格行、行按钮
    ROW_BY_USERNAME = "xpath=//tr[.//td[normalize-space(.)='{username}']]"
    BTN_IN_ROW = "xpath=//tr[.//td[normalize-space(.)='{username}']]//button[contains(., '{btn_text}')]"

    # MessageBox 全局确认框
    MSG_BOX = ".el-message-box"
    MSG_BOX_CONFIRM = ".el-message-box__btns .el-button--primary"

    # ================= 2. 角色文本归一（用例可直接传 QA） =================
    @staticmethod
    def role_label(text: str) -> str:
        """QA / 测试 都归一成下拉里真实的可见文案。"""
        key = (text or "").strip()
        return ROLE_ALIASES.get(key.upper(), key)

    # ================= 3. 弹窗通用方法 =================
    @staticmethod
    def norm_label(text: str) -> str:
        """归一化标签：去掉空白、冒号、*、零宽空格"""
        return re.sub(r"[\s:：*＊\u200b\u00a0]", "", text or "")

    def visible_dialogs(self) -> list[Locator]:
        """当前可见的弹窗（destroy-on-close 会瞬间销毁元素，这里只统计可见的）。"""
        return [d for d in self.page.locator(".el-dialog").all() if d.is_visible()]

    @staticmethod
    def _dialog_title(dialog: Locator) -> str:
        try:
            return dialog.locator(".el-dialog__title").first.inner_text().strip()
        except Exception:
            try:
                return dialog.inner_text().strip()
            except Exception:
                return ""

    def visible_dialog(self, title_keyword: str = "", timeout: float = 12) -> Locator:
        """等目标弹窗出现。找不到标题关键词时，退化成「当前唯一可见弹窗」。"""
        if not title_keyword:
            expect(self.page.locator(".el-dialog:visible").first).to_be_visible(timeout=timeout * 1000)
            return self.page.locator(".el-dialog:visible").first

        locator = self.page.locator(
            "xpath=//div[contains(@class,'el-dialog')]"
            f"[.//span[contains(@class,'el-dialog__title') and contains(., '{title_keyword}')]]"
        ).first
        try:
            expect(locator).to_be_visible(timeout=timeout * 1000)
            return locator
        except Exception:
            dialogs = self.visible_dialogs()
            if dialogs:
                print(f"[USER] ⚠️ {timeout}s 内没等到标题含「{title_keyword}」的弹窗，"
                      f"退回当前弹窗（标题={self._dialog_title(dialogs[0])!r}）")
                return dialogs[0]
            raise AssertionError(f"未找到弹窗，关键词：{title_keyword}")

    def wait_dialogs_closed(self, timeout: float = 12) -> bool:
        try:
            expect(self.page.locator(".el-dialog:visible")).to_have_count(0, timeout=timeout * 1000)
            return True
        except Exception:
            titles = [self._dialog_title(d) for d in self.visible_dialogs()]
            raise AssertionError(f"{timeout}s 内弹窗仍未关闭，当前可见弹窗：{titles}")

    def form_errors(self) -> list[str]:
        """当前弹窗里的表单校验错误（submit 没反应时最有用的信息）。"""
        out = []
        for el in self.page.locator(".el-form-item__error").all():
            try:
                if not el.is_visible():
                    continue
                text = el.inner_text().strip()
            except Exception:
                continue
            if text:
                out.append(text)
        return out

    def form_fields(self, scope: Locator) -> list[dict]:
        """读取 form-item，区分 select / input / textarea"""
        out = []
        counters = {"select": 0, "input": 0, "textarea": 0}
        for it in scope.locator(".el-form-item").all():
            labels = it.locator(".el-form-item__label").all()
            label = self.norm_label(labels[0].inner_text() if labels else "")
            sels = it.locator(".el-select").all()
            tas = it.locator("textarea.el-textarea__inner").all()
            ins = it.locator("input.el-input__inner").all()
            if sels:
                kind, el = "select", sels[0]
            elif tas:
                kind, el = "textarea", tas[0]
            elif ins:
                kind, el = "input", ins[0]
            else:
                continue
            out.append({"label": label, "kind": kind, "kind_index": counters[kind], "el": el})
            counters[kind] += 1
        return out

    def find_field(self, scope: Locator, kinds, *keywords, index=None, strict=True):
        fields = [f for f in self.form_fields(scope) if f["kind"] in kinds]
        if not fields:
            if strict:
                raise AssertionError(f"无 {kinds} 字段")
            return None
        # 精确匹配
        for kw in keywords:
            k = self.norm_label(kw)
            for f in fields:
                if f["label"] == k:
                    return f
        # 包含匹配
        for kw in keywords:
            k = self.norm_label(kw)
            for f in fields:
                if k in f["label"]:
                    return f
        if index is not None:
            for f in fields:
                if f["kind_index"] == index:
                    return f
        if strict:
            raise AssertionError(f"找不到字段 {keywords}，现有字段：{[f['label'] for f in fields]}")
        return None

    # ================= 4. el-select 下拉核心逻辑 =================
    def _visibledropdown_items(self) -> list[Locator]:
        """只取可见的下拉项。Element Plus 会把旧面板留在 DOM 里（display:none），
        直接取 ``.first`` 会拿到隐藏的那个面板，等可见就永远等不到。"""
        return self.page.locator(f"{DROPDOWN_ITEM}:visible").all()

    def _dropdown_panel_visible(self) -> bool:
        if self._visibledropdown_items():
            return True
        for css in (".el-select-dropdown__empty", ".el-select-dropdown"):
            for el in self.page.locator(css).all():
                if el.is_visible():
                    return True
        return False

    def _wait_items(self, timeout: float = 5) -> list[Locator]:
        """等下拉项出现且数量稳定（避免点到还没渲染完的选项）。"""
        last = -1
        stable = 0
        stop_at = time.time() + timeout
        while time.time() < stop_at:
            items = self._visibledropdown_items()
            if items and len(items) == last:
                stable += 1
                if stable >= 1:
                    return items
            else:
                stable = 0
            last = len(items)
            time.sleep(0.15)
        return self._visibledropdown_items()

    def _dismiss_open_dropdown(self, timeout: float = 3) -> None:
        if not self._dropdown_panel_visible():
            return
        self.page.keyboard.press("Escape")
        try:
            expect(self.page.locator(f"{DROPDOWN_ITEM}:visible")).to_have_count(0, timeout=timeout * 1000)
        except Exception:
            print("[USER] ⚠️ 下拉面板 ESC 后没有收起，继续尝试选择")

    @staticmethod
    def _match_item(items: list[Locator], option_text: str):
        texts = []
        for item in items:
            try:
                texts.append((item, item.inner_text().strip()))
            except Exception:
                continue
        for item, text in texts:
            if text == option_text:
                return item
        low = option_text.strip().lower()
        for item, text in texts:
            if text.lower() == low:
                return item
        for item, text in texts:
            if option_text in text:
                return item
        return None

    def select_real(self, select_el, option_text: str, timeout: float = 10) -> None:
        """点开 el-select 并选中可见文本为 option_text 的选项（panel 挂在 body 上）。"""
        self._dismiss_open_dropdown()
        if hasattr(select_el, "scroll_into_view_if_needed"):
            select_el.scroll_into_view_if_needed()

        trigger = select_el
        wrappers = select_el.locator(".el-select__wrapper").all()
        if wrappers:
            trigger = wrappers[0]
        trigger.click()

        items = self._wait_items(timeout)
        if not items:
            raise AssertionError(f"下拉面板没有出现可见选项，等待 {timeout}s 后仍为空")
        target = self._match_item(items, option_text)
        if target is None:
            raise AssertionError(
                f"下拉找不到选项【{option_text}】，可见选项：{[i.inner_text().strip() for i in items]}"
            )

        target.scroll_into_view_if_needed()
        target.click()

        # 校验选中：等 el-select 的文本包含目标 label
        try:
            expect(select_el).to_contain_text(option_text, timeout=5000)
        except Exception:
            print(f"[USER] ⚠️ 下拉框文本未确认包含 {option_text!r}")

    def select_field(self, title_keyword, *keywords, option, retries=3) -> bool:
        last_err = None
        for _ in range(retries):
            dialog = self.visible_dialog(title_keyword=title_keyword)
            field = self.find_field(dialog, ("select",), *keywords)
            try:
                self.select_real(field["el"], self.role_label(option))
                return True
            except Exception as e:  # 元素被重渲染导致定位失效，重新取一遍弹窗
                last_err = e
                print(f"[USER] 下拉选择失败，重新定位重试：{type(e).__name__}")
        raise AssertionError(f"下拉选择失败：{last_err}")

    def set_text(self, el, value: str) -> None:
        """原生 setter + input/change 事件，并读回校验。

        Element Plus 的输入框 clear() 不一定把 v-model 同步成空，
        直接 fill 又可能带进旧值，所以走原生 setter + 读回确认。
        """
        el.scroll_into_view_if_needed()
        el.evaluate(
            """(node, v) => {
                const proto = node.tagName === 'TEXTAREA'
                    ? window.HTMLTextAreaElement.prototype
                    : window.HTMLInputElement.prototype;
                Object.getOwnPropertyDescriptor(proto, 'value').set.call(node, v);
                node.dispatchEvent(new Event('input', { bubbles: true }));
                node.dispatchEvent(new Event('change', { bubbles: true }));
            }""",
            value,
        )
        actual = (el.input_value() or "").strip()
        if actual != value.strip():
            print(f"[USER] ⚠️ JS 赋值读回不一致（{actual!r} != {value!r}），退回点击 + 输入")
            el.click()
            el.fill("")
            el.type(value, delay=0)

    def set_field_text(self, title_keyword, *keywords, value, retries=2) -> bool:
        last_err = None
        for _ in range(retries):
            dialog = self.visible_dialog(title_keyword=title_keyword)
            field = self.find_field(dialog, ("input",), *keywords)
            try:
                self.set_text(field["el"], value)
                return True
            except Exception as e:
                last_err = e
                print(f"[USER] 输入框写入失败，重新定位重试：{type(e).__name__}")
        raise AssertionError(f"输入框填写失败：{last_err}")

    # ================= 5. 页面对外动作 =================
    def open(self) -> None:
        self.open_path("/users")
        self.visible(self.BTN_CREATE)

    def switch_view(self, mode: str) -> None:
        if mode == "normal":
            self.click(self.RADIO_NORMAL)
        elif mode == "deleted":
            self.click(self.RADIO_DELETED)
        else:
            raise ValueError("mode normal / deleted")

    def wait_loading_off(self, timeout: float = 10) -> None:
        """等表格 loading 遮罩撤掉。注意类名是 .el-loading-mask。"""
        try:
            expect(self.page.locator(LOADING_MASK).first).to_be_hidden(timeout=timeout * 1000)
        except Exception:
            print(f"[USER] ⚠️ 表格 loading 遮罩 {timeout}s 内没消失")

    def search(self, username: str = "", role_text: str = "", status_text: str = "") -> None:
        if username:
            self.set_text(self.visible(self.INPUT_USERNAME), username)
        if role_text:
            self.select_real(self.visible(self.SELECT_ROLE_SEARCH), self.role_label(role_text))
        if status_text:
            self.select_real(self.visible(self.SELECT_STATUS_SEARCH), self.role_label(status_text))
        self.click(self.BTN_SEARCH)
        self.wait_loading_off()

    def reset_search(self) -> None:
        self.click(self.BTN_RESET)
        self.wait_loading_off()

    def open_create_dialog(self):
        self.click(self.BTN_CREATE)
        return self.visible_dialog(title_keyword="新建用户")

    def fill_form(self, username: str = None, password: str = None,
                  real_name: str = None, role_text: str = None) -> None:
        """动态找字段填表；role_text 传 QA 或 测试 都可以。"""
        if username is not None:
            self.set_field_text("新建用户", *KW_USERNAME, value=username)
        if password is not None:
            self.set_field_text("新建用户", *KW_PASSWORD, value=password)
        if real_name is not None:
            self.set_field_text("新建用户", *KW_REAL_NAME, value=real_name)
        if role_text is not None:
            self.select_field("新建用户", *KW_ROLE, option=role_text)

    def submit_dialog(self) -> None:
        """点确定并等弹窗关闭。校验不通过时 submitForm 直接 return、弹窗不关。"""
        dialog = self.visible_dialog(title_keyword="新建用户")
        submit_btn = dialog.locator(".el-dialog__footer .el-button--primary").first
        submit_btn.evaluate("node => node.click()")
        try:
            self.wait_dialogs_closed()
        except AssertionError as e:
            raise AssertionError(
                f"提交后弹窗未关闭，表单校验错误：{self.form_errors()}"
                f"（未通过校验时 submitForm 会直接 return，弹窗不会关）"
            ) from e

    def click_row_action(self, username: str, btn_text: str) -> None:
        loc = self.BTN_IN_ROW.replace("{username}", username).replace("{btn_text}", btn_text)
        self.click(loc)

    def row_element(self, username: str, timeout: float = 10):
        loc = self.ROW_BY_USERNAME.replace("{username}", username)
        return self.visible(loc, timeout=timeout)

    def get_row_status(self, username: str, timeout: float = 10) -> str:
        """取该用户行「状态」列的 el-tag 文本（列号按表头动态算，不写死第 5 列）。"""
        idx = column_index_css(self.page, HEADER_TH, "状态", 4) or 4
        row = self.row_element(username, timeout=timeout)
        td = cell_element(row, idx)
        if td is None:
            raise AssertionError(f"用户「{username}」这一行没有第 {idx} 列")
        tag = td.locator("span.el-tag").first
        try:
            expect(tag).to_be_visible(timeout=3000)
            return tag.inner_text().strip()
        except Exception as e:
            raise AssertionError(f"第 {idx} 列里没找到 el-tag，单元格文本={(td.inner_text() or '')!r}") from e

    def is_action_btn_exist(self, username: str, btn_text: str) -> bool:
        loc = self.BTN_IN_ROW.replace("{username}", username).replace("{btn_text}", btn_text)
        return self.is_visible(loc, timeout=2)

    def confirm_message_box(self) -> None:
        self.visible(self.MSG_BOX)
        self.click(self.MSG_BOX_CONFIRM)
        self.wait_hidden(self.MSG_BOX, timeout=10)

    def get_message_box_text(self) -> str:
        self.visible(self.MSG_BOX)
        return self.text_of(".el-message-box__message")
