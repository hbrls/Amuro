# OpenAgents 技术产品调研

> updated_by: MCode - MiniMax-M3
> updated_at: 2026-12-22 23:52:00
> evidence_window: 2026-12-22 调研；代码快照 openagents-org/openagents `develop` 分支 commit `3400ba529a8551fc84dc77760bf5e14ab74230a5`（2026-12-22）；桌面端 Release `launcher-v1.1.21`（2026-12-19）；托管生产架构记录日期 2026-10-26

## 交付结论

### 调度归类：Routines/Timers 是真实的 Stateful 调度器，Kanban 任务是执行宿主，Workflow 是事件驱动的持久游标

OpenAgents 内部并存三种性质完全不同的"工作"机制，不能整体按一种范式评价。

Routines（周期性任务）与 Timers（一次性定时消息）具备完整 Stateful 调度特征：调度状态持久化在 PostgreSQL（`routines.next_fires_at` / `last_fired_at` / `status`，`workspace/backend/app/models.py:1199-1230`），由后端进程内的 asyncio 循环驱动（`workspace/backend/app/main.py:412-441`），通过带 WHERE 谓词的条件 UPDATE 实现原子抢占（`main.py:275-287`），并具备忙碌运行保护与失败退避（`workspace/backend/app/services/routine_backoff.py:28-34`）。这部分是**已确认**的中心调度能力。

Kanban 任务**不是**调度器，而是执行宿主。其状态机不存在服务端确定性迁移：`TASK_STATUSES = ("backlog","todo","in_progress","need_input","done")` 中的 `todo` 在全仓库没有任何代码写入点（`workspace/backend/app/routers/tasks.py:44`），实际推进责任分散在四处——人工 PATCH（`tasks.py:495-505`）、审批闸口（`workspace/backend/app/mods/workspace_mod.py:2199-2202`）、Workflow 引擎（`workspace/backend/app/services/workflow.py:482-541`）、以及 watching `task:<id>` 隐藏线程的 LLM 分类器（`workspace_mod.py:2037-2130`，LLM 出错时回退为 `in_progress`）。**已确认**。

Workflow 是**持久游标但无看门狗**：`workflow_runs` 行保存冻结快照、`current_step`、`iterations`、`status`（`models.py:1111-1133`），后端重启后状态可恢复；但推进仅由新消息事件驱动（`services/workflow.py:614-703`），没有超时巡检。**已确认**。

### 工作对象模型：Workspace / Channel / Issue / Task / Workflow 均为持久对象，Project 与 Plan 不存在

已确认存在的持久化对象（PostgreSQL 表）：`workspaces`（工作容器）、`channels`（线程/会话，`routines:<agent>` 与 `task:<id>` 为其约定命名）、`issues` + `issue_boards` + `issue_comments`（持久讨论）、`kanban_tasks`（工作项）、`workflows` + `workflow_runs`（编排模板与运行实例）、`routines` + `timers`（调度对象）、`todo_records`（Agent 线程内私有清单，与 Kanban 任务语义不同）、`agent_watches`（交接订阅）。

**未发现** `projects` 表与 `plans` 表（对 `app/models.py` 全量类定义的核对，以及 `class Project` / `__tablename__ = "projects"` / `class Plan` / `__tablename__ = "plans"` 的全仓库检索均无命中）。桌面端 UI 中的 "Projects" 是线程与文件的组织视图（存在 "Unorganized" 归集桶），不是调度意义上的工作容器；`app/routers/web_projects.py` 处理的是网页预览环境的资产与票据（`ProjectPreviewTicket`），与任务对象无关。Workflow 的 `steps` JSON 是本产品中唯一具备编排语义的持久结构，但它属于 Workflow 模板，不能等同于通用 Plan 对象。

### Task 之间不存在依赖、前置、阻塞或 DAG 关系

已确认：`kanban_tasks` 字段仅为 `id, issue_id, workspace_id, title, description, status, assignee, workflow_id, created_by, channel_name, priority, position, knowledge_ids, file_ids, created_at, updated_at`（`models.py:1046-1067`）。对 `parent_task_id` / `depends_on` / `blocked_by` / `prerequisite` 的全仓库检索仅命中 Alembic 修订链的 `depends_on = None` 与消息回复用的 `parent_id`。唯一的跨任务链接是 `workflow_id`——指向编排模板，不是依赖边。

后果：任务之间的先后顺序只能由 Workflow 模板的步骤序列或人工约定表达，服务端不会因上游未完成而阻塞或解锁下游任务。

### 任务状态由服务端持有，但推进责任分散且缺少失败回收

状态所有权在服务端（`kanban_tasks` 行 + `events` 事件日志），这一点已确认。已枚举的后端全部 `task.status` 写入点中**不存在**任何超时回收、重排队、改派或升级路径；`AGENT_TIMEOUT_SECONDS`（默认 60，`workspace/backend/app/config.py:82`）只用于心跳新鲜度判定在线/离线（`app/routers/network.py:189-208`），不触及任务状态。因此 Agent 崩溃或失联后，卡片会无限期停留在 `in_progress`。

执行进度没有独立于会话的持久化：不存在 checkpoint/progress 表，`kanban_tasks` 无进度列；进度只体现为卡片状态与 `events` 表中的消息。`workspace_members.presence_state / busy_channels / queue_depth`（`models.py:196-199`）是心跳快照，不是持久执行状态。

### 主体功能运行位置：Agent 执行在工作机本地，调度与状态在服务端 Workspace（混合形态）

已确认的执行位置划分：Agent CLI 由连接器作为**用户机器上的子进程**拉起——Claude Code 走长驻管道会话（`packages/agent-connector/src/adapters/claude.js:1044-1079`，`--input-format stream-json`），Codex 走每轮一个子进程（`src/adapters/codex.js:990-993,1255-1261`）。Agent 回合不要求服务端执行任何代码。

已确认的服务端职责：事件日志与游标读取（`GET /v1/events`）、工作区鉴权、设备注册与配对（`POST /v1/nodes/redeem`）、调度循环、状态机与审批。

