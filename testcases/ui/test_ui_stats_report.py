"""数据统计看板 UI 用例。

两个身份各一条：ADMIN 看项目整体，DEV 看本项目内属于自己的任务与缺陷。
ECharts 画在 Canvas 里读不到图内数据，所以只断言卡片 label/数值 + 图表卡片标题。

账号查找、登录跳转校验、失败诊断、标题等待与归一，全部在页面对象里：
    login_page.login_as(env, "admin")        → pages/login_page.py
    stats_page.check_titles(...)             → pages/stats_page.py
    stats_page.check_cards(...)              → pages/stats_page.py
这里只留业务断言：标题期望列表、数据口径、空状态对照。

【本版对齐 src/views/Stats.vue 的改动】
1. 四张卡统一文案，个人视角不再加「我的」前缀：任务总数 / 缺陷总数 / 任务完成率 / 缺陷关闭率；
2. 四张图标题同样去掉「我的」：
   缺陷状态分布 / 任务完成情况 / 近 7 天缺陷趋势 / 任务优先级分布；
3. 「任务完成情况」两个视角同名：管理端按负责人分组，个人端只有自己一组（标题不再随角色变化）；
4. 页头只剩「统计报表」标题 + 右侧项目下拉，原来那句
   「仅统计进行中的项目，且只含与我相关的任务与缺陷」已删除，用例不再断言它。
"""
from __future__ import annotations

import allure
import pytest

pytestmark = pytest.mark.ui

# 期望标题（不带空格；页面对象会先 norm 再比，所以「近 7 天」也能对上）
# 个人视角与管理视角标题已统一，不再有「我的」版本
ADMIN_TITLES = ["缺陷状态分布", "任务完成情况", "近7天缺陷趋势", "任务优先级分布"]
DEV_TITLES = ["缺陷状态分布", "任务完成情况", "近7天缺陷趋势", "任务优先级分布"]

# statCards 顺序：前两张数值卡、后两张百分比卡；个人视角同样不带「我的」
CARD_LABELS = ["任务总数", "缺陷总数", "任务完成率", "缺陷关闭率"]
PERCENT_CARDS = ["任务完成率", "缺陷关闭率"]


@allure.feature("UI 自动化")
@allure.story("数据统计看板")
class TestStatsReportUI:

    @pytest.fixture
    def stats_page(self, driver, env):
        from pages.stats_page import StatsPage
        return StatsPage(driver, env["web_base_url"])

    # login_page 由 conftest 提供，这里不用再定义一遍
    @allure.title("ADMIN 视图：验证全量统计卡片与图表标题")
    def test_stats_admin_view(self, env, stats_page, login_page):
        with allure.step("ADMIN 登录并打开统计报表"):
            login_page.login_as(env, "admin")
            stats_page.open()

        with allure.step("验证图表标题（项目整体视角，逐个精确比对）"):
            titles = stats_page.check_titles(ADMIN_TITLES, "ADMIN")

        with allure.step("ADMIN 不应出现个人视角的标题"):
            joined = stats_page.norm("".join(titles))
            assert "我的" not in joined, f"ADMIN 视图出现了个人视角标题：{titles!r}"

        with allure.step("验证卡片 label 顺序、数值已渲染、数值形态"):
            stats_page.check_cards(CARD_LABELS, PERCENT_CARDS)

        with allure.step("页头不应再出现「仅统计进行中的项目」这类说明"):
            desc = stats_page.norm(stats_page.get_page_desc())
            print(f"[STATS] page-desc = {desc!r}")
            assert "仅统计进行中" not in desc, f"页头说明应已删除，实际 {desc!r}"

        with allure.step("打印页面事实，方便日后核对文案"):
            stats_page.debug_dump()

    @allure.title("DEV 视图：标题与卡片同样不带「我的」，但口径只算自己")
    def test_stats_dev_view(self, env, stats_page, login_page):
        with allure.step("DEV 登录并打开统计报表"):
            login_page.login_as(env, "dev01")
            stats_page.open()

        with allure.step("验证图表标题（个人视角，逐个精确比对）"):
            titles = stats_page.check_titles(DEV_TITLES, "DEV")

        with allure.step("个人视角的标题/卡片同样不带「我的」"):
            joined = stats_page.norm("".join(titles))
            assert "我的" not in joined, f"DEV 视图标题不应再带「我的」：{titles!r}"

        with allure.step("验证卡片 label 与数值形态（文案与 ADMIN 一致）"):
            stats_page.check_cards(CARD_LABELS, PERCENT_CARDS)

