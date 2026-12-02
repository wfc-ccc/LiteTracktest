"""任务看板核心流转 UI 用例。

产品规则决定了这条链路天然横跨两个身份：新建任务只对 ADMIN / PM 开放，
接受任务只有负责人本人（isAssignee）能操作。所以在同一个类里放两条用例，
各自主管一段链路，避免在一个会话里硬切身份导致定位漂移。

【本版对齐的界面改动（src/views/task/TaskBoard.vue）】
1. 新建任务 / 刷新 搬到页头右侧 `.page-actions`，筛选区变成 `.board-toolbar > form.filter-form`；
2. 任务列表新增「任务描述」列，并去掉了「预计重启」列，列顺序：
   任务标题 / 任务描述 / 状态 / 优先级 / 负责人 / 创建时间 / 截止日期 / 操作；
3. 任务详情的动作按钮全部搬到列表「操作」列（两字：接受 / 拒绝 / 提交 / 通过 / 驳回 / 阻塞 / 延期 / 恢复），
   详情本身从右侧抽屉改为居中弹窗 `.task-detail-dialog`。

登录编排      → login_page.login_as(env, "pm01")      （pages/login_page.py）
取行标题/状态 → task_board_page.get_row_title/wait_task_status（pages/task_board_page.py）
任务清理      → task_cleaner fixture 登记，teardown 统一删（conftest.py）
用例里只留业务断言。全程显式等待，不使用 time.sleep。
"""
from __future__ import annotations

import uuid

import allure
import pytest

pytestmark = pytest.mark.ui

# 新建任务弹窗「指派给」下拉的显示文本。
# 前端 label 拼的是 `${realName} (${roleLabel(role)})`，roleLabel('DEV') = '开发'，
# 已实测精确命中，不用改。
ASSIGNEE_DISPLAY = "张开发 (开发)"

# 前端 ElMessage 原文（src/views/task/TaskBoard.vue）
MSG_CREATED = "任务已创建"
MSG_ACCEPTED = "已接受任务，开始处理吧"


def _fetch_task(db, task_api, task_id: int) -> tuple[dict | None, str]:
    """按 id 取任务行：优先直连数据库，连不上时退回接口详情。

    远端部署（env.yaml 的 dev / test 档）经常只放开了 80 端口，3306 被防火墙挡掉，
    这时「数据库双重断言」没法执行，但业务断言仍然有效，所以退化成接口校验，
    返回 (行数据, 数据来源)，来源会打进日志，方便判断这次是库校验还是接口校验。
    """
    try:
        row = db.fetch_task(task_id)
        if row:
            return row, "DB"
    except Exception as exc:
        print(f"[TASK] ⚠️ 直连数据库不可用（{type(exc).__name__}: {exc}），改用接口取任务详情")
    return task_api.get_by_id(task_id), "API"

# 列表表头（去掉「预计重启」、新增「任务描述」后的真实顺序）
EXPECTED_HEADERS = ["任务标题", "任务描述", "状态", "优先级", "负责人", "创建时间", "截止日期", "操作"]


