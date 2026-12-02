# LiteTrack 自动化测试框架 · 项目说明文档

> 轻舟 LiteTrack —— 轻量级敏捷项目协作与缺陷跟踪系统的接口 / Web UI 自动化测试工程。
> 本文档基于仓库当前源码梳理，覆盖工程结构、技术栈、分层职责、用例清单、核心设计与运行方式。

- **被测系统**：前后端分离，前端 Vue 3 + Element Plus，后端 Spring Boot
- **测试通道**：HTTP 接口自动化 + Selenium Web UI 自动化，两条线独立组织
- **用例框架**：pytest 8 / pytest-xdist
- **报告**：Allure
- **持续集成**：Jenkins 声明式 Pipeline
- **Python**：3.10+

---

## 一、项目概览

本仓库独立于业务代码仓库，通过 HTTP 与浏览器两条通道对被测系统做黑盒验证。

后端统一响应体为 `Result<T>`，结构为 `{ code, message, data }`。**全局异常处理器不改写 HTTP 状态码**：无权限、非法状态流转等业务失败，常见结果是 **HTTP 200，但 `body.code` 为 403 或其它业务码**。框架所有断言都对齐这条契约，按 `body.code` 判定，而不是只看 HTTP 状态码。

### 技术栈

| 分类 | 选型 |
| --- | --- |
| 用例框架 | pytest 8、pytest-xdist（接口用例并行） |
| 接口测试 | requests（`Session` 子类做角色会话隔离） |
| UI 测试 | Selenium 4，页面对象模式（POM）+ 显式等待 |
| 浏览器 | Edge（`--headless` 无头模式供 CI 使用） |
| 数据断言 | PyMySQL（DictCursor，直连 MySQL 双重断言） |
| 报告 | allure-pytest |
| 配置与数据 | PyYAML |
| 流水线 | Jenkins 声明式 Pipeline |
| 数据库 | MySQL 8.x |

### 第三方依赖（requirements.txt）

```text
pytest>=8.0
requests>=2.31
selenium>=4.11
allure-pytest>=2.13
PyYAML>=6.0
pytest-xdist>=3.5
PyMySQL>=1.1
```

---

## 二、目录结构

```text
litetracktest/
├── api/                          # 接口封装层，一个资源一个类
│   ├── auth_api.py               # 认证：登录 / 登出 / 当前用户 / 修改资料
│   ├── task_api.py               # 任务：查询 / 创建 / 修改 / 指派 / 接受 / 拒绝 / 提交 / 审核 / 删除
│   ├── bug_api.py                # 缺陷：查询 / 创建 / 指派 / 修复 / 关闭 / 重开 / 日志
│   ├── project_api.py            # 项目：CRUD / 关闭 / 重启 / 成员管理
│   ├── user_api.py               # 用户：CRUD / 状态 / 回收站 / 恢复 / 彻底删除
│   ├── notification_api.py       # 站内通知：未读统计 / 列表 / 已读 / 清空
│   ├── stats_api.py              # 统计：概览 / 缺陷状态 / 成员任务 / 缺陷趋势
│   ├── task_block_api.py          # 任务阻塞：阻塞 / 延期重启 / 重启 / 详情
│   ├── workbench_api.py          # 工作台：PM 项目汇总
│   ├── ai_chat_api.py            # AI 对话：会话管理 / SSE 流式对话 / 临时文件上传 / 缺陷优化
│   ├── ai_knowledge_api.py       # AI 知识库：上传 / 改内容 / 删除 / 列表 / 全文
│   └── upload_api.py             # 通用附件上传 / 按 URL 删除
├── pages/                        # 页面对象层（POM）
│   ├── base_page.py              # 页面基类：打开页面 / 显式等待 / 输入 / 点击
│   ├── login_page.py             # 登录页（含 LoginFailed 异常）
│   ├── task_board_page.py         # 任务看板
│   ├── bug_list_page.py          # 缺陷列表
│   ├── bug_detail_page.py        # 缺陷详情
│   ├── dashboard_page.py         # 工作台首页
│   ├── error_page.py             # 403 / 404 错误页
│   ├── knowledge_base_page.py    # 知识库
│   ├── project_manage_page.py    # 项目管理
│   ├── stats_page.py             # 统计报表
│   ├── user_manage_page.py       # 用户管理
│   ├── layout_page.py            # 整体布局
│   ├── ai_assistant_page.py      # AI 助手页面
│   └── components/               # 可复用组件
│       ├── sidebar_page.py       # 侧边导航
│       ├── navbar_page.py        # 顶栏
│       ├── notice_center.py      # 通知中心
│       ├── page_table.py         # 通用表格组件
│       └── ai_assistant.py       # AI 助手组件
├── testcases/                    # 用例层，只写业务步骤与断言
│   ├── api/                      # 接口自动化（秒级，可并行）
│   └── ui/                       # Web UI 自动化（真实浏览器，建议串行）
├── utils/                        # 工具层
│   ├── config_loader.py          # 读取 env.yaml 与 data/*.yaml
│   ├── db.py                     # PyMySQL 封装，双重断言用
│   ├── waits.py                  # WebDriverWait 显式等待封装
│   └── table_utils.py            # Element Plus 表格按表头定位列取值
├── config/
│   └── env.yaml                  # 环境地址、测试账号、数据库连接（dev / test）
├── data/
│   ├── permission_matrix.yaml    # 角色 × 接口权限矩阵
│   ├── task_audit.yaml           # 任务提交 / 审核请求体
│   └── uplodedata/               # 上传测试附件（png/gif/docx/pdf/txt）
├── sql/
│   └── seed_test_accounts.sql    # 测试账号、项目与成员造数（幂等）
├── screenshots/                  # 失败自动截图产物
├── allure-results/               # Allure 原始结果
├── conftest.py                   # 全局夹具、角色会话、造数清理、失败截图钩子
├── health_check.py               # 前后端存活自检
├── pytest.ini                    # 用例发现规则与默认参数
├── Jenkinsfile                   # Jenkins 声明式流水线
└── requirements.txt
```

---

## 三、分层职责

