"""工作台首页 POM（Playwright）。
源码是 src/views/Dashboard.vue。

【对齐的界面改动】
1. 个人视角（DEV / QA）不再是一个「我的工作」大卡片套两段，而是**两张独立卡片**：
   卡片头直接写「任务」「缺陷」（不带「我的」），行是 li.work-row--task / li.work-row--bug，
   标题格子带 class work-cell--title；行内点击整行即可跳转。
2. 管理视角（ADMIN / PM）仍是 el-row dashboard__row 两列 el-table（卡片头「项目任务」「项目缺陷」）。
3. 页头的解释性副标题已删除，`.page-desc` 不再渲染。

所以 click_task_row / click_bug_row 要能同时命中两种结构：
先试个人视角的 work-row，没有再退到管理视角的表格行。
"""
from __future__ import annotations

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage


class DashboardPage(BasePage):
    # ================= 元素定位器 =================
    # 未读动态提示 (el-alert)
    UNREAD_ALERT = ".dashboard__hint"
    UNREAD_TEXT = ".dashboard__hint .el-alert__title"

    # 统计卡片 (根据 label 匹配)
    STAT_CARD = "xpath=//div[contains(@class, 'stat-card')][.//div[text()='{label}']]"
    STAT_VALUE = ".stat-card__value"

    # PM / ADMIN 专属：项目概览面板
    PM_OVERVIEW_CARD = ".pm-overview"
    PM_OVERVIEW_TITLE = ".pm-overview .card-header span"
    PM_PROJECT_CARD = ".pm-card"
    PM_PROJECT_TITLE = ".pm-card__title"

    # 底部表格：通过所在列区分任务表 / 缺陷表
    TASK_TABLE_TITLE = (
        "xpath=//div[contains(@class, 'el-row dashboard__row')]//div[contains(@class, 'el-col')][1]"
        "//div[contains(@class, 'card-header')]//span"
    )
    BUG_TABLE_TITLE = (
        "xpath=//div[contains(@class, 'el-row dashboard__row')]//div[contains(@class, 'el-col')][2]"
        "//div[contains(@class, 'card-header')]//span"
    )

    # 表格行：使用 contains(.) 匹配全部内部文本，规避 Element Plus 文本拆分
    TASK_ROW = "xpath=//div[contains(@class, 'el-col')][1]//tr[contains(., '{title}')]"
    BUG_ROW = "xpath=//div[contains(@class, 'el-col')][2]//tr[contains(., '{title}')]"

    # 个人视角（DEV / QA）：任务卡 / 缺陷卡里的 li 行，标题在 work-cell--title 里
    PERSONAL_TASK_CARD = (
        "xpath=//div[contains(@class,'work-card')][.//div[contains(@class,'card-header')]"
        "//span[normalize-space()='任务']]"
    )
    PERSONAL_BUG_CARD = (
        "xpath=//div[contains(@class,'work-card')][.//div[contains(@class,'card-header')]"
        "//span[normalize-space()='缺陷']]"
    )
    PERSONAL_TASK_ROW = (
        "xpath=//li[contains(@class,'work-row--task')]"
        "[.//span[contains(@class,'work-cell--title')][contains(normalize-space(.),'{title}')]]"
    )
    PERSONAL_BUG_ROW = (
        "xpath=//li[contains(@class,'work-row--bug')]"
        "[.//span[contains(@class,'work-cell--title')][contains(normalize-space(.),'{title}')]]"
    )
    # 卡片头的条数：如「7 条」
    PERSONAL_COUNT = ".work-box__count"

    # 审核未通过标签及气泡
    AUDIT_REJECT_FLAG = ".task-audit-flag"
    AUDIT_REJECT_POPPER = ".audit-reject-popper"
    AUDIT_REJECT_REASON = ".audit-reject-popper__reason"

    # ================= 页面动作 =================
    def open(self) -> None:
        """打开工作台"""
        self.open_path("/dashboard")
        # 等页面核心元素（统计卡片）加载完成
        self.visible(".stat-card")

    # ---------- 数据获取 ----------
    def get_stat_value(self, label: str) -> str:
        """
        获取统计卡片的值。

        :param label: 卡片的标签（如 '待办任务', '我的待办任务'）
        """
        card = self.visible(self.STAT_CARD.replace("{label}", label))
        return card.locator(self.STAT_VALUE).first.inner_text().strip()

    def get_unread_hint(self) -> str:
        """获取未读动态提示文本（如果没有未读，调用此方法会超时）"""
        return self.text_of(self.UNREAD_TEXT)

    def get_pm_overview_title(self) -> str:
        """获取项目概览面板的标题"""
        return self.text_of(self.PM_OVERVIEW_TITLE)

    def get_table_titles(self) -> tuple[str, str]:
        """获取任务表格和缺陷表格的标题"""
        return self.text_of(self.TASK_TABLE_TITLE), self.text_of(self.BUG_TABLE_TITLE)

    # ---------- 列表交互 ----------
    def _first_present(self, templates: list[str], title: str) -> Locator:
        """按顺序试多个定位器，返回第一个已渲染的（个人视角 / 管理视角结构不同）。"""
        for template in templates:
            locator = self.locator(template.replace("{title}", title)).first
            try:
                expect(locator).to_be_visible(timeout=3000)
                return locator
            except Exception:
                continue
        raise AssertionError(
            f"工作台里找不到标题包含「{title}」的行（已尝试 {len(templates)} 种结构）"
        )

    def click_task_row(self, title: str) -> None:
        """点击任务列表中的某一行，跳转到任务看板。

        个人视角点 li.work-row--task，管理视角点 el-table 的行，两种都支持。
        """
        self._first_present([self.PERSONAL_TASK_ROW, self.TASK_ROW], title).click()

    def click_bug_row(self, title: str) -> None:
        """点击缺陷列表中的某一行，跳转到缺陷详情（同样兼容两种结构）。"""
        self._first_present([self.PERSONAL_BUG_ROW, self.BUG_ROW], title).click()

    def get_personal_card_titles(self) -> tuple[str, str]:
        """个人视角两张卡片的标题：应为「任务」「缺陷」（不再带「我的」）。"""
        task = self.visible(self.PERSONAL_TASK_CARD).locator(".card-header span").first.inner_text().strip()
        bug = self.visible(self.PERSONAL_BUG_CARD).locator(".card-header span").first.inner_text().strip()
        return task, bug

    # ---------- 气泡交互 ----------
    def click_audit_reject_flag(self) -> None:
        """点击任务列表中的『审核未通过』标签，弹出气泡"""
        self.click(self.AUDIT_REJECT_FLAG)

    def get_audit_reject_reason(self) -> str:
        """获取悬浮气泡中的审核未通过原因"""
        self.visible(self.AUDIT_REJECT_POPPER)
        return self.text_of(self.AUDIT_REJECT_REASON)