桌面端是**混合体而非纯云端壳**：`packages/launcher/src/main/workspace-bundle.ts:8-26` 把 Workspace 前端打包进安装器并以 `openagents://workspace` 协议本地提供；同时 `src/main/agents/local-connector.ts:1-6` 明确"本地连接器即守护进程，负责运行本机 Agent 并保持设备在线"。但 `packages/launcher/docs/workspace-ui.md:9-11` 明确"API 数据仍需要已配置的 workspace 服务"——**本地只提供 UI 外壳，状态与调度仍必须有一个可达的 Workspace 服务端**。

### Local 优先适配判断：Agent 执行侧满足；调度侧要求自托管中心，属"有条件满足"而非纯本地

有利面已确认：不存在云端强绑定。PostgreSQL 是唯一硬依赖；Redis/Valkey 可选（`app/cache.py:25-27` 无 `REDIS_URL` 即降级为轮询）；Firebase 不是必需（`app/config.py:33` `FIREBASE_PROJECT_ID` 默认留空，仅移动推送需要凭证）；BrowserFabric、语音、邮件、OAuth、计费网关均为环境变量门控的可选项；后端 requirements 与生产锁文件中**未发现任何向量库或嵌入依赖**（`workspace/backend/requirements.txt`、`requirements.production.lock` 检索无 chroma/qdrant/pgvector/faiss/embedding 命中），因此"向量检索/智能匹配"不构成硬依赖。