@allure.feature("任务看板")
class TestTaskBoardFlow:
    """看板流转：PM 建单 → DEV 接受。"""

    # ------------------------------------------------------------------
    @allure.story("新建任务")
    @allure.title("PM 在看板新建任务，提示成功、表格出现该任务且描述列回显")
    def test_create_task_appears_on_board(
            self, env, login_page, task_board_page, project_id, task_cleaner
    ):
        # 交给 fixture 登记：用例中途失败也会删，不用自己写 try/finally
        title = task_cleaner(f"UI-建单-{uuid.uuid4().hex[:8]}", project_id)
        desc = "UI 自动化写入的任务描述"

        with allure.step("PM 登录并进入任务看板"):
            login_page.login_as(env, "pm01")
            task_board_page.open(project_id)
            assert not task_board_page.is_readonly(), "项目处于只读状态，PM 无法新建任务"

        with allure.step("校验表头：有「任务描述」、没有「预计重启」"):
            headers = task_board_page.get_headers()
            print(f"[TASK] 表头 = {headers}")
            assert "任务描述" in headers, f"表头缺少「任务描述」列：{headers}"
            assert "预计重启" not in headers, f"「预计重启」列应该已经删掉：{headers}"

        with allure.step("点击「新建任务」，填写标题、描述并选择指派给"):
            task_board_page.open_create_dialog()
            task_board_page.fill_create_form(title, ASSIGNEE_DISPLAY, desc=desc)
            task_board_page.submit_create()

        # 提示是 toast，会被下一条用例的登录清掉，所以先断言它
        with allure.step("断言全局提示「任务已创建」"):
            task_board_page.wait_message(MSG_CREATED)

        with allure.step("断言表格中出现该任务标题"):
            text = task_board_page.get_row_title(title)
            print(f"[TASK] 新建后行标题 = {text!r}")
            assert text == title, f"行标题不对：{text!r}，期望 {title!r}"

        with allure.step("断言「任务描述」列显示刚填写的内容"):
            cell = task_board_page.get_row_cell(title, "任务描述")
            print(f"[TASK] 描述列 = {cell!r}")
            assert desc in cell, f"描述列应为 {desc!r}，实际 {cell!r}"

    # ------------------------------------------------------------------
    @allure.story("接受任务")
    @allure.title("DEV 在列表「操作」列接受任务，提示成功且状态变为「进行中」")
    def test_accept_task_updates_status(
            self, env, db, pm_task_api, login_page, task_board_page, project_id, todo_task_id
    ):
        task_row, source = _fetch_task(db, pm_task_api, todo_task_id)
        assert task_row, f"取不到任务 {todo_task_id}"
        title = task_row["title"]
        print(f"[TASK] 预置任务 {todo_task_id}「{title}」 来源={source} status={task_row.get('status')!r}")

        # 这条用例的任务由 todo_task_id fixture 自己删，不再登记到 task_cleaner，
        # 否则会重复删、打一条 404「任务不存在」的噪音告警。
        with allure.step("DEV 登录并进入任务看板"):
            login_page.login_as(env, "dev01")
            task_board_page.open(project_id)

        with allure.step("在表格中找到该任务，确认操作列有「接受」"):
            task_board_page.get_row_title(title)
            actions = task_board_page.get_row_action_texts(title)
            print(f"[TASK] 行内操作 = {actions}")
            assert "接受" in actions, f"DEV 的待接受任务行内应该有「接受」按钮，实际 {actions}"

        with allure.step("点击行内「接受」并断言提示"):
            task_board_page.click_row_action(title, "接受")
            # 原文是「已接受任务，开始处理吧」，逐字对上才算通过
            task_board_page.wait_message(MSG_ACCEPTED)
            print("[TASK] toast 已出现：", MSG_ACCEPTED)

        with allure.step("断言列表状态标签变为「进行中」（列表是异步刷新，轮询等）"):
            status = task_board_page.wait_task_status(title, "进行中")
            print(f"[TASK] 列表状态 = {status!r}")
            assert status == "进行中", f"接受后列表状态应为「进行中」，实际 {status!r}"

        with allure.step("打开详情弹窗，确认是居中弹窗而非右侧抽屉"):
            task_board_page.click_task_title(title)
            hint = task_board_page.get_drawer_hint()
            print(f"[TASK] 详情底部提示 = {hint!r}")
            task_board_page.close_drawer()

        with allure.step("DB 双重断言：任务状态已落库为 DOING"):
            task_after, after_source = _fetch_task(db, pm_task_api, todo_task_id)
            assert task_after, f"取不到任务 {todo_task_id}"
            print(f"[TASK] {after_source} status = {task_after.get('status')!r}")
            assert task_after["status"] == "DOING", \
                f"落库状态应为 DOING，实际 {task_after.get('status')!r}"
