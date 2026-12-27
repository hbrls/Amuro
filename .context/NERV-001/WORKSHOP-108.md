# Dagu技术产品调研

> updated_by: Qoder - Qoder
> updated_at: 2026-12-28 15:45:00 CST
> evidence_window: 2026-12-28；稳定应用 Release `v2.32.1`（2026-12-27，提交 `1c645c496f8145054a082a5973b8b2c819302f73`）；`main` 快照 `484c5c5b23c2686356368dd8ec96505a4c53000b` 与同日在线文档用于架构交叉核验及演进判断，主干已进入 v3 开发，不视作稳定版 Release；同日补充核验官方 Web UI、MCP、Git Sync 文档

## 交付结论

### Dagu 是 Stateful DAG 调度器，但不是自治 Agent 工作分派中心

**已确认。** Dagu 持久拥有 DAG 定义、Run、Attempt、Step 依赖与状态、队列、调度槽位和执行结果；Scheduler 决定何时创建或放行 Run，Coordinator 按标签与健康状态把 Run 分派给 Worker。它满足本专项对 Stateful 调度的判定基准，而不是仅在 Task 到达后唤起一次 Agent 的执行宿主。[Core Concepts](https://docs.dagu.sh/getting-started/concepts)、[Architecture](https://docs.dagu.sh/overview/architecture)

**边界。** Agent DAG 中的 `tasks` 是一次 Agent Run 内由 YAML 声明的目标，LLM 通过 `set_task_status` 改变其状态；它们不是由中心调度器解释依赖、选择 Agent 并持续推进的跨 Run 工作记录。Dagu 可通过日程、Webhook、watched folder 等触发工作，但没有证据表明它会自主观察外部环境并生成 Issue／Plan。[Agent DAGs](https://docs.dagu.sh/writing-workflows/agent)

**选型影响。** 适合作为“声明式工作流与 Agent 步骤的持久执行和调度引擎”；若目标是 Issue／Plan 驱动、可认领、可转交的 Agent 工作中心，需要在其上补充工作对象与调度语义，不能把 Agent DAG 的名称直接视为该能力。

### 对本专项而言 DAG 是数据而非配置：Dagu 的「定义 → 多次 Run」模型与「一件事一张可变任务图」根本错位

**专项前提。** 本专项的目标场景中，每一件工作都是独特的一次性任务：用户接到任务后拆分为子任务，用一张 DAG 跟踪；下一件「类似」的任务在协作方、沟通节奏和拆分方式上都是另一个对象，尤其在涉及外部沟通协作时。因此 DAG 不是被反复实例化的模板，而是被跟踪的工作本身：它需要身份，会在执行中增删节点和修改依赖，有多个写者，并长期存活。

**已确认。** Dagu 的核心对象模型是「DAG 定义 → 多次 Run」：定义是 YAML 文件，身份即文件名，由 Scheduler 按日程反复实例化；Run 是消耗品，启动时把定义快照为 `dag.json`，之后按快照执行，修改 YAML 只影响后续 Run。Agent DAG 的 `tasks` 在 YAML 中预声明，运行中的模型只能用 `set_task_status` 改状态，不能新增任务；`dagu retry` 把对话清空、所有任务重置为 `open`。[Core Concepts](https://docs.dagu.sh/getting-started/concepts)、[Agent DAG Internals](https://docs.dagu.sh/writing-workflows/agent-internals)、[Web UI](https://docs.dagu.sh/overview/web-ui)

**判断。** 这是对象模型方向上的错位，而不是功能缺位：Dagu 把「定义」当配置、「实例」当数据；本专项的实例本身就是数据，且不存在可复用的定义。定义不可变、运行中不能改图、Run 历史按文件名聚合、Git Sync 等设计，都是「DAG 是配置」这一前提的一致延伸。

**选型影响。** 若要在 Dagu 上承载本专项的工作图，只有两条路：一是把 Dagu 降级为叶子步骤执行器，任务图的创建、变更和跟踪放在外部带事务的存储中，仅把 `harness.run`、shell、HTTP、Human Task 等步骤映射为 Run；二是不以 Dagu 作为工作中心。按本场景，几乎没有对象应映射为 Dagu 的 DAG。

### 写入只有一个执行者：所有入口经 Server 进程落盘，持久化是追加日志加文件

**已确认。** UI 保存、MCP `dagu_change`、REST `/api/v1` 调用同一套服务端写入逻辑：权限检查、Git Sync 写策略、YAML 校验，然后由 Server 进程写入 `DAGU_HOME/dags/`，再由 Server 重新扫描目录加载。浏览器不直接写盘。Server 以启动它的 OS 账户运行（macOS LaunchAgent 为登录用户，Windows 服务为 LocalSystem），对该账户有写权限的目录可写，权限边界等于 OS 账户边界。[Web UI](https://docs.dagu.sh/overview/web-ui)、[MCP](https://docs.dagu.sh/mcp/)

**已确认。** 新增或修改 DAG 不需要重启：UI 的 Save 直接写文件，MCP 创建后可立即执行，Scheduler 自动纳入新定义中的日程。CLI 可先用 `dagu validate` 或 `dagu dry-run` 校验，MCP `dagu_change` 自带 preview 校验。

**已确认。** Run 状态以追加方式写入 `status.jsonl`，每次状态变化追加一行，当前状态由全部记录折叠得到。这是单 Run 作用域的追加日志，提供崩溃安全和完整历史，但没有跨 Run 索引和事务；Queue、Scheduler 槽位等跨对象状态依赖各自独立的文件和文件锁。[Architecture](https://docs.dagu.sh/overview/architecture#where-data-lives)

### Git Sync 会引入第二写者，本专项保持关闭以维持 Dagu 单写

**已确认。** Git Sync 为可选功能，默认关闭；启用后把 `dags/` 及脚本、Wiki、日历、Skills 接到 Git 分支，Pull 拉取、Publish 提交并推送，本地与仓库同时修改的文件标为 Conflict。`push_enabled: false` 时 Server 拒绝来自 UI 和 API 的 DAG、日历、Skills 修改，只通过 Pull 更新。[Git Sync](https://docs.dagu.sh/server-admin/git-sync)

**判断。** 该功能的前提是「DAG 是可 review、可复用的配置」。启用后 `dags/` 出现两个写者；冲突只能整文件二选一；Pull 进来的定义对下一个 Run 立即生效；能推送该分支的人等于拥有服务器 shell。官方也将其列为「Treat the repository as code that runs on the server」。

**选型决策。** 本专项关闭 Git Sync，Dagu 是其数据目录的唯一写者。该决策独立于上一节的模型错位：即使不使用 Git，Dagu 自身的「定义 → Run」模型仍与本专项不符。

### 核心对象是 DAG／Run／Attempt／Step，Agent Task 与 A2A Task 不是另一套中心任务模型

**已确认。** DAG 是 YAML 工作流，Run 是一次执行，Attempt 是同一次 Run 下的一轮尝试，Step 是执行单元；Run 有独立 ID、状态、日志和输出，`depends` 定义 Step 间 DAG 关系，Sub-DAG 形成父子 Run。运行状态包括 `queued`、`running`、`waiting`、`succeeded`、`partially_succeeded`、`failed`、`aborted`、`rejected` 等。[Core Concepts](https://docs.dagu.sh/getting-started/concepts)

**已确认。** A2A 的一条 Message 启动一个 Run，“Task 就是这个 Run”；`contextId` 仅把消息分组，每条消息仍创建独立 Run。Agent DAG 的 Task 则是 Run 内目标，只有 `open`、`completed`、`skipped`、`failed`，不支持 `depends`，其状态由模型决定。[A2A Messages and Tasks](https://docs.dagu.sh/ai/a2a/tasks)、[Agent DAGs](https://docs.dagu.sh/writing-workflows/agent)

**已确认。** Workspace 是 Workflow、Run、Wiki、Secret、配置与访问权限的分组，所有 Workspace 共享 Scheduler、Worker、Queue 和存储，不构成执行隔离或独立调度域；官方文档还声明 v3.0 将以 Namespace 替代 Workspace。[Workspaces](https://docs.dagu.sh/web-ui/workspaces)

**当前证据未发现。** 官方核心对象文档未定义独立的 Project、Issue 或 Plan 对象，也未定义跨 Run 的 Issue 依赖、认领和阻塞关系。这里的“未发现”仅限本次官方产品模型与架构资料，不是对全仓库不存在相关词语的断言。

### 调度状态可跨进程重启恢复，但执行故障采用重跑而非无损续算

**已确认。** 每次状态变化追加到 Run 的 `status.jsonl`，运行定义、输出、队列、Scheduler 状态和锁均保存在 `DAGU_HOME` 下的文件中。Scheduler 重启后可依据持久状态继续日程、catch-up、队列消费和 DAG 级自动重试；备份恢复要求保持相同绝对路径，否则 catch-up 可能重复执行槽位。[Architecture](https://docs.dagu.sh/overview/architecture)、[Backup and Restore](https://docs.dagu.sh/server-admin/backup-restore)

**已确认。** 本地 Run 由独立 `dagu start` 进程执行，Scheduler 停止时，若服务管理器不连带终止，Run 可继续；若 Run 进程死亡，心跳过期后会被标记为 `failed`，不会从最后一条状态自动续跑。DAG 级 `retry_policy` 由 Scheduler 扫描并启动同一 Run ID 下的新 Attempt，但所有 Step 从头执行，因此副作用必须具备幂等性。[Scheduling](https://docs.dagu.sh/writing-workflows/scheduling)、[Automatic Retries](https://docs.dagu.sh/writing-workflows/durable-execution)、[Scheduler HA](https://docs.dagu.sh/server-admin/deployment/high-availability)

**选型影响。** Dagu 的“durable”是持久状态、故障检测和可重试，而不是步骤内检查点或 Agent 会话的无损迁移。长步骤、外部写操作和 coding-agent 会话都需要按“可能重跑”设计。

### Coordinator 分派的是 Run，Worker 断线后不会自动转交原执行上下文

**已确认。** Worker 通过出站 gRPC 主动轮询 Coordinator，按 `worker_selector` 标签、健康状态和容量领取 Run；DAG 定义随任务下发，Worker 回传状态、日志、产物和 DAG 状态，中心保存这些记录。Worker 不需要中心 DAG／数据目录，也不需要入站端口。[Distributed Execution](https://docs.dagu.sh/server-admin/distributed/)

**已确认。** Worker 每秒心跳；Run 五分钟没有报告即因租约到期而失败。Coordinator 不可达时，Worker 上的 Run 最多继续五分钟，随后取消；其他 Coordinator 副本不会接管该 Run。要再次执行，需由 DAG 级重试创建新 Attempt，而非把原进程或 Agent 会话转交另一 Worker。[Worker Health and Settings](https://docs.dagu.sh/server-admin/distributed/workers/)

**已确认。** Human Task 使 Run 进入 `waiting` 并结束执行进程、释放 Worker 槽位；人工完成后，同一 Run 重新入队，另一台匹配 Worker 可以继续后续 Step。这里恢复的是持久 DAG 状态，不是原 Agent 的内存会话。[Human Tasks](https://docs.dagu.sh/writing-workflows/human-tasks)

### Windows 与 macOS 均可承载完整中心与 Worker，隔离和服务化能力存在差异

**已确认。** 官方提供 Windows 图形安装器和 PowerShell 安装脚本，提供 macOS／Linux 安装脚本，并支持 Homebrew、npm、手动二进制与源码构建；`start-all`、独立 Server／Scheduler／Coordinator／Worker 使用同一二进制。Windows 可注册以 LocalSystem 运行的 Windows Service，macOS 官方方案是用户 LaunchAgent，桌面应用处于 Beta。[Installation](https://docs.dagu.sh/getting-started/installation/)、[Windows Service](https://docs.dagu.sh/server-admin/deployment/windows)、[macOS Service](https://docs.dagu.sh/server-admin/deployment/macos)

**选型缺陷。** 核心调度与执行在两平台均存在，不构成平台缺失；但 Sandbox 仅支持 Linux 或 Apple silicon macOS，不支持 Windows，Windows 上需要改用主机进程或容器隔离。macOS 没有官方 LaunchDaemon 指南，Windows 图形服务安装器仅 x64，桌面 Beta 也不能替代对服务模式的验证。[Architecture](https://docs.dagu.sh/overview/architecture#step-isolation)

### 核心流程可完全本地运行，Dagu Cloud 是可选的混合控制面

**已确认。** 单机最小形态为 `dagu start-all` 加本地文件，核心 DAG、队列、Run、日志和 Secret 均在工作机或自托管服务器；官方明确说明 Dagu Cloud 不可达时 Workflow 照常运行。因此核心能力不依赖云端，Local 优先适配成立。[Architecture](https://docs.dagu.sh/overview/architecture)

**边界。** 连接 Dagu Console 后会出现许可证签到；显式启用后，云端还承担跨服务器 Console、Public Webhook Relay、Remote MCP Relay 和 Workload Identity 等职责。这些功能形成各自的数据与可用性边界，不能因为核心可离线就把云端组件忽略。[Architecture](https://docs.dagu.sh/overview/architecture#connections-to-dagu-cloud)

### 最小部署没有外部数据库或消息代理，HA 与 AI 能力引入按需依赖

**已确认。** 核心硬依赖只有 Dagu 二进制、文件系统以及被执行命令本身；不需要外部 DBMS 或消息代理。容器、Kubernetes、SSH、数据库等只在使用相应 Step 时成为依赖。[Architecture](https://docs.dagu.sh/overview/architecture)

**已确认。** Scheduler HA 需要共享 `DAGU_HOME`、NFSv3／NFSv4.x（`hard,actimeo=0`）或 RWX 卷、相同路径与版本、相同 UID／GID、时钟同步和进程监督；只有一个 Scheduler 持有目录锁并消费队列。该高可用方案不覆盖 Coordinator 对既有分布式 Run 的接管。[Scheduler HA](https://docs.dagu.sh/server-admin/deployment/high-availability)、[Worker Health](https://docs.dagu.sh/server-admin/distributed/workers/#coordinator-outages)

**边界。** Agent DAG 需要模型提供方或本地模型，`harness.run` 需要执行主机上存在对应 coding-agent CLI；这些是 AI 增值能力依赖，不是 DAG 调度核心的数据库式硬依赖。

### 可通过公开接口接入，但外部 Issue／Plan 需要显式映射为 DAG 与 Run

**已确认。** 系统边界提供 CLI、REST `/api/v1`、MCP `/mcp`、A2A、Webhook 和 Go 嵌入接口；UI、MCP 客户端或外部系统均可读取定义、创建／控制 Run 和获取结果，不必模拟桌面客户端。[Architecture](https://docs.dagu.sh/overview/architecture)、[MCP](https://docs.dagu.sh/mcp/)、[Go API](https://docs.dagu.sh/embedding/go-api)

**合理推导。** 若外部系统已拥有 Issue／Plan，适配层应保留其权威对象与关系，仅把叶子执行步骤映射为 Run ID、参数、Workspace／Namespace 和输出，并保存外部节点 ID 与 Run ID 的对应；按本专项「一件事一张可变任务图」的前提，任务图本身不应映射为 DAG 定义（见交付结论第二节）。若要求 Dagu 直接持久拥有 Issue 依赖与 Agent 认领语义，则不是简单 API 对接，而是新增调度对象与状态机。直接实现 Coordinator 的内部 gRPC Worker 协议还需处理证书、轮询、心跳、租约、状态和日志流，改造范围明显大于使用公开 Run 接口。

### 核心调度未见闭源核心，但团队治理和嵌入方式有明确许可边界

**已确认。** 核心引擎公开并采用 `GPL-3.0-or-later`，Community 可运行任意数量 Server／Worker；SSO、细粒度 RBAC、审计和 Incident Routing 需要商业许可，Remote MCP 属于付费 Cloud 能力。Community 用户全部为 Admin，因此“核心可私有部署”不等于“组织治理无成本”。[LICENSING.md](https://github.com/dagucloud/dagu/blob/v2.32.1/LICENSING.md)、[Plans and Licenses](https://docs.dagu.sh/overview/self-host-license)

**改造影响。** 独立进程／REST 接入不会把 GPL 扩展到外部 Workflow 或程序；导入 Experimental Go API 形成组合作品，分发时整体适用 GPL。托管 Console 的源码开放状态未决，不能将核心仓库的许可证外推到整个云端控制面。

## 调研目标

- 判断 Dagu 是否持久拥有工作对象、依赖、状态与执行归属。
- 梳理 DAG、Run、Agent Task 与 A2A Task 的生命周期和分派方式。
- 核验 Windows 与 macOS 工作机部署、接入及平台差异。
- 明确本地、云端与混合形态及 Local 优先适配程度。
- 识别最小依赖、故障恢复、架构范式与私有化改造边界。

## 产品调研

### 产品定位与目标用户

**一句话定位。** Dagu 是面向运维和内部自动化的 Local-first、声明式 DAG 工作流引擎：用单二进制和 YAML 为既有脚本、容器、远程命令及 Agent 工具补上依赖、计划、队列、重试、人工介入、日志和历史，而不要求业务代码导入编排框架。[v2.32.1 README](https://github.com/dagucloud/dagu/blob/v2.32.1/README.md)

目标用户是已有可用脚本／Runbook、但不希望把编排平台本身变成主要工作的团队。典型场景包括数据运维、基础设施自动化、遗留计划任务、内部自助流程和边缘作业；AI coding agent、LLM、MCP／A2A／ACP 是已发布能力扩展，不改变其 DAG 执行核心。

正式入口为[官网](https://dagu.sh/)、[官方文档](https://docs.dagu.sh/)与[源码仓库](https://github.com/dagucloud/dagu)。Dagu Desktop 是本机后台服务的桌面外壳，当前 Beta；Dagu Cloud／Console 是可选托管控制面，三者不能混为同一运行形态。

### 核心流程

1. 用户在 YAML 中声明 Step、命令／Action、`depends`、参数与可选日程，业务实现仍保留在原脚本或工具中。
2. 用 `dagu start <workflow.yaml>` 做一次前台运行，或用 `dagu start-all --dags .` 启动 UI、Scheduler 与 Coordinator。
3. 通过 UI、CLI、REST、MCP、日程、Webhook 或 watched folder 创建 Run；Queue 决定放行时间，本地进程或 Worker 执行。
4. 用户在 UI 查看 DAG、Step 状态、日志、输出与历史；失败时修复后 Retry，等待时提交审批或人工输入。
5. 需要跨机执行时添加 Worker 并用标签路由；需要团队治理或集中控制时再启用相应许可与 Cloud 功能。

证据：[Quickstart](https://docs.dagu.sh/getting-started/quickstart)、[Core Concepts](https://docs.dagu.sh/getting-started/concepts)。

### 功能地图与边界

| 功能域 | 已发布能力 | 边界 |
| --- | --- | --- |
| DAG 编排 | YAML、依赖与并行、Sub-DAG、参数、输出、Artifacts、增量构建、测试 | 工作流结构是配置，业务逻辑在外部程序 |
| 调度与可靠性 | Cron／单次日程、catch-up、overlap、Queue、超时、Step／DAG Retry、Backfill | 恢复以新 Attempt 重跑为主，不是步骤内 checkpoint |
| 执行集成 | Shell、容器、Kubernetes、SSH／SFTP、HTTP、SQL、Git、文件与数据处理、可复用 Actions | 各执行器的环境和凭据由部署者提供 |
| 人工协作 | Human Task、Approval、Hold、Chat、运行中修复与重试 | 人工等待恢复仍依赖 Scheduler 与 Queue |
| Agent 接入 | Agent DAG、coding-agent CLI、LLM、MCP、A2A、ACP、Skills | Agent Task 是 Run 内目标，不是通用 Issue／Plan 调度对象 |
| 编辑与写入 | Web UI 画布与 YAML 编辑器、MCP、REST、Git Sync 共用服务端写入与校验 | 定义即文件，运行中不可改图；Git Sync 引入第二写者 |
| 治理 | 用户、API Key、Service Account；SSO、RBAC、审计和 Incident Routing 属商业许可功能 | Community 所有用户均为 Admin，团队最小权限治理存在许可边界 |
| 隔离 | 主机进程、Docker／Podman；Sandbox Beta | Sandbox 不支持 Windows、Intel Mac 或 Dagu 自身在容器中的形态 |
| 云端控制 | 可选 Console、Public Webhook、Remote MCP、Workload Identity | 核心 Workflow 不依赖 Cloud；具体联网功能分别判断 |

实验性边界：Dagu Desktop 与 Sandbox 为 Beta，Workload Identity 为 Beta，Embedded Go API 为 Experimental；不能把这些能力的稳定性与核心 DAG 调度等同。[Desktop](https://docs.dagu.sh/getting-started/installation/desktop)、[Sandbox](https://docs.dagu.sh/writing-workflows/sandbox/)、[Workload Identity](https://docs.dagu.sh/features/identity/)、[Go API](https://docs.dagu.sh/embedding/go-api)

### 维护状态与版本演进

**已确认。** 最新稳定应用 Release 为 [v2.32.1](https://github.com/dagucloud/dagu/releases/tag/v2.32.1)，发布于 2026-12-27，主要修复问题并改善 Desktop 更新进度与无效重试配置警告。Helm Chart 使用独立 tag，不能与应用版本混用。

近期方向性变化集中在三条线：

- [v2.32.0](https://github.com/dagucloud/dagu/releases/tag/v2.32.0)（2026-12-26）引入 Sandbox 与 Workload Identity Beta，并增强 Agent 对话、运行中人工干预和 Backfill。
- [v2.31.0](https://github.com/dagucloud/dagu/releases/tag/v2.31.0)（2026-12-20）强化 ACP 会话、Agent CLI、MCP 诊断与嵌套 Run 重试、A2A 上下文和 Service Account。
- [v2.30.1](https://github.com/dagucloud/dagu/releases/tag/v2.30.1)（2026-12-16）及 [v2.29.3](https://github.com/dagucloud/dagu/releases/tag/v2.29.3)（2026-12-15）继续完善 Agent 接入、Skills 和 Desktop。

**判断。** 连续发布与主干提交表明项目活跃维护且快速演进。官方支持政策以最新稳定系列和 `main` 为主，旧版本不保证持续修复；生产接入应固定应用 tag，不宜追随主干。[Support Policy](https://docs.dagu.sh/server-admin/support-policy)

**版本风险。** `main` 在调研日已转入 Go module `/v3`，而 `release/v2.x` 保留 `/v2`；在线 Workspace 文档同时说明 v3.0 将迁移为 Namespace。v3 正式 Release 时间与最终迁移承诺均为未决，本报告不将主干开发状态包装成稳定版事实。[主干 v3 提交](https://github.com/dagucloud/dagu/commit/acad071a0c01000b9e7e0b54a39e9b9adbf5cbf9)、[Workspaces](https://docs.dagu.sh/web-ui/workspaces#namespaces-in-v3-0)

### 生态与反馈

与接入和改造直接相关的生态入口包括[内置与可复用 Actions](https://docs.dagu.sh/dagu-actions/)、[REST](https://docs.dagu.sh/web-ui/api)、[MCP](https://docs.dagu.sh/mcp/)、[A2A](https://docs.dagu.sh/ai/a2a/)、[ACP](https://docs.dagu.sh/step-types/harness/acp)与[Agent Skills](https://docs.dagu.sh/features/skills/)。OpenAPI、JSON Schema 和 Examples 采用 MIT，便于生成客户端与集成；核心引擎许可证不同，见部署改造边界。

本次未对 Issue／Discussion 做社区口碑抽样，因此不对实际故障率、采用率或用户满意度下结论；维护判断只来自 Release、提交与官方支持政策的时间窗口。

### 开源与商业许可边界

**已确认。** 核心仓库采用 `GPL-3.0-or-later`，`api/v1/api.yaml`、`schemas/` 和 `examples/` 采用 MIT。以独立进程运行 Dagu CLI／Server，不会把 GPL 扩展到 Workflow 或其启动的程序；Go 程序导入 Experimental Embedded Go API 会形成组合作品，分发时整体适用 GPL。[v2.32.1 LICENSING.md](https://github.com/dagucloud/dagu/blob/v2.32.1/LICENSING.md)

**已确认。** Community 可在任意数量 Server 与 Worker 上运行核心 Workflow、UI 和通知；SSO、RBAC、审计日志与 Incident Routing 由 Team／Pro 许可开启，Remote MCP 也属于付费 Cloud 能力。当前资料未显示核心调度引擎被拆成不可见闭源模块，但治理和云端功能存在明确的商业许可与签到／离线许可边界。[Plans and Licenses](https://docs.dagu.sh/overview/self-host-license)

**选型影响。** 私有化使用核心调度没有闭源核心缺陷；需要细粒度组织权限时，不能把 Community 的全 Admin 模型误判为已满足治理要求。独立进程／REST 集成与 Go 嵌入的许可证后果不同，应在接入方式确定前评审。

## 技术架构调研

### 系统全貌与运行形态

**已确认。** Dagu 是单一 Go 二进制承载多角色的自托管系统，角色可同进程也可拆分；持久状态默认在本地文件，不要求外部数据库或消息中间件。[Architecture](https://docs.dagu.sh/overview/architecture)

| 组件 | 职责 | 状态与边界 |
| --- | --- | --- |
| Server | Web UI、REST `/api/v1`、MCP `/mcp` | 读取文件状态；通过本地控制 Socket 查询或停止活动 Run |
| Scheduler | Cron、单次日程、catch-up、队列放行、僵尸 Run 检测、DAG 自动重试 | 调度权威；HA 时仅目录锁持有者为 Active |
| Run 进程 | `dagu start` 执行一个 DAG，解析依赖、运行 Step、重试和生命周期处理器 | 每次状态变化写文件；写心跳并监听本地控制 Socket |
| Coordinator | Worker 的 gRPC 端点，保存 Dispatch 的 pending／claimed 状态及 Worker 回报 | 中心执行归属与分布式租约边界 |
| Worker | 出站轮询、在所在主机执行 Run、回传状态／日志／产物 | 不挂载中心数据目录；保存本人执行文件，非中心权威 |
| 文件存储 | DAG、Run／Attempt／Step 状态、Queue、Scheduler、用户、Secret、日志和产物 | `DAGU_HOME` 或平台对应配置／数据目录 |

三种官方执行拓扑是：单机 `start-all`；外部平台创建一次性 Worker、通过共享卷交换状态；常驻 Worker 通过 Coordinator 分布式执行。三者均为自托管形态。[Deployment Models](https://docs.dagu.sh/overview/deployment-models)

### 工作对象、关系与生命周期

| 对象 | 持久化与归属 | 关系及推进方式 |
| --- | --- | --- |
| DAG／Workflow | YAML 文件，Server 加载并校验 | 包含 Step、日程、Queue、重试和 Worker 选择策略 |
| Step | Run 定义快照及状态记录的一部分 | `depends` 成功完成后解锁；失败默认使依赖者 `aborted`，`continue_on` 与前置条件改变后续路径 |
| Run | 独立 Run ID、触发来源、状态、日志、输出 | 由 CLI、UI／REST、MCP、日程、Webhook、watched folder 或父 Run 创建 |
| Attempt | 同一 Run ID 下的一轮执行 | Step 重试留在当前 Attempt；DAG 重试创建新 Attempt并重跑所有 Step |
| Sub-DAG Run | 独立子 Run ID、状态与日志 | 由父 Step 调用，父子分别应用执行位置规则 |
| Workspace | 文件配置、标签和权限分组 | 共享调度与执行资源；v3.0 计划迁移为 Namespace |
| Agent Task | Agent Run 内的目标和状态 | 由 LLM 决策推进，不使用 `depends`，不是中心 Scheduler 的通用 Task |
| A2A Task | 对一次 Run 的协议映射 | Message 创建 Run；读取、流式订阅和取消均映射到该 Run |

Run 的等待状态不仅来自 Queue，也来自 Human Task、Approval、Chat 或人工 Hold。人工输入和 Prompt 随 Run 保存，完成后经 Queue 恢复；已完成输入不会因恢复而丢失。[Human Tasks](https://docs.dagu.sh/writing-workflows/human-tasks)

### 主要组件与核心链路

#### 日程触发的本地 Run

1. Scheduler 每分钟评估日程槽位，结合暂停、挂起、`skip_if_successful`、catch-up 和 overlap 策略决定是否创建 Run。
2. Run 直接进入本地执行或进入持久 Queue；Scheduler 根据全局／局部 Queue 容量按先进先出放行。
3. 独立 `dagu start` 进程加载 Run 的 DAG 快照，按 `depends` 并行或顺序执行 Step。
4. 状态追加到 `status.jsonl`，日志与输出写文件，Server 通过心跳和控制 Socket 提供实时查看与停止。
5. 进程死亡后由 Scheduler 标记失败；若配置顶层 `retry_policy`，Scheduler 在重试窗口内创建新 Attempt。

证据：[Scheduling](https://docs.dagu.sh/writing-workflows/scheduling)、[Queues](https://docs.dagu.sh/server-admin/queues)、[Automatic Retries](https://docs.dagu.sh/writing-workflows/durable-execution)。

#### Coordinator／Worker 分布式 Run

1. Scheduler 或 API 将 Run 交给 Coordinator，Queue 仍计算本地与分布式运行占用。
2. Worker 出站轮询；Coordinator 选择标签匹配且健康的 Worker，下发包含 DAG 定义与声明文件依赖的任务。
3. Worker 确认 claim，执行并持续回传心跳、状态、日志和产物，中心记录 Worker 与 Run 的执行关系。
4. 无匹配 Worker 时，入队或日程 Run 可持续等待；Worker 失联或 Coordinator 中断超过五分钟后 Run 失败，不自动漂移。
5. 若需重试，Scheduler 创建新 Attempt；原步骤可能再次产生副作用。

证据：[Distributed Execution](https://docs.dagu.sh/server-admin/distributed/)、[Worker Health](https://docs.dagu.sh/server-admin/distributed/workers/)。

#### Agent／Human-in-the-loop Run

1. Agent DAG 启动后，Dagu 把 YAML 中声明的 Task、可用 Action、历史报告发给模型。
2. 模型选择 Action 或修改 Task 状态；Dagu 执行对应 Step／子 Run 并把结果反馈给模型，直到所有 Task 不再是 `open` 或达到限制。
3. Human Task 或 `ask_user` 使 Run 进入 `waiting`，进程退出，输入和对话保存在 Run 中。
4. 人工完成后 Scheduler 重新入队并恢复；Agent 对话与 Task 状态可延续，但 `dagu retry` 会从空对话和全 `open` Task 重新开始。

证据：[Agent DAG Internals](https://docs.dagu.sh/writing-workflows/agent-internals)、[Human Tasks](https://docs.dagu.sh/writing-workflows/human-tasks)。

### 主要依赖

| 场景 | 必要依赖 | 架构影响 |
| --- | --- | --- |
| 单机核心调度 | Dagu 二进制、可写本地目录、被执行命令运行时 | 无外部 DBMS／Broker，适合单 PC 或边缘主机 |
| 分布式执行 | 网络可达的 Coordinator gRPC 端口、Worker 二进制；跨主机推荐 mTLS | Worker 仅出站连接，中心保存权威状态 |
| Scheduler HA | NFS／RWX、同路径与身份、NTP、进程监督、Queue 开启 | 文件锁成为核心一致性依赖，不能随意换成普通对象存储 |
| 容器／Kubernetes Step | Docker／Podman 或 Kubernetes 环境 | 仅相关 Step 需要 |
| Sandbox | Linux gVisor 或 Apple silicon macOS Virtualization Framework | Windows 不支持；不是核心调度依赖 |
| Agent／LLM | 模型端点与凭据，或本地模型；coding-agent CLI | AI 步骤可离线程度取决于所选模型和工具，不改变 DAG 核心本地性 |

### 接口形态

- **CLI**：编写、校验、启动、入队、重试、停止、状态与历史、Worker 和人工任务操作；既可直接操作本地文件，也可通过远程上下文连接 Server。
- **REST／OpenAPI**：`/api/v1` 覆盖 DAG、Run、Queue、Worker、用户与人工任务等系统边界，适合外部控制面集成。[REST API](https://docs.dagu.sh/web-ui/api)
- **MCP**：`/mcp` 暴露 `dagu_read`（读 DAG、Run、日志、Wiki）、`dagu_change`（创建、编辑、重命名、删除 DAG，先 preview 校验再写入）、`dagu_execute`（start、retry、stop、审批等待步骤）、`dagu_watch`、`dagu_sync`；与 UI 走同一 API 和权限检查。`dagu_change` 需 `developer` 角色，而 DAG 步骤在主机执行命令，官方提示仅在与 shell 等价信任的场景授予。[MCP](https://docs.dagu.sh/mcp/)
- **A2A**：把发布的 Workflow 暴露为 Agent，把 Message 映射成 Run，支持轮询、SSE 和取消；不是独立任务数据库。[A2A Tasks](https://docs.dagu.sh/ai/a2a/tasks)
- **gRPC**：Coordinator 与 Worker 之间的执行分派、心跳、状态和日志流协议，属于执行层接入而非通用工作对象 API。
- **Go API**：可在 Go 程序中嵌入引擎；引入的是同一 DAG／Run 模型。[Go API](https://docs.dagu.sh/embedding/go-api)
- **Webhook／Watched folder**：把外部事件或文件到达转换为 Run，属于触发器而非工作认领接口。

当前官方资料未提供稳定的 Python／JavaScript 客户端 SDK；npm 包只是平台二进制分发方式，通用远程集成边界是 REST／OpenAPI，Go Embedded API 仍为 Experimental。[npm Installation](https://docs.dagu.sh/getting-started/installation/npm)、[Go API](https://docs.dagu.sh/embedding/go-api)

认证与权限覆盖内建用户／RBAC、API Key、Service Account、OIDC、代理认证及 Workspace 级访问；Worker 邀请可签发独立证书并使用双向 TLS。执行权限和读取权限分别作用于 Workflow／Workspace，A2A Task 还归属调用方 Service Account 或 Key。[Authentication](https://docs.dagu.sh/server-admin/authentication/)、[Distributed Transport Security](https://docs.dagu.sh/server-admin/distributed/transport-security)

### 持久化方式

**已确认。** 默认没有数据库类型、最低版本或专属数据库扩展依赖。DAG 是 YAML；Run 的每次 Attempt 保存 `status.jsonl`、执行时的 `dag.json` 与 `outputs.json`，Step stdout／stderr 是独立日志文件；Queue、Scheduler、用户、Secret、索引和锁也在数据目录中。[Architecture](https://docs.dagu.sh/overview/architecture#where-data-lives)

**追加语义与边界。** `status.jsonl` 为追加写日志，每次状态变化追加一行记录，当前状态由全部记录折叠得到；进程中断最多丢失最后一行，不会损坏整个文件。它是单 Run 作用域的，不提供跨 Run 查询索引；Queue、Scheduler 槽位等跨对象状态各自依赖独立文件与文件锁，没有数据库式事务。

**状态所有权。** Server／Scheduler／Coordinator 共享中心数据目录；普通分布式 Worker 不拥有中心历史。临时 Worker 拓扑则通过共享卷让 Server 读取其状态。备份应停止 Dagu 或做原子卷快照，排除进程心跳、服务注册、Scheduler 锁和缓存等运行时目录；加密密钥必须一同保管。[Backup and Restore](https://docs.dagu.sh/server-admin/backup-restore)

**保留边界。** 持久化不等于永久归档：Run 有历史保留策略，过期状态、日志、输出和产物会被清理。进行中状态与故障恢复仍以文件为准，但外部工作系统不应把 Dagu Run History 当作无期限 Issue 档案。[Operations](https://docs.dagu.sh/server-admin/operations#delete-old-runs)

### 通信方式

- UI／CLI／外部客户端到 Server 以 HTTP REST、MCP、SSE 等同步请求和事件流为主。
- 本地活动 Run 通过心跳文件和本机控制 Socket 与 Server 协作，已完成 Run 直接读取文件。
- Scheduler 与 Queue／Run 主要通过共享文件状态及子进程协作，不经过第三方消息中间件。
- Worker 到 Coordinator 是出站 gRPC 轮询、心跳、状态报告和日志流；Coordinator 不反向连接 Worker。
- Human Task 等待期间不保持执行进程或 Worker 长连接，恢复重新经过 Queue。
- 可选 Dagu Cloud 连接均由自托管 Server 向外发起；Remote MCP 与 Public Webhook 使用到 Cloud Relay 的 WebSocket，其他受启用功能使用 HTTPS。[Architecture](https://docs.dagu.sh/overview/architecture#connections-to-dagu-cloud)

### 任务队列

**形态。** Queue 是文件持久化的中心 Run 队列，不是外部 Broker。全局 Queue 由 Server 配置并限制多个 DAG 的总并发；未配置全局 Queue 的 DAG 有本地 Queue。Scheduler 在状态变化、Run 结束或周期检查时计算空闲槽，按 oldest first 放行；Backfill 排在其他等待 Run 之后。[Queues](https://docs.dagu.sh/server-admin/queues)

**调度决策。** Queue 同时计算本地运行、分布式运行和正在启动的 Run。阻塞原因显式包括并发达到上限、无匹配／可用 Worker、Dispatch 暂不可用、DAG 快照缺失和启动未被观察等。官方核心 Queue 文档未给出通用优先级字段，当前可确认的是 FIFO、并发限制、Worker 标签与容量约束。

**防重与恢复。** Scheduler HA 通过共享目录锁保证只有一个 Active Scheduler 消费 Queue；日程槽位有持久去重。分布式侧由 Coordinator 保存 pending／claimed 并等待 Worker claim 确认，Worker 租约过期后先把 Run 标失败，重试不会与原 Run 并行。更底层的文件原子写、 fencing token 或数据库式事务语义未在本次官方架构资料中说明，不能扩张为已验证的任意多写者一致性保证。

**故障边界。** Queue 关闭后 `enqueue` 失败且 catch-up 不运行。Scheduler 故障可由 Standby 接管日程与 Queue，但 Coordinator 故障没有等价的既有 Run 接管；运行失败后的再次执行由 DAG 级 Retry 驱动。[Scheduler HA](https://docs.dagu.sh/server-admin/deployment/high-availability)

### 部署形态

#### 工作机安装（Windows / macOS）

| 项目 | Windows | macOS |
| --- | --- | --- |
| 原生安装 | x64 图形安装器、PowerShell／CMD、Scoop、npm、Release 归档；归档另有 arm64／386 | Homebrew、脚本安装器、npm、arm64／amd64 Release 归档 |
| 完整中心入口 | `dagu.exe start-all`，也可拆分 Server／Scheduler／Coordinator | `dagu start-all`，角色与 Windows 相同 |
| Worker 入口 | `dagu.exe worker`，实际命令在 Windows Worker 主机执行 | `dagu worker`，实际命令在 macOS Worker 主机执行 |
| 官方后台服务 | x64 图形安装器可注册 Windows Service，WinSW 随安装提供，开机启动 | 脚本注册 `local.dagu.server` LaunchAgent，或 `brew services`；用户登录后运行 |
| 服务账户与数据 | Windows Service 以 **LocalSystem、session 0** 运行，数据在 `C:\ProgramData\Dagu` | LaunchAgent 以该用户运行，脚本服务数据在 `~/.dagu`；普通归档默认配置在 `~/.config/dagu`，数据在 `~/Library/Application Support/dagu` |
| Desktop Beta | x64／arm64，按用户安装，依赖 Edge WebView2，Task Scheduler 从 logon 到 logout | macOS 13+，universal DMG 覆盖 Apple silicon／Intel，login item 从登录到注销 |
| 升级 | 手工／脚本安装可 `dagu upgrade`，Scoop／npm 用各自包管理器，Desktop 自动验签更新 | 手工／脚本安装可 `dagu upgrade`，Homebrew／npm 用各自包管理器，Desktop 自动验签更新 |
| 卸载 | Settings > Apps、安装器卸载程序或脚本 `-Uninstall`；删除程序与服务，默认保留 Workflow 和历史，`-PurgeData` 才清服务数据 | 脚本 `--uninstall`、`brew services stop` 后 `brew uninstall` 或包管理器卸载；默认保留数据，`--purge-data` 仅清服务目录，普通用户目录需另删 |

证据：[Install on Windows](https://docs.dagu.sh/getting-started/installation/windows)、[Windows Service](https://docs.dagu.sh/server-admin/deployment/windows)、[Install on macOS](https://docs.dagu.sh/getting-started/installation/macos)、[macOS Service](https://docs.dagu.sh/server-admin/deployment/macos)、[Uninstall](https://docs.dagu.sh/getting-started/installation/uninstall)、[Desktop Beta](https://docs.dagu.sh/getting-started/installation/desktop)。

**共同依赖与权限。** 运行核心不需要 Go、Node 或外部数据库；源码构建才需要 Go、Node／pnpm 等工具链。Step 默认继承 Dagu／Worker 的 OS 账户权限。Windows LocalSystem 服务看不到单用户工具、PATH 和交互桌面；macOS LaunchAgent 继承安装时 PATH，后装工具可能需要修复安装或使用绝对路径。需要桌面交互的 Computer Step 不能直接当作 Windows session 0 服务能力。

**网络。** 本机 UI 默认使用 loopback `8080`；远程 UI／REST／MCP 仅在显式开放时需要入站，并应配置认证和 HTTPS。跨主机 Worker 只需出站访问 Coordinator `TCP 50055`，Worker 的 `8092` 是可选健康探针而非任务通道。可选 Cloud、升级检查和外部模型分别需要相应的出站 HTTPS，核心本地调度不需要互联网。

**平台选型缺陷与证据边界。** Windows 不支持 Sandbox；图形服务安装器仅 x64，arm64／386 虽提供 CLI 归档，但其服务化支持级别不同。macOS 官方没有 LaunchDaemon 指南，因此不能假设未登录即运行的系统级服务；Sandbox 还限定 Apple silicon。官方 Add Worker 流程未提供与中心安装器等价的 Windows／macOS 原生长期服务模板，生产使用需自行验证服务配置（[Add and Remove Workers](https://docs.dagu.sh/server-admin/distributed/workers/add-and-remove)）。官方未给出原生 CLI 的最低 Windows／macOS 版本矩阵，Desktop 的 macOS 13+ 不能外推为 CLI 最低版本。

**容器边界。** 官方镜像是 Linux amd64／arm64／armv7；在 Windows／macOS Docker Desktop 中运行的是 Linux 环境，不能替代原生工作机工具、钥匙串、桌面权限或 Windows-native 容器支持。仅运行 Dagu 不需要 Docker socket，开放 socket 给容器 Step 会显著提高宿主权限边界。[Docker Installation](https://docs.dagu.sh/getting-started/installation/docker)

#### 主体功能运行位置

**已确认。** 主体调度、状态、队列、执行与日志均可在 PC 本地或自托管服务器完成；单机模式不需要云端账号或外部数据库。Distributed Worker 可把实际命令放到另一台 PC，但中心状态仍在自托管 Coordinator／数据目录。

**Local 优先判断。** 核心形态符合 Local 优先，不存在“桌面端只是云端壳”的问题。只有显式使用托管模型、Cloud Relay、Remote MCP 或 Workload Identity 时，对应增值链路依赖外部服务；不能把这类可选联网步骤误判为整个调度器云端化。

#### 云端形态（如存在）

**职责与托管形态。** Dagu Cloud 是自托管 Server 的可选控制面，包含 Dagu Console、Cloud Relay、Public Webhook 入口及 Workload Identity 公钥发布；它不托管 Workflow 执行，实际命令、Secret 和权威 Run 状态始终在用户 Server／Worker。私有控制面可由 Enterprise 协议约定部署，不能把托管 SaaS 与自托管核心混为一谈。[Dagu Cloud](https://docs.dagu.sh/overview/dagu-cloud)

**核心组件、依赖与持久化。** 官方安全文档明确：Console 及其数据库托管在 Google Cloud `us-central1`，静态加密并以数据库行级安全分隔 Workspace；Relay 与待领取 Webhook 请求使用 Cloudflare Workers／Durable Objects；登录、邮件和支付分别依赖 Auth0、Resend、Stripe。托管服务的更细内部进程、数据库产品和源码开放状态未在本次资料中确认，不作推断。[Security and Data Flow](https://docs.dagu.sh/overview/security)

| 云端能力 | 本地发起方与接口 | 云端数据及权限边界 | 云端不可达影响 |
| --- | --- | --- | --- |
| License Check-in | Server／`start-all` 出站 HTTPS，连接后每小时签到 | 发送许可／Server ID、名称、版本与 heartbeat secret；secret 仅存哈希。完全隔离环境可改用离线许可 | 核心 Workflow 继续；商业功能按许可期限与离线许可规则处理 |
| Console 汇总 | Server 出站 HTTPS，管理员选择发送级别 | 可发送健康、Run 状态与失败错误；完整日志、输出、参数和 Secret 不通过该报告通道发送，云端按保留期保存所选元数据 | 本地执行和本地 UI 继续，集中页面失去新数据 |
| Cloud Audit | 管理员设置后 Server 出站 HTTPS | 操作者、时间、IP、接口及可能的 Run 参数可发往美国并保存；已知 Secret 在发送前遮蔽 | 不影响执行，但失去云端审计汇总 |
| Public Webhook | Active Scheduler 到 Relay 的 WebSocket，外部发送者访问 `hooks.dagu.sh` | 请求 body／headers 在云端等待领取，最长 7 天；URL token 仅存 SHA-256 | 公网入口及等待投递不可用，本地日程和其他本地触发继续 |
| Remote MCP | 每个 Server 到 Relay 的 WebSocket；Console 对单次请求签名 | Relay 不存调用及响应，但终止 TLS，响应可在其内存中包含日志；Server 校验一分钟、一次性签名并取各方权限下限 | 远程读取、Retry／Stop／Approval 等不可用，本地 MCP 与执行继续 |
| Workload Identity Beta | Server、Coordinator 及本机 Run 出站 HTTPS | 发送 Server 公钥、许可和 Server ID；不发送私钥、Token 或云凭据，Cloud 发布公钥 | 依赖该身份签发的新链路不可用，不使用身份的 Workflow 不受影响 |

证据统一来自[Security and Data Flow](https://docs.dagu.sh/overview/security)；表中“影响”仅限对应云端功能，不扩展为整个 Dagu 停机。

**通信与信任边界。** Server 主动建立所有到 Cloud 的连接，无需公网地址或入站端口。Remote MCP 调用由 Cloud 签名、Relay 转发、Server 验证并再次限权；但控制 Cloud 的一方仍可能在 Server 允许的级别内发起操作，Relay 也能看到远程响应明文。AI 客户端经 Cloud 读取日志时，内容还会进入该客户端及其模型提供方边界。

**Local 优先结论。** 不连接 Console、不启用 Cloud 功能时，核心调度、执行、文件状态、本地 UI／CLI／REST／MCP 可完全私有和离线运行，符合 Local 优先。启用 Remote MCP、Public Webhook 或 Workload Identity 后形成明确的混合形态；这些增值链路的云端依赖与数据离开边界必须单独批准，不能用“核心可离线”覆盖。

### 改造边界与扩展可行性

**最小核心。** YAML／IR、Run 与 Step 生命周期、Scheduler、文件持久化、Queue，以及按部署需要选择的 Coordinator／Worker，构成 Stateful 调度核心。UI、Console、模型连接、具体 Action、Sandbox 和各类触发器可按需启用，不是替换核心状态模型的理由。

**适合下沉的能力。** 单个 Agent、LLM、脚本或人工审批可以作为 DAG Step／子 Run，借助 Dagu 获得持久 Run、重试、队列和结果记录。此模式保留中心 DAG 状态，因此不同于把调度逻辑完全塞进一次性 Agent 会话。

**不能直接等价下沉的能力。** 若把 Scheduler、Queue 和 Run 状态剥离，只剩 Agent 自主调用工具，就会失去槽位去重、依赖解析、执行归属和故障扫描，不能视为等价调度。

**接入改造。** 对已有外部 Issue／Plan 系统，优先通过 REST／MCP／Go API 创建和控制 Run，并保存外部对象 ID 与 Run ID 的映射。若要求跨 Issue 依赖、优先级、认领、租约与转交，需在外部权威层新增或复用这些语义，再编译为一个或多个 DAG；直接把 Agent DAG Task 当作通用 Issue 会缺少中心依赖和 Worker 分配语义。

**模型对照。** 把本专项的任务图需求与 Dagu 实际能力逐项对齐，错位集中在身份、可变性、状态归属和生命周期四点：

| 本专项的任务图需要 | Dagu 提供 |
| --- | --- |
| 运行时经 API 创建并返回 ID | 写入 YAML 文件，身份即文件名 |
| 执行中增删节点、修改依赖 | 按启动时的 `dag.json` 快照执行，修改只影响后续 Run |
| 节点状态独立于单次运行 | 节点状态附着在 Run／Attempt 上，retry 全部归零 |
| 一件事一张图，数量随任务增长 | 目录扫描，历史按 DAG 文件名聚合 |
| 多方并发写入同一张图 | 文件与文件锁，没有事务 |
| 长期存活并作为跟踪对象 | Run 是消耗品，受保留策略清理 |

因此「接入改造」中的映射应收窄为：外部权威层持有任务图及其身份、依赖、认领与状态，仅把叶子执行步骤映射为 Dagu Run，并保存外部节点 ID 与 Run ID 的对应关系；任务图本身不应编译为 Dagu DAG。

**主要风险。** 文件存储要求严格的路径、权限、备份和共享文件系统约束；故障重试会重跑步骤；Worker 与 Coordinator 的故障接管并不对称；Agent 对话和外部 coding-agent CLI 会话不能默认随 Run 无损迁移；v3.0 Namespace 迁移需要纳入版本升级评估。

## 未决项与证据边界

- **未做运行验证。** 本报告依据同日官方文档、仓库 `main` 指定快照和 Release 资料，未实际执行 Windows／macOS 安装、服务重启、断网、Worker 故障或性能 benchmark。
- **Queue 底层协调未决。** 已确认单 Active Scheduler、文件锁、pending／claimed 和 Worker 租约语义；未审计文件原子写、锁续期或 fencing 的具体实现，不能据此证明异常共享存储下的所有一致性边界。
- **对象缺失的证据边界。** Project／Issue／Plan 的缺失判断来自官方核心概念、对象模型与接口资料，未为证明“不存在”而枚举全仓库。
- **托管云内部未决。** 已确认 Console／数据库的 Google Cloud 区域、Relay 的 Cloudflare 形态、主要第三方依赖及数据流；其源码开放状态、数据库产品、内部进程和更细部署拓扑未在本次资料中确认，不作实现推断。
- **Agent 连续性边界。** 已确认 Dagu Run 状态的等待恢复和重试语义；不同 coding-agent CLI 自身的会话恢复能力不由这些资料统一保证。
- **Git Sync 冲突行为未验证。** 冲突为整文件二选一、rename 靠内容相同推断且官方列出多种误判场景，均为文档阅读结论，未实际演练；本专项已决定关闭该功能，不影响选型结论。

## 后续验证建议

1. 在 Windows 与 macOS 各安装同一 Release，验证 `start-all`、开机服务、升级、卸载、数据目录权限以及断网情况下的日程与本地执行。
2. 分别终止 Scheduler、Run 进程、Worker 和 Coordinator，验证 5 分钟租约、僵尸检测、幂等重试以及人工等待后跨 Worker 恢复，确认没有并行重复执行。
3. 在实际共享存储上演练 Scheduler HA、备份恢复与同路径要求；若需要 Coordinator 高可用，应单独设计故障窗口和重试策略。
4. 用外部 Issue／Plan 原型验证 ID 映射、重复触发去重、状态回写、权限和失败补偿，再决定是否需要新增通用 Task 层。
5. 对 Agent 场景固定模型与 CLI 版本，验证外部凭据是否离开工作机、重试副作用及 coding-agent 会话中断行为；需要完全离线时关闭可选 Cloud 功能并使用本地模型。
6. 用 REST 或 MCP 按「一件事一张 DAG」的方式批量创建，并在执行中尝试增加节点，验证文件名身份、快照不可变、历史按文件聚合和保留策略对一次性任务图的实际影响，为「Dagu 仅作叶子执行器」的边界提供运行证据。

