"""统计报表页 POM（Playwright）。

源码是 src/views/stats/Stats.vue。
ECharts 画在 Canvas 里，DOM 上读不到图里的数据，所以这层只负责：
统计卡片 label/数值、图表卡片标题、无数据时的空状态。

【时序要点】`loading = ref(false)` 是初值，fetchAll() 开头才置 true，
所以 open() 先用 wait_loading_cycle() 努力抓到遮罩出现→消失，
再用 wait_stats_stable() 连续 3 次采样一致兜底，避免读到 overview 的初始 0。
"""
from __future__ import annotations

from playwright.sync_api import expect

from pages.base_page import BasePage


def _class_token(cls: str) -> str:
    """XPath 里按「class 整词」匹配，避免 stat-card 命中 stat-card__label。"""
    return f"contains(concat(' ', normalize-space(@class), ' '), ' {cls} ')"


CHART_CARD_XPATH = "xpath=./ancestor::div[{token}]"


class StatsPage(BasePage):
    # ================= 元素定位器 =================
    PAGE_TITLE = ".page-title"

    # 顶部项目选择器
    PROJECT_SELECT = ".page-header .el-select"
    PROJECT_INPUT = ".page-header .el-select input"
    # 下拉面板（挂在 body 上）
    PROJECT_OPTION = "xpath=//li[contains(@class,'el-select-dropdown__item')]//span[text()='{name}']"

    # 统计卡片：整词匹配 stat-card，label 精确匹配
    STAT_CARD = "xpath=//div[{token}][.//div[normalize-space(text())='{{label}}']]".format(
        token=_class_token("stat-card")
    )
    STAT_CARD_ANY = ".stat-card"
    STAT_LABEL = ".stat-card__label"
    STAT_VALUE = ".stat-card__value"
    STAT_PROGRESS = ".stat-card__progress .el-progress__text"

    # 图表卡片
    CHART_HEADERS = ".chart-card .el-card__header"
    CHART_EMPTY = ".chart-box .el-empty__description"

    # 通用 loading 遮罩
    LOADING_MASK = ".el-loading-mask"

    # ================= 文本归一 =================
    @staticmethod
    def norm(text: str) -> str:
        """去掉所有空白再比较。

        前端标题会写成「近 7 天缺陷趋势」，断言里写「近7天缺陷趋势」，
        直接比较差一个空格就红，统一归一后再比。
        """
        return "".join((text or "").split())

    # ================= 页面动作 =================
    def open(self, timeout: float = 20) -> None:
        """打开统计报表页。

        不硬等 .page-title（万一类名变了会污染所有用例），
        只要是「标题 或 任意一张卡片」出现，就认为页面进来了。
        """
        self.open_path("/stats")
        self.wait_until(
            lambda: self.count(self.PAGE_TITLE) > 0 or self.count(self.STAT_CARD_ANY) > 0,
            timeout=timeout,
            interval=0.3,
            message=(
                f"打开统计页后 {timeout}s 内既没有 .page-title 也没有 .stat-card，"
                f"当前 URL={self.page.url}——检查 StatsPage.open 的路径是不是 /stats"
            ),
        )
        self.wait_loading_cycle()

    def wait_loading_off(self, timeout: float = 20) -> None:
        """等 v-loading 遮罩撤掉（没有遮罩时立刻返回）。"""
        try:
            expect(self.page.locator(f"{self.LOADING_MASK}:visible")).to_have_count(
                0, timeout=timeout * 1000
            )
        except Exception:
            print(f"[STATS] ⚠️ loading 遮罩 {timeout}s 内没消失，继续往下走")

    def wait_loading_cycle(self, appear_timeout: float = 2, timeout: float = 20) -> None:
        """尽量抓到一次遮罩的「出现 → 消失」。

        `loading` 初值是 ref(false)，fetchAll() 开头才置 true，遮罩可能在页面
        就绪之后才出现。所以只等「消失」会秒过、读到初始 0。这里先努力抓到出现，
        抓不到（接口太快）就直接返回，交给 wait_stats_stable 的多轮采样兜底。
        """
        try:
            self.wait_until(
                lambda: self.count(f"{self.LOADING_MASK}:visible") > 0,
                timeout=appear_timeout,
                interval=0.1,
            )
        except AssertionError:
            return
        self.wait_loading_off(timeout=timeout)

    def select_project(self, project_name: str) -> None:
        """切换顶部项目筛选下拉框（只列出进行中的项目）"""
        self.click(self.PROJECT_SELECT)
        expr = self.PROJECT_OPTION.replace("{name}", project_name)
        self.pick_visible(expr).click()
        # 下拉收起，再等数据重新渲染
        try:
            expect(self.page.locator(".el-select-dropdown:visible")).to_have_count(
                0, timeout=5_000
            )
        except Exception:
            pass
        self.wait_loading_cycle()

    def get_page_desc(self) -> str:
        """页头说明文案；说明已经被删掉时返回空串（不抛异常）。"""
        if not self.is_visible(".page-desc", timeout=2):
            return ""
        return self.text_of(".page-desc", timeout=2)

    # ================= 卡片读取 =================
    def get_stat_value(self, label: str, timeout: float = 10, wait_loading: bool = True) -> str:
        """取指定统计卡片的值。

        例：get_stat_value("任务总数") -> "12"
            get_stat_value("任务完成率") -> "50%"（百分比卡走 el-progress 的文本）
        取不到返回空串（交给 check_cards 断言，报错信息里会带卡片原文）。

        wait_loading=False 用于轮询采样时跳过遮罩等待。
        """
        if wait_loading:
            self.wait_loading_off(timeout=5)

        card = self.visible(self.STAT_CARD.replace("{label}", label), timeout=timeout)
        for sub in (self.STAT_VALUE, self.STAT_PROGRESS):
            loc = card.locator(sub).first
            try:
                if loc.count():
                    txt = loc.inner_text().strip()
                    if txt:
                        return txt
            except Exception:
                continue

        print(f"[STATS] ⚠️ 卡片「{label}」里没找到 .stat-card__value / .el-progress__text，"
              f"卡片原文 = {(card.inner_text() or '').strip()!r}")
        return ""

    def get_card_labels(self) -> list:
        """所有统计卡片的 label，按页面顺序。"""
        labels = []
        for el in self.page.locator(self.STAT_CARD_ANY).all():
            loc = el.locator(self.STAT_LABEL).first
            if not loc.count():
                continue
            try:
                t = loc.inner_text().strip()
            except Exception:
                continue
            if t:
                labels.append(t)
        return labels

    def _read_all_values(self, labels: list) -> dict:
        """一次采样：{label: value}。采样期间不等遮罩，交给 wait_stats_stable 反复采。"""
        out = {}
        for label in labels:
            try:
                out[label] = self.get_stat_value(label, timeout=2, wait_loading=False)
            except Exception:
                out[label] = "<取不到>"
        return out

    def wait_stats_stable(self, labels: list, stable_rounds: int = 3,
                          timeout: float = 15, poll: float = 0.5) -> dict:
        """等卡片数值稳定：连续 stable_rounds 次采样完全一致，才认为数据已落定。

        为什么不只靠遮罩：`loading = ref(false)` 是初值，fetchAll() 开头才置 true，
        页面刚就绪时遮罩可能还没出现，「等遮罩消失」会秒过、读到 overview 的初始 0。
        也不靠「两次一致」——两次都在 API 返回前采样就都是 0，一样会骗过判定。
        """
        state = {"last": {}, "streak": 0}

        def _probe():
            cur = self._read_all_values(labels)
            complete = bool(cur) and all(v not in ("", "<取不到>") for v in cur.values())
            if complete and cur == state["last"]:
                state["streak"] += 1
                if state["streak"] >= stable_rounds:
                    return cur
            else:
                state["streak"] = 0
            state["last"] = cur
            return False

        try:
            return self.wait_until(_probe, timeout=timeout, interval=poll)
        except AssertionError:
            print(f"[STATS] ⚠️ 卡片数值 {timeout}s 内没稳定（连续 {stable_rounds} 次一致才算稳定），"
                  f"最后一次 = {state['last']}")
            return state["last"]

    def check_cards(self, expected_labels: list, percent_labels: list = ()) -> dict:
        """校验卡片：label 顺序、数值已渲染、数值形态。

        只校验前 len(expected_labels) 个 label，允许后面再加卡片（加卡不该红用例）。
        数值卡必须纯整数（容忍千分位逗号），百分比卡必须带 % 后缀。
        返回稳定后的 {label: value}，供用例做进一步断言。
        """
        labels = self.get_card_labels()
        print(f"[STATS] 卡片 label：{labels}")
        assert labels[:len(expected_labels)] == list(expected_labels), (
            f"卡片顺序/文案不对：实际 {labels!r}，期望前 {len(expected_labels)} 个是 "
            f"{list(expected_labels)!r}"
        )

        values = self.wait_stats_stable(list(expected_labels))
        print(f"[STATS] 卡片数值：{values}")

        for label in expected_labels:
            raw = str(values.get(label, "")).strip()
            assert raw, (
                f"卡片「{label}」取不到值——跑 print(stats_page.debug_dump()) 对照真实 DOM"
            )
            if label in percent_labels:
                assert raw.endswith("%"), f"「{label}」是进度卡，应带 %，实际 {raw!r}"
            else:
                assert raw.replace(",", "").isdigit(), f"「{label}」应是整数，实际 {raw!r}"
        return values

    # ================= 图表标题 =================
    def get_chart_titles(self) -> list:
        """获取所有图表卡片标题（已去空白、已过滤空标题）。"""
        titles = []
        for el in self.page.locator(self.CHART_HEADERS).all():
            try:
                t = el.inner_text().strip()
            except Exception:
                continue
            if t:
                titles.append(t)
        return titles

    def get_norm_titles(self) -> list:
        """标题归一后的列表，便于和期望值逐个对比。"""
        return [self.norm(t) for t in self.get_chart_titles()]

    def get_chart_title(self, index: int) -> str:
        titles = self.get_chart_titles()
        return titles[index] if index < len(titles) else ""

    def wait_chart_titles(self, need: int = 4, timeout: float = 20) -> list:
        """等图表标题凑够 need 个，返回原始标题 list。

        4 张图表卡片是常驻渲染的（有没有数据都渲染，没数据只是图里显示「暂无数据」），
        所以标题几乎立刻可读；这里显式等待是为了扛住路由切换/慢首屏。
        超时也返回 list（可能是空/不足），让后续断言给出可读原因，而不是 IndexError。
        """
        try:
            return list(
                self.wait_until(
                    lambda: (lambda t: t if len(t) >= need else False)(self.get_chart_titles()),
                    timeout=timeout,
                    interval=0.3,
                )
            )
        except AssertionError:
            got = self.get_chart_titles() or []
            print(f"[STATS] ⚠️ {timeout}s 内只拿到 {len(got)} 个标题：{got}")
            return got

    def check_titles(self, expected: list, view: str, timeout: float = 20) -> list:
        """等标题就绪并逐个精确比对（用 `in` 会被「我的X」包含「X」骗过去）。"""
        titles = self.wait_chart_titles(need=len(expected), timeout=timeout)
        norm_titles = [self.norm(t) for t in titles]
        assert len(norm_titles) >= len(expected), (
            f"{view} 图表数量不足，期望至少 {len(expected)} 个，"
            f"实际 {len(norm_titles)} 个：{titles!r}"
        )
        for i, exp in enumerate(expected):
            act = norm_titles[i]
            assert act == exp, (
                f"{view} 第 {i + 1} 张图标题不对：实际 {titles[i]!r}，期望 {exp!r}；"
                f"全部标题：{titles!r}"
            )
        print(f"[STATS] {view} 图表标题全部匹配：{titles}")
        return titles

    def is_chart_empty(self, index: int) -> bool:
        """判断第 N 个图表（0 基）是否显示「暂无数据」。"""
        headers = self.page.locator(self.CHART_HEADERS).all()
        if index >= len(headers):
            return False
        card = headers[index].locator(
            "xpath=./ancestor::div[{}]".format(_class_token("chart-card"))
        ).first
        empty = card.locator(self.CHART_EMPTY).first
        if not empty.count() or not empty.is_visible():
            return False
        return "暂无数据" in (empty.inner_text() or "")

    # ================= 排查用 =================
    def debug_dump(self) -> dict:
        """一次性打印页面事实，用来核对文案/定位器。

        用法：print(stats_page.debug_dump())
        """
        cards = []
        for el in self.page.locator(self.STAT_CARD_ANY).all():
            label_loc = el.locator(self.STAT_LABEL).first
            label = label_loc.inner_text().strip() if label_loc.count() else "<无 .stat-card__label>"
            value = ""
            for sub in (self.STAT_VALUE, self.STAT_PROGRESS):
                loc = el.locator(sub).first
                if not loc.count():
                    continue
                try:
                    value = loc.inner_text().strip()
                except Exception:
                    continue
                if value:
                    break
            cards.append({"label": label, "value": value, "raw": (el.inner_text() or "").strip()})

        dump = {
            "url": self.page.url,
            "page_title": self._safe_text(self.PAGE_TITLE),
            "cards": cards,
            "chart_titles": self.get_chart_titles(),
        }
        print(f"[STATS-DUMP] {dump}")
        return dump

    def _safe_text(self, locator) -> str:
        try:
            return (self.visible(locator, timeout=3).inner_text() or "").strip()
        except Exception:
            return "<取不到>"