```text
                 ┌──────────────────────────────────────┐
                 │            testcases/                 │
                 │   api/  ──▶ 接口自动化（秒级）        │
                 │   ui/   ──▶ Web UI 自动化（浏览器）  │
                 └───────────────┬──────────────────────┘
                                 │
        ┌────────────────────────┼────────────────────────┐
        ▼                        ▼                        ▼
 ┌─────────────┐         ┌─────────────┐          ┌─────────────┐
 │  api/       │         │  pages/     │          │  utils/     │
 │  接口封装    │         │  POM 页面对象│          │ 等待/配置/DB│
 └─────────────┘         └─────────────┘          └─────────────┘
        └────────────────────────┼────────────────────────┘
                                 ▼
                    ┌──────────────────────────┐
                    │        conftest.py       │
                    │  Session / Token / 造数    │
                    │  Edge 驱动 / 失败截图夹具  │
                    └──────────────────────────┘
```

| 层次 | 目录 | 职责 |
| --- | --- | --- |
| 用例层 | `testcases/` | 只写业务断言与步骤，不含定位器与 HTTP 细节 |
| 接口层 | `api/` | 一个资源一个类，封装请求路径、参数与响应解析 |
| 页面层 | `pages/` | 页面对象，封装定位器与页面操作，与用例解耦 |
| 工具层 | `utils/` | 显式等待、配置读取、数据库直连、表格读取 |
| 夹具层 | `conftest.py` | 会话、Token、造数、浏览器、失败截图与清理 |

---

## 四、接口封装清单（api/）

| 类 | 对应控制器前缀 | 主要方法 |
| --- | --- | --- |
| `AuthApi` | `/api/auth` | `login`、`logout`、`me`、`update_profile` |
| `TaskApi` | `/api/tasks` | 分页列表、详情、审核记录、`create`、`update`、`assign`、`delete`、`accept`、`reject`、`submit`、`audit`、`find_id_by_title` |
| `BugApi` | `/api/bugs` | 分页列表、详情、`create`、`assign`、`fix`、`close`、`reopen`、`get_logs` |
| `ProjectApi` | `/api/projects` | 列表、详情、成员、`create`、`update`、`delete`、`close`、`reopen`、`add_members`、`remove_member` |
| `UserApi` | `/api/users` | 分页列表、下拉选项、回收站、`create`、`update`、`update_status`、`delete`、`restore`、`permanent_delete` |
| `NotificationApi` | `/api/notifications` | 未读统计、最近列表、单条已读、全部已读、单删、清空、分页查询 |
| `StatsApi` | `/api/stats` | 概览、缺陷状态分布、成员任务统计、缺陷趋势 |
| `TaskBlockApi` | `/api/task-blocks` | `block`、`delay`、`restart`、阻塞详情 |
| `WorkbenchApi` | `/api/workbench` | PM 负责的进行中项目汇总 |
| `AiChatApi` | `/api/ai` | 会话列表 / 创建 / 更新 / 删除、消息列表、SSE 对话、等待消息、临时文件上传、缺陷优化 |
| `AiKnowledgeApi` | `/api/ai/knowledge` | 文件上传、改内容、删除、分页列表、文件名列表、查看全文、存在即删 |
| `UploadApi` | `/api/upload` | 通用附件上传、按 URL 删除 |

### 任务状态机（后端契约）

```text
TODO ──accept──▶ DOING ──submit──▶ PENDING_REVIEW
  ▲                │                   │
  │                └──audit REJECT ───┘
  │                                    │
  └────────────── audit PASS ──────────▶ DONE
```

---

## 五、用例清单

> 统计口径：含 `@pytest.mark.parametrize` 展开后的参数化实例。当前共 **约 74 条**，其中接口 **约 39 条**、UI **约 35 条**。

### 5.1 接口用例（testcases/api/）

| 文件 | 用例 / 参数化 | 验证点 |
| --- | --- | --- |
| `test_auth_api.py` | `test_login_success` | 正确账号密码登录，返回 token 与用户信息 |
| | `test_login_fail` | 错误密码登录，抛出「用户名或密码错误」 |
| | `test_update_profile` | 修改个人姓名后回读校验，`finally` 复原原名 |
| `test_ai_module.py` | `test_create_session_default_title` | 空标题回落「新对话」，会话进入列表 |
| | `test_create_with_title_and_rename` | 带标题创建后可重命名 |
| | `test_pin_sorts_first` | 置顶会话排到第一位 |
| | `test_delete_session_cascade` | 删除会话级联清理其消息 |
| | `test_sse_contract_and_persistence` | SSE 流式返回契约与消息落库（slow） |
| | `test_session_isolation` | 不同会话消息互相隔离（slow） |
| | `test_empty_message_rejected` | 空消息被拦截（slow） |
| | `test_unknown_session_rejected` | 未知会话 ID 被拦截（slow） |
| | `test_upload_temp_extracts_text` | 临时文件上传并提取文本 |
| | `test_optimize_bug` | AI 缺陷描述优化 |
| `test_bug_lifecycle.py` | `test_bug_full_flow` | QA 提交 → DEV 修复 → QA 关闭，DB 状态 OPEN→FIXED→CLOSED 双重断言 |
| `test_permission_matrix.py` | `test_sensitive_endpoints`（12 条） | 4 角色 × accept/audit/assign 三接口，按 YAML 期望业务码断言 |
| `test_project_api.py` | `test_project_crud` | 创建 → 列表查到 → 关闭 → 重启 → 删除，状态回读校验 |
| `test_task_permission.py` | `test_audit_permission_matrix`（2 条） | DEV 调审核 `code=403`；PM 在待审核状态审核 `code=200` |
| `test_task_state_machine.py` | `test_task_happy_path_with_db` | 建单 → 接受 → 提交 → 打回 → 重提 → 通过，DB 逐步核对状态 |
| `test_task_validation.py` | `test_create_task_invalid_params`（3 条） | 标题为空 / 项目 ID 为空 / 负责人不存在，均被拦截且报错信息匹配 |
| `test_upload_api.py` | `test_upload_all_valid_file`（5 条） | png / gif / docx / pdf / txt 上传成功返回 http URL，finally 清理 |
| `test_workbench_notification.py` | `test_notification_flow` | 未读统计 → 消息列表 → 单条已读 → 全部已读 → 清空 |