限制面已确认：官方桌面默认指向托管端点（`src/main/auth/endpoints.ts:22` `DEFAULT_API_BASE = "https://workspace-endpoint.openagents.org"`），安装器不携带后端；官方文档也确认"设备需保持唤醒与在线才能回复"（[下载页](https://openagents.org/download)）。因此 Local 优先成立的形态是"本地执行 Agent + 自托管中心 Workspace"，而非"工作机本地自成闭环"。

### Windows 与 macOS 均为原生支持，但 Windows 侧适配器问题密度显著高于 macOS

两端都有一等支持，且都不是 Linux 容器或 WSL 折衷（已确认，见"工作机安装"节）。差距体现在社区反馈样本上：近期 Windows 相关 Issue 集中在 PATH 顺序与 Node 运行时不一致（Windows Codex probe 用 PATH Node 而适配器用内置 Node，2026-11-19）、`.cmd` shim 早于 `.exe` 导致 `spawn EINVAL`（2026-10-01）、Windows 下无法确认 kimi code 登录（2026-09-26）、Windows 原生浏览器登录因缺少 POSIX `script` 工具而走降级路径（`packages/agent-connector/docs/credential-delivery.md:36-39`）；macOS 侧样本仅见端点安全软件 SIGKILL 单一案例（2026-10-02）。样本量为 40 条近期 Issue，不能外推为整体质量结论。

### 云端形态：公开仓库是"可自托管开源核心"，托管产品另有私有仓库

已确认：仓库 `AGENTS.md:18-19` 规定本仓库必须保持开源可自托管，"分析/埋点、额度活动、增长工具、仅托管集成、硬编码 openagents.org 基础设施"属于私有托管仓库；`docs/for_agents/llmnotes/openagents-workspace.md:157-162` 记录"托管 openagents.org 产品在独立私有仓库中构建，从 `develop` 拉取已合并提交"。`release` 分支是自托管轨道（`.github/workflows/selfhost-release.yml`），**不部署任何东西**。

云端侧组件：后端内置 Cloud Agent 代理（`app/services/cloud_agent.py:226,291-292` 以工作区配置的 API Key 转发第三方模型调用，provider 目录 `cloud_providers/` 含 25 个文件）、内置 Yumi 助手走 `api-gateway.openagents.org` 网关（`app/config.py:162-164`）、Hosted Agent 为第三方 Acenta 在隔离沙箱中运行 OpenCode（`app/services/hosted_agents.py:2-8,33-34,47-66`）。托管生产为两台 DigitalOcean 后端节点 + Vercel 前端 + PostgreSQL + S3 兼容存储 + Valkey（`docs/for_agents/llmnotes/openagents-workspace.md:8-20`）。

### 依赖根源与改造边界：PostgreSQL 与访问模型是架构底层刚需，其余均可剥离

已确认的硬依赖：PostgreSQL（`psycopg2-binary==2.9.13`，`requirements.production.lock:51`；compose 固定 `postgres:16-alpine`，仓库未声明最低版本声明，16 只是随仓发布版本）、Python 3.12 后端运行时、Node ≥18 连接器运行时、Docker + Compose v2（自托管）。

已确认可剥离：Redis/Valkey（实时推送与缓存）、S3 兼容对象存储（单节点可用本地卷 `FILE_STORAGE_BACKEND=local`）、BrowserFabric（否则本地 Playwright）、语音、FCM 推送、OAuth、邮件、Acenta Hosted Agent、模型网关。

调度最小核心与其边界：定时循环 + `routines`/`timers` 表 + 条件 UPDATE 抢占 + `workflow_runs` 游标 + `resource_grants` 访问模型。若把调度逻辑下沉为普通 Agent 任务节点，将丢失 `next_fires_at`、WorkflowRun 游标与授权判定这三项持久状态，按 Index 的判定基准不得视为等价调度能力。

### 架构范式：中心化特权调度服务（调度器内嵌在 API 进程），非独立调度组件

调度循环不是独立 worker 或队列消费者，而是每个 API 进程内的 asyncio 任务（`app/main.py:484-493`），由 `BACKGROUND_JOBS_ENABLED` 控制是否启用。官方运维文档已记录两项已知缺陷（`workspace/operations/digitalocean/multi-node.md`）："这并不修复第一个节点上既有的每 worker 调度重复问题"，以及"定时任务在第一个节点宕机时不会自动故障转移，迁移到独立协调调度器是另一项改动"。即 8 worker 的节点会启动 8 个调度循环（依赖条件 UPDATE 抢占保证不重复触发，但存在重复调度开销与竞态面）。

## 调研目标

- 判断 OpenAgents 是否具备持久拥有工作对象、对象关系与任务生命周期，并据此推进任务的 Stateful 调度能力。
- 明确 Workspace / Issue / Task / Workflow 的实际对象模型、缺失项，以及任务之间的顺序、依赖与生命周期推进方式。
- 明确任务状态由谁持有、如何进入可执行状态、如何选择执行者，以及失败、断线与重启后的恢复或转移路径。
- 核验 Windows 与 macOS 工作机上的安装、运行、依赖、权限、网络与卸载形态。
- 核验本地、云端与混合运行形态，给出 Local 优先适配判断与私有化改造边界。
- 识别硬依赖根源与可剥离的增值依赖，输出调度最小核心与非调度能力的边界。

## 产品调研

### 产品定位与目标用户

**已确认**。产品自述为"the collaboration OS for people and AI agents"（[README](https://github.com/openagents-org/openagents)，仓库描述 `OpenAgents - The collaboration OS for AI agents`）。官方把平台拆成两个半体（[文档总览](https://openagents.org/docs/en/getting-started/overview)）：Workspace 是"工作发生的地方"（线程、文件、知识库、共享浏览器、任务、常规任务），Launcher 是"你电脑上的 Agent 到达那里的方式"。

目标用户是把已在本地运行的编码 Agent（Claude Code、Codex、OpenCode、Aider、Gemini CLI 等）纳入共享工作区、并需要人工审批与周期化自动执行的开发团队。官方说明的上手路径是三选一：添加云端 Agent、用配对码连接本机、或把接入片段直接粘进已经在跑的 Agent 里。

产品演进方向可见于仓库 `README.md` 的措辞变化：从早期的 "OpenAgents Network"（Agent 互联网络、Python SDK 为主）演进为当前的 "Workspace"（人机协作工作区）。旧的 Network SDK 已移出主仓（`CONTRIBUTING.md:35` 说明 Python SDK 位于独立仓库 `openagents-org/openagents-sdk`）。

### 核心流程

**已确认**（依据[下载页](https://openagents.org/download)、[文档总览](https://openagents.org/docs/en/getting-started/overview) 与 `workspace/README.md`）：

1. 打开工作空间：使用托管工作区 `workspace.openagents.org`，或按自托管指南部署自己的后端（[自托管 llms.txt](https://openagents.org/docs/self-hosting/llms.txt)）。
2. 连接 Agent：内置云端 Agent（Yumi 开箱可用）、配对码连接本机、或粘贴接入片段；CLI 路径为 `agn device connect XXXX-XXXX` 后 `agn create my-claude --type claude --install` → `agn connect my-claude --workspace SLUG` → `agn up`。
3. 开线程并 @提及 Agent；Agent 在线程中工作，工具调用步骤可展开，产出的文件可直接打开，共享浏览器可供人工接管后交还。
4. 人工介入：Agent 可在线程内发起审批请求，有权限的同事批准或拒绝（`approvals` 表与 `app/services/approvals.py`）。
5. 周期化：`workspace_create_routine` 让 Agent 在对话中把请求固化为常规任务；常规任务有自己的活动历史，必要时把结果带回源对话请求人工处理（`workspace/docs/routines.md`）。
6. 结构化工作：发现可转成带负责人的 Issue；重复流程可用（实验性的）Workflow 串起 Draft/Review/Publish 等步骤。

### 功能地图与边界

已发布能力（已确认存在对应实现或官方文档）：线程与消息、知识库、文件、共享浏览器与预览环境、审批、Agent 目录与共享、Skill Hub、看板任务、Issue 与看板、工作流、常规任务（Routines）、定时消息（Timers）、Agent 交接订阅（Agent Watches）、云端 Agent、第三方托管 Agent（Hosted Agent）、CLI 连接器、桌面启动器、iOS/Android 客户端、自托管部署。

实验性能力：Workflow 在官方 README 中被明确标为 "an experimental Workflow"（`README.md:61`），其步骤判定依赖 LLM 裁决（`app/services/workflow.py:236-274,318-352`）。

仅托管层能力（不在公开仓库）：Jam 分享页与云端副本、额度/活动体系、增长与分析工具——由 `AGENTS.md:18` 明确排除在开源仓库之外，发布记录中可见 "Remove OpenAgents Jam from the open-source branch"（launcher-v1.1.20）。

已废弃/移出：旧 Agent 网络与 SDK 形态（`chore/remove-network-sdk`、`chore/remove-sdk` 分支；SDK 迁至独立仓库）。

### 维护状态与版本演进

**维护状态：高度活跃**。已确认：仓库创建于 2025-03-10，默认分支为 `develop`（非 main），最近提交 2026-12-22 03:04 PDT；快照时 4583 star / 498 fork / 98 open issue / 130 个 tag；最新合并 PR 编号约 #1607。

版本演进：桌面端发布节奏为 launcher-v1.1.19（2026-12-03）、v1.1.20（2026-12-16）、v1.1.21（2026-12-19）；仓库内 `packages/launcher/changelog/1.1.22.json` 已存在但对应 Release 未发布（版本号已推进到 `packages/launcher/package.json:3` 的 1.1.22）。方向性变化集中在：多 Agent 工作区 UX（可用性、投递状态、多指派、按 Agent 停止）、Jam 与云端副本、连接器从 0.2.x 持续演进（1.1.20 发布记录中 core 版本号到 0.2.271）。

自托管发行轨道（**已确认且存在缺口**）：`.github/workflows/selfhost-release.yml` 定义了由 `workflow_dispatch` 手动触发的自托管发布，产出 `workspace-vX.Y.Z` tag 与 `ghcr.io/openagents-org/openagents-workspace-backend:<version>` 镜像；但截至证据窗口，公开仓库的 130 个 tag 中**没有任何 `workspace-v*` tag**（`git ls-remote --tags` 权威枚举），且 `ghcr.io` 的匿名 token 接口未返回可用 token，未能独立确认镜像 tag 是否已发布。即：自托管目前实际依赖源码构建（`docker compose -f docker-compose.prod.yml up -d --build`），文档描述的"发布镜像"路径在公开快照中尚未兑现。

仓库形态上存在一个值得注意的信号：远程分支数量极大且大量为长期存在的 `bugfix/*`、`jam-hotfix/*`、`codex/*` 分支，说明开发以并行特性分支推进而非主干线性合并。

### 生态与反馈

生态入口：Agent 运行时注册表 `registry/*.json`（约 40 种 Agent，含平台特定的安装命令与卸载命令）、PyPI 包 `openagents`（独立仓库的 Python SDK）、npm 包 `@openagents-org/agent-launcher`、移动端 App、Skill Hub、Discord 社区。

反馈主题（仅收录影响部署、接入、Local 优先判断、依赖剥离、架构范式或改造边界者；样本为最近 40 条 Issue，2026-08 至 2026-12，不足以外推整体）：

- 自托管的构建期绑定：Issue "Self-hosting: set the API domain at runtime, not when the frontend image is built"（2026-12-05，开放）直接对应 `workspace/README.md:69-72` 描述的前端构建时内联 API URL，属自托管接入门槛。
- Workflow 引擎对 LLM 裁决的脆弱性：Issue "Workflow runs never advance: the step judge gets an empty verdict from DeepSeek (10-token budget)"（2026-11-01，已关闭）表明步骤推进依赖模型裁决输出，模型侧异常会直接卡死编排。
- 跨设备投递的上下文膨胀：Issue（2026-12-16，开放，中文）报告下发给其他设备 Agent 的消息/任务附带大量上下文导致响应变慢，直接影响任务派发效率。
- 投递与幂等性缺陷：多条 Issue 指向同一类问题——恢复执行重复投递 DONE/ack 且无幂等/环保护（2026-10-13）、`stop` 被确认后适配器仍在处理 DM 并启动 CLI 子进程（2026-10-13）、DM 会话中停止按钮静默失效（2026-11-14）、不可读 outbox 条目使通道缺少终止回复（2026-11-19）。这些落在"任务完成与反馈闭环"这一核心关注点上。
- 平台适配风险（Windows 侧集中，见"交付结论"中的双平台判断）。
- 中断/引导能力缺失：Feature Issue "Support interrupting and steering active agent turns"（2026-12-18，开放）表明运行中的 Agent 回合目前不可被外部打断或改向。
- 可见性问题：Issue "Tool calls (with full arguments) are visible to every workspace member"（2026-12-05，开放）涉及工具调用参数的可见范围，与权限模型中 `resource_grants` 的 read/act/share 语义存在张力。

## 技术架构调研

### 系统全貌与运行形态

**已确认**。系统由五类进程/服务构成，可独立部署：

1. **Workspace 后端**（`workspace/backend/`）：Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic，实现 ONM 事件协议，入口 `app/main:app`，`entrypoint.sh` 以 `uvicorn ... --workers ${WEB_CONCURRENCY:-2}` 启动，无 gunicorn。内含定时循环与浏览器维护等后台任务（`app/main.py:444-501`）。
2. **Workspace 前端**（`workspace/frontend/`）：Next.js，构建期内联 `NEXT_PUBLIC_API_URL`。托管形态部署在 Vercel，桌面端另有 `build:desktop` 产物随安装器分发。
3. **桌面启动器**（`packages/launcher/`）：Electron 42 + electron-builder 26（`package.json:68-70`，版本 1.1.22），本地提供 `openagents://workspace` 前端包 + 拉起本地 Agent 守护进程 + 下载便携 Node 运行时（`src/main/bootstrap/node-runtime.ts:184-196`）。
4. **Agent 连接器**（`packages/agent-connector/`）：Node ≥18 的 CommonJS CLI，二进制名 `agn` / `openagents` / `agent-connector`（`package.json:6-10`），守护进程负责保持设备在线并驱动本机 Agent CLI。
5. **外部 Agent 运行时**：Claude Code、Codex、OpenCode 等第三方 CLI，以子进程方式由连接器驱动。

服务端事件管线为 `mod/auth` → `mod/workspace` → `mod/persistence` 三段式（`workspace/README.md:41-47`）。后端可在多副本部署，副本共享 PostgreSQL 与 Redis；仅一个副本启用后台任务（`app/main.py:485-490`）。

### 主要组件与核心链路

核心链路一（周期任务触发，最能解释调度机制）：

1. `_timer_loop` 在 API 进程内按固定周期唤醒（`app/main.py:412-441`）；每轮调用 `_fire_due_in_thread`（`main.py:156`），在独立工作线程上开一个短连接会话执行，避免跨 sleep 周期持有连接池。
2. 查询 `status='active' AND next_fires_at <= now` 的 routines（`main.py:216-221`），逐条用条件 UPDATE 抢占：`UPDATE routines SET next_fires_at=<下一次> WHERE id=? AND status='active' AND next_fires_at<=?`，依据 `rowcount==0` 判断已被其他副本抢占（`main.py:275-287`）。这是 Postgres READ COMMITTED 下的行级 compare-and-swap（`main.py:256-274` 记录了设计理由）。
3. 抢占成功后检查忙碌保护：查该 `routines:<agent>` 通道最近一次 `system:routine` 触发事件，若其后没有 Agent 的 `chat` 回复且运行时长未超过 `ROUTINE_STUCK_MS`（30 分钟，`app/services/routine_backoff.py:28`），则跳过本轮（`main.py:296-336`）。
4. 检查失败退避：连续失败次数达阈值后按指数退避延后（基准 30 分钟、上限 6 小时、连续失败 2 次后触发、回顾最近 8 次触发，`routine_backoff.py:30-34,61-113`），成功一次即清零（`routine_backoff.py:96-106`）。
5. 触发事件以 `workspace.message.posted`、`source="system:routine"`、`target="channel/routines:<agent>"` 投递进 ONM 管线，payload 携带 `routine_id / routine_agent / source_channel`（`main.py:375-388`）。
6. 连接器侧：Agent 心跳或 SSE 唤醒后轮询 `GET /v1/events` 取回事件，适配器拉起 Agent CLI，回包经本地 outbox 落盘后 `POST /v1/events` 写回事件日志。

关键边界：触发时不校验 Agent 在线状态——事件无条件落入 Postgres 事件日志等待 Agent 回来取（`main.py:375-388`）；连接器侧有 1 小时回放窗口与"上一轮仍在运行则跳过本轮"的客户端保护（`packages/agent-connector/src/adapters/base.js:137,616-621,1757-1761`）。

核心链路二（看板任务派发与回收）：

1. 人工或 API 把任务置为 `todo`，指派 Agent（`tasks.py:672-721`）→ 创建隐藏通道 `task:<id>`（Agent 为 master 与 participant）→ 投递带 `metadata.target_agents=[agent]` 的 kickoff 事件 → 状态置 `in_progress`。
2. Agent 在隐藏线程中工作；快模型分类器监听该线程回复并输出 `done / need_input / in_progress`（`workspace_mod.py:2037-2130`），驱动卡片在列之间移动（`workspace_mod.py:2169-2215`）。
3. 若 Agent 发起审批，卡片停在 `need_input`（`workspace_mod.py:2199-2202`）；审批通过回到 `in_progress`（`app/services/approvals.py:678-683`）；人工在阻塞态回复同样回到 `in_progress`（`workspace_mod.py:2208-2215`）。

关键边界（**选型相关**）：链路二没有超时回收、没有重排队、没有改派。Agent 死亡时卡片永久停留 `in_progress`，且没有其他 Agent 会接手。

核心链路三（Workflow 编排推进）：

1. 运行任务或线程时把 Workflow 模板快照复制进 `workflow_runs`（`models.py:1089-1090`），冻结后续编辑不影响在途执行。
2. 每当有 `workspace.message.posted` 到达即尝试推进（`services/workflow.py:614-703`），只有当前步骤 assignee 的消息才计入（`workflow.py:640-650`）。
3. 步骤是否完成由快模型裁决（`workflow.py:236-274,335-352`）；步骤 gate（"go to step X if <condition>"）由同一裁决器判定（`workflow.py:318-326,379-388`），裁决不可用时返回 false 从而向下顺延而非回环。
4. 回跳或自跳会累加 `iterations`，超过快照中的 `max_iterations`（默认 5）即 `_stall()`，运行置 `stalled`、卡片置 `need_input` 并通知人工（`workflow.py:537-554`）。

关键边界：推进完全由消息事件驱动，后端重启后虽然 `workflow_runs` 状态可恢复，但没有新消息就不会自行继续；模型侧输出异常会直接阻断推进（对应前述 2026-11-01 已关闭 Issue）。另有一处**文档与实现不一致**：`models.py:1099-1100` 声称存在 `max_iterations * len(steps)` 的硬性激活次数兜底，但在 `app/services/workflow.py` 的 `_stall` 调用点中未发现该计数器——**未决**，无法排除其位于本次检索范围之外的实现。

### 主要依赖

影响安装、运行与关键能力的依赖（不铺开完整依赖树）：

后端硬依赖：Python 3.12、PostgreSQL（`psycopg2-binary==2.9.13`）、SQLAlchemy 2.0、Alembic、uvicorn。`requirements.txt` 的 `sqlalchemy>=2.0.0,<2.1` 上界是刻意约束（2.1 会把 `postgresql://` 解析到 psycopg3 导致崩溃），生产镜像使用 `requirements.production.lock` 锁定版本。

后端可选依赖：Redis（`redis==8.1.0`，未配置即降级为纯轮询）、S3 兼容对象存储（`FILE_STORAGE_BACKEND=s3`）、Playwright（浏览器本地回退）或 BrowserFabric 云浏览器、语音服务（`VOICE_API_URL`）、Firebase 服务端凭证（仅移动推送）、Google/Slack OAuth、Resend 邮件、TokenPay 网关、Acenta Hosted Agent。

连接器硬依赖：Node.js ≥18（安装脚本实际分发便携 Node 22 到 `~/.openagents/nodejs`）、Windows 上另需目标 Agent CLI 及其自身运行时。

桌面端硬依赖：Electron 运行时、macOS 上需 Developer ID 签名与公证（`packages/launcher/package.json:135-143` `hardenedRuntime: true` + `notarize: true`，签名身份 `ZHONGYUAN ZHU (AP69DBR725)`），Windows 走 SignPath Authenticode（`packages/launcher/signpath/artifact-config.xml:26-35`）。

### 接口形态

系统边界上的接口类型：

- **事件协议（ONM）**：`POST /v1/events` 写入、`GET /v1/events` 按游标读取、`POST /v1/join` 与 `POST /v1/leave` 管理 Agent 生命周期、`GET /v1/discover` 发现 Agent/通道/资源（`workspace/README.md:41-46`）。
- **资源 REST（`/v1` + `network=` 作用域）**：issues、tasks、workflows、routines、timers、approvals、grants、groups、files、knowledge、devices/nodes、issues 附带任务与线程链接（`workspace/README.md:231-238`）。
- **SSE 推送**：`GET /v1/events/live`（Web 与桌面客户端）与 `GET /v1/events/agent-stream`（连接器唤醒流）；后者只在配置 `REDIS_URL` 且工作区列入 `AGENT_STREAM_WORKSPACES` 时可用，未启用时连接器回落轮询（`workspace/README.md:58,62`）。
- **CLI**：`agn` 提供 device connect/create/connect/up/down/status/install/uninstall/search/runtimes/autostart/mcp-server 等子命令（`packages/agent-connector/src/cli.js:1373-1416`）。
- **MCP**：连接器内建 MCP server，Agent 通过它调用工作区工具（如 `workspace_create_routine`、`workspace_list_routines`、`workspace_update_routine`，见 `workspace/docs/routines.md:7-9`）。
- **鉴权**：工作区 token（自托管默认 `AUTH_MODE=workspace_token`）、Agent 调用附加 `X-Agent-Name` 头、每设备 token、托管侧 Google/Firebase/Apple 登录与 HS256 工作区会话（`app/config.py:21,52-54`；`app/firebase_auth.py:1-16`）。

### 持久化方式

**已确认**：PostgreSQL 是唯一权威状态存储。调度状态（`routines.next_fires_at/status`、`timers.fires_at/status`）、任务状态（`kanban_tasks.status/assignee/channel_name`）、编排游标（`workflow_runs.current_step/iterations/status`）、执行归属（`tasks.assignee`、`tasks.channel_name`）、事件与消息（`events` 表）、授权（`resource_grants` + `security_groups`）、审批（`approval_requests`）、文件元数据（`file_records`）均落在 Postgres。

进程内/易失状态：连接器侧每通道消息队列为进程内内存队列（`packages/agent-connector/src/adapters/base.js:268`，上限 `MAX_CHANNEL_QUEUE=20`），深度通过心跳上报到 `workspace_members.queue_depth`；断连即丢（重连后从服务端游标重放）。Redis/Valkey 只承载唤醒信号与缓存失效，**不是持久队列**（`app/services/agent_stream.py:1-40`，唤醒流"不携带事件内容"）。

工作机本地持久化：连接器根目录 `~/.openagents`（`src/index.js:31-36`，可用 `--config` 覆盖），含 `daemon.yaml`（含工作区 token，**明文、无 chmod 加固**，`src/config.js:190-213,118-123`）、`node.json`（设备配对与 node_key，`0600`）、`identity.json`（`0600`）、`env/<type>.env`（第三方 API Key 明文）、会话、缓存、便携 Node 运行时与本地响应 outbox（`src/adapters/response-outbox.js:67-80`）。桌面端 Electron userData 位于 `~/Library/Application Support/OpenAgents`（macOS）/`%APPDATA%\OpenAgents`（Windows）（`src/main/store.ts:14-16`）。

文件存储：`FILE_STORAGE_BACKEND` 为 `local`（本地卷，默认）或 `s3`（多副本必需）；后端默认 `FILE_STORAGE_PATH=/tmp/openagents_files`。

### 通信方式

总体模式是"服务端持有事件日志 + 客户端游标读取 + 可选推送唤醒"，不是服务端主动推送业务内容。

- 读取：连接器对 `GET /v1/events` 做带 `after` 游标的短轮询（**非长轮询**）；暖机阶段 5 秒间隔约 60 次后转 15 秒冷间隔，开启实时流时另有 30 秒安全轮询（`packages/agent-connector/src/adapters/base.js:1597-1617`）。
- 推送：Redis/Valkey 支撑的 SSE 唤醒流，空闲 45 秒、连接 15 秒、服务端 15 秒保活，404 视为未启用并回落轮询（`packages/agent-connector/src/workspace-client.js:364-412`）。
- 心跳：Agent 每 30 秒 `POST /v1/heartbeat`，设备每 10 秒 `POST /v1/nodes/heartbeat`（`src/adapters/base.js:537`、`src/daemon.js:1857-1858`）。
- 进程内/本机：Agent CLI 与连接器之间为 stdin/stdout 管道。Claude Code 走长驻 `--input-format stream-json` 会话并在进程死亡时重建（`src/adapters/claude.js:1737-1802`）；Codex 为每轮一次 `codex exec --json` 子进程（`src/adapters/codex.js:990-993`）。
- 回程：Agent stdout 的 JSONL 事件被解析为通道回复，先落本地 outbox 再 `POST /v1/events`（`src/adapters/base.js:2302-2310`、`src/workspace-client.js:477-484`）——即**回包默认经服务端中转**，不是直连。
- 跨机器边界：工作机 ↔ Workspace 后端（HTTPS）；工作机 ↔ 模型供应商（HTTPS）；服务端 ↔ 第三方模型 API 与 Hosted Agent（Acenta）。

### 任务队列

持久化队列形态：**服务端事件日志即持久队列**。`routines:<agent>` 是 `channels` 表中的一条约定命名的通道，其"队列项"是 `events` 行，由 `GET /v1/events` 分页读取（`workspace/docs/routines.md:13`、`app/routers/events.py:901-925`）。系统内没有独立消息中间件作为任务队列；Redis/Valkey 只做唤醒与缓存。

防重复领取与原子抢占：**已确认**为条件 UPDATE 的 compare-and-swap（`main.py:275-287`），而非 `SELECT ... FOR UPDATE SKIP LOCKED`。`rowcount==0` 即表示已被其他副本领取。多副本下靠该机制避免重复触发（`main.py:256-274` 记录设计理由）。

领取、租约、超时回收与失败转移由谁驱动：

- Routines/Timers —— **由中心状态驱动**。状态在 Postgres；抢占是中心数据库内的条件更新；超时回收由"触发时刻检查上一次运行是否超过 30 分钟窗口"实现（`main.py:296-336`）；失败转移由指数退避实现（`routine_backoff.py:30-34`）；任务永不自动暂停（`routine_backoff.py:9-13`）。
- Kanban Task —— **不由中心状态驱动**。没有租约、没有超时回收、没有重排队或改派；执行归属仅记录在 `assignee` 字段上，实际推进依赖隐藏线程里的模型分类器。
- WorkflowRun —— 状态在 Postgres 且可跨重启恢复，但**没有看门狗**：只有新消息到达才推进，无超时判定、无自动重试。

并发协调：Postgres 行锁 + 条件 UPDATE 是唯一并发原语；官方运维文档记录了未修复的"每 worker 调度重复"问题（节点内 8 个 worker 各跑一个调度循环）。

### 部署形态

#### 工作机安装（Windows / macOS）

**Windows（已确认）**

- 桌面端：Electron 打包，**仅 x64**；NSIS 安装包（`oneClick:false`，允许用户自选安装目录）+ MSI（`perMachine`）+ 便携版 exe（`packages/launcher/package.json:148-182`）。Authenticode 签名由 SignPath 提供。自动更新走 electron-updater 的 generic feed `https://dl.openagents.org/launcher/stable`（`package.json:201-206`），下载可自动但**安装始终等用户确认**（`src/main/updater.ts:610-613`）。
- CLI 连接器：`irm https://openagents.org/install.ps1 | iex`（`scripts/install.ps1`）。安装便携 Node 22 到 `%USERPROFILE%\.openagents\nodejs`，写入 `agn.cmd` / `openagents.cmd` / `agent-connector.cmd` shim 并配置 PATH（`scripts/install.ps1:68,100-113,239-242,352-362`）。
- **原生支持，非 WSL 折衷**：安装脚本为纯 PowerShell；WSL 桥只是可选路径，用于承载安装在发行版内部的 CLI（`packages/agent-connector/src/wsl.js:1-26`、`src/paths.js:203-229`）。平台适配代码包含 `process.platform` 分支、Windows UTF-8 与 ComSpec 处理、以及 PATH 分隔符差异（`src/paths.js:24-27,189-199`）；自启动分别对应 launchd / systemd user unit / Task Scheduler XML（`src/autostart.js:1-8`）。
- 已知 Windows 限制（已确认于代码与文档）：浏览器登录因缺少 POSIX `script` 工具而在原生 Windows 走降级路径（`packages/agent-connector/docs/credential-delivery.md:36-39`）；GitHub Copilot CLI 在 Windows 上标记为 "Real-CLI run not verified"（`docs/agents/github-copilot-cli.md:293`）。
- 卸载：NSIS 卸载器存在；**不会清除** Electron userData（未设置 `deleteAppDataOnUninstall`），`%APPDATA%\OpenAgents` 与 `~/.openagents`（便携 Node、agent core、daemon 日志与 PID、会话）保留。

**macOS（已确认）**

- 桌面端：dmg + zip，**x64 与 arm64 双架构**（`package.json:28,129-132`）；要求 Developer ID 签名（`ZHONGYUAN ZHU (AP69DBR725)`）、Hardened Runtime 与公证（`package.json:135-143`，CI 通过 `APPLE_API_KEY` + `APPLE_CERTIFICATE`）；entitlements 含 `cs.allow-jit`（Apple Silicon + hardened runtime 必需）、`cs.allow-unsigned-executable-memory`、`cs.disable-library-validation`、`cs.allow-dyld-environment-variables`、`network.client/server`、`files.user-selected.read-write`、`device.audio-input`（`packages/launcher/entitlements.mac.plist:11-40`）。
- CLI 连接器：`curl -fsSL https://openagents.org/install.sh | bash`（`scripts/install.sh`）；安装便携 Node 22 到 `~/.openagents/nodejs`，写入 shim 并自动配置 PATH（`scripts/install.sh:209-210,275-285,341-354`）。
- 已知 macOS 限制：pi 适配器 `pi --mode rpc` 在端点安全软件下被 SIGKILL（Issue 2026-10-02）；`pi` 为单一样本。
- 卸载：**无卸载器**，采用拖入废纸篓；同样不清除 `~/Library/Application Support/OpenAgents` 与 `~/.openagents`。

**共同要求（已确认）**

- 权限：macOS 需要网络访问、用户选定文件读写与麦克风（语音）entitlement；Windows 安装包需管理员权限（MSI `perMachine`）。
- 网络：工作机需对 Workspace 端点与模型供应商的出站 HTTPS。首次运行还需下载便携 Node、npm 上的 agent core 与更新包。桌面端的 Workspace 前端虽在本地，但**API 数据必须可达服务端**（`packages/launcher/docs/workspace-ui.md:9-11`）。
- 在线性：官方明确"Agent 所在设备需保持唤醒与在线才能回复"；笔记本休眠或离线时其上的 Agent 无法回复，但工作空间与历史仍可用，其他设备上的 Agent 可继续（[下载页 FAQ](https://openagents.org/download)）。
- 连接器卸载：安装脚本中无 uninstall/cleanup 例程，官方也未提供"移除连接器"的文档路径；`~/.openagents/` 与 PATH 修改需人工清理。Agent 运行时本身可卸载（`agn uninstall <type>`，命令来自 `registry/*.json` 的 `uninstall` 定义，部分类型为 `null` 即无法卸载）。

#### 主体功能运行位置

**混合环境，已确认**：Agent 执行在工作机本地（子进程），调度与状态在服务端 Workspace（托管或自托管）。

Local 优先适配判断：**有条件满足**。工作机侧的模型调用、文件读写、凭据使用均不离开本机，Agent 回合无需服务端执行代码；服务端无强制云依赖（Redis、Firebase、BrowserFabric、计费网关均可选），自托管路线可实现"数据不出内网"。但桌面端默认指向托管端点且不携带后端，桌面本地包只解决 UI 与本机 Agent 托管，不解决状态与调度。因此若要求"单台工作机本地闭环"，当前形态**不满足**；若允许"本地执行 + 内网自托管中心"，则**满足**。

未构成选型缺陷的项：没有云端强绑定、没有闭源核心模块阻塞自托管（公开仓库的后端、连接器、启动器均可自托管构建）。

**构成选型缺陷的项（按 Index 的 Local 优先与调度判定基准）**：

1. 调度中心没有独立进程与故障转移能力：调度循环内嵌 API 进程，主节点宕机定时任务不转移，节点内多 worker 重复调度问题官方自述未修复（`workspace/operations/digitalocean/multi-node.md`）。
2. Kanban 任务不具备失败回收与改派：Agent 死亡后任务永久 `in_progress`，无自动转交或重排队。
3. Task 之间无依赖/DAG 表达能力：顺序只能由 Workflow 模板或人工约定给出。
4. Workflow 的步骤判定依赖 LLM 裁决，模型侧异常即阻断推进，且缺少看门狗。
5. 自托管缺少已发布版本标签（无 `workspace-v*` tag），实际以源码构建为准，前端 API 地址还需在构建期指定。

#### 云端形态

**职责边界**：云端（托管 Workspace）承担全部权威状态与调度职责，包括工作区与成员、线程与消息、文件元数据、Issue、看板任务、Workflow、常规任务与定时消息、审批与授权、设备与 Agent 注册表、路由决策（提及/主动/被动响应模式、completion routing、pending `routing_choice`，见 `docs/for_agents/llmnotes/openagents-workspace.md:89-107`）、以及云端 Agent 的模型调用代理。

**核心组件**：FastAPI 后端（两台 DigitalOcean 节点，8 worker/节点，共享 PostgreSQL 16、S3 兼容存储、Valkey TLS、认证配置）；Next.js 前端（Vercel 托管 `https://workspace.openagents.org`，API 基址 `https://workspace-endpoint.openagents.org`）；Cloud Agent 代理（`app/services/cloud_agent.py`，有界 worker 池 `CLOUD_AGENT_WORKERS` 默认 2，25 个 provider 目录）；Hosted Agent 客户端（对接 Acenta 隔离沙箱）；私有托管仓库承载 Jam、额度、增长与分析等仅托管能力。

**接口**：对外为 `/v1` REST + ONM 事件协议 + SSE；前端托管在 Vercel，后端在负载均衡之后；托管产品还通过 `api-gateway.openagents.org` 提供内置 Yumi 助手。

**持久化**：托管侧 Postgres 为权威库，文件在 S3 兼容对象存储，缓存与 pub/sub 在 Valkey；多副本必须共享同一 Redis namespace 否则缓存失效与事件通知不互通（`workspace/operations/digitalocean/multi-node.md`）。

**通信**：客户端经负载均衡与 Cloudflare TLS 访问；节点间经内网 Postgres/Valkey/S3；SSE 需关闭代理缓冲（nginx `proxy_buffering off; proxy_read_timeout 120s;`）否则流式失效（[自托管 llms.txt](https://openagents.org/docs/self-hosting/llms.txt)）。

**部署/托管形态**：前端 Vercel，后端两台 DigitalOcean 后端节点 + 负载均衡，私有托管仓库构建发布；预览环境为独立 droplet（`workspace/docs/preview-environment.md`）每 2 分钟追踪 `develop` 自动构建部署。仓库中的 `railway.toml` 已不是当前生产路径（`docs/for_agents/llmnotes/openagents-workspace.md:10-12`）。

**数据、权限与网络边界**：

- 数据边界：消息、文件元数据、知识库条目、任务与调度状态全部经过服务端；Agent 回合的模型输入在服务端可见（云端 Agent 场景下服务端直接持有推理请求）。工作区推理凭据保存在服务端且不外泄（`app/routers/model_access.py`），但 Cloud Agent 的 API Key 以**明文列**存储于 `CloudAgentConfig.api_key`（`app/models.py:1281`），API 输出侧做掩码（`app/routers/cloud_agents.py:44-47`）——属于需在私有化时加固的点。
- 权限边界：资源单一所有者 + 授权并集 + 公开可见，无拒绝规则；权利分 `read / act / share`，授权可带过期时间与预算；线程默认私有；管理员对私有资源只见元数据、不可读取；Agent 默认私有且继承其人类所有者权限；设备由配对它的人类独占控制（`workspace/docs/permission-model-v1.md:9-20,63-87`）。
- 网络边界：工作机 ↔ Workspace 后端（必须）、工作机 ↔ 模型供应商（必须）、服务端 ↔ 第三方模型 API 与 Acenta（启用 Hosted Agent 时）。断网时，工作机上的 Agent 无法被唤醒；后端不可达时，已排队事件仍持久化在 Postgres，恢复后由游标重放（连接器有 1 小时回放窗口）。

**故障影响**：Workspace 后端不可用 → 所有 Agent 无法被唤醒、调度停止、审批不可处理，但本地 Agent 进程与本地文件不受影响，Agent 已运行中的回合继续（其回包会滞留本地 outbox，恢复后补投）。主调度节点宕机 → 定时任务不转移，需人工介入。

## 未决项与证据边界

- **未决**：Workflow 的硬性激活次数兜底（`models.py:1099-1100` 声称的 `max_iterations * len(steps)`）在 `app/services/workflow.py` 中未找到对应计数器。不排除其位于本次检索范围外的模块，也可能是文档滞后。未决。
- **未决**：`ghcr.io/openagents-org/openagents-workspace-backend` 是否已发布可用 tag。GitHub tag 侧已权威确认为空（130 个 tag 中无 `workspace-v*`），但匿名 token 接口未返回 token，无法直接读取镜像 tag 列表。未决。
- **未决**：`AUTH_MODE`（`workspace_token` / `firebase`）在 `app/config.py:21` 定义后，全仓库未发现其他 Python 代码对其分支判断——"自托管默认走工作区 token、托管走 Firebase"目前是文档意图而非本提交中的强制实现。未决（可能由入口层或私有托管仓库处理）。
- **未决**：连接器侧的完整交付路径（`src/daemon.js`、`nanoclaw-channel`、launcher 侧代理）未逐文件通读，关于常规任务在 Agent 离线时的端到端表现仅由 `adapters/base.js` 的相关片段支撑。
- **证据边界**：本报告的代码结论基于 `develop` 分支单一提交快照与该分支的官方文档；`develop` 是持续变动的默认分支，结论可能随提交漂移。托管生产的运行时表现依赖私有仓库与线上环境，仓库内 2026-10-26 的架构记录是 dated observation，已按其自述边界处理。
- **证据边界**：社区反馈来自最近 40 条 Issue（2026-08 至 2026-12，总 Issue 数 176），用于指示主题而非衡量发生率；Star/Fork 数只描述公开快照，不代表采用率或质量。
- **证据边界**：未进行运行时验证，未实际启动桌面端、连接器或自托管栈；所有结论均为静态代码与官方文档证据。

## 后续验证建议

1. 运行一次最小自托管（Postgres + backend + frontend）并创建常规任务，验证：调度触发是否按预期发生、Agent 离线时事件的滞留与重放、修改 `next_fires_at` 后多副本是否重复触发。这是把"调度能力"从静态结论升级为运行验证的最小成本路径。
2. 以 8 worker 配置启动单节点后端，观测同一 tick 内调度循环的实际次数与抢占行为，量化官方所称"每 worker 调度重复"的具体表现面。
3. 故意杀掉正在执行看板任务的 Agent 进程，确认卡片是否停留在 `in_progress` 且无任何回收动作，并检查 `routines` 路径在同样故障下 30 分钟窗口的实际表现差异。
4. 在 Windows 与 macOS 各完成一次端到端安装→连接→执行→卸载，逐项确认残留目录与 PATH 修改，作为私有化交付清单的输入。
5. 向官方确认 `workspace-v*` 自托管发布轨道与 GHCR 镜像的可用时间表，以及 `AUTH_MODE` 的实际生效路径。
6. 核实 Workflow 硬性激活兜底是文档滞后还是实现缺失，结论直接影响能否把 Workflow 作为可靠的编排基座。
