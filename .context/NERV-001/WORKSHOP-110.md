# Omnigent技术产品调研

> updated_by: Qoder - GLM
> updated_at: 2026-12-28 16:45:00 CST
> evidence_window: 调研日期 2026-12-28；源码快照 `main@4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9`；最新 Release `v0.27.0`（2026-12-23）/ PyPI 0.27.0

## 交付结论

### 架构原型判定：多 harness 会话编排与执行宿主，附带持久的会话触发调度器；不是面向工作对象的 Stateful 调度器

**已确认。** Omnigent 自称 "meta-harness"：一个 Server（FastAPI）统一编排约 18 种编码 agent harness（Claude Code、Codex、Cursor、OpenCode、Goose、Copilot、Devin、Kiro、Qwen、Kimi、Grok Build、Jupyter、`acp:<slug>` 自定义等），实际 LLM 循环与工具执行发生在用户机器上的 Host/Runner 子进程中（[README](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/README.md)）。它的核心持久对象是 Session（会话），调度对象是"到点启动一个会话并投递提示词"。

**已确认。** 它具备真实的持久化定时/事件调度器（Automations）：`scheduled_tasks` 与 `scheduled_task_runs` 落库，`PersistentTaskScheduler` 每 15 秒轮询，以单事务 Claim（创建 `starting` 运行记录 + 租约 `lease_expires_at` + 推进 `next_run_at`）保证多副本下不重复触发，并有租约过期恢复通道（[scheduled/README.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/omnigent/server/scheduled/README.md#L1-L130)）。

**已确认。** 它不是 Index 定义下的 Stateful 工作对象调度器：定时任务之间没有依赖、优先级、资源约束或能力匹配；执行目标只按"钉住的 host_id"或"拥有者最近活跃的 host"选取；计划（Plan）步骤的推进由 agent 自行写日志，服务端只校验前置步骤是否 `done`。最接近"工作对象 + 角色 + 阶段"的 Factory 工单看板处于 beta，默认关闭。

**选型影响。** 若需求是"在本地/自有基础设施上可靠地按时间或事件拉起 agent 会话，并留存运行记录"，Omnigent 可直接满足；若需求是"把 Issue/任务拆成有依赖的工作对象，由调度中心按能力/优先级派发给执行者"，Omnigent 需要依赖 beta 状态的 Factory，或在其上层自建。

### 对象模型：Workspace 为租户分区键，Project 为会话分组容器，Session 为核心持久对象，ScheduledTask/Workflow/Ticket 为附属对象

**已确认。** `workspace_id` 是所有表的租户分区键，不是面向用户的调度容器；Project 是"拥有者私有的会话分组容器"，其 `config` 字段仅作为提示（hint）传给会话（[entities/project.py](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/omnigent/entities/project.py)）。Session 是核心持久对象，承载消息、工具调用、journal 条目、host/runner 绑定与恢复意图。

**已确认。** 与调度相关的持久对象有三组：`ScheduledTask`（RRULE 或事件触发器、目标 host、`overlap_mode`、`max_retries`）与其 `ScheduledTaskRun`（状态 scheduled/starting/running/succeeded/failed/skipped）；`Workflow`（保存的计划模板，运行时拷贝进 journal）；`InboxItem`（Slack/GitHub 等外部事件的收件箱，作为事件触发器的输入）。Factory beta 另有 `project_tickets`、`project_identities`、`project_ticket_events`、`project_ticket_sessions` 等表（[db_models.py](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/omnigent/db/db_models.py)）。

**当前证据未发现。** 没有 Issue 对象：Jira/GitHub Issue 只能作为触发器模板的输入，被读取后转为会话提示词。没有独立的 Task 实体：UI 的 "Tasks" 标签页展示的是 journal 中的计划步骤，不具备指派人、队列、优先级等属性。

**选型影响。** 不能把 Omnigent 当作工作对象系统使用；Issue→Task→Run 的建模需要在 Omnigent 之外完成，再通过 API 创建会话或定时任务。

### 计划（Plan）生命周期：依赖图持久化，但状态推进由 agent 驱动，服务端只做前置校验

**已确认。** 会话 journal 是只追加的 `plan`/`status`/`note` 条目；计划步骤构成 DAG（ID 唯一、无环、≤100 步），状态为 started/done/needs_input/failed，只有 `done` 才解锁依赖步骤，服务端对越权推进返回 `step_not_ready`（[session-journal.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/docs/session-journal.md#L28-L69)）。journal 与 workflows 自 0.25 起默认开启。

**已确认。** 步骤的"完成"是 agent 的自述：执行由 workflow skill 配合 3 分钟进度定时器（`sys_timer_set`）推动；UI 的 Run/Retry/Continue 按钮本质是向 agent 发送消息（[session-journal.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/docs/session-journal.md#L122-L123)）。步骤没有独立的调度时刻、指派对象、优先级或重试策略。

**选型影响。** 计划的可靠性取决于底层 harness 与模型的遵循度；Omnigent 提供的是"记录 + 校验"，不是"推进"。需要确定性推进的场景应在 journal 之外实现状态机。

### 定时任务队列：数据库表即队列，Claim/租约/恢复完整，但不重放错过的触发，也没有跨任务依赖

**已确认。** 触发链路：轮询 → Claim（单事务，创建带租约的 `starting` 运行记录并推进 `next_run_at`）→ 启动期间心跳续租 → 执行 → 记录结果。另有恢复通道扫描租约过期的运行记录，`max_retries` 仅覆盖启动阶段（最多 5 次）。`overlap_mode` 支持 allow/skip/queue，queue 最多保留一次排队；服务器停机期间错过的触发不会重放；`poll_seconds` 最小 15 秒，RRULE 最小间隔 10 分钟（[AUTOMATIONS.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/docs/AUTOMATIONS.md#L236-L249)、[Current limits](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/docs/AUTOMATIONS.md#L373-L382)）。

**已确认。** 多副本部署要求 Postgres，并通过 `owned_hosts` 路由键把 host 归属到特定副本；关闭 `automations_v2` 时回退到进程内定时器（每进程一个调度器，无租约）。目标 host 的选取是钉住的 `host_id` 或拥有者最近活跃的在线 host，否则使用全新的托管沙箱。

**选型影响。** 作为"拉起会话的 cron"是可靠的；作为工作队列缺少优先级、依赖、能力匹配和错过重放，不适合承载工作对象的调度语义。

### Agent 派发与连续性：会话绑定 host，消息/定时器可唤醒或重启空闲 runner，中断回合有有界恢复

**已确认。** 会话绑定到某个 host；Server 通过 WebSocket runner 隧道（`WS /v1/runner/tunnel`，runner 主动外拨）把提示词投递到该 host 的 runner，runner 在本地驱动 harness。空闲 runner 会被新消息、定时器或 Automations 以"消息唤醒"的方式拉起或重启（[AUTOMATIONS.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/docs/AUTOMATIONS.md#L236-L249)）。

**已确认。** 回合中断后的连续性由 `session_recovery.py` 实现：恢复意图以 `omnigent.recovery.*` 标签持久化在会话上，24 小时内最多 3 次尝试，恢复时注入 `[System: session resumed]` 提示让 agent 继续（[session_recovery.py](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/omnigent/session_recovery.py)）。进度状态存在服务端数据库（journal）与 harness 自身的 transcript 中。

**选型影响。** 执行者不是可插拔的"能力节点"，而是绑定在会话上的 host 进程；跨机器迁移会话需要 host 侧配合，派发决策不基于执行者能力。

### 持久化：Postgres（生产默认、多副本必需）或 SQLite（本地默认、单实例），无强制向量库

**已确认。** 本地默认 SQLite `~/.omnigent/chat.db`；部署形态默认 Postgres；仓库同时提供 CockroachDB、MySQL 方言说明。Alembic 管理迁移，制品存储为本地文件系统或可选 S3（[DATABASE_BEST_PRACTICES.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/docs/DATABASE_BEST_PRACTICES.md)、[deploy/README.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/deploy/README.md#L152-L173)）。向量库不是必需组件，记忆能力以可选 extra 形式存在。

**选型影响。** 单机 Local-first 使用零外部依赖；需要多副本或远程访问时必须引入 Postgres，SQLite 在大规模数据下已有性能相关 issue（#17965、#13762、#18918）。

### 接口与直接接入：REST/SSE/CLI/Python SDK 齐全，可跳过官方客户端直接创建会话与定时任务

**已确认。** 提供 REST `/v1/*`（含 openapi.json）、会话事件 SSE `GET /v1/sessions/{id}/stream`、CLI `omnigent`/`omni`、Python SDK `omnigent-client`、agent 侧 `sys_*` 工具、ACP 接入自定义 agent、Slack 与 GitHub Actions 集成。鉴权三档：关闭时单用户 header 模式；开启后 `accounts` 或 `oidc`；另有 `header` 反向代理模式（[deploy/README.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/deploy/README.md#L536-L565)）。

**选型影响。** 第三方系统可以直接通过 REST 或 SDK 创建会话、注册定时任务、订阅事件流；但 Factory 的派发路由未进入公开 API 参考，第三方 agent 运行时只能以 ACP/自定义 harness 的形式被接入，而非作为对等执行节点接入 runner 协议。

### 工作机支持：macOS 为一等平台；Windows 可运行但处于降级模式

**已确认。** macOS：安装脚本、`uv tool install`、Homebrew tap、桌面 `.dmg`（Apple silicon/Intel）；可用 seatbelt 做文件系统沙箱，tmux 用于原生 TUI harness。Windows：需 Python 3.12 + `uv tool install`，桌面 `.exe` 的 "Start locally" 依赖 `omni` CLI；README 明确列出 Windows 降级项：无 tmux/PTY 原生包装、无文件系统/网络沙箱与 L7 出口代理（仅 Job Object）、不支持环境变量透传；桌面端 Windows 不支持 SSH host 连接，建议 WSL（[README](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/README.md#L182-L207)）。

**选型影响。** 以 Windows 为主要工作机时，沙箱隔离与原生 TUI 体验受损，issue 中有 WinError 193、cp1252 编码崩溃、ProactorEventLoop 等平台问题记录（#19429、#18876、#19347）。

### Local-first 判定：核心功能可完全本地运行，云端组件均为可选

**已确认。** `omnigent start` 在本地启动 Server（:6767）并注册 host，会话、journal、定时任务全部落在本机 SQLite；LLM 通过 API key、订阅、网关或本地 Ollama 调用。云端形态仅三种且均可选：自托管部署的 Server（docker compose、Render、Railway、Fly.io、HF Spaces、Modal、Cloudflare、Databricks Apps）、托管沙箱 provider、Databricks 托管 beta（[deploy/README.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/deploy/README.md#L120-L290)）。不存在 omnigent.ai 运营的 SaaS 调度中心。

**架构推导。** 默认开启的更新检查与匿名使用数据上报构成对 omnigent.ai 的网络出口边界，可通过环境变量关闭；本报告不展开其内容。

**选型影响。** 符合 Local-first 要求，不构成筛选障碍；但托管沙箱与 Databricks 路径依赖 header/oidc 或单用户模式。

### 维护状态与选型缺陷：Apache-2.0、alpha、周级发版、功能开关多

**已确认。** 仓库创建于 2026-06-11，Apache-2.0，README 标注 alpha；PyPI 自 0.0.1rc1（2026-06-09）起共 53 个版本，v0.27.0 发布于 2026-12-22，另有 nightly 构建。快照时 11.9k stars / 2k forks，772 个 open bug issue、2752 个已关闭 issue、1884 个 open PR（大量为 bot 自动化）。官方描述为 "Built by the Databricks AI team, Neon and the Omnigent Contributors"。

**选型影响。** 主要缺陷：alpha 阶段的破坏性变更与迁移风险；`automations_v2`、`factory`、`spaces` 等功能开关及配套回滚流程增加运维复杂度；Factory beta 表明确标注数据可能丢失；Windows 降级；多副本强依赖 Postgres；派发决策不基于执行者能力。

## 调研目标

- 判定 Omnigent 的架构原型：它是会话编排/执行宿主，还是面向工作对象的 Stateful 调度器。
- 梳理对象模型（Workspace / Project / Session / ScheduledTask / Workflow / Ticket）及其生命周期与关系，确认是否存在 Issue、Task、Run 等工作对象实体。
- 验证定时任务队列的实现机制：持久化、Claim、租约、恢复、错过触发处理、跨任务依赖。
- 确认 Agent 派发与连续性机制：会话与 host 的绑定、空闲 runner 唤醒、中断回合恢复。
- 验证 Windows 与 macOS 工作机支持、Local-first 程度、云端组件形态，以及能否跳过官方客户端直接接入。

## 产品调研

### 产品定位与目标用户

**已确认。** Omnigent 将自身定义为开源的 "meta-harness"：用一个统一的服务端与界面编排多种编码 agent harness，而不是再实现一个 agent。用户在同一处选择 harness（Claude Code、Codex、Cursor、OpenCode、Goose、Antigravity、Copilot、Devin、Kiro、Qwen、Kimi、Grok Build、Jcode、Hermes、Pi、OpenAI Agents/Responses、`acp:<slug>`、YAML 自定义 agent），由本机 Host/Runner 代为运行（[README](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/README.md)、[feature-map](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/feature-map/README.md)）。

**合理推导。** 目标用户是同时使用多种编码 agent 的个人开发者与小团队，以及希望把 agent 会话变成可持续运行、可定时触发、可远程访问的团队；托管 Databricks 版本面向已有 Databricks 账户的企业。

### 核心流程

**已确认。** 交互链路：用户在 CLI、Web UI、桌面应用、Slack 或 Python SDK 中创建会话并选择 agent/harness → Server 创建会话并绑定 host → 通过 WebSocket 隧道把提示词投递到该 host 上的 runner → runner 在本地驱动 harness → 事件经 SSE 流回客户端，journal 条目同步写入数据库。

**已确认。** 自动化链路：用户创建 ScheduledTask（RRULE 或事件触发器）→ `PersistentTaskScheduler` 轮询并 Claim → Server 为本次运行创建会话或复用指定会话 → 若目标 host 的 runner 空闲则以消息方式唤醒/重启 → 投递提示词 → 运行结果记录为 `ScheduledTaskRun`（[AUTOMATIONS.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/docs/AUTOMATIONS.md#L236-L249)）。

**已确认（beta）。** Factory 链路：工单进入 intake → 通知发件箱把工单事件投递到角色会话 → Lead（路由身份）会话分诊并指派 → 被指派的角色 agent 会话执行 → 阶段流转与人工签核 → 板面扫描器每 60 秒提醒路由会话处理停滞或未分诊的工作（[factory/notifications.py](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/omnigent/factory/notifications.py)、[factory/board_scan.py](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/omnigent/factory/board_scan.py)）。

### 功能地图与边界

**已确认。** 功能边界：多 harness 会话编排；持久化 Automations（定时/事件）；会话 journal 与 workflows（计划 DAG）；Slack、GitHub Actions、Web 扩展、Discord 等入口；沙箱 provider（约 12 种，含本地 Docker 与托管）；MCP 注册/网关原型；Python 客户端 SDK 与 UI SDK；ACP 自定义 agent 接入；策略与工作规则（`WORK_RULES.md`）。

**已确认。** 不在范围内：跨任务依赖与优先级；基于执行者能力的派发；工作对象（Issue/Task）建模；错过触发的重放；每步独立调度时刻。Factory 工单看板是唯一接近工作对象调度的模块，但受 `factory` 功能开关控制，默认 Off，版本 0.30.0，标注 beta（[FEATURE_FLAGS.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/designs/FEATURE_FLAGS.md#L91)），其数据表明确标注 "data may be lost"。

### 维护状态与版本演进

**已确认。** 版本节奏：v0.20.0（2026-10-28）到 v0.27.0（2026-12-23）约每周一版；0.25 起 journal/workflows 默认开启；`automations_v2` 默认开启并保留回滚开关；`factory` 在 0.30.0 引入。CHANGELOG 与 AUTOMATIONS 文档均带有"破坏性变更/回滚"章节，说明接口与 schema 仍在快速变动（[CHANGELOG.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/CHANGELOG.md)、[AUTOMATIONS.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/docs/AUTOMATIONS.md#L384-L409)）。

### 生态与反馈

**已确认。** 许可证 Apache-2.0；PyPI 包 `omnigent`（>=3.12）；Homebrew tap；桌面应用由 omnigent.ai 分发；GitHub Actions 与 Slack 应用；示例项目（Polly、Debby、Deep Research）。快照时 issue 搜索：`label:bug` 且 open 772 个，已关闭 issue 2752 个，open PR 1884 个；issue 标题多为自动化审查风格，人工反馈淹没其中。与 Windows 相关的 issue 约 234 个。

## 技术架构调研

### 系统全貌与运行形态

**已确认。** 两个常驻进程角色：Server（FastAPI；HTTP/SSE/WebSocket；持久化；Web UI 服务）与 Host/Runner（用户机器上的 Python 子进程，主动外拨连接 Server，运行 LLM 循环与工具）。单机模式下两者都在本机，`omnigent start` 同时拉起 Server（默认 :6767）并注册 host；多用户模式下 Server 可部署到云端，多个 host 从各自机器连入（[deploy/README.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/deploy/README.md#L251-L269)）。

**已确认。** 多副本 Server 依赖 Postgres 与 host 归属路由：每个 host 被某个副本"拥有"（`owned_hosts`），会话消息与自动化通过路由键转发到持有该 host 连接的副本（[routing_key.py](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/omnigent/routing_key.py)、[session_host.py](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/omnigent/session_host.py)）。不需要第三方消息中间件。

**已确认。** 数据目录约定见 `docs/DATA_DIR_LAYOUT.md`：本地默认 `~/.omnigent/`，SQLite 库文件 `chat.db`，制品与日志同目录；生产环境通过环境变量切换到 Postgres 与外部制品存储。

### 主要组件与核心链路

**已确认。** Automations 触发链路（服务端）：`PersistentTaskScheduler` 每 `poll_seconds`（默认 15 秒）扫描到期任务 → Claim（单事务：创建 `starting` 状态的 run，写入 `lease_expires_at`，推进 `next_run_at`）→ `ClaimedRunExecutor` 解析目标（钉住的 `host_id` / 拥有者最近活跃的在线 host / 新建托管沙箱）→ 创建或复用会话并投递提示词 → 启动阶段心跳续租 → 运行记录状态迁移 → 恢复通道回收租约过期的 run（[scheduled/README.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/omnigent/server/scheduled/README.md#L1-L130)、[entities/scheduled_task.py](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/omnigent/entities/scheduled_task.py)）。

**已确认。** 交互链路：客户端（CLI/Web/桌面/Slack/SDK）→ REST 创建会话 → Server 定位会话绑定的 host → 通过 `WS /v1/runner/tunnel` 下发 → runner 调用本地 harness CLI（如 `claude`、`codex`）→ 事件流经 SSE `GET /v1/sessions/{id}/stream` 返回；终端附着另有专用 WebSocket。

**已确认（beta）。** Factory 链路：`intake` 接收工单 → `ticket_store` 落库并产生事件 → `notifications` 发件箱投递到角色会话 → Lead 身份（`identity_store`）分诊，`role_launch`/`role_agents` 启动被指派角色的会话 → `signoffs` 处理人工签核 → `stall`/`board_scan` 周期性提醒。派发决策由路由会话中的 LLM 做出，而非确定性规则（[factory/runtime.py](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/omnigent/factory/runtime.py)）。

### 主要依赖

**已确认。** Python >= 3.12，包管理 `uv`；数据库 SQLite（本地）/ Postgres（部署）；Alembic 迁移；Web UI 构建需 Node 22+ 与 pnpm；原生 TUI harness 需 tmux 3.3+；Linux 沙箱依赖 bubblewrap，macOS 使用 seatbelt，Windows 无文件系统沙箱；各类 harness 自身的 CLI 与鉴权（Claude Code、Codex 等）；LLM 凭证（API key、订阅、网关或本地 Ollama）。可选：S3 制品存储、托管沙箱 provider、`hindsight` 记忆组件。

### 接口形态

**已确认。** REST `/v1/*`（提供 openapi.json）；SSE 会话事件流；WebSocket runner 隧道与终端附着；浏览器与 Factory 看板之间的更新 socket；CLI `omnigent`/`omni`；Python SDK `omnigent-client`；agent 工具 `sys_*`（含 `sys_timer_set`）；ACP 用于自定义 agent；Slack 应用；GitHub Actions。

**已确认。** 鉴权四档：`OMNIGENT_AUTH_ENABLED` 关闭 → 单用户 `header` 模式；开启 → `accounts` 或 `oidc`；反向代理场景可配 `header` 模式。托管沙箱要求 header/oidc 或单用户模式（[deploy/README.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/deploy/README.md#L536-L565)）。

**当前证据未发现。** Factory 的派发路由未列入公开 API 参考；第三方运行时不能作为对等执行节点直接讲 runner 协议接入，只能以 ACP/自定义 harness 形式被 runner 调用。

### 持久化方式

**已确认。** 单机默认 SQLite（`~/.omnigent/chat.db`，仅支持单实例）；部署默认 Postgres，文档另有 CockroachDB 与 MySQL 方言说明；多副本必须 Postgres。Schema 由 Alembic 迁移管理，迁移与版本发布强绑定（Cloudflare D1 环境下的迁移问题见 issue #14668）。制品（文件、附件）存本地文件系统，可选 S3。

**已确认。** 与调度相关的持久表：`scheduled_tasks`、`scheduled_task_runs`、`workflows`、`workflow_shares`、`session_journal_entries`、`session_journal_heads`、`inbox_items`；Factory beta 表：`project_tickets`、`project_ticket_counters`、`project_ticket_events`、`project_ticket_sessions`、`project_identities`（[db_models.py](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/omnigent/db/db_models.py)）。

**当前证据未发现。** 没有强制的向量数据库或独立的消息队列；记忆与回顾能力以可选 extra 形式提供。

### 通信方式

**已确认。** 客户端 ↔ Server：HTTP REST + SSE（会话流）+ WebSocket（终端附着、看板更新）。Server ↔ Runner：Runner 主动外拨建立 WebSocket 隧道 `WS /v1/runner/tunnel`，适用于 runner 位于 NAT 之后的情况。多副本 Server 之间：通过 Postgres 共享状态与路由键转发，不依赖额外消息中间件。

### 任务队列

**已确认。** 没有独立队列组件，`scheduled_task_runs` 表即队列。机制要点：轮询周期 `poll_seconds` 默认 15 秒；Claim 为单事务并带租约 `lease_expires_at`；心跳仅在启动阶段续租；恢复通道扫描过期租约并按 `max_retries`（≤5，仅启动阶段）重试；运行状态 scheduled/starting/running/succeeded/failed/skipped；`overlap_mode` 为 allow/skip/queue，queue 最多保留一次排队；停机期间错过的触发不重放；RRULE 最小间隔 10 分钟；任务之间无依赖、无优先级；事件触发器读取 `inbox_items`（[AUTOMATIONS.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/docs/AUTOMATIONS.md#L294-L307)、[Current limits](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/docs/AUTOMATIONS.md#L373-L382)）。

**已确认。** 关闭 `automations_v2` 时回退到进程内定时器：每进程一个调度器，无租约，多副本下可能重复触发，因此多副本部署必须开启 v2（[AUTOMATIONS.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/docs/AUTOMATIONS.md#L384-L409)）。

**当前证据未发现。** 工作对象级别的队列（按能力路由、优先级抢占、依赖解锁后自动派发）不存在；计划步骤的依赖解锁只会让服务端允许 agent 推进，不会主动派发。

### 部署形态

#### 工作机安装（Windows / macOS）

**已确认。** macOS：`curl -fsSL https://omnigent.ai/install.sh | sh`、`uv tool install --python 3.12 omnigent` 或 Homebrew tap；桌面应用 `.dmg`（Apple silicon 与 Intel），可从桌面应用 "Start Omnigent" 拉起本地 Server（需 `omni` CLI）；原生 TUI harness 依赖 tmux 3.3+，文件系统沙箱使用 seatbelt。卸载 `omnigent uninstall [--purge]`。

**已确认。** Windows：安装脚本是 POSIX-only，官方路径为 Python 3.12 + `uv tool install --python 3.12 omnigent`，或桌面应用 `.exe` 的 "Start locally"（需 `omni` CLI）。降级项（[README](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/README.md#L182-L207)）：无 tmux/PTY 原生包装，原生 TUI harness 不可用；无 bubblewrap/seatbelt 文件系统沙箱、无 L7 出口代理，仅 Job Object 级进程约束；不支持环境变量透传到 runner；桌面端不支持 SSH host 连接。官方建议需要这些能力时使用 WSL 或 Linux/macOS。

**已确认。** 两平台共同前置：Python 3.12+、uv、git；从源码构建 Web UI 需 Node 22+ 与 pnpm；各 harness 的 CLI 与凭证；LLM 网络可达（或本地 Ollama）。

**已确认。** Windows 相关 issue 样本：#19429（WinError 193 启动崩溃）、#18876（cp1252 编码下 lint 崩溃）、#19347（ProactorEventLoop 相关）。issue 搜索提及 Windows 的约 234 条。

#### 主体功能运行位置

**已确认。** 单机模式下 Server、host、runner、SQLite、journal、调度器全部运行在本机；LLM 推理在 provider 侧（API/订阅/网关）或本地 Ollama。只有 LLM 调用、可选的更新检查与使用数据上报、可选的托管沙箱构成网络出口。

**合理推导。** 不使用托管沙箱时，代码执行完全发生在本机，无云端执行副本。

#### 云端形态（如存在）

**已确认。** 三种可选云端形态：（1）自托管 Server：docker compose、Render、Railway、Fly.io、HF Spaces、Modal、Cloudflare、Databricks Apps，配合 Postgres，供多用户远程接入与多 host；（2）托管沙箱 provider：Automations 或会话可在全新托管沙箱中运行，要求 header/oidc 或单用户模式；（3）"Omnigent on Databricks (Beta)" 托管服务。omnigent.ai 仅提供安装脚本、桌面应用下载与文档，不是托管的调度 SaaS（[deploy/README.md](https://github.com/omnigent-ai/omnigent/blob/4f303d4fb6f49a74daedd68e7cc11f4a3f1b63e9/deploy/README.md#L120-L290)）。

**架构推导。** 对于 Local-first 要求，形态（1）可部署在自有机房或本机局域网内，仍满足数据不出域；形态（2）（3）会把会话内容与代码送到第三方，选型时需按数据边界单独评估。

## 未决项与证据边界

- **桌面应用源码**：仓库中仅发现桌面端相关测试与一个 vite 配置（`web/vite.browser-react-desktop.config.ts`），未发现桌面壳本体源码；桌面应用的安装包、自动更新与 "Start locally" 行为依据 omnigent.ai 文档，未实际运行验证。
- **运行时行为**：调度器 Claim/租约/恢复、runner 唤醒、会话恢复等机制依据源码与文档阅读，未做部署复现；多副本下的重复触发与恢复时效需实测。
- **Factory beta**：`factory` 功能开关默认 Off，版本号 0.30.0 高于当前 Release v0.27.0，其工单/身份/签核表与路由行为可能在正式发布前变化，beta 表明确标注数据可能丢失。
- **issue/PR 计数**：来自 GitHub 搜索 API 快照，open PR 中大量为 bot 自动化条目，不等同于社区贡献活跃度。
- **telemetry 与更新检查**：仅作为网络出口边界事实记录，未展开调研内容。

## 后续验证建议

1. 在 macOS 与 Windows 各做一次全新安装，分别验证：`omnigent start` 本地启动、一条最小 RRULE 定时任务按期触发、host 休眠后唤醒 runner 的实际延迟。
2. 用 `omnigent-client` 或 REST 创建会话与定时任务，验证跳过官方客户端的接入路径与鉴权配置。
3. 在 Docker Compose + Postgres 上以两个 Server 副本运行，关闭再开启 `automations_v2`，观察同一任务是否重复触发以及租约恢复时长。
4. 在 Windows 上实际运行 Claude Code 与 Codex harness，确认降级项（无 PTY 包装、无沙箱）对常用 harness 的具体影响。
5. 若考虑 Factory，先在隔离实例开启 `factory` 开关验证工单流转、Lead 分诊与人工签核，并确认升级时 beta 数据的处置方式。