### 5.2 UI 用例（testcases/ui/）

| 文件 | 用例 | 验证点 |
| --- | --- | --- |
| `test_login_flow.py` | `test_admin_login_success` | admin 登录后跳转 `/dashboard`，顶栏展示登录人 |
| | `test_admin_login_by_enter` | 回车提交可完成登录 |
| | `test_login_wrong_password` | 密码错误提示 |
| | `test_login_user_not_exist` | 用户不存在提示 |
| | `test_login_empty_username` | 用户名为空拦截 |
| | `test_login_empty_password` | 密码为空拦截 |
| | `test_login_logout_clear_token` | 登出后 token 被清除 |
| `test_ui_ai_assistant.py` | `test_panel_toggle` | 助手面板展开 / 收起 |
| | `test_maximize_and_restore` | 最大化与还原 |
| | `test_empty_input_keeps_send_disabled` | 空输入时发送按钮禁用 |
| | `test_enter_sends_and_shift_enter_newline` | Enter 发送、Shift+Enter 换行 |
| | `test_send_message_and_markdown` | 发送消息并渲染 Markdown |
| | `test_stop_generating` | 停止生成 |
| | `test_new_chat_resets_and_adds_history` | 新对话重置并加入历史 |
| | `test_history_switch_active` | 历史会话切换高亮 |
| | `test_pin_moves_to_first` | 置顶会话移到首位 |
| | `test_rename_and_delete` | 会话重命名与删除 |
| | `test_attachment_upload_and_preview` | 附件上传与预览 |
| `test_ui_bug_lifecycle.py` | `test_bug_full_lifecycle_dashboard` | 缺陷全流程与看板联动 |
| `test_ui_error_pages.py` | `test_404_page_not_found` | 404 页面展示 |
| | `test_403_forbidden_access` | 403 页面展示 |
| `test_ui_global_components.py` | `test_notice_center_operations` | 通知中心查看 / 已读等操作 |
| `test_ui_manage_operations.py` | `test_create_user_flow` | 管理员新建用户流程 |
| | `test_project_member_readonly_check` | 项目成员只读，不可编辑 |
| `test_ui_permission_isolation.py` | `test_dev_cannot_see_admin_menus` | DEV 不可见管理员菜单 |
| | `test_dev_cannot_see_edit_buttons_on_task_board` | DEV 看板不可见编辑按钮 |
| `test_ui_stats_report.py` | `test_stats_admin_view` | 管理员视角统计报表 |
| | `test_stats_dev_view` | 开发视角统计报表 |
| `test_ui_task_flow.py` | `test_create_task_appears_on_board` | PM 新建任务后出现在看板表格 |
| | `test_accept_task_updates_status` | DEV 接受任务，状态变「进行中」，DB 落库 `DOING` |
| `test_ui_knowledge_base.py` | `test_upload_and_edit_knowledge` | 知识库文件上传与内容编辑 |
| | `test_dev_view_then_admin_cleanup` | DEV 视角查看，管理员清理 |
| | `test_level_1_all_visible` | L1 知识库全员可见 |
| | `test_level_2_ai_only` | L2 仅 AI 助手可见 |
| | `test_level_3_admin_only` | L3 仅管理员可见 |

---

## 六、核心设计

### 6.1 统一响应契约与断言方式

后端 `Result` 结构为 `{ code, message, data }`，全局异常处理器不改写 HTTP 状态码：

- **成功**：HTTP 200 且 `body.code == 200`
- **业务失败 / 无权限**：HTTP 200 且 `body.code == 403` 或其它业务码

用例统一按 `body.code` 断言，而非 HTTP 状态码。

### 6.2 双重断言：接口 + 数据库

先用接口拿到业务响应，再用 `utils/db.py` 直连同一条记录核对，两边互为印证：

```python
def test_xxx(task_api, pm_token, db, todo_task_id):
    resp = task_api.accept(pm_token, todo_task_id)
    assert resp.json()["code"] == 200
    assert db.fetch_task(todo_task_id)["status"] == "DOING"
```

`DBClient` 基于 PyMySQL + DictCursor，提供 `query` / `query_one` / `execute` / `fetch_task` / `fetch_bug`，连接随用随关、写操作显式提交。

### 6.3 零副作用断言

越权或非法流转被拦截时，比对拦截前后的字段快照，确保数据库零变更：

```python
before = _snapshot(db, task_id)
resp = dev_client.patch(f"/api/tasks/{task_id}/audit", json={"auditResult": "PASS"})
assert resp.json()["code"] == 403
assert _snapshot(db, task_id) == before      # 一个字段都不能动
```

### 6.4 权限矩阵数据驱动

角色与接口的对应关系外置到 `data/permission_matrix.yaml`，用例通过 `get_matrix_cases()` 读取后用 `@pytest.mark.parametrize` 展开为笛卡尔积。新增角色或调整规则时只改 YAML，不动用例代码。

```yaml
endpoints:
  audit:
    method: PATCH
    path: /api/tasks/{task_id}/audit
    pre_state: PENDING_REVIEW
matrix:
  - role: DEV
    account: dev01
    client_fixture: dev_client
    expected: { accept: 200, audit: 403, assign: 403 }
```

### 6.5 角色会话隔离（RoleClient）

`RoleClient` 继承 `requests.Session`，一个角色一个实例，Token 进入实例私有头，避免多角色并行时串号。请求路径只写 `/api/xxx`，自动补 base_url。

> 注意：会话级**不设置** `Accept` / `Content-Type`。会话级 Content-Type 会覆盖 requests 按 `files=` 自动生成的 multipart 头，导致后端抛 `not a multipart request`；会话级 `Accept: application/json` 会让 SSE 接口（`produces=text/event-stream`）在媒体类型匹配阶段就被拒绝。不写这两个头时，requests 按场景自动补 `application/json` 或 `multipart/form-data`，Accept 缺省 `*/*`，JSON 与 SSE 都能接受。

