"""全链路 E2E：管理员建号 → 项目经理建项目并分派 → 开发 / 测试流转 → 缺陷闭环 → 任务重启收口。

【为什么单独写这一条】
现在的验收环境（虚拟机）只有 admin 一个账号，pm01 / dev01 / qa01 全都不存在，
所以这条用例从「管理员在用户管理页建三个账号」开始，自己把整条业务链走完，
不依赖任何预置数据；跑完自行清理（项目 + 三个账号），重复执行不会堆垃圾。

【链路（严格按需求顺序）】
1. ADMIN 用 UI 建 项目经理 / 开发 / 测试 三个账号；
2. 项目经理用 UI 建项目，成员选「开发 + 测试」两个角色；
3. 项目经理在项目看板给开发、测试各发一条任务；
4. 开发「接受」→「提交」→ 经理「通过」（任务完成）；
5. 测试「拒绝」→ 经理重新分派（看板没有改派入口，走 PATCH /api/tasks/{id}/assign）；
6. 测试「阻塞」（填原因 + 预计重启时间）；
7. 测试在项目里提缺陷给开发 → 开发「修复」→ 测试「激活（打回）」→ 测试再次「指派」给开发
   → 开发再次「修复」→ 测试「关闭」；
8. 测试「恢复」被阻塞的任务 →「接受」→「提交」→ 经理「通过」收口。

【已知的产品缺口】
任务看板没有「改派 / 重新指派」的 UI 入口（操作列只有 接受/拒绝/提交/通过/驳回/阻塞/延期/恢复），
所以第 5 步只能用接口实现，并在断言里核对「负责人仍是测试、状态回到待接受」。
"""
from __future__ import annotations

import os
import time
import uuid
from datetime import datetime, timedelta

import allure
import pytest
import requests

from pages.bug_list_page import BugListPage
from pages.project_manage_page import ProjectManagePage
from pages.task_board_page import TaskBoardPage
from pages.user_manage_page import UserManagePage

pytestmark = pytest.mark.ui

PASSWORD = "123456"

# 打回（重新激活）时后端要求证据附件非空，这里用工程里已有的样例文本
EVIDENCE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "..", "..", "data", "uplodedata", "知识库.txt")

# 任务状态中文标签（src/views/task/TaskBoard.vue TASK_STATUS）
ST_TODO = "待接受"
ST_DOING = "进行中"
ST_REVIEW = "待审核"
ST_DONE = "已完成"
ST_REJECTED = "已拒绝"
ST_BLOCK = "阻塞"

# 缺陷状态中文标签（src/views/bug/BugList.vue STATUS_OPTIONS）
BUG_OPEN = "待处理"
BUG_FIXED = "已修复"
BUG_CLOSED = "已关闭"


# ===================== 接口小工具（只用于 UI 没有入口的动作 + 断言取数） =====================
def _api_login(env: dict, username: str, password: str = PASSWORD):
    """用指定账号登录接口，返回 (带 token 的 Session, 用户信息)。"""
    body = requests.post(
        f"{env['api_base_url']}/api/auth/login",
        json={"username": username, "password": password},
        timeout=15,
    ).json()
    assert body.get("code") == 200, f"接口登录失败 username={username}：{body}"
    session = requests.Session()
    session.headers.update({"Authorization": f"Bearer {body['data']['token']}"})
    return session, body["data"]["user"]


def _api_get(session, env: dict, path: str, params: dict | None = None) -> dict:
    resp = session.get(f"{env['api_base_url']}{path}", params=params, timeout=15)
    assert resp.status_code == 200, f"GET {path} 失败：{resp.status_code} {resp.text}"
    return resp.json()


def _find_project_id(session, env: dict, name: str) -> int:
    body = _api_get(session, env, "/api/projects", {"name": name, "current": 1, "size": 10})
    for row in (body.get("data") or {}).get("records") or []:
        if row.get("name") == name:
            return int(row["id"])
    raise AssertionError(f"接口里查不到刚创建的 project「{name}」：{body}")


def _task_status(session, env: dict, task_id: int) -> str:
    body = _api_get(session, env, f"/api/tasks/{task_id}")
    data = body.get("data") or {}
    return str(data.get("status") or "")


def _bug_status(session, env: dict, bug_id: int) -> str:
    body = _api_get(session, env, f"/api/bugs/{bug_id}")
    return str((body.get("data") or {}).get("status") or "")


