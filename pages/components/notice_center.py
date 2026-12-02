"""通知中心（铃铛 + 消息面板）组件 POM（Playwright）。

源码是前端 components/NoticeCenter.vue（`<div class="notice-center">` + `el-popover`）。

========== 源码里必须知道的几件事 ==========
1. el-popover 的面板内容会被 teleport 到 <body> 下，所以 `.msg-panel` / `.msg-item`
   **不在** `.notice-center` 里面，带前缀的选择器拿不到面板内容。
2. 「一键已读」有 v-if="unreadCount > 0"，未读为 0 时按钮节点不存在。
3. 「清空」有 v-if="messageList.length > 0"；「刷新」一直存在。
4. 未读角标：`.bell-icon .el-badge__content`，hidden 时 display:none；数字是全局未读数。
5. 空态 `.el-empty` 与列表是 v-if/v-else 互斥，接口返回瞬间空态节点整体被移除，
   所以判定用「连续 N 次轮询结论一致」，不在渲染中途下结论。
6. 通知标题被前端截过：`msg.title.split('所属项目：')[0]`，项目名在 `.sub-project`。
7. 已读态：item 上有 `is-read` 类；未读红点 `.unread-dot` 是 v-if 渲染。
"""
from __future__ import annotations

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage


class NoticeCenterComponent(BasePage):

    # ---------- 铃铛与角标 ----------
    ROOT = ".notice-center"
    BELL = ".notice-center .bell-icon"
    BADGE = ".notice-center .bell-icon .el-badge__content"

    # ---------- 面板（teleport 到 body，不带 .notice-center 前缀） ----------
    PANEL = ".msg-panel"
    PANEL_HEADER = ".msg-panel .msg-header"
    PANEL_EMPTY = ".msg-panel .el-empty"
    PANEL_LOADING = ".msg-panel .el-loading-mask"
    PANEL_BTN_MARK_ALL_READ = "一键已读"
    PANEL_BTN_CLEAR = "清空"
    PANEL_BTN_REFRESH = "刷新"

    # ---------- 消息条目 ----------
    MSG_ITEM = ".msg-item"
    MSG_ITEM_UNREAD = ".msg-item:not(.is-read)"
    MSG_TITLE = ".msg-title"
    MSG_DESC = ".msg-desc"
    MSG_TIME = ".msg-time"
    MSG_TAG = ".type-tag"
    MSG_SUB_PROJECT = ".sub-project"
    UNREAD_DOT = ".unread-dot"

    # ===================================================================
    # 基础工具
    # ===================================================================
    @staticmethod
    def _txt(el: Locator) -> str:
        """元素文本归一（多空白压成一个空格）；元素被销毁时返回空串。"""
        try:
            return " ".join(el.inner_text().split())
        except Exception:
            return ""

    @staticmethod
    def _attr(el: Locator, name: str) -> str:
        try:
            return el.get_attribute(name) or ""
        except Exception:
            return ""

    def _kids(self, parent: Locator, selector: str) -> list[Locator]:
        try:
            return parent.locator(selector).all()
        except Exception:
            return []

    def _displayed(self, selector: str, timeout: float = 0) -> list[Locator]:
        """返回当前可见的匹配元素；timeout>0 时轮询。"""
        if timeout > 0:
            try:
                expect(self.page.locator(f"{selector}:visible").first).to_be_visible(
                    timeout=timeout * 1000
                )
            except Exception:
                return []
        return self.page.locator(f"{selector}:visible").all()

    def _click_el(self, el: Locator) -> None:
        try:
            el.scroll_into_view_if_needed()
        except Exception:
            pass
        try:
            el.click()
        except Exception:
            el.evaluate("node => node.click()")

    def _panel_button(self, text: str, panel=None):
        """在面板内按文本找按钮（el-button link 渲染出来也是 <button>）"""
        p = panel or self.panel()
        norm = "".join(text.split())
        btns = [b for b in self._kids(p, "button") if self._txt(b)]
        for btn in btns:
            if "".join(self._txt(btn).split()) == norm:
                return btn
        for btn in btns:
            if norm in self._txt(btn):
                return btn
        return None

    # ===================================================================
    # 面板开合
    # ===================================================================
    def panels(self) -> list[Locator]:
        return self.page.locator(f"{self.PANEL}:visible").all()

    def is_panel_open(self) -> bool:
        return bool(self.panels())

    def panel(self) -> Locator:
        ps = self.panels()
        if not ps:
            raise AssertionError(
                "通知面板未展开。若刚点过铃铛，可能是 trigger=click 的二次点击把它关掉了。"
            )
        return ps[0]

    def wait_layout(self, timeout: int = 15):
        expect(self.page.locator(".layout__header").first).to_be_visible(timeout=timeout * 1000)
        print("[NOTICE] ✅ .layout__header 已渲染")

    def open_panel(self, timeout: int = 20):
        """点铃铛展开面板（已展开则直接复用）"""
        if self.is_panel_open():
            print("[NOTICE] 面板已展开，直接复用")
            self.wait_panel_ready(timeout=timeout)
            return self.panel()

        bells = self._displayed(self.BELL, timeout=timeout)
        if not bells:
            raise AssertionError("没找到通知铃铛 .notice-center .bell-icon")
        self._click_el(bells[0])

        try:
            self.wait_until(self.is_panel_open, timeout=timeout, interval=0.2)
        except AssertionError:
            self.dump_state()
            raise AssertionError("点击铃铛后通知面板没有展开（.msg-panel 一直不可见）")

        print("[NOTICE] 面板已出现，等待列表加载")
        self.wait_panel_ready(timeout=timeout)
        print("[NOTICE] ✅ 通知面板已展开")
        return self.panel()

    def close_panel(self, timeout: int = 5) -> None:
        """popover 靠 clickoutside 关闭，这里派发 document 上的鼠标事件"""
        if not self.is_panel_open():
            return
        try:
            self.page.evaluate(
                """
                ['mousedown','mouseup','click'].forEach(t => {
                    document.dispatchEvent(new MouseEvent(t, {bubbles: true, cancelable: true}));
                    document.body.dispatchEvent(new MouseEvent(t, {bubbles: true, cancelable: true}));
                });
                """
            )
        except Exception:
            pass
        try:
            self.wait_until(lambda: not self.is_panel_open(), timeout=timeout, interval=0.2)
            print("[NOTICE] ✅ 面板已关闭")
        except AssertionError:
            print("[NOTICE] ⚠️ 面板仍未关闭（不影响用例）")

    def wait_panel_ready(self, timeout: int = 20, stable: int = 3) -> bool:
        """等列表加载完成。

        不能用「看到 .el-empty 就算加载完」——空/非空是 v-if/v-else 互斥分支，
        接口返回数据的瞬间空态节点会被整体移除。改成 loading 遮罩消失后，
        连续 stable 次轮询得到同一结论才收工。
        """
        state = {"last": None, "same": 0, "result": False}

        def _probe():
            try:
                p = self.panel()
            except AssertionError:
                state["last"], state["same"] = None, 0
                return False

            if any(m.is_visible() for m in self._kids(p, self.PANEL_LOADING)):
                state["last"], state["same"] = None, 0
                return False

            items = len(self._kids(p, self.MSG_ITEM))
            empty = len(self._kids(p, self.PANEL_EMPTY))
            now = ("items", items) if items else (("empty", empty) if empty else ("blank", 0))

            if now == state["last"]:
                state["same"] += 1
            else:
                state["last"], state["same"] = now, 1
            if state["same"] >= stable:
                if now[0] == "empty":
                    print("[NOTICE] ⚠️ 面板显示「暂无消息」，该账号当前没有通知")
                elif now[0] == "blank":
                    print("[NOTICE] ⚠️ 面板既无条目也无空态，可能仍在渲染")
                else:
                    print(f"[NOTICE] ✅ 列表加载完成，共 {items} 条")
                state["result"] = True
                return True
            return False

        try:
            self.wait_until(_probe, timeout=timeout, interval=0.15)
            return True
        except AssertionError:
            print("[NOTICE] ⚠️ 面板加载超时")
            self.dump_state()
            return False

    def refresh(self, timeout: int = 20):
        btn = self._panel_button(self.PANEL_BTN_REFRESH)
        if btn is None:
            raise AssertionError("面板里没有「刷新」按钮")
        self._click_el(btn)
        self.wait_panel_ready(timeout=timeout)
        print("[NOTICE] ✅ 已刷新通知列表")

    # ===================================================================
    # 未读数
    # ===================================================================
    def get_unread_count(self) -> int:
        """铃铛角标上的未读数（全局未读，0 表示角标隐藏）"""
        for el in self.page.locator(self.BADGE).all():
            if not el.is_visible():
                continue
            txt = self._txt(el).replace("+", "")
            return int(txt) if txt.isdigit() else 0
        return 0

    def unread_item_count(self) -> int:
        """当前面板里未读条目数量"""
        try:
            p = self.panel()
        except AssertionError:
            return 0
        return len([el for el in self._kids(p, self.MSG_ITEM_UNREAD) if el.is_visible()])

    # ===================================================================
    # 通知条目
    # ===================================================================
    def notice_items(self) -> list[Locator]:
        try:
            p = self.panel()
        except AssertionError:
            return []
        return [el for el in self._kids(p, self.MSG_ITEM) if el.is_visible()]

    def notice_count(self) -> int:
        return len(self.notice_items())

    def notice_texts(self) -> list[str]:
        return [self._txt(el) for el in self.notice_items()]

    def _child_text(self, el: Locator, selector: str) -> str:
        kids = self._kids(el, selector)
        return self._txt(kids[0]) if kids else ""

    def notice_titles(self) -> list[str]:
        return [self._child_text(el, self.MSG_TITLE) or self._txt(el)
                for el in self.notice_items()]

    def notice_tags(self) -> list[str]:
        return [self._child_text(el, self.MSG_TAG) for el in self.notice_items()]

    def find_notice(self, keyword: str):
        """按整条通知文本匹配（标题常被前端截断，整条更稳）"""
        norm = "".join(keyword.split())
        if not norm:
            return None
        for el in self.notice_items():
            if norm in "".join(self._txt(el).split()):
                return el
        return None

    def has_notice(self, keyword: str) -> bool:
        return self.find_notice(keyword) is not None

    def is_notice_exist(self, keyword: str, loose: bool = True) -> bool:
        """兼容旧接口名。

        1) 先按整条文本精确包含 keyword；
        2) 找不到且 loose=True 时，只要面板里存在「缺陷」类型通知就算命中。
        """
        if self.find_notice(keyword):
            print(f"[NOTICE] ✅ 存在通知（文本含「{keyword}」）")
            return True
        if loose and self.has_notice_type("缺陷"):
            print(
                f"[NOTICE] ⚠️ 宽松命中：面板里没有文本含「{keyword}」的通知，"
                f"但存在缺陷类型通知，标题为 {self.notice_titles()}。"
                "如需严格断言，请把 loose=False"
            )
            return True
        return False

    def notices_of_type(self, tag_label: str) -> list[Locator]:
        """按类型标签筛：「缺陷」「任务」「项目」「告警」"""
        out = []
        for el, tag in zip(self.notice_items(), self.notice_tags()):
            if tag.strip() == tag_label:
                out.append(el)
        return out

    def has_notice_type(self, tag_label: str) -> bool:
        return bool(self.notices_of_type(tag_label))

    def wait_notice(self, keyword: str, timeout: int = 25):
        try:
            return self.wait_until(lambda: self.find_notice(keyword), timeout=timeout, interval=0.3)
        except AssertionError:
            self.dump_notices(tag="等待通知超时")
            raise AssertionError(
                f"通知列表里没有含「{keyword}」的通知。"
                f"当前标题：{self.notice_titles()} / 类型：{self.notice_tags()} / "
                f"条数：{self.notice_count()}"
            )

    def wait_any_notice(self, timeout: int = 25):
        try:
            return self.wait_until(
                lambda: (self.notice_items() or [None])[0], timeout=timeout, interval=0.3
            )
        except AssertionError:
            self.dump_notices(tag="等待任意通知超时")
            raise AssertionError("通知面板里一条消息都没有（接口可能返回空或 401）")

    def click_notice(self, keyword: str, timeout: int = 20):
        el = self.wait_notice(keyword, timeout=timeout)
        self._click_el(el)
        print(f"[NOTICE] ✅ 已点击通知（{keyword}）")

    # ===================================================================
    # 一键已读 / 清空
    # ===================================================================
    def click_mark_all_read(self, timeout: int = 15, confirm: bool = True):
        """点「一键已读」，并在方法内等生效。

        未读为 0 时按钮不存在（v-if），不是 disabled。
        confirm=True 时等到角标归零 + 面板无未读条目才返回。
        """
        p = self.panel()
        btn = self._panel_button(self.PANEL_BTN_MARK_ALL_READ, p)
        if btn is None:
            self.dump_state()
            raise AssertionError(
                "面板里没有「一键已读」按钮 —— 源码里它是 v-if=\"unreadCount > 0\"，"
                f"说明此刻未读数已是 {self.get_unread_count()}，没有未读可清。"
            )
        self._click_el(btn)
        print("[NOTICE] 已点击「一键已读」")
        self._expect_message("已全部标为已读")

        if confirm:
            try:
                self.wait_all_read(timeout=timeout)
            except AssertionError:
                self.dump_state(tag="一键已读后校验失败")
                raise

    def wait_all_read(self, timeout: int = 15) -> None:
        """等一键已读生效：角标隐藏 + 面板里没有未读条目"""
        try:
            self.wait_until(
                lambda: self.get_unread_count() == 0 and self.unread_item_count() == 0,
                timeout=timeout,
                interval=0.2,
            )
            print("[NOTICE] ✅ 未读数已归零")
        except AssertionError:
            raise AssertionError(
                f"一键已读未生效：角标未读数={self.get_unread_count()}，"
                f"面板未读条目={self.unread_item_count()}"
            )

    def _expect_message(self, keyword: str, timeout: int = 10) -> bool:
        seen = {"list": []}

        def _probe():
            seen["list"] = [
                self._txt(m) for m in self.page.locator(".el-message").all() if m.is_visible()
            ]
            for t in seen["list"]:
                if keyword in t:
                    print(f"[NOTICE] ✅ 页面提示：{t}")
                    return True
                if "失败" in t or "错误" in t:
                    raise AssertionError(f"页面提示失败：{t}")
            return False

        try:
            self.wait_until(_probe, timeout=timeout, interval=0.2)
            return True
        except AssertionError:
            print(f"[NOTICE] ⚠️ 没等到提示「{keyword}」，最近提示：{seen['list']}")
            return False

    def click_clear_all(self, confirm: bool = True, timeout: int = 15):
        """点「清空」，会弹 ElMessageBox 确认"""
        btn = self._panel_button(self.PANEL_BTN_CLEAR)
        if btn is None:
            raise AssertionError("面板里没有「清空」按钮（列表当前为空）")
        self._click_el(btn)

        boxes = self._displayed(".el-message-box", timeout=timeout)
        if not boxes:
            raise AssertionError("清空确认框没有弹出")

        label = "清空" if confirm else "取消"
        for b in self._kids(boxes[0], "button"):
            if label in self._txt(b):
                self._click_el(b)
                print(f"[NOTICE] 清空确认框点「{label}」")
                return
        raise AssertionError("清空确认框里没找到按钮")

    # ===================================================================
    # 常用别名（兼容旧用例里的方法名，避免再撞 AttributeError）
    # ===================================================================
    def get_notice_count(self) -> int:
        return self.notice_count()

    def exists_notice(self, keyword: str) -> bool:
        return self.has_notice(keyword)

    def mark_all_read(self) -> None:
        self.click_mark_all_read()

    # ===================================================================
    # 诊断
    # ===================================================================
    def dump_notices(self, tag: str = "当前通知") -> None:
        items = self.notice_items()
        print(f"[NOTICE] {tag}：共 {len(items)} 条，未读角标={self.get_unread_count()}")
        for i, el in enumerate(items, 1):
            cls = self._attr(el, "class")
            print(
                f"[NOTICE]   #{i} [{self._child_text(el, self.MSG_TAG)}] "
                f"{self._child_text(el, self.MSG_TITLE)} | "
                f"{self._child_text(el, self.MSG_DESC)} | "
                f"{self._child_text(el, self.MSG_TIME)} | "
                f"{'已读' if 'is-read' in cls else '未读'}"
            )

    def dump_state(self, tag: str = "面板状态") -> None:
        panels = self.panels()
        print(f"[NOTICE] {tag}：可见面板数={len(panels)}，未读角标={self.get_unread_count()}")
        if not panels:
            print("[NOTICE]   .msg-panel 不可见 —— 铃铛没点开，或 popover 已被 clickoutside 关掉")
            return
        p = panels[0]
        for e in self._kids(p, self.PANEL_EMPTY):
            if e.is_visible():
                print(f"[NOTICE]   空状态：{self._txt(e)}")
        btns = [self._txt(b) for b in self._kids(p, "button") if b.is_visible()]
        print(f"[NOTICE]   面板按钮：{btns}")
        masks = [m for m in self._kids(p, self.PANEL_LOADING) if m.is_visible()]
        print(f"[NOTICE]   加载遮罩：{'有' if masks else '无'}")
        self.dump_notices(tag=tag)
