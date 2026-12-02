"""缺陷详情页 POM（Playwright）。

源码是 src/views/bug/BugDetail.vue。定位器统一字符串，等待走 ``expect`` / ``wait_until``。
"""
from __future__ import annotations

import os

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage
from utils.waits import wait_for_first_displayed


class BugDetailPage(BasePage):

    # ================= 1. 顶部 Header 与操作区 =================
    BUG_TITLE = ".bug-header__title"
    STATUS_TAG = ".bug-header__tags .el-tag:nth-child(1)"
    SEVERITY_TAG = ".bug-header__tags .el-tag:nth-child(2)"
    READONLY_TIP = ".readonly-tip"

    # 顶部操作按钮：用按钮整体文本匹配（icon 和文字各是 span，contains(span, ...) 不可靠）
    HEADER_ACTION_BTN = (
        "xpath=//div[contains(@class,'bug-header__actions')]"
        "//button[contains(normalize-space(), '{btn_text}')]"
    )

    # ================= 2. 详情卡片与内容 =================
    CARD_BY_TITLE = (
        "xpath=//div[contains(@class,'detail-card')]"
        "[.//div[contains(@class,'card-header')]//span[contains(., '{title}')]]"
    )

    BASE_FIELD_VALUE = (
        "xpath=//div[contains(@class,'base-info')]"
        "//td[contains(@class,'el-descriptions__label')][contains(., '{label}')]"
        "/following-sibling::td"
    )

    CONTENT_BLOCK_BODY = (
        "xpath=//div[contains(@class,'content-block')]"
        "[.//div[contains(@class,'content-block__title') and contains(., '{title}')]]"
        "//div[contains(@class,'content-block__body')]"
    )

    ATTACHMENT_IMAGE = ".attachment-images .attachment-thumb"
    ATTACHMENT_FILE = ".attachment-files .file-link"

    # ================= 3. 流转时间轴 =================
    TIMELINE_ITEMS = ".timeline-item"
    TIMELINE_ITEM_TAG = (
        "xpath=.//div[contains(@class,'timeline-item__header')]"
        "//span[contains(@class,'el-tag')]"
    )

    # ================= 4. 弹窗 =================
    DIALOG_TITLE = ".el-dialog__title"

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
    DIALOG_RADIO = (
        "xpath=//div[contains(@class,'el-dialog')]//label[contains(., '验证结果')]"
        "/following-sibling::div//label[contains(., '{text}')]"
    )

    DIALOG_FILE_INPUT = ".el-dialog input[type='file']"

    # ⚠️ footer 是 <footer class="el-dialog__footer">，不是 div，不能用 //div 限定
    DIALOG_FOOTER_BTN = (
        "xpath=//*[contains(@class,'el-dialog__footer')]"
        "//button[contains(normalize-space(), '{btn_text}')]"
    )

    # ===================================================================
    # 页面初始化与读取
    # ===================================================================
    def open(self, bug_id: int) -> None:
        self.open_path(f"/bugs/{bug_id}")
        self.visible(self.BUG_TITLE)
        print(f"[BUG-DETAIL-PAGE] 已打开详情页：{self.page.url}")

    def wait_detail_loaded(self, title: str = "", timeout: int = 20) -> None:
        """等详情页头部渲染；传 title 时顺便校验标题"""
        expect(self.page.locator(self.BUG_TITLE).first).to_be_visible(timeout=timeout * 1000)
        if title:
            expect(self.page.locator(self.BUG_TITLE).first).to_contain_text(
                title, timeout=timeout * 1000
            )
        print(f"[BUG-DETAIL-PAGE] ✅ 详情页已加载：{self.page.url}")

    def is_readonly(self) -> bool:
        return self.is_visible(self.READONLY_TIP, timeout=2)

    def get_title(self) -> str:
        return self.text_of(self.BUG_TITLE)

    def get_status(self) -> str:
        return self.text_of(self.STATUS_TAG)

    def get_severity(self) -> str:
        return self.text_of(self.SEVERITY_TAG)

    def get_base_field(self, label: str) -> str:
        return self.text_of(self.BASE_FIELD_VALUE.replace("{label}", label))

    def get_content_block(self, title: str) -> str:
        return self.text_of(self.CONTENT_BLOCK_BODY.replace("{title}", title))

    # ===================================================================
    # 顶部操作按钮
    # ===================================================================
    def is_action_exist(self, btn_text: str) -> bool:
        loc = self.HEADER_ACTION_BTN.replace("{btn_text}", btn_text)
        return self.is_visible(loc, timeout=2)

    def available_actions(self) -> list:
        """顶部当前可见按钮文案（断言失败时打印，便于判断 assignee / 角色）"""
        return [
            (" ".join(b.inner_text().split()) if b.inner_text() else "").strip()
            for b in self.page.locator(".bug-header__actions button").all()
            if b.is_visible()
        ]

    def click_header_action(self, btn_text: str):
        loc = self.HEADER_ACTION_BTN.replace("{btn_text}", btn_text)
        btn = self.visible(loc, timeout=15)
        print(f"[BUG-DETAIL-PAGE] 点击顶部「{(btn.inner_text() or '').strip()}」")
        self.click(loc)
        return btn

    # ===================================================================
    # 弹窗工具：只认当前可见的那个
    # ===================================================================
    def _visible_dialog(self, keyword: str = "", timeout: float = 15) -> Locator:
        """返回当前可见的 dialog；keyword 用于按标题区分四大弹窗"""
        def _probe():
            found = []
            for d in self.page.locator(".el-dialog").all():
                try:
                    if not d.is_visible():
                        continue
                except Exception:
                    continue
                title = ""
                title_loc = d.locator(self.DIALOG_TITLE).first
                if title_loc.count():
                    title = (title_loc.inner_text() or "").strip()
                if not keyword or keyword in title:
                    found.append(d)
            # 最新打开的通常在 DOM 末尾
            return found[-1] if found else None

        return self.wait_until(
            _probe,
            timeout=timeout,
            interval=0.2,
            message=f"没有等到标题含 {keyword!r} 的可见弹窗",
        )

    def _dialog_field(self, dialog: Locator, label: str, kind: str) -> Locator:
        """在指定弹窗内按 label 找输入控件（不跨弹窗）"""
        base = f"xpath=.//label[contains(normalize-space(), '{label}')]/following-sibling::div"
        if kind == "textarea":
            expr = f"{base}//textarea"
        elif kind == "input":
            expr = f"{base}//input"
        else:  # select
            expr = f"{base}//div[contains(@class,'el-select')]"
        el = dialog.locator(expr).first
        if not el.count():
            raise AssertionError(f"弹窗内没找到字段「{label}」（{kind}）")
        return el

    def _fill_dialog_input(self, label: str, value: str, dialog=None):
        dlg = dialog or self._visible_dialog()
        el = self._dialog_field(dlg, label, "input")
        el.scroll_into_view_if_needed()
        el.click()
        el.fill("")
        el.type(str(value), delay=0)
        print(f"[BUG-DETAIL-PAGE] «{label}» ← {value}")

    def _fill_dialog_textarea(self, label: str, value: str, dialog=None):
        dlg = dialog or self._visible_dialog()
        el = self._dialog_field(dlg, label, "textarea")
        el.scroll_into_view_if_needed()
        el.click()
        el.fill("")
        el.type(str(value), delay=0)
        print(f"[BUG-DETAIL-PAGE] «{label}» ← {value}")

    def _dump_page_message(self, tag: str = "页面提示"):
        """把 Element Plus 的 message / notification 文案打出来，提交失败时一眼看到原因"""
        try:
            for m in self.page.locator(".el-message, .el-notification").all():
                if m.is_visible():
                    print(f"[BUG-DETAIL-PAGE] {tag}：{(m.inner_text() or '').strip()}")
        except Exception:
            pass

    def _dialog_buttons(self, dialog: Locator) -> list[Locator]:
        return dialog.locator("button").all()

    def _wait_enabled(self, text: str, dialog: Locator, timeout: int = 15) -> Locator:
        """在弹窗内找可点的按钮。

        el-dialog 的 #footer 渲染成 <footer class="el-dialog__footer">，不是 <div>，
        用 //div[contains(@class,'el-dialog__footer')] 会一条都找不到。
        这里直接遍历弹窗内所有 button，按规范化文本匹配。
        """
        norm = "".join(text.split())
        diag = {"list": []}

        def _probe():
            diag["list"] = []
            for btn in self._dialog_buttons(dialog):
                try:
                    if not btn.is_visible():
                        continue
                    t = "".join((btn.inner_text() or "").split())
                    cls = btn.get_attribute("class") or ""
                    diag["list"].append(
                        f"{t!r}(enabled={btn.is_enabled()}, loading={'is-loading' in cls})"
                    )
                    if btn.is_enabled() and (t == norm or norm in t):
                        return btn
                except Exception:
                    continue
            return None

        try:
            return self.wait_until(_probe, timeout=timeout, interval=0.2)
        except AssertionError:
            pass

        # 弹窗内没找到 → 退到全文档的 footer（多弹窗/嵌套时兜底）
        for btn in self.page.locator(
            "xpath=//*[contains(@class,'el-dialog__footer')]//button"
        ).all():
            try:
                t = "".join((btn.inner_text() or "").split())
                if btn.is_visible() and btn.is_enabled() and (t == norm or norm in t):
                    print(f"[BUG-DETAIL-PAGE] footer 兜底命中「{t}」")
                    return btn
            except Exception:
                continue

        self._dump_page_message()
        raise AssertionError(f"弹窗里找不到可点的按钮「{text}」。当前弹窗内按钮：{diag['list']}")

    def _click_dialog_btn(self, btn_text: str, dialog=None, wait_closed: bool = True,
                          timeout: int = 15):
        """点 footer 按钮 → 等弹窗关闭（这一步是确认操作真的提交了）"""
        dlg = dialog or self._visible_dialog()
        btn = self._wait_enabled(btn_text, dlg, timeout=timeout)
        print(f"[BUG-DETAIL-PAGE] 点击「{btn_text}」")
        btn.scroll_into_view_if_needed()
        try:
            btn.click()
        except Exception:
            btn.evaluate("node => node.click()")

        if wait_closed:
            self._wait_dialog_closed(dlg, timeout=timeout)
        return dlg

    def _wait_dialog_closed(self, dialog: Locator, timeout: int = 15) -> None:
        """destroy-on-close 会移除节点，不可见或已销毁都视为关闭"""
        try:
            expect(dialog).to_be_hidden(timeout=timeout * 1000)
            print("[BUG-DETAIL-PAGE] ✅ 弹窗已关闭")
            return
        except Exception:
            pass

        self._dump_page_message("提交未关闭弹窗，页面提示")
        errs = [
            e.inner_text()
            for e in dialog.locator(".el-form-item__error").all()
            if e.is_visible()
        ]
        raise AssertionError(f"提交后弹窗没有关闭，操作可能未生效。残留校验错误：{errs}")

    def upload_dialog_attachment(self, file_path: str, dialog=None):
        dlg = dialog or self._visible_dialog()
        abs_path = os.path.abspath(file_path)
        if not os.path.isfile(abs_path):
            raise FileNotFoundError(f"附件不存在：{abs_path}")
        dlg.locator("input[type='file']").first.set_input_files(abs_path)
        print(f"[BUG-DETAIL-PAGE] 已选择附件：{abs_path}")

    def _assert_no_form_error(self, dialog: Locator) -> None:
        errs = [
            e.inner_text()
            for e in dialog.locator(".el-form-item__error").all()
            if e.is_visible()
        ]
        if errs:
            raise AssertionError(f"提交前仍有校验错误，字段没填上：{errs}")

    # ===================================================================
    # 业务动作：DEV 提交修复报告
    # ===================================================================
    def submit_fix_report(
        self,
        root_cause: str,
        version: str,
        self_test: str,
        impact: str = "",
        risks: str = "",
        file_path: str = None,
        timeout: int = 15,
    ):
        self.click_header_action("标记已修复")
        dialog = self._visible_dialog("填写修复报告", timeout=timeout)

        self._fill_dialog_textarea("根因与修复说明", root_cause, dialog)
        self._fill_dialog_input("修复版本/提交", version, dialog)
        self._fill_dialog_textarea("自测结果", self_test, dialog)
        if impact:
            self._fill_dialog_textarea("影响范围/回归建议", impact, dialog)
        if risks:
            self._fill_dialog_textarea("风险/限制", risks, dialog)
        if file_path:
            self.upload_dialog_attachment(file_path, dialog)

        self._assert_no_form_error(dialog)
        self._click_dialog_btn("提交修复报告", dialog, timeout=timeout)
        print("[BUG-DETAIL-PAGE] ✅ 修复报告已提交")

    # ===================================================================
    # 业务动作：QA 验证关闭
    # ===================================================================
    def submit_qa_verification(self, result: str = "验证通过", steps: str = "",
                               file_path: str = None, timeout: int = 15):
        if "重新激活" in result or "不通过" in result:
            raise AssertionError(
                "「回归不通过」走的是打回弹窗，请改用 submit_reopen_report(...)"
            )

        self.click_header_action("验证关闭")
        dialog = self._visible_dialog("提交测试报告", timeout=timeout)

        radio_loc = self.DIALOG_RADIO.replace("{text}", result)
        if not self.is_visible(radio_loc, timeout=3):
            raise AssertionError(f"弹窗里没有单选「{result}」")
        self.click(radio_loc)

        self._fill_dialog_textarea("测试验证步骤", steps, dialog)
        if file_path:
            self.upload_dialog_attachment(file_path, dialog)

        self._assert_no_form_error(dialog)
        self._click_dialog_btn("提交测试报告", dialog, timeout=timeout)
        print("[BUG-DETAIL-PAGE] ✅ 测试报告已提交")

    # ===================================================================
    # 业务动作：QA 打回单
    # ===================================================================
    def submit_reopen_report(self, reason_type: str, reason_desc: str, env: str,
                             expected: str, actual: str, steps: str, timeout: int = 15):
        self.click_header_action("重新激活")
        dialog = self._visible_dialog("打回", timeout=timeout)

        self.click(self.DIALOG_SELECT.replace("{label}", "打回原因分类"))
        opt = (
            "xpath=//li[contains(@class,'el-select-dropdown__item')]"
            f"//span[normalize-space()='{reason_type}']"
        )
        wait_for_first_displayed(self.page, opt).click()

        self._fill_dialog_textarea("打回详细说明", reason_desc, dialog)
        self._fill_dialog_input("验证版本与环境", env, dialog)
        self._fill_dialog_textarea("预期结果", expected, dialog)
        self._fill_dialog_textarea("实际结果", actual, dialog)
        self._fill_dialog_textarea("复现步骤与测试数据", steps, dialog)

        self._assert_no_form_error(dialog)
        self._click_dialog_btn("确认打回", dialog, timeout=timeout)
        print("[BUG-DETAIL-PAGE] ✅ 打回单已提交")

    # ===================================================================
    # 业务动作：QA / PM 重新指派
    # ===================================================================
    def reassign_bug(self, assignee_name: str, timeout: int = 15):
        self.click_header_action("重新指派")
        dialog = self._visible_dialog("重新指派", timeout=timeout)

        self.click(self.DIALOG_SELECT.replace("{label}", "指派人"))
        opt = (
            "xpath=//li[contains(@class,'el-select-dropdown__item')]"
            f"//span[contains(normalize-space(), '{assignee_name}')]"
        )
        wait_for_first_displayed(self.page, opt).click()

        self._click_dialog_btn("确定", dialog, timeout=timeout)
        print(f"[BUG-DETAIL-PAGE] ✅ 已重新指派给 {assignee_name}")

    # ===================================================================
    # 流转记录断言
    # ===================================================================
    def get_timeline_actions(self) -> list:
        actions = []
        for el in self.page.locator(self.TIMELINE_ITEMS).all():
            tag = el.locator(self.TIMELINE_ITEM_TAG).first
            if not tag.count():
                continue
            try:
                actions.append((tag.inner_text() or "").strip())
            except Exception:
                continue
        return actions
