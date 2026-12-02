"""AI 助手面板组件 POM（Playwright）。

和高层 AiAssistantPage 的区别：这里只做「打开/关闭面板、发一句话、等回复」这类轻量动作，
给早期用例当快捷入口用；完整能力（历史抽屉、附件、重命名）在 pages/ai_assistant_page.py。
"""
from __future__ import annotations

import os

from pages.base_page import BasePage


class AiAssistantComponent(BasePage):
    # ================= 1. 悬浮球与面板基础 =================
    FAB_BTN = ".ai-fab"
    PANEL = ".ai-panel"
    HEADER_TITLE = ".ai-header__title"

    # 头部按钮
    BTN_HISTORY = ".history-btn"
    BTN_NEW_CHAT = ".ai-header__right .icon-btn[title='新对话']"
    BTN_MAXIMIZE = (
        ".ai-header__right .icon-btn[title='最大化'], .ai-header__right .icon-btn[title='还原']"
    )
    BTN_CLOSE = ".ai-header__right .icon-btn--close"

    # ================= 2. 消息区 =================
    WELCOME_TEXT = ".ai-welcome h3"
    MSG_ROWS = ".msg-row"
    LAST_AI_MSG_WRAPPER = (
        "xpath=(//div[contains(@class,'msg-row--ai')])[last()]//div[contains(@class,'msg-bubble')]"
    )
    LAST_AI_MSG_MARKDOWN = (
        "xpath=(//div[contains(@class,'msg-row--ai')])[last()]//div[contains(@class,'markdown-body')]"
    )
    THINKING_INDICATOR = ".msg-bubble.thinking"

    # ================= 3. 输入区 =================
    INPUT_TEXTAREA = ".footer-input textarea"
    BTN_UPLOAD_FILE = ".footer-actions input[type='file']"
    ATTACHMENT_TAG = ".attachment-tag .el-tag"
    BTN_SEND = ".send-btn"
    BTN_STOP = ".stop-btn"

    # ================= 4. 历史记录侧边栏 =================
    HISTORY_DRAWER = ".ai-history-drawer-el"
    HISTORY_ITEMS = ".history-item"
    HISTORY_ITEM_BY_TITLE = (
        "xpath=//div[contains(@class,'history-item')]"
        "[.//span[contains(@class,'history-item__title') and text()='{title}']]"
    )

    # ================= 5. 文件预览弹窗 =================
    PREVIEW_DIALOG = ".file-preview-dialog"
    PREVIEW_TEXTAREA = ".file-preview-dialog textarea"

    # ================= 工具 =================
    def _is_visible(self, locator, timeout=0):
        return self.is_visible(locator, timeout=timeout or 0.5)

    def _wait_chat_ready(self, timeout: float = 10) -> None:
        """欢迎语或消息行出现，说明一轮对话已经渲染出来。"""
        self.wait_until(
            lambda: self.count(self.MSG_ROWS) > 0 or self.count(self.WELCOME_TEXT) > 0,
            timeout=timeout,
            interval=0.3,
        )

    # ================= 页面动作 =================
    def open_panel(self) -> None:
        """点击悬浮球打开 AI 面板"""
        self.click(self.FAB_BTN)
        self.visible(self.PANEL, timeout=10)
        self.visible(self.HEADER_TITLE, timeout=10)
        try:
            self._wait_chat_ready(timeout=10)
        except AssertionError:
            print("[AI-COMP] ⚠️ 面板打开后 10s 内没有欢迎语也没有消息行")

    def close_panel(self) -> None:
        if self._is_visible(self.PANEL):
            self.click(self.BTN_CLOSE)

    def is_panel_maximized(self) -> bool:
        panel = self.visible(self.PANEL)
        width = panel.evaluate("node => node.getBoundingClientRect().width")
        window_width = self.page.evaluate("() => window.innerWidth")
        expected_max_width = min(800, window_width - 60)
        return abs(width - expected_max_width) < 10

    # ---------- 对话交互 ----------
    def send_message(self, text: str) -> None:
        textarea = self.visible(self.INPUT_TEXTAREA)
        textarea.fill("")
        textarea.type(str(text), delay=0)
        textarea.press("Enter")

    def upload_file(self, file_path: str) -> None:
        abs_path = os.path.abspath(file_path)
        self.page.locator(self.BTN_UPLOAD_FILE).first.set_input_files(abs_path)
        self.visible(self.ATTACHMENT_TAG, timeout=10)

    def stop_generating(self) -> None:
        if self._is_visible(self.BTN_STOP, timeout=0):
            self.click(self.BTN_STOP)

    def wait_for_ai_reply(self, timeout: float = 30) -> str:
        try:
            self.wait_until(
                lambda: not self._is_visible(self.BTN_STOP)
                and not self._is_visible(self.THINKING_INDICATOR),
                timeout=timeout,
                interval=0.4,
            )
        except AssertionError:
            print(f"[AI-COMP] ⚠️ {timeout}s 内回复没结束")

        try:
            return self.visible(self.LAST_AI_MSG_MARKDOWN, timeout=3).inner_text().strip()
        except Exception:
            try:
                return self.visible(self.LAST_AI_MSG_WRAPPER, timeout=2).inner_text().strip()
            except Exception:
                return ""

    def get_last_user_message(self) -> str:
        loc = "xpath=(//div[contains(@class,'msg-row--user')])[last()]//div[contains(@class,'msg-content')]"
        return self.text_of(loc)

    def click_new_chat(self) -> None:
        self.click(self.BTN_NEW_CHAT)
        try:
            self.wait_until(lambda: self._is_visible(self.WELCOME_TEXT), timeout=10, interval=0.3)
        except AssertionError:
            print("[AI-COMP] ⚠️ 新对话后 10s 内没看到欢迎语")

    # ---------- 历史记录管理 ----------
    def open_history(self) -> None:
        self.click(self.BTN_HISTORY)
        self.visible(self.HISTORY_DRAWER)

    def select_history(self, title: str) -> None:
        self.click(self.HISTORY_ITEM_BY_TITLE.replace("{title}", title))
        try:
            self._wait_chat_ready(timeout=10)
        except AssertionError:
            print(f"[AI-COMP] ⚠️ 切到历史「{title}」后 10s 内没有消息行")

    def get_history_count(self) -> int:
        return self.count(self.HISTORY_ITEMS)

    # ---------- 文件预览弹窗 ----------
    def preview_file(self) -> str:
        file_card = "xpath=(//div[contains(@class,'msg-row--user')])[last()]//div[contains(@class,'msg-file')]"
        self.click(file_card)
        self.visible(self.PREVIEW_DIALOG)
        return self.page.locator(self.PREVIEW_TEXTAREA).first.input_value()