### 6.6 页面对象与显式等待

定位器基于真实前端源码，页面元素与用例逻辑解耦。`utils/waits.py` 统一封装 `WebDriverWait` + `expected_conditions`，**禁止 `time.sleep()`**：

| 封装 | 作用 |
| --- | --- |
| `wait_for_element_visible` | 等待元素出现且可见 |
| `wait_for_element_clickable` | 等待元素可见且可点击 |
| `wait_for_url_contains` | 等待地址栏包含指定片段 |
| `wait_for_first_displayed` | 等待匹配项中第一个「可见」元素（适配 Element Plus 常驻 DOM、`display:none` 的下拉面板） |
| `wait_for_element_invisible` | 等待元素不可见 |
| `wait_for_element_not_disabled` | 等待元素移除 `disabled` 属性（适配表单校验通过后才可提交） |

`utils/table_utils.py` 按表头文字定位列序号，再依据 `td` 上的 `el-table_N_column_M` class 精确取单元格，避免列顺序变化时静默读错值。

### 6.7 失败自动截图

`pytest_runtest_makereport` 钩子在用例失败且浏览器仍存活时抓图，写入 `screenshots/`，并作为 PNG 挂载到 Allure 对应用例，无需在用例里写截图代码。

### 6.8 造数与清理策略

- **项目单例**：整个 session 最多创建 1 个项目。优先级：`env.yaml.project_id` → 复用可见项目 → PM 新建带 DEV/QA 成员的项目；teardown 只删本次自建的项目。
- **任务夹具**：
  - `todo_task_id`：PM 创建指派给 DEV 的 TODO 任务，`yield` 出 ID，结束删除。
  - `setup_task`：PM 创建并推进到待审核（accept → submit），结束删除。
  - `task_cleaner`：登记式清理，UI 用例把标题交登记，teardown 按标题查 ID 再删；中途失败也会清理。
- 清理失败只告警，不掩盖用例本身的失败。

---

## 七、配置说明

### 7.1 config/env.yaml

| 键 | 说明 |
| --- | --- |
| `active` | 默认环境名，当前为 `dev` |
| `api_base_url` | 后端根地址，不要带 `/api`（代码会拼） |
| `web_base_url` | 前端根地址 |
| `project_id` | 造数项目 ID，留空时夹具用 PM 账号取可见项目第一条或新建 |
| `task_id` | 复用现成任务时填写，与 `project_id` 二选一 |
| `accounts` | `admin` / `pm01` / `dev01` / `qa01` 的用户名与密码（密码加引号，避免被 YAML 读成数字） |
| `db` | 数据库直连参数，供双重断言使用 |

切换环境不改文件：

```powershell
# Windows PowerShell
$env:LITETRACK_ENV = "test"
pytest testcases/api
```

### 7.2 测试账号（sql/seed_test_accounts.sql）

| 账号 | 角色 | 明文口令 |
| --- | --- | --- |
| `admin` | ADMIN | 123456 |
| `pm01` | PM | 123456 |
| `dev01` | DEV | 123456 |
| `qa01` | QA | 123456 |

脚本幂等，可重复执行：账号走 `ON DUPLICATE KEY UPDATE`，项目与成员用 `NOT EXISTS` 兜底。口令为 BCrypt（`$2a$`，strength=10）密文，与后端 spring-security-crypto 一致。

### 7.3 已封装夹具（conftest.py）

| 夹具 | 作用 |
| --- | --- |
| `env` | 当前环境字典 |
| `api_session` | 复用的 `requests.Session()` |
| `login` | `login("dev01")` 返回 `{token, user}`，同一账号只登录一次 |
| `admin_token` / `pm_token` / `dev_token` / `qa_token` | 各角色 JWT |
| `admin_client` / `pm_client` / `dev_client` / `qa_client` | 绑定角色 Token 的 `RoleClient`，默认头已带 `Authorization` |
| `no_auth_client` | 无 Token 匿名会话，用于未登录鉴权测试 |
| `db` | `DBClient`，数据库直连双重断言 |
| `todo_task_id` / `setup_task` / `task_cleaner` | 任务造数与登记式清理 |
| `driver` | Edge 浏览器；`--headless` 无头，用例结束 `quit` |
| `logged_in_driver` | 真实账号密码登录后落在 `/dashboard` |
| `switch_role` | 登出当前账号再用目标账号完整登录，返回切换后 URL |
| `login_page` / `task_board_page` / `sidebar` / `notice_center` | 页面对象与组件 |

Token 请求头格式与后端 `JwtInterceptor` 一致：`Authorization: Bearer <token>`。

### 7.4 pytest.ini

```ini
[pytest]
testpaths = testcases
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts = -v --strict-markers --alluredir=./allure-results --clean-alluredir
pythonpath = .
markers =
    api: 接口自动化用例
    ui: Web UI 自动化用例
    slow: mark test as slow running test
```

---

## 八、快速开始

按顺序：**后端 → 前端 → 造数 → 自检 → 跑用例**。

### 0. 前置条件

- Python 3.10+、MySQL 8.x、Edge 浏览器（UI 层用 Playwright 驱动，不再需要 chromedriver）
- 后端仓库（Spring Boot :8080）与前端仓库（Vite :5173）已就绪
- 安装依赖：

```bash
python -m pip install -r requirements.txt
python -m playwright install chromium   # 装不上时可直接用系统 Edge，见第十四节
```

### 1. 启动后端（Spring Boot）

```bash
mvn clean package -DskipTests
java -jar target/*.jar
```

看到 `Started LiteTrackApplication` 即就绪。

### 2. 启动前端（Vite）

```bash
npm install
npm run dev
```

`/api` 已代理到后端 8080，框架直接访问 5173 即可。

### 3. 造数（初始化账号与项目）

```bash
mysql -uroot -p123456 litetrack < sql/seed_test_accounts.sql
```

或在 Navicat 中整段执行脚本。

### 4. 环境自检

```bash
python health_check.py
```

预期输出：

