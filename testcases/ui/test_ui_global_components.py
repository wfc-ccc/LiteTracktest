import allure
import pytest
import uuid

from playwright.sync_api import expect


@pytest.mark.ui
class TestGlobalComponentsUI:

    @pytest.fixture
    def notice_center(self, page, env):
        from pages.components.notice_center import NoticeCenterComponent
        return NoticeCenterComponent(page, env["web_base_url"])

    @pytest.fixture
    def login_page(self, page, env):
        from pages.login_page import LoginPage
        return LoginPage(page, env["web_base_url"])

    @pytest.fixture
    def dashboard_page(self, page, env):
        from pages.dashboard_page import DashboardPage
        return DashboardPage(page, env["web_base_url"])

    @pytest.fixture
    def bug_list_page(self, page, env):
        from pages.bug_list_page import BugListPage
        return BugListPage(page, env["web_base_url"])

    def _wait_notice_item_exists(self, notice_center, notice_title, timeout=15):
        # 通知条目：.msg-item 里 .msg-title（源码里是 span）含缺陷标题
        item = notice_center.page.locator(
            "xpath=//div[contains(@class,'msg-item')]"
            f"[.//*[contains(@class,'msg-title') and contains(., '{notice_title}')]]"
        ).first
        expect(item).to_be_visible(timeout=timeout * 1000)

    @allure.title("通知中心：QA提交缺陷 → DEV收到通知，打开通知面板、一键已读")
    def test_notice_center_operations(
        self,
        notice_center,
        login_page,
        dashboard_page,
        bug_list_page,
        page,
        env,
        switch_role
    ):
        bug_title = f"BUG-NOTICE-{uuid.uuid4().hex[:8]}"
        assignee_name = env.get("dev_user_realname", "张开发")  # 从环境变量读，避免硬编码

        with allure.step("1. QA账号登录，新建缺陷指派给开发，产生通知消息"):
            switch_role("qa01")
            login_page.logout()
            login_page.wait_login_page_display()
            login_page.login(username="qa01", password="123456")
            login_page.wait_until_logged_in()

            bug_list_page.open(env["project_id"])
            bug_list_page.open_create_dialog()
            bug_list_page.fill_create_form(
                title=bug_title,
                assignee=assignee_name,
                module="登录模块",
                found_version="V1.0",
                env="测试环境",
                priority="MEDIUM",
                severity="严重",
                description="复现步骤：打开页面，点击按钮，页面报错",
                expect="正常跳转",
                actual="页面抛出异常"
            )
            bug_list_page.submit_create()
            # 等缺陷列表工具栏渲染出来，确认弹窗已提交
            expect(page.locator(".search-toolbar").first).to_be_visible(timeout=20_000)

        with allure.step("2. DEV账号登录，进入工作台，打开通知铃铛面板"):
            switch_role("dev01")
            login_page.logout()
            login_page.wait_login_page_display()
            login_page.login(username="dev01", password="123456")
            login_page.wait_until_logged_in()

            dashboard_page.open()
            # 等待导航头部（和 layout 源码 class 对齐：layout__header）
            notice_center.visible(".layout__header", timeout=15)
            allure.attach(
                page.screenshot(full_page=True),
                name="打开通知面板前",
                attachment_type=allure.attachment_type.PNG
            )
            notice_center.open_panel(timeout=20)
            allure.attach(
                page.screenshot(full_page=True),
                name="通知面板展开",
                attachment_type=allure.attachment_type.PNG
            )

        with allure.step("3. 校验通知列表存在缺陷通知，执行一键已读"):
            self._wait_notice_item_exists(notice_center, bug_title)
            # 记录一键已读前未读数
            before_read = notice_center.get_unread_count()
            notice_center.click_mark_all_read()
            # 加断言：一键已读后，未读角标消失/未读数为0
            after_read = notice_center.get_unread_count()
            assert before_read >= 1, "一键已读前未读数量不能为0"
            assert after_read == 0, f"一键已读失败，未读数量仍然是 {after_read}"

        with allure.step("4. 后置：关闭通知面板（可选）"):
            # 点击页面空白处关闭面板，避免污染后续用例
            page.locator(".layout__main").first.click()
            expect(page.locator(".msg-panel").first).to_be_hidden(timeout=3_000)