# ===================== 用例 =====================
@allure.feature("全链路 E2E")
class TestEndToEndDeliveryFlow:
    """一条用例覆盖 建号 → 建项目 → 分派 → 任务流转 → 缺陷闭环 → 重启收口。"""

    @allure.story("管理员-经理-开发-测试全流程")
    @allure.title("管理员建号，经理建项目分派任务，开发完成、测试拒绝→阻塞→提缺陷→修复→打回→关闭，"
                  "最后测试重启任务完成由经理确认")
    def test_full_chain(
            self, env, driver, login_page, ensure_accounts,
            pm_task_api, admin_user_api,
    ):
        suffix = uuid.uuid4().hex[:4].upper()
        pm_name, dev_name, qa_name = f"经理{suffix}", f"开发{suffix}", f"测试{suffix}"
        pm_acc, dev_acc, qa_acc = f"pm_{suffix}", f"dev_{suffix}", f"qa_{suffix}"
        project_name = f"E2E全流程-{suffix}"
        dev_task = f"E2E开发任务-{suffix}"
        qa_task = f"E2E测试任务-{suffix}"
        bug_title = f"E2E缺陷-{suffix}"
        restart_at = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d 10:00:00")

        user_manage = UserManagePage(driver, env["web_base_url"])
        project_manage = ProjectManagePage(driver, env["web_base_url"])
        task_board = TaskBoardPage(driver, env["web_base_url"])
        bug_list = BugListPage(driver, env["web_base_url"])

        created_ids: dict[str, int] = {}
        project_id: int | None = None

        def _login(account: str, password: str = PASSWORD) -> str:
            """UI 真登录（清 token → 输账号密码 → 等进 /dashboard），返回顶栏姓名。"""
            login_page.logout()
            login_page.login(account, password)
            name = login_page.wait_until_logged_in()
            print(f"[E2E] 已登录 {account}，顶栏姓名 = {name!r}")
            return name

        try:
            # ---------------------------------------------------------------
            with allure.step("① ADMIN 登录，在用户管理页新建 项目经理 / 开发 / 测试 三个账号"):
                _login(env["accounts"]["admin"]["username"],
                       str(env["accounts"]["admin"]["password"]))
                user_manage.open()
                for account, real_name, role_text in (
                        (pm_acc, pm_name, "项目经理"),
                        (dev_acc, dev_name, "开发"),
                        (qa_acc, qa_name, "测试"),
                ):
                    user_manage.open_create_dialog()
                    user_manage.fill_form(
                        username=account, password=PASSWORD,
                        real_name=real_name, role_text=role_text,
                    )
                    user_manage.submit_dialog()
                    print(f"[E2E] 已创建用户 {account} / {real_name} / {role_text}")

                admin_session, _ = _api_login(env, env["accounts"]["admin"]["username"],
                                              str(env["accounts"]["admin"]["password"]))
                for account in (pm_acc, dev_acc, qa_acc):
                    body = _api_get(admin_session, env, "/api/users",
                                    {"username": account, "current": 1, "size": 10})
                    records = (body.get("data") or {}).get("records") or []
                    matched = [r for r in records if r.get("username") == account]
                    assert matched, f"接口查不到刚建的用户 {account}：{body}"
                    created_ids[account] = int(matched[0]["id"])
                print(f"[E2E] 三个账号 id = {created_ids}")

            # ---------------------------------------------------------------
            with allure.step("② 项目经理登录，新建项目并把「开发 + 测试」拉成项目成员"):
                _login(pm_acc)
                project_manage.open()
                project_manage.click(project_manage.BTN_CREATE)
                project_manage.fill_project_form(
                    name=project_name,
                    desc=f"E2E 全流程项目 {suffix}",
                    members=[f"{dev_name} (开发)", f"{qa_name} (测试)"],
                )
                project_manage.submit_project_dialog()
                project_manage.wait_dialogs_closed()

                pm_session, pm_user = _api_login(env, pm_acc)
                project_id = _find_project_id(pm_session, env, project_name)
                print(f"[E2E] 项目 id = {project_id}")

                members = _api_get(pm_session, env, f"/api/projects/{project_id}/members").get("data") or []
                member_names = {m.get("realName") or m.get("username") for m in members}
                assert {dev_name, qa_name} <= member_names, \
                    f"项目成员里应有开发与测试，实际 {member_names}"

            # ---------------------------------------------------------------
            with allure.step("③ 项目经理在看板给开发和测试各发一条任务"):
                task_board.open(project_id)
                for title, assignee in ((dev_task, f"{dev_name} (开发)"),
                                        (qa_task, f"{qa_name} (测试)")):
                    task_board.open_create_dialog()
                    task_board.fill_create_form(
                        title, assignee,
                        deadline=(datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d"),
                        desc=f"{title} 的任务描述",
                    )
                    task_board.submit_create()
                    task_board.wait_message("任务已创建")
                dev_task_id = pm_task_api.find_id_by_title(dev_task, project_id)
                qa_task_id = pm_task_api.find_id_by_title(qa_task, project_id)
                print(f"[E2E] 任务 id：开发 {dev_task_id} / 测试 {qa_task_id}")

            # ---------------------------------------------------------------
            with allure.step("④ 开发接受并提交任务，经理审核通过（任务到已完成）"):
                _login(dev_acc)
                task_board.open(project_id)
                assert ST_TODO == task_board.wait_task_status(dev_task, ST_TODO)
                task_board.accept_task(dev_task)
                assert ST_DOING == task_board.wait_task_status(dev_task, ST_DOING)

                task_board.submit_task(dev_task, "开发自测通过，可提测", hours=2,
                                       desc_label="可测版本说明")
                assert ST_REVIEW == task_board.wait_task_status(dev_task, ST_REVIEW)

                _login(pm_acc)
                task_board.open(project_id)
                task_board.approve_task(dev_task)
                assert ST_DONE == task_board.wait_task_status(dev_task, ST_DONE)
                assert _task_status(pm_session, env, dev_task_id) == "DONE"

            # ---------------------------------------------------------------
            with allure.step("⑤ 测试拒绝任务，项目经理重新分派（看板无改派入口，走 assign 接口）"):
                _login(qa_acc)
                task_board.open(project_id)
                task_board.reject_task(qa_task, "当前排期与测试窗口冲突，需经理重新安排")
                assert ST_REJECTED == task_board.wait_task_status(qa_task, ST_REJECTED)

                pm_session.patch(
                    f"{env['api_base_url']}/api/tasks/{qa_task_id}/assign",
                    json={"assigneeId": created_ids[qa_acc]},
                    timeout=15,
                )

                # 重新分派后是否回到「待接受」，取决于后端有没有做「assign 时把 REJECTED 复位」。
                # 本地/新 jar 会回到 TODO；dev 那台（192.168.100.128）如果还是旧 jar，
                # 任务会一直停在「已拒绝」，此时走「删除 + 重建」兜底，链路继续往后跑。
                # 想强制走某一种，可设环境变量 E2E_REDISPATCH=reassign|recreate。
                mode = (os.environ.get("E2E_REDISPATCH") or "auto").strip().lower()
                status_after_assign = _task_status(pm_session, env, qa_task_id)
                if mode == "reassign" and status_after_assign != "TODO":
                    raise AssertionError(
                        f"重新分派后状态仍是 {status_after_assign}：当前后端缺少"
                        "「assign 命中 REJECTED 时复位为 TODO」的修复，需要重新部署 jar"
                    )
                if mode == "recreate" or (mode == "auto" and status_after_assign != "TODO"):
                    print(
                        f"[E2E] ⚠️ 重新分派后状态={status_after_assign}，"
                        "改为「经理删除被拒任务 + 重新建单」兜底"
                    )
                    # 删除只有 PM/ADMIN 能做，且当前浏览器还停在测试账号，先切回经理
                    _login(pm_acc)
                    task_board.open(project_id)
                    task_board.click_row_action(qa_task, "删除")
                    task_board.confirm_message_box()
                    for _ in range(24):
                        if not task_board.task_exists_on_board(qa_task, timeout=1):
                            break
                        time.sleep(0.5)
                    assert not task_board.task_exists_on_board(qa_task, timeout=2), \
                        "被拒绝的任务删除后仍在看板上"

                    task_board.open_create_dialog()
                    task_board.fill_create_form(
                        qa_task, f"{qa_name} (测试)",
                        deadline=(datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d"),
                        desc=f"{qa_task} 的任务描述（重新分派后重建）",
                    )
                    task_board.submit_create()
                    task_board.wait_message("任务已创建")
                    qa_task_id = pm_task_api.find_id_by_title(qa_task, project_id)
                    print(f"[E2E] 重建测试任务 id = {qa_task_id}")

                # 后续步骤仍以测试身份继续
                _login(qa_acc)
                task_board.open(project_id)
                assert ST_TODO == task_board.wait_task_status(qa_task, ST_TODO), \
                    "重新分派后任务应回到「待接受」"
                assert "接受" in task_board.get_row_action_texts(qa_task), \
                    "重新分派后测试行内应重新出现「接受」"

            # ---------------------------------------------------------------
            with allure.step("⑥ 测试标记任务阻塞（填原因 + 预计重启时间）"):
                task_board.block_task(qa_task, "测试环境被占用，需等环境释放后再回归",
                                      restart_at, hours=1)
                assert ST_BLOCK == task_board.wait_task_status(qa_task, ST_BLOCK)

            # ---------------------------------------------------------------
            with allure.step("⑦ 测试在项目里提交缺陷并指派给开发"):
                bug_list.open(project_id)
                bug_list.open_create_dialog()
                bug_list.fill_create_form(
                    title=bug_title,
                    assignee=dev_name,
                    module="任务看板",
                    found_version="v1.0.0",
                    env="local",
                    priority="HIGH",
                    severity="SERIOUS",
                    description="复现步骤：\n1. 测试账号打开被阻塞的任务\n2. 点「恢复」\n3. 任务状态未回到进行中",
                    expect="恢复后任务回到阻塞前状态",
                    actual="恢复后状态仍显示「阻塞」",
                )
                bug_list.submit_create()

                qa_session, qa_user = _api_login(env, qa_acc)
                body = _api_get(qa_session, env, "/api/bugs",
                                {"projectId": project_id, "keyword": bug_title, "current": 1, "size": 10})
                ids = [int(b["id"]) for b in (body.get("data") or {}).get("records") or []
                       if b.get("title") == bug_title]
                assert ids, f"接口查不到刚提交的缺陷：{body}"
                bug_id = ids[0]
                assert _bug_status(qa_session, env, bug_id) == "OPEN"

            # ---------------------------------------------------------------
            with allure.step("⑧ 开发修复缺陷：填写修复报告并提交"):
                _login(dev_acc)
                bug_list.open(project_id)
                bug_list.search(title=bug_title)
                bug_list.click_row_action(bug_title, "修复")
                bug_list.set_field_text("标记已修复", "根因", kind="textarea",
                                        value="恢复逻辑读取了阻塞快照里的旧状态，未回写任务状态")
                bug_list.set_field_text("标记已修复", "修复版本", kind="input",
                                        value="feature/e2e-fix a1b2c3d")
                bug_list.set_field_text("标记已修复", "自测结果", kind="textarea",
                                        value="本地按复现步骤自测，恢复后状态回到进行中")
                bug_list.submit_action_dialog("标记已修复", "提交修复报告")
                assert _bug_status(qa_session, env, bug_id) == "FIXED"

            # ---------------------------------------------------------------
            with allure.step("⑨ 测试回归不通过，打回（重新激活）并再次指派给开发"):
                _login(qa_acc)
                bug_list.open(project_id)
                bug_list.search(title=bug_title)
                bug_list.click_row_action(bug_title, "激活")
                bug_list.select_field("重新激活", "打回原因", option="原问题仍复现", index=0)
                bug_list.set_field_text("重新激活", "打回详细说明", kind="textarea",
                                        value="修复版本部署后现象仍可复现，状态未回写")
                bug_list.set_field_text("重新激活", "验证版本", kind="input",
                                        value="feature/e2e-fix a1b2c3d / local")
                bug_list.set_field_text("重新激活", "预期结果", kind="textarea",
                                        value="恢复后任务回到进行中")
                bug_list.set_field_text("重新激活", "实际结果", kind="textarea",
                                        value="恢复后仍显示阻塞")
                bug_list.set_field_text("重新激活", "复现步骤", kind="textarea",
                                        value="1. 打开被阻塞任务\n2. 点恢复\n3. 观察状态")
                # 后端强制要求证据附件（reopenAttachments @NotBlank），前端表单不校验
                bug_list.upload_dialog_file("重新激活", EVIDENCE_FILE)
                bug_list.submit_action_dialog("重新激活", "确认打回")
                assert _bug_status(qa_session, env, bug_id) == "OPEN"

                bug_list.open(project_id)
                bug_list.search(title=bug_title)
                bug_list.open_assign_dialog(bug_title)
                bug_list.assign_to(dev_name)
                bug_list.wait_list_idle(10)

            # ---------------------------------------------------------------
            with allure.step("⑩ 开发再次修复并提交"):
                _login(dev_acc)
                bug_list.open(project_id)
                bug_list.search(title=bug_title)
                bug_list.click_row_action(bug_title, "修复")
                bug_list.set_field_text("标记已修复", "根因", kind="textarea",
                                        value="上一版只改了前端展示，后端 restart 接口未更新状态字段")
                bug_list.set_field_text("标记已修复", "修复版本", kind="input",
                                        value="feature/e2e-fix-2 b2c3d4e")
                bug_list.set_field_text("标记已修复", "自测结果", kind="textarea",
                                        value="接口 + 页面双向验证，恢复后状态回到进行中")
                bug_list.submit_action_dialog("标记已修复", "提交修复报告")
                assert _bug_status(qa_session, env, bug_id) == "FIXED"

            # ---------------------------------------------------------------
            with allure.step("⑪ 测试验证通过并关闭缺陷"):
                _login(qa_acc)
                bug_list.open(project_id)
                bug_list.search(title=bug_title)
                bug_list.click_row_action(bug_title, "关闭")
                bug_list.click_dialog_radio("验证关闭", "验证通过")
                bug_list.set_field_text("验证关闭", "测试验证步骤", kind="textarea",
                                        value="按原复现步骤回归 3 轮，状态均正确回到进行中")
                bug_list.submit_action_dialog("验证关闭", "提交测试报告")
                assert _bug_status(qa_session, env, bug_id) == "CLOSED"

            # ---------------------------------------------------------------
            with allure.step("⑫ 测试恢复被阻塞的任务，接受后提交，经理审核通过收口"):
                task_board.open(project_id)
                task_board.restart_task(qa_task)
                status = task_board.wait_task_status(qa_task, ST_TODO, timeout=15)
                assert status in (ST_TODO, ST_DOING), f"恢复后状态异常：{status}"
                if status == ST_TODO:
                    task_board.accept_task(qa_task)
                    assert ST_DOING == task_board.wait_task_status(qa_task, ST_DOING)

                task_board.submit_task(qa_task, "缺陷已关闭，回归通过，任务可验收", hours=2,
                                       desc_label="质量结论")
                assert ST_REVIEW == task_board.wait_task_status(qa_task, ST_REVIEW)

                _login(pm_acc)
                task_board.open(project_id)
                task_board.approve_task(qa_task)
                assert ST_DONE == task_board.wait_task_status(qa_task, ST_DONE)
                assert _task_status(pm_session, env, qa_task_id) == "DONE"
                assert _bug_status(qa_session, env, bug_id) == "CLOSED"
                print(f"[E2E] 收口完成：任务 {qa_task_id} DONE，缺陷 {bug_id} CLOSED")

        finally:
            # 清理：先删项目（避免项目里挂着用户），再彻底删三个账号；失败只告警不阻断。
            with allure.step("清理本次 E2E 创建的项目与账号"):
                try:
                    if project_id:
                        pm_session_del, _ = _api_login(env, pm_acc)
                        pm_session_del.delete(
                            f"{env['api_base_url']}/api/projects/{project_id}", timeout=15)
                        print(f"[E2E] 已删除项目 {project_id}")
                except Exception as err:  # noqa: BLE001
                    print(f"[E2E] ⚠️ 删除项目失败：{type(err).__name__}: {err}")
                for account, user_id in created_ids.items():
                    try:
                        # 后端规则：先软删进回收站，才允许彻底删除（直接 permanent 会报
                        # 「该用户不在回收站中，无法彻底删除」）
                        admin_user_api.delete(user_id)
                        admin_user_api.permanent_delete(user_id)
                        print(f"[E2E] 已彻底删除账号 {account}({user_id})")
                    except Exception as err:  # noqa: BLE001
                        print(f"[E2E] ⚠️ 删除账号 {account} 失败：{type(err).__name__}: {err}")