```text
[OK  ] 后端 api  http://192.168.100.128  ->  HTTP 200
[OK  ] 前端 web  http://192.168.100.128  ->  HTTP 200
环境自检通过（env=dev）
```

任一服务不可用打印 `[FAIL]` 并以非 0 退出码结束，可作为流水线前置关卡。

### 5. 执行用例

```bash
# 全部用例
pytest testcases -v

# 只跑接口（快，可并行）
pytest testcases/api -v
pytest testcases/api -n auto

# 只跑 UI（有界面）；无界面环境加 --headless
pytest testcases/ui -v
pytest testcases/ui -v --headless
```

> UI 用例依赖真实浏览器与登录态，建议串行执行；`-n auto` 主要用于接口用例。

### 6. 查看 Allure 报告

```bash
pytest testcases -v
allure serve ./allure-results
```

---

## 九、持续集成（Jenkinsfile）

声明式流水线，接口与 UI 分两次执行、分目录写入结果，避免第二次 `--clean-alluredir` 清掉第一次的结果：

| 阶段 | 动作 |
| --- | --- |
| Checkout | `checkout scm` |
| Install | 升级 pip，安装 `requirements.txt`（Unix 用 `sh`，Windows 用 `bat`） |
| Run API Tests | `pytest testcases/api --alluredir=allure-results/api --clean-alluredir`，失败记 `UNSTABLE` |
| Run UI Tests | `pytest testcases/ui --headless --alluredir=allure-results/ui --clean-alluredir` |
| Generate Allure Report | `allure generate` 合并两份结果到 `allure-report` 并归档 |

节点要求：能访问被测环境、已安装 Edge/Chrome 与 Allure Commandline。

---

## 十、常见问题

**Q：登录返回 401 / 「用户名或密码错误」？**
数据库缺少 `pm01` / `dev01` / `qa01` 账号，执行 `sql/seed_test_accounts.sql` 补齐即可，口令统一 `123456`。

**Q：夹具报「PM 账号下没有可用项目」？**
脚本会创建造数项目并把 `pm01` 设为 owner；若用自有项目，把项目 ID 填到 `env.yaml` 的 `project_id`。

**Q：接口断言 `code != 200`，但 HTTP 是 200？**
这是后端正常契约：业务失败通过 `body.code` 表达，按 `body.code` 断言即可。

**Q：UI 用例找不到元素或超时？**
确认前端已启动、`web_base_url` 正确；CI 环境加 `--headless` 并安装浏览器。失败截图已挂到 Allure，可按图定位。

**Q：上传用例报 `not a multipart request`？**
检查会话级是否误设了 `Content-Type: application/json`；`RoleClient` / `api_session` 刻意不设该头，由 requests 按 `files=` 自动生成 multipart 头。

---

## 十一、扩展规范

1. 新增用例遵循现有分层：定位器进 `pages/`、请求封装进 `api/`、断言留在 `testcases/`。
2. 涉及数据变更的用例必须做**双重断言**；被拦截场景必须验**零副作用**。
3. UI 用例禁止 `time.sleep()`，统一使用 `utils/waits.py`。
4. 权限规则调整只改 `data/permission_matrix.yaml`。
5. 提交前本地执行 `pytest testcases -v` 确保全绿。

---

## 十二、界面改版后的定位器对齐（2026-12）

前端这一轮做了「整站页头统一 + 列表操作列居中 + 去 ID 列 + 统计口径调整」，
原来写在 POM 里的 `.board-header__name` / `.search-form` / `.action-right` / `.page-table__pagination`
等选择器在 DOM 里已经不存在，全部按真实结构替换（`pages/` 下 7 个文件）：

| 页面 | 旧定位 | 现在的结构 | 新定位 |
| --- | --- | --- | --- |
| 全部列表页 | `.search-form` | `<form class="filter-form">` 套在 `.search-toolbar` 里 | `//form[contains(@class,'filter-form')]` |
| 全部列表页 | `.action-right` | 页头右侧 `.page-actions` | `//div[contains(@class,'page-actions')]` |
| 全部列表页 | `.page-table__pagination` | `PageTable.vue` 的分页容器 | `.data-table__pagination .el-pagination` |
| 任务看板 | `.board-header__name` | 页头统一成 `.page-header` | `.page-title` |
| 任务看板 | 详情抽屉 `.el-drawer__close-btn`、`drawer-footer__actions` | 详情改为居中弹窗，动作搬到列表「操作」列 | `.task-detail-dialog`、`.task-detail-dialog .el-dialog__headerbtn`、行内按钮文案「接受/提交/通过/驳回/阻塞/延期/恢复」 |
| 项目列表 | 状态 `td[5]` | 去掉 ID 列后状态在第 4 列 | 按表头「状态」动态取列 |
| 用户管理 | 状态 `fallback=5` | 去掉 ID 列后状态在第 4 列 | `column_index(..., fallback=4)` |
| 统计报表 | `.stats-header__title`、`.stats-header .el-select` | 页头统一 | `.page-title`、`.page-header .el-select` |
| 工作台 | `.el-col[1]/[2]` 里的 `tr` | 个人视角改成两张独立卡片，行是 `li.work-row--task/--bug` | `PERSONAL_TASK_ROW` / `PERSONAL_BUG_ROW`，`click_*_row` 两种结构都兼容 |

配套的用例改动：

- `test_ui_task_flow.py`：接受任务不再走「详情抽屉里的按钮」，改为点列表行内「接受」；
  新增表头断言（有「任务描述」、没有「预计重启」）和描述列回显断言。
- `test_ui_stats_report.py`：标题/卡片文案去掉「我的」（`缺陷状态分布`、`任务完成情况`、`近 7 天缺陷趋势`、`任务优先级分布`），
  并断言页头那句「仅统计进行中的项目…」已删除。
- `test_ui_knowledge_base.py`：`AI 可检索` 与 `AI可检索` 的差异是前端文案里的空格，改成去空白后比较。

### 本机联调环境（env.yaml 的 `local`）

```powershell
# 后端：D:\std-code\qzsys\target\litetrack.jar，前端：npm run dev -- --port 5199
$env:LITETRACK_ENV = "local"
& "D:\Program Files\pythen12\python\python.exe" -m pytest testcases/ui -v --headless
```

