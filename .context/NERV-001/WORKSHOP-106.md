# Kandev 技术产品调研

> updated_by: Qoder - kimi-k3.1-pro-cp
> updated_at: 2026-12-28
> evidence_window: 2026-12-28；main@783459cd4b526f365343ab0788e9a5434c1b4da6；Release v0.111.0@0a73c8bf962e66c107537f44cb6af7090ceceae5（2026-12-27）

## 交付结论

### Kandev 是本地优先的中心化 Stateful 调度器，同时包含任务执行宿主

**已确认。** Go 后端持久拥有 Workspace、Task、依赖关系、Workflow 位置、运行状态、TaskSession、ExecutorRunning 和 AutomationRun，并负责依赖准入、容量裁决、Agent 唤起及失败恢复；`agentctl` 与各类 Executor 只承担任务环境和 Agent 子进程执行。它不符合“仅在 Task 到达后启动 Agent”的 Stateless 消费者定义。[对象模型](https://github.com/kdlbs/kandev/blob/783459cd4b52/apps/backend/internal/task/models/models.go#L1606-L1634)、[架构](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/architecture.md)

**架构推导。** 其范式是“单控制面特权服务 + 持久任务池 + 本地或远程执行宿主”，不是分布式调度控制面。官方 Kubernetes 示例为单副本，PostgreSQL 与 NATS 也不构成高可用方案。[部署限制](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/k8s.md#architecture-and-limitations)

### 常规任务已具备 DAG 解锁、优先级、并发准入和重启恢复，但稳定版文档存在契约冲突

**已确认。** `ParentID` 表达组成关系，`task_blockers` 表达执行前置关系；同一 Workspace 内支持多前驱、多后继并拒绝环。只有前驱 `COMPLETED` 才解锁，`FAILED/CANCELLED` 保持阻塞，读取依赖失败时自动启动 fail-closed；人工 Start 是显式绕过。普通任务优先级参与队列排序，WIP、实例 Session 数和 Automation 并发上限继续约束启动。[依赖实现](https://github.com/kdlbs/kandev/blob/783459cd4b52/apps/backend/internal/task/service/service_dependencies.go)、[任务与 Workflow](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/tasks-and-workflows.md#task-dependencies)

**证据边界。** v0.111.0 的专项指南描述完整依赖编辑、自动链路和固定 Cron 时区行为，但同标签的 Feature Status 仍把 Blocker/dependency editing 标为 In progress，并对固定 Cron 保留限制。源码确认 main 的核心调度行为，未执行 v0.111.0 运行验证，因此不能把全部指南细节视为稳定版实测结果。[Release 功能状态](https://github.com/kdlbs/kandev/blob/v0.111.0/docs/public/feature-status.md)、[Release 任务指南](https://github.com/kdlbs/kandev/blob/v0.111.0/docs/public/tasks-and-workflows.md#task-dependencies)

### 调度最小核心是 Go 控制面、持久数据库与 agentctl，不能等价下沉为普通 Agent 节点

**已确认。** SQLite 是最小默认持久化，PostgreSQL 是受支持替换项；实时事件默认使用进程内总线，NATS 可选但不提供持久回放。MCP 允许 Agent 创建任务、声明依赖和移动步骤，但这些只是受权限校验的中心命令，数据库、原子领取、容量裁决、凭据和最终启动权仍属于后端。剥离后端或数据库后会失去 Index 所定义的 Stateful 调度能力。[架构与持久化](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/architecture.md#events-and-persistence)

### Windows 与 macOS 均可运行完整本地控制面，但 Windows 能力及当前桌面安装信任存在缺口

**已确认。** 两个平台都有包含后端、Web UI 与 host `agentctl` 的桌面和 CLI 形态，并非云端薄客户端。macOS 支持 ARM64/x64 DMG、Homebrew/npm 与 launchd；Windows 仅 x64 正式支持，提供 NSIS、Scoop/npm，但无原生系统服务、无原生 ARM64、不能作为 SSH Executor 目的地，Local/Worktree 也不提供嵌入式 VS Code。[桌面安装](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/desktop-app.md)、[Windows 支持](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/windows-support.md)

**选型缺陷。** v0.111.0 的 macOS 与 Windows 桌面安装器被官方明确标为“未签名开发构建、非受信任下载”，可能需要操作系统安全绕过；应优先选用可校验的 CLI 包，或在组织内重新评估桌面分发信任链。[Release 警告](https://github.com/kdlbs/kandev/releases/tag/v0.111.0)

### 核心符合 Local 优先，云能力是可选择的执行边界而非必需控制面

**已确认。** 当前证据未发现 Kandev 运营的中心 SaaS、云同步或闭源调度核心；账号、配置、调度和任务元数据由自托管后端持有，默认数据位于 `~/.kandev`，主仓库采用 AGPL-3.0。远程模型 API、Git 托管和 Sprites 等供应商按所选能力形成外部数据边界，核心 Local/Worktree 路径不需要 Sprites。[许可证](https://github.com/kdlbs/kandev/blob/783459cd4b52/LICENSE)、[配置与数据](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/cli.md#data-and-cleanup)

**边界。** 本地 UI、历史与状态不依赖 Kandev 云，但在线模型、Provider、更新及远程执行仍需要网络；后端停机时调度不触发，漏掉的计划在后端恢复后只补一次。远程 Agent 可继续执行并重连恢复输出，本地 Agent 默认随后端停止。[Automation 恢复](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/automation-and-mcp.md#schedule)、[Executor 恢复](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/executors.md#agent-lifetime-and-reconnect)

### 可以绕过官方工作台接入，但稳定 MCP、实验 External API 与内部 WebSocket 必须分层评估

**已确认。** 外部 MCP 是 Supported 接入面；`kandev remote` 与 External Agent HTTPS API/OpenAPI 可在没有本地后端的情况下管理任务和会话，但该 API 为 Experimental，通用 `/ws` 是未版本化的内部协议。完整替代官方客户端需要适配 REST/WS envelope、Origin、鉴权、幂等及版本匹配，不能直接视为稳定 SDK。[External API](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/external-agent-access.md)、[WebSocket 边界](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/websocket-api.md)

**选型缺陷。** 认证、团队权限和多租户均为 Experimental，且默认关闭认证时，所有可达客户端获得合成管理员身份。共享或远程部署必须自行提供 TLS 认证代理并保护 HTTP、WebSocket、MCP 与长连接，不应把应用内角色当作共享主机、凭据或不信任租户之间的完整隔离。[安全边界](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/security.md)、[功能状态](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/feature-status.md#authentication-and-team-access)

## 调研目标

- 判定 Kandev 是否持久拥有工作对象、关系、任务生命周期与执行归属。
- 梳理任务依赖、分派、队列、失败及重启后的推进方式。
- 核验 Windows 与 macOS 工作机部署、接入和卸载形态。
- 明确本地、云端与远程执行边界及 Local 优先适配性。
- 识别数据库等硬依赖、架构范式与私有化改造边界。

## 产品调研

### 产品定位与目标用户

Kandev 是开源、Agent 中立的 AI Kanban 与开发环境，面向需要在一个工作台内并行运行编码 Agent、隔离工作树、审查变更并创建 PR 的开发者与团队。正式入口为[官网](https://kandev.ai)和[官方仓库](https://github.com/kdlbs/kandev)，主仓库许可证为 AGPL-3.0。[README](https://github.com/kdlbs/kandev/blob/783459cd4b52/README.md)

其价值不只是发起一次 Agent 对话，而是把 Task、Plan、Session、Workflow、Executor、Automation、代码审查和人工批准放在同一持久工作模型中。适合需要自定义工作流、Agent/Executor Profile、自动触发和人工交付门的场景；只需要单次聊天或不希望维护控制面的用户并非核心目标。

### 核心流程

1. 启动本地或自托管 Kandev，创建 Workspace 并添加 Repository。
2. 选择 Workflow、Agent Profile 与 Executor Profile，创建 Task；可指定父子关系、依赖和启动意图。
3. 后端通过依赖、WIP、Session 与 Automation 并发准入后，交由对应 `agentctl` 启动或恢复 Agent。
4. Task 在 Workflow 步骤间由人工、Workflow 事件、Agent 完成事件或外部 Automation 推进；Plan 与会话随 Task 保留。
5. 用户检查 Diff、终端与 PR 状态，在人工 Review/Approval 门决定完成、返工、归档或后续执行。[快速流程](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/use-kandev.md)

另一条自动链路为：Cron/Webhook/GitHub/Manual 触发 → 生成有独立身份的 AutomationRun → 创建新 Task 或继续共享 Task/Session/Turn → 记录成功、失败、跳过、取消或重试 → 保留历史与恢复所有权。[Automation 链路](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/automation-and-mcp.md#what-a-firing-produces)

### 功能地图与边界

| 功能域 | 当前能力与边界 |
| --- | --- |
| 常规 Workspace / Task / Workflow | 持久工作容器、Kanban、 Workflow 步骤、WIP、人工门、一层父子任务、会话与代码审查为核心路径。 |
| Plan / Session / Executor | 每任务一份带版本历史的 Markdown Plan；多个 Session 可复用任务环境；Local、Worktree、Docker、Kubernetes、SSH、Remote Docker、Sprites 按依赖选用。 |
| Automation | 支持计划、Webhook、GitHub 与手动触发，运行历史、并发限制、重试、共享会话和启动恢复；MCP 是工具接口而非调度器。 |
| Project / Office / Coordinator | Office Project 与 Feature-flag AgentProject 是不同对象；Office、任意深度任务树、团队自主协调和 Coordinator 仍属功能开关后的演进层，不能并入稳定常规合同。 |
| Integration / Plugin | Git Provider、Issue 类系统、外部 MCP、Workflow YAML 与插件构成扩展入口；Provider 能力、权限和限流决定实际边界。 |
| Team governance | 认证、组织角色、动态 Agent 路由与多租户为 Experimental；默认单机管理员模型不能等同于成熟团队治理。 |

Worktree 只隔离 Git checkout，不隔离进程、网络、凭据或主机文件系统；Docker socket、远程主机与云沙箱必须分别评估信任边界。[安全说明](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/security.md#understand-executor-access)

### 维护状态与版本演进

**合理推导：项目处于高频活跃演进期。** 仓库创建于 2026-01，调研日 HEAD 与最新 Release 均为 2026-12-27，稳定版本已到 v0.111.0；大量恢复、并发和状态一致性修复说明 Stateful 行为仍在快速强化，生产采用需要锁定版本并验证迁移。[Release v0.111.0](https://github.com/kdlbs/kandev/releases/tag/v0.111.0)

近期与本调研直接相关的方向性变化包括：v0.107.0 强化 Office 持久状态与执行策略；v0.109.0 引入工作区维护和动态 Profile 故障切换；v0.110.0 增加 AgentProject、远程恢复估计并修复依赖任务提前启动；v0.111.0 强化自然语言完成规则、显式 Stop、远程会话冷唤醒恢复与 Team SSO。上述演进没有把 Office、认证或多租户转为稳定合同。[v0.110.0](https://github.com/kdlbs/kandev/releases/tag/v0.110.0)、[v0.111.0](https://github.com/kdlbs/kandev/releases/tag/v0.111.0)

### 生态与反馈

生态入口包括插件市场、外部 MCP、Workflow YAML、Provider 集成与 Discord；它们影响接入和私有化扩展，但不改变后端拥有调度状态的架构事实。

以下为 4 个目的抽样，时间截至 2026-12-28，仅代表这些 Issue，不能外推为普遍反馈或官方交付承诺：

- [#5478](https://github.com/kdlbs/kandev/issues/5478) 请求禁止控制面本机执行；维护者提供 Executor Policy 后关闭，说明控制面与执行面可通过配置分离。
- [#3873](https://github.com/kdlbs/kandev/issues/3873#issuecomment-8099128639) 请求复用仓库 devcontainer；维护者接受默认关闭、窄范围、分阶段贡献，反映项目环境配置仍存在接入成本。
- [#6077](https://github.com/kdlbs/kandev/issues/6077) 请求无克隆的受控 GitHub 发现访问，尚无维护者结论，不能视为已支持能力。
- [#6215](https://github.com/kdlbs/kandev/issues/6215) 提出插件优先演进且保留核心、数据与执行设施，属于维护者架构意向而非已发布改造结果。

## 技术架构调研

### 系统全貌与运行形态

发布形态是一个内嵌 React SPA 的原生 Go 二进制，同一监听提供 Web UI、REST、WebSocket 与 MCP；桌面 Tauri 壳启动随附 `kandev --headless`，UI 仍由后端提供。后端是持久状态与外部 Provider 的权威边界。[架构](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/architecture.md)

主要组件关系如下：

```text
Browser / Tauri Desktop / External Client
                  | HTTP / WebSocket / MCP
                  v
       Go Kandev Control Plane
  Task / Workflow / Orchestrator / Runs
  SQLite or PostgreSQL / Provider Access
                  | authenticated control channel
                  v
       agentctl in task environment
       ACP / Agent process / Git / MCP relay
                  |
        Local / Worktree / Docker /
        Kubernetes / SSH / Sprites
```

`agentctl` 在 Local/Worktree 中与控制面同机，在容器或远程 Executor 中随任务环境部署。Worktree 与 Session 文件、日志、加密设置和备份仍由 `<home>` 管理；使用外部 PostgreSQL 不会消除本地文件状态。

### 主要组件与核心链路

#### 工作对象及状态所有权

| 对象 | 实际形态、归属与调度意义 |
| --- | --- |
| Workspace | 持久容器，具有 ID、Owner/Org/Unit 归属，包含 Repository、Workflow、Task、Automation 与默认配置。 |
| Project | 存在两类：实验性 Office Project 具有负责人及生命周期；Feature-flag AgentProject 以 MainTaskID 关联协调任务、以 AgentProjectID 关联 worker，worker 不走普通 Workflow。二者不能混称。 |
| Issue | 没有统一、独立的中心调度 Issue 对象。GitHub Issue 是 Task 链接元数据，Jira/Linear/Sentry 等外部 watch 去重后创建 Task，Issue 状态仍由外部系统拥有。 |
| Plan | 每 Task 一份持久 Markdown，附 revisions 与实施标记；是执行参考和协作产物，不是独立编排对象或调度状态机。 |
| Task | 核心工作对象，UUID 标识，归属 Workspace、Workflow/Step，包含 ParentID、Position、Priority、Origin、ExternalID 与项目关联；来源包括人工、Agent、Automation 和 AgentProject。 |
| TaskSession / ExecutorRunning | 持久保存 Agent/Executor 绑定、运行状态、执行 ID、环境、恢复令牌及 worktree/容器信息，是重启后恢复原执行而非任意转交的依据。 |
| AutomationRun | 每次触发独立持久运行身份，绑定精确 Task/Session/Turn，保存准入、结果、重试和恢复所有权。 |

Task 的 Workflow 位置与运行时状态是两个维度。运行时包括创建、调度、进行中、阻塞、等待输入、完成、失败和取消等状态；移动卡片本身不证明 Agent 已运行、代码已提交或 Review 已通过。[对象源码](https://github.com/kdlbs/kandev/blob/783459cd4b52/apps/backend/internal/task/models/models.go#L1606-L1634)、[Session 源码](https://github.com/kdlbs/kandev/blob/783459cd4b52/apps/backend/internal/task/models/models.go#L2610-L2663)

#### 依赖链与生命周期推进

- 父子表示“B 是 A 的组成部分”，依赖表示“A 成功前 B 不得自动启动”，可组合且依赖构成 DAG；常规 Kanban 稳定路径为一层父子，任意深度任务树属于 Office 演进层。
- 创建带启动意图的阻塞 Task 会保存 start-when-unblocked 意图；所有前驱成功后中心重新进行 WIP/Session 容量准入并启动，重启扫描可恢复该意图。
- `FAILED/CANCELLED` 前驱使下游持续阻塞，系统不自动重试前驱；重试至成功、移除依赖或人工启动才有后续。删除前驱可解除阻塞，但不会把删除视为成功或自动启动。
- `Position` 只排序步骤内卡片，不是执行前置关系。Priority 参与普通队列排序；普通 Task 没有日历计划时间，Cron 与 retry 时间属于 Automation。[依赖实现](https://github.com/kdlbs/kandev/blob/783459cd4b52/apps/backend/internal/task/service/service_dependencies.go)、[Automation](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/automation-and-mcp.md#schedule)
- 人工移动、Workflow Engine、Orchestrator 生命周期事件、Automation 触发器及前驱完成事件都可推进状态，步骤历史记录 trigger、actor kind 与 actor ID。

#### Agent 分派与故障连续性

Agent 选择来自显式 Task/Session Profile、Workflow 固定 Profile、Task override、Workspace 默认和子任务继承，Executor Profile 与 Agent Profile 还需兼容及权限校验。动态 Profile 可按顺序选择候选，但属于 Experimental；已经模糊开始的 Turn 不切换候选。稳定核心不是依据全局资源自主抢单的 Agent 池。

后端经 Executor 唤起 `agentctl`。本地 Agent 默认随后端退出，可显式开启生存功能；远程 Agent 可继续运行，恢复时中心按持久 TaskSession/ExecutorRunning 重连原执行、重放保存输出且不重复发送 Prompt。证据不足时保持阻塞或人工恢复，而非任意转交其他 Agent。[执行器恢复](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/executors.md#agent-lifetime-and-reconnect)

### 主要依赖

最小本地部署需要 Go 原生运行时、内嵌 SQLite、host `agentctl` 和实际选用的 Agent CLI；Git 用于 Repository/Worktree。桌面运行时不需要 Node.js、Go、Rust 或独立 Web 服务器；Node/npm 只用于 npm shim 或部分 Agent CLI。[CLI 依赖](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/cli.md#supported-release-targets)

- SQLite 使用 WAL 与 FTS5；PostgreSQL 为受支持替代，`pg_trgm` 只影响会话搜索。官方未声明 PostgreSQL 最低版本，不能把 Compose 或测试版本当作最低承诺。
- Docker、Kubernetes、SSH、Sprites、NATS、PostgreSQL 与远程 helper 都可选；但选择某个 Executor 后其运行时为硬依赖，缺失会失败而不会自动回退 Local。
- Stable 标准包首次远程执行可能需要从 GitHub 下载 helper；full CLI 包可覆盖离线需求，Desktop 没有 full 离线安装或更新包。
- 数据库和后端是调度底层刚需，不能剥离；Worktree、插件、远程执行和增值 Provider 可按场景裁剪，未见受支持的内置模块编译裁剪开关，进一步剥离属于源码改造。

### 接口形态

- **REST / WebSocket：**承载 Web 客户端、后端控制与 agentctl 控制面；通用 `/ws` 是内部协议，重连需重新订阅并读取权威状态，不提供完整持久回放。
- **MCP：**Task 内工具、Workspace 配置工具与 External MCP 分离；External MCP 支持 Streamable HTTP 和兼容 SSE，不是 Agent runtime adapter。
- **External Agent HTTPS API / CLI：**`/api/v1/external`、OpenAPI 与 `kandev remote` 支持任务、会话及配置接入，无需本地后端；当前为 Experimental，且不提供完整终端或文件操作。
- **ACP：**agentctl 与结构化 Agent Session 之间的协议；CLI passthrough 不具备同等的恢复、Plan 与 Automation 能力。
- **插件 IPC：**gRPC 用于 Kandev 监督的 Go 插件与 capability-gated Host RPC，不是普通外部客户端协议。[架构协议](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/architecture.md#acp-rest-and-mcp)、[External API](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/external-agent-access.md)

认证启用后，External API 使用 workspace-scoped token，External MCP 使用 PAT 或同源 Session；默认关闭认证时这些网络边界没有用户级准入保护。

### 持久化方式

默认根目录为 `~/.kandev`（Windows 为用户 Profile 下 `.kandev`），SQLite 通常位于 `<home>/data/kandev.db`，Repository、Worktree、日志和加密设置也位于该根目录。密钥使用 `<home>/data/master.key` 对应 AES-256 加密，备份必须同时考虑数据库、master key 与文件目录。[数据与清理](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/cli.md#data-and-cleanup)、[密钥边界](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/security.md#protect-stored-secrets)

工作对象、依赖、状态、执行归属、进度和结果由后端数据库拥有；实时总线不是事实来源。AgentProject 的共享 Context 另存 `<home>/agent-projects/`，不包含在数据库备份中。远程 Executor 可保留交付记录帮助重放输出，但不能替代原生 Agent Session 状态。

### 通信方式

浏览器通过 HTTP 读取、WebSocket 接收实时更新，后端在状态持久化后广播；客户端必须容忍重复、丢失和过期事件并重新拉取权威状态。默认进程内事件总线可换 NATS，但两者都不提供 durable replay。[事件与持久化](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/architecture.md#events-and-persistence)

后端与 agentctl 通过认证控制通道协调，Agent 使用 ACP，Task MCP 经 agent stream 中继到后端。远程执行期间 Agent 可在后端断线时继续工作；其 Kandev 工具调用默认等待 15 分钟，超时取消当前 Turn，恢复后按原执行重连并恢复已保存输出，不承诺 exactly-once 外部副作用。[离线预算](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/executors.md#offline-budget)

### 任务队列

常规队列是混合结构：进程内优先堆负责任务排序、互斥和 TaskID 防重，queued messages、pending moves、deferred launches、AutomationRun 与恢复标记进入数据库。因而“优先堆是内存的”不等于“调度状态只在内存”，重启扫描会从持久记录重新建立执行与领取状态。

依赖启动、Automation 初始启动及容量准入由中心拥有；外部接受结果不明时保持 pending，不贸然重复启动。实验性 Office Run 另有 SQL 事务领取：SQLite 依赖单写者，PostgreSQL 使用事务 advisory lock，随后以 `status='queued'` CAS 更新并写入 launch ledger；并发和预算检查均在事务内完成。[Office Run 领取](https://github.com/kdlbs/kandev/blob/783459cd4b52/apps/backend/internal/runs/repository/sqlite/claim.go#L60-L133)

该模型不是多控制面分布式队列。单后端假设、数据库/文件所有权和本地执行资源共同限制扩展方式；把调度下沉到 Agent 会丢失持久状态、原子准入和执行归属。

### 部署形态

#### 工作机安装（Windows / macOS）

**macOS**

- 安装与入口：ARM64/x64 DMG 拖入 Applications；也可 `brew install kdlbs/kandev/kandev`、npm/npx 或 Release archive。桌面启动随附后端，CLI 执行 `kandev` 并打开本地 URL。
- 依赖与权限：桌面使用系统 WebKit，无需 Node/Go/Rust；仓库操作需要 Git 和所选 Agent CLI。访问 macOS 受保护目录需用户授权，不应为绕过授权而授予全盘访问。
- 服务与网络：支持 launchd 用户/系统服务；默认 loopback。远程 helper、在线 Agent、Provider 与更新按功能需要出站 HTTPS。
- 升级与卸载：签名 feed 完整时确认后应用桌面更新，否则手工换包；CLI 用 `brew upgrade` 或包管理器。删除 `Kandev.app` 或卸载包即可，应用数据不会自动删除；如需清除，先停止后端与 Executor、备份后移除 `~/.kandev`。[Desktop](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/desktop-app.md)、[CLI](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/cli.md)

**Windows**

- 安装与入口：x64 NSIS `.exe` 后从开始菜单启动；也可用 Scoop、npm/npx 或 Windows archive。WSL 2 仅适用于需要 Linux 工具链的场景，不应与原生实例共享 SQLite 或 Worktree。
- 依赖与权限：桌面需要 WebView2；Scoop 包无需 Node，npm 需要 npm 7+；Git for Windows 用于 Repository/Worktree。符号链接可能需要 Developer Mode 或提升权限，脚本必须使用所选 Windows shell。
- 服务与网络：无原生 Windows 服务和桌面后台托盘，CLI 保持前台或由用户自行设计托管；Docker Desktop 使用 named pipe。Windows 无远程 helper，不能作为 SSH 目的地，Remote Docker 仍需兼容 Linux 环境。
- 升级与卸载：桌面通过签名 feed 或手工换包，CLI 用 `scoop update` 或 npm；从“已安装的应用”卸载。数据默认保留在 `%USERPROFILE%\.kandev`，按备份与停止执行资源的同一流程单独清理。[Windows 支持](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/windows-support.md)

#### 主体功能运行位置

主体控制面、持久状态、调度、配置和 Local/Worktree 执行均可位于工作机或自有服务器，属于本地/自托管优先；远程 Executor 构成“自托管控制面 + 远程执行”的混合形态，而不是桌面连接 Kandev 云。

断网可读取本地状态和历史，但不能把在线模型或远程执行视为离线可用。调度和计划触发要求后端运行；远程沙箱、Provider 与 Git 凭据的可用性分别影响对应任务。

#### 云端与远程形态

当前证据未发现必须的 Kandev 云端组件。可选 Sprites 需要独立 `SPRITES_API_TOKEN`，Provider 在远端沙箱运行 agentctl、Agent、Git 与终端；Kandev 控制面保存资源身份和恢复记录，所选 Repository、凭据和配置进入沙箱。沙箱销毁可能丢失未推送工作，网络规则、令牌权限、供应商生命周期与费用均由用户承担。[Sprites](https://github.com/kdlbs/kandev/blob/783459cd4b52/docs/public/executors.md#spritesdev)

SSH、Remote Docker、Kubernetes 与插件远程 Executor 同理：后端仍拥有 Task 和调度，远端拥有实际工作区与进程。远程 helper 下载失败、供应商不可用或凭据失效只影响对应执行路径，不会自动转移到 Local，从而避免静默改变信任边界。

## 未决项与证据边界

- **未做运行验证。** 未安装 v0.111.0，未实际验证依赖自动链、Cron 时区、重复领取、故障恢复、桌面更新或卸载。
- **官方文档内部冲突。** Release 的 Feature Status 与专项指南对依赖编辑、固定 Cron 及 SSH Windows 目标的描述不完全一致；报告以 main 源码确认架构能力，但不据此宣称所有 Release 行为已实测。
- **数据库版本未决。** 官方未声明 PostgreSQL 最低版本或完整扩展基线；需要以目标部署版本做兼容验证。
- **源码边界。** 主仓库和所调研控制面公开，未发现闭源调度核心；该结论不覆盖独立插件、Agent CLI、模型服务或远程供应商。
- **反馈边界。** Issue 为目的抽样，不代表整体采用率、普遍问题或维护者路线承诺。

## 后续验证建议

1. 在 v0.111.0 创建 A→B→C 依赖链，分别验证成功、失败、取消、删除前驱、人工绕过、WIP 与 Priority，并在每个阶段重启后端确认启动意图和状态恢复。
2. 对固定 Cron、时区、停机补跑、并发满额、Automation retry 和接受结果不明做故障注入，确认不会重复启动或错误释放容量。
3. 在 macOS ARM64 与 Windows x64 分别验证 CLI 和桌面安装、Agent 发现、Git/Worktree、服务、升级和卸载；桌面先处理未签名安装包的分发信任问题。
4. 对 Local、SSH/Docker 与 Sprites 各选一条任务，测试后端停止、网络断开、远程主机重启、输出重放及未推送工作保留，核对实际数据离开工作机的范围。
5. 通过 External MCP 与 External API 完成同一任务创建/恢复链路，验证 token 权限、Origin/TLS 代理、幂等和版本匹配，再决定直接接入或编写桥接层。
6. 明确目标 PostgreSQL 版本与扩展，演练数据库、master key、Worktree、AgentProject Context 和远程交付记录的一致备份恢复。