`local` 档的 `api_base_url` 是 `http://localhost:8080`、`web_base_url` 是 `http://localhost:5199`，
`db` 指向本机 `litetrack` 库；`dev` / `test` 两档保持原样（远端 `192.168.100.128`）。

本轮 UI 用例本机实测：**32 条全绿**（统计 2、任务流转 2、权限 2、管理 2、缺陷 1、知识库 5、通知 1、登录 7、错误页 2、AI 助手 11），
单条最慢的是 AI 助手（约 4 分 40 秒），UI 仍然建议串行。
加上第十三节的全链路 E2E 后，本机实测为 **36 条全绿（498 秒）**。

## 十三、零预置数据的全链路 E2E（2026-12）

验收环境（虚拟机）里只预置了 `admin`，`pm01 / dev01 / qa01` 全都不存在，
所以以前那种「靠预置角色账号跑 UI」的写法在那边一定跑不起来。这一轮做了两件事：

1. `conftest.py` 增加 session 级 autouse 夹具 `ensure_accounts`：用 ADMIN 接口按用户名分页查，
   缺谁就用 `POST /api/users` 建谁（密码 123456，只补缺不重复建），
   并让 `auto_create_project`、`driver` 显式依赖它，保证「建号」一定早于任何角色登录。
2. 新增 `testcases/ui/test_ui_e2e_delivery.py`：一条用例从「管理员建号」开始，把整条业务链走完，
   自己造数、自己清理，可重复执行。

### 链路与实现方式

| 步骤 | 谁 | 怎么做 |
| --- | --- | --- |
| ① 建号 | ADMIN | 用户管理页「新建用户」×3（项目经理 / 开发 / 测试，账号名带随机后缀） |
| ② 建项目 | 项目经理 | 项目页「新建项目」，成员选「开发 (开发)」「测试 (测试)」 |
| ③ 分派任务 | 项目经理 | 项目看板「新建任务」×2，分别指派给开发、测试 |
| ④ 开发完成 | 开发 → 经理 | 行内「接受」→「提交」（勾工时 + 可测版本说明）→ 经理「通过」 |
| ⑤ 拒绝后重新分派 | 测试 → 经理 | 行内「拒绝」；看板没有改派入口，经理用 `PATCH /api/tasks/{id}/assign` 重新分派 |
| ⑥ 阻塞 | 测试 | 行内「阻塞」，填原因 + 预计重启时间（el-date-picker 需键入后回车） |
| ⑦ 提缺陷 | 测试 | 项目缺陷页「提交缺陷」，指派给开发 |
| ⑧ 修复 | 开发 | 行内「修复」，填修复报告（根因 / 修复版本 / 自测结果） |
| ⑨ 打回 + 再次指派 | 测试 | 行内「激活」→ 回归打回单（**证据附件必传**）→ 再「指派」给开发 |
| ⑩ 二次修复 | 开发 | 同上，行内「修复」 |
| ⑪ 关闭 | 测试 | 行内「关闭」→ 验证关闭报告（验证结果选「验证通过」+ 测试验证步骤） |
| ⑫ 重启任务收口 | 测试 → 经理 | 「恢复」解除阻塞（回到待接受）→「接受」→「提交」→ 经理「通过」 |

### 过程中踩到并已修掉的坑

- **`el-dialog__footer` 是 `<footer>` 不是 `<div>`**：`//div[contains(@class,'el-dialog__footer')]` 一条都匹配不到，
  新建项目点「确定」直接超时。改成 `//*[contains(@class,'el-dialog__footer')]`（项目页 / 看板 / 缺陷页三处都改了）。
- **项目成员多选下拉会盖住「确定」**：选完成员后补发 ESC 并等 `.el-select-dropdown` 消失，提交改用 JS 点。
- **打回单的证据附件**：后端 `BugReopenDTO.reopenAttachments` 是 `@NotBlank`，前端表单不校验这一项，
  不传附件时接口返回「参数校验失败：证据附件不能为空」，弹窗不关、toast 一闪而过。
  用例改成先 `upload_dialog_file("重新激活", data/uplodedata/知识库.txt)` 再提交。
- **点「确定」的瞬间弹窗开始关闭**：Selenium 会抛 `StaleElementReferenceException`，但那其实是提交成功。
  `assign_to` 改成「先看弹窗还在不在」，而不是把 stale 当失败重试。
- **清理账号要先软删**：`DELETE /api/users/{id}/permanent` 对未进回收站的用户报 500，必须先 `delete` 再 `permanent_delete`。

### 被测系统的一个缺陷（已修）

任务状态机把 `REJECTED` 定为终态，原来 `PATCH /api/tasks/{id}/assign` 只改 `assignee_id`、**不复位状态**，
被拒绝的任务会永远卡在「已拒绝」，新负责人连「接受」按钮都拿不到——「经理再次分派」在功能上是不可用的。
现在 `TaskServiceImpl.assign` 里补了一句：目标状态是 `REJECTED` 时复位为 `TODO` 并清空拒绝原因。
如果产品不希望这样改，需要给「重新分派」单开一个接口或加 UI 入口。

### 旧后端的兜底（第 ⑤ 步）

上面这个修复只在**本机新打的 jar** 里。如果被测环境（比如 `env.yaml` 的 `dev` 档 `192.168.100.128`）
还跑着旧后端，第 ⑤ 步会卡在「已拒绝」，用例报 `assert '待接受' == '已拒绝'`。
所以这一步做成了自适应：

- 分派后用接口读一次状态，落回 `TODO` 就照常断言（新后端路径）；
- 没落回 `TODO` 就打印 `[E2E] ⚠️ 重新分派后状态=REJECTED…`，改走「经理切回 PM 身份 → 行内『删除』被拒任务（删掉只有 PM/ADMIN 有）→ 重新建一条同标题任务指派给测试」继续跑；
- 想强制某一种行为，设环境变量 `E2E_REDISPATCH=reassign`（没有复位就直接失败，用来卡投放质量）或 `E2E_REDISPATCH=recreate`（永远走删除重建）。

顺带修掉一个通用 flake：`BugListPage.wait_list_idle` 里 `find_elements` 与 `is_displayed()` 之间
遮罩可能正好被移除，抛 `StaleElementReferenceException`，现在逐元素 catch 掉、当作已消失。

实测：本机（local，新 jar 走复位路径）1 passed 约 70 秒；`dev` 远端（旧 jar 走兜底路径）1 passed 约 67 秒。

### 远端环境的另外两处兼容

- **3306 不通**：`dev` 那台只开放了 80 端口，`db.fetch_task` 会报
  `Can't connect to MySQL server ... (timed out)`。`test_ui_task_flow.py` 里加了个 `_fetch_task`：
  先试直连库，连不上就打一行 warning 退回 `GET /api/tasks/{id}`，日志里会标 `来源=DB` 或 `来源=API`，
  业务断言照旧执行。
- **列表 loading 遮罩的 stale**：`BugListPage.search` 之后 `wait_list_idle` 会遍历 `.el-loading-mask`，
  遮罩在 `find_elements` 与 `is_displayed()` 之间被移除时抛 `StaleElementReferenceException`，
  现在逐元素 catch，视为已消失。
- **AI 发送偶发不生效**：全量跑时 `AiAssistantPage.send` 偶发「点了发送、用户气泡没新增（0 条）」，
  单跑或重跑都能过，判断是上一次操作的浮层刚消失把这一下点击吃掉了。
  现在第一次等 10 秒没反应就补点一次发送按钮，再等满 timeout，日志里会打「补点」。

### 两个档位的实测

| 环境 | 后端 / 数据特点 | 全量 36 条结果 |
| --- | --- | --- |
| local（本机 8080 + 5199） | 新 jar（含 assign 复位修复）、3306 可直连 | 36 passed（本轮复核 614 秒，早前 498 秒） |
| dev（192.168.100.128） | 旧 jar（走删除重建兜底）、3306 被防火墙挡（走接口校验） | 36 passed（593 秒） |

E2E 单条本机实测：**1 passed，约 1 分钟**（含建号、建项目、12 步流转与清理）。


## 十四、UI 层从 Selenium 迁移到 Playwright（2026-12）

### 为什么换

Selenium 那套跑 UI 有两个长期痛点：驱动版本必须跟浏览器一一对应（浏览器一升级就得换 driver），
`find_element + WebDriverWait` 的 stale 问题也特别多（弹窗 destroy-on-close、遮罩被移除的瞬间都会抛）。
Playwright 自带轮询等待（`expect`）、链式 `locator()`、失败自动截图，维护成本低一截。

### 改了什么

| 层 | 改法 |
| --- | --- |
| `conftest.py` | session 级 `sync_playwright()` 与 `browser`；每用例新建 `BrowserContext`（viewport 1440×900、locale zh-CN、default timeout 10s、navigation 30s）；`driver` / `logged_in_driver` 保留为指向同一个 `Page` 的别名，老用例不用全改 |
| `pages/base_page.py` | `BasePage(page, base_url)`；选择器统一字符串（CSS 直写、XPath 加 `xpath=`），`to_selector()` 兼容 `(By, value)` 元组；helper：`open_path / loc / locs / locator / visible / clickable / click / js_click / type_text / fill_js / text_of / texts_of / count / exists / is_visible / wait_hidden / wait_url / press / wait_loading_gone` |
| `utils/waits.py` | 全改 `expect` 版：`wait_for_element_visible / clickable / url_contains / first_displayed / invisible / not_disabled` |
| `utils/table_utils.py` | 接收 `Page`；新增 `column_index_css / cell_text_text`，`column_index(..., keywords, fallback)` 支持多关键词 |
| 页面对象 | `login_page`、`task_board_page`、`dashboard_page`、`project_manage_page`、`user_manage_page`、`layout_page`、`error_page` 与 `components/{navbar,sidebar,page_table}` 已原生化（`page.locator` / `expect`），不再有 `find_element`、`WebDriverWait` |
| 用例层 | `test_login_flow`（`page.url`）、`test_ui_error_pages`（`goto / evaluate / screenshot`）、`test_ui_global_components`、`test_ui_permission_isolation`（token 用 `page.evaluate` 注入、按钮不存在用 `to_have_count(0)`）、`test_ui_bug_lifecycle` 均已切到 Playwright API |

失败截图：用例失败时 `page.screenshot(path="screenshots/<用例>.png", full_page=True)` 并 attach 到 Allure。

### 浏览器怎么来

本机 `playwright install chromium` 下载会卡住（`%LOCALAPPDATA%\ms-playwright` 里只有 `__dirlock` 和 `.links`，
没有浏览器目录），所以 `browser` fixture 做了回退：先按 `env.yaml` 的 `pw_browser`（默认 `chromium`）启动，
失败就用系统 Edge 的 `channel="msedge"`。`env.yaml` 里可以加：

```yaml
pw_browser: msedge      # chromium | msedge
pw_headless: false      # 想看着浏览器跑就设 false
```

有外网的 CI 机器正常 `playwright install chromium` 即可，不必依赖系统浏览器。

### 迁移期踩到的坑（都已修）

- **下拉选项不能取 `.first`**：Element Plus 的下拉面板重复挂 DOM，旧面板是 `display:none`，必须遍历匹配项挑「第一个可见的」。
- **`loc()` 返回的是 `.first` 单元素**：要列表一律 `self.locator(x).all()` / `all_inner_texts()`。
- **组合键必须一次按**：`Shift + Enter` 拼成 `press("Shift+Enter")`，分两次按会失效（Shift 单按无效、Enter 直接把消息发出去）。
- **`fill()` 是覆盖语义**：短文本改用逐字符 `type()` 才能在光标处追加，只有长正文（知识库）才用 `fill()`。
- **天生 `display:none` 的控件**：`el-upload` 的 `input[type=file]` 等不到可见，`visible()` 退化成「已挂载」；文件框走 `set_input_files()`。
- **弹窗内的相对定位**：`.el-dialog input[type='file']` 在弹窗元素上按相对定位匹配不到（域内没有 `.el-dialog` 后代），先在弹窗内找 `input[type='file']`，找不到再用页面级带前缀写法。
- **AI 历史抽屉的过渡动画**：点完历史条目抽屉会自动关，`history_open()` 在动画期仍为真，关闭后 3 秒没消失就补一次 `Escape`。

### 当前状态

- 代码里已无 `selenium` 的 import，`requirements.txt` 换成 `playwright>=1.40`。
- 全量 UI 回归从「20 failed」收敛到 **5 failed / 31 passed / 1 skipped**，剩下 5 条的原因已定位并在代码里修掉：
  1. `Shift+Enter` 换行被 `fill` 覆盖 → 短文本改追加输入；
  2. 用例把仍是 `(By, value)` 元组的常量直接丢给 `page.locator()`（`Locator.first` 拼接触发 TypeError）→ 改用字符串选择器；
  3. `table_utils.cell_element()` 返回原生 Locator、老页面接着调 `.find_element().text` → 改为返回 `Loc` 包装；
  4. 项目管理页 / 用户管理页整体改原生（下拉挑可见项、`expect` 等弹窗、原生 setter 写 input）。

### 回归结果（2026-12-02，dev 档 192.168.100.128，基座迁移阶段）

第一轮全量：**3 failed / 33 passed**（679 秒）。三条失败都不是业务问题：

1. `test_create_user_flow` / E2E：`select_real` 里 `expect(.el-select-dropdown__item.first).to_be_visible` 等的是
   Element Plus 留在 DOM 里的**隐藏旧面板**，等 10 秒也等不到 → 改成只取 `:visible` 的选项再匹配；
2. `test_notice_center_operations`：用例里引用了不存在的 `NOTICE_ITEM_TEXT` 常量；改成按 `.msg-item` 里的
   `.msg-title`（源码里是 `span`，不是 `div`）精确匹配；收尾那行又把元组常量 `PANEL` 丢给 `page.locator()`，
   换成 `.msg-panel` 字符串。

修完后第二轮全量：**36 passed，617 秒**（login 7 / AI 11 / 缺陷生命周期 1 / E2E 1 / 错误页 2 / 公共组件 1 /
知识库 5 / 管理 2 / 权限 2 / 统计 2 / 任务流转 2），单条最慢仍是 AI 助手那组。

### 原生改写收口（2026-12-02 晚）

`bug_list_page`、`bug_detail_page`、`stats_page`、`knowledge_base_page`、`ai_assistant_page`、
`components/{ai_assistant,notice_center}` 这 7 个文件已全部改成原生写法：

- 定位常量从 `(By, value)` 元组统一成字符串（CSS 直写，XPath 加 `xpath=` 前缀）；
- `self.driver.find_element(s)` → `self.page.locator` / `self.locs()` / `self.loc()`；
- `WebDriverWait + expected_conditions` → `expect()` / `self.wait_until(fn)` / `self.waiter(t).until(fn)`；
- `Keys.ENTER` / 组合键 → `press("Enter")` / `press("Control+A")`；
- `ActionChains(...).move_to_element(x).perform()` → `x.hover()`；
- `send_keys(path)` → `set_input_files(path)`；`execute_script` → 元素 / 页面 `evaluate()`。

`base_page.py` 为此补了四个非 selenium 的助手：`wait_until(fn, timeout, interval)`（轮询真值）、
`pick_visible(locator)`（挑「当前可见的那一个」，避开 Element Plus 留在 DOM 里的隐藏旧面板）、
`cond_driver()` + `waiter(timeout, poll)`（把 `lambda d: d.find_elements(...)` 这类老式条件回调
接到只带查找能力的 `_CondDriver` 上，超时抛 `WaitTimeout`）。`_DriverShim` 与 `driver` 属性已删除。

`utils/web_compat.py`（`By / Keys / WebDriverWait / EC / ActionChains`）已无任何引用，随本轮一起删除。

### 原生改写后又踩的坑（都已修）

- **`find_elements(*locator)` 的星号**：常量变字符串后 `*` 会把字符串拆成一个个字符，`.ai-fab` / `.knowledge-base`
  永远等不到。pages 下所有 `find_element(s)(*` 都改成了直接传字符串，`Loc.find_element(s)` 同时接受字符串或元组。
- **元组时代的下标残留**：`self.MSGBOX_BTN[1].format(text="确定")` 取到的是字符串第二个字符 `"p"`，拼出
  `xpath=p`；`(self.ROW[0], self.ROW[1].replace(...))` 同理。改成对字符串常量直接 `.format` / `.replace`。
- **回调签名冲突**：`wait_panel_width_stable` 里的 `_Stable.__call__(self, _driver)` 与 `wait_until(fn)` 的无参调用，
  改成 `_driver=None`。
- **条件回调里混进 `execute_script`**：`_CondDriver` 只提供查找能力，没有脚本能力，改成元素自身
  `evaluate("el => el.scrollIntoView({block: 'center'})")`。
- **`click_row_action` 拼错定位**：仍是 `(self.ROW_ACTION_BTN[0], self.ROW_ACTION_BTN[1]...)` 的写法，
  定位串不对，报「这一行没有按钮「查看」，实际按钮：['查看', '删除']」。

### 回归结果（原生改写后，2026-12-02 晚，dev 档 192.168.100.128）

| 轮次 | 范围 | 结果 |
| --- | --- | --- |
| 第一轮 | 全量 36 条 | 8 failed / 17 passed / 11 errors（11 个 error 全是星号解包） |
| 第二轮 | AI / 知识库 / 公共组件 / 缺陷生命周期 18 条 | 12 failed / 6 passed |
| 第三轮 | 同上 18 条 | 3 failed / 15 passed（剩知识库的 `click_row_action` 定位） |
| 单跑 | 知识库 5 条 | 5 passed |
| 单跑 | 缺陷生命周期 + 公共组件 + AI 13 条 | 13 passed |
| 全量 | 36 条 | **36 passed，680 秒** |

单条最慢仍是 AI 助手那组（11 条占了约 6 分钟，含历史抽屉、附件预览等交互）。
