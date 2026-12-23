# Ruflo（ruvnet/ruflo）技术产品调研

> updated_by: Qoder - Qoder
> updated_at: 2026-12-23（Asia/Shanghai）
> evidence_window: 2026-12-23；ruvnet/ruflo main@497369ce8b090225285708bc6aaa2e2f89926465；v3.88.1（2026-12-22）

## 交付结论

### Ruflo 是本地多 Agent 编排与执行宿主，不具备 Index 所定义的统一 Stateful 中心调度能力

**已确认**：Ruflo 分别提供持久 Task 记录、持久 Workflow 顺序执行、进程内 DAG TaskOrchestrator、固定 Worker 的周期 Daemon，以及跨机消息与资源 Claim；这些能力没有共享一个工作对象模型，也没有一个组件同时负责持久任务关系、可执行判定、执行者选择、失败恢复与跨机领取。[Task 存储](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-tools/task-tools.ts#L14-L67)、[Workflow 执行](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-tools/workflow-tools.ts#L452-L580)、[SDK 调度器](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/swarm/src/coordination/task-orchestrator.ts#L95-L160)

**架构判断**：产品的准确定位是「本地持久化工作流运行器 + 多 Agent 任务执行宿主 + 若干自治自动化插件」，而不是中心化特权调度服务或分布式任务池。把现有 Task、Workflow、Autopilot 和 Federation 叠加使用，仍不能等价获得统一调度语义。

### 通用 Task 能跨会话保存，但依赖、优先级与执行归属不构成调度决策

**已确认**：规范 Task 记录包含 `taskId/type/description/priority/status/progress/assignedTo/tags/swarmId`，持久化在项目 `.claude-flow/tasks/store.json`；状态为 `pending/in_progress/completed/failed/cancelled`。`task_assign` 由调用者显式指定 Agent，并将 pending 改为 in_progress；`task_retry` 由调用者显式创建一个新 Task，而不是中心自动重试。[Task 模型](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-tools/task-tools.ts#L36-L67)、[手工分派](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-tools/task-tools.ts#L609-L704)、[手工重试](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-tools/task-tools.ts#L776-L835)

**已确认**：CLI 虽接受 `--parent` 与 `--dependencies` 并把它们发给 `task_create`，MCP 输入 schema 和 `TaskRecord` 却不接收或保存这些字段；优先级可用于记录和过滤，但规范 Task 路径没有按优先级选择下一任务的执行循环。[CLI 参数](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/commands/task.ts#L68-L188)、[MCP 创建](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-tools/task-tools.ts#L232-L305)

**选型缺陷**：Task 到达后由 Agent 或工作流推进属于任务承接与执行，不是 Stateful 调度。当前证据也未发现 Agent 退出后将规范 Task 自动重新排队、转交或恢复的负责组件。

### Workflow 有持久状态与手动暂停续跑，但硬崩溃恢复、DAG 和自动重试均未闭环

**已确认**：Workflow 将定义、步骤状态、`currentStep`、变量与错误写入 `.claude-flow/workflows/store.json`，执行器按数组顺序逐步调用 Agent，逐步保存进度；支持的实际步骤为 task、condition、wait。`parallel` 与 `loop` 会被运行时明确拒绝，任一步失败即将整个 Workflow 置为 failed，未实现自动重试。[持久模型与步骤校验](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-tools/workflow-tools.ts#L17-L83)、[顺序执行与失败](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-tools/workflow-tools.ts#L452-L580)

**已确认**：正常暂停时，`workflow_resume` 可从 `currentStep` 继续；但 `workflow_execute` 会拒绝已处于 running 的记录，`workflow_resume` 又只接受 paused。当前源码中未发现启动时把崩溃遗留 running 记录调和为可恢复状态的机制。[重复执行防护](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-tools/workflow-tools.ts#L368-L430)、[暂停与恢复](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-tools/workflow-tools.ts#L715-L806)

**架构推导**：逐步落盘可支持受控暂停，不等于进程崩溃续跑。执行中断在 step 尚未完成时，还可能重复该步骤的外部副作用；是否可安全重放必须由运行验证和业务幂等性决定。

### Daemon 是固定维护 Worker 的本地调度器，文件队列不是通用任务池

**已确认**：Node Worker Daemon 对 map、audit、optimize、consolidate、testgaps 等固定 Worker 使用本地定时器和并发上限，状态写入 `daemon-state.json`；重启后将上次 mid-flight Worker 记为失败，并等到下一周期再运行，而非立即恢复现场。[周期调度](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/services/worker-daemon.ts#L1397-L1550)、[崩溃结算](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/services/worker-daemon.ts#L706-L744)

**已确认**：MCP Worker dispatch 以 JSON 文件写入用户目录 `~/.claude-flow/daemon-queue/<project-key>/`，Daemon 每五秒轮询，完成后移到 `.processed/`。防重入标记仅在单进程内，文件在执行结束后才移动。[队列位置](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/services/dispatch-queue.ts#L1-L29)、[领取与完成](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/services/worker-daemon.ts#L1075-L1173)

**架构推导**：该队列面向固定 Worker 触发，没有通用 Task 的依赖图、执行者能力匹配或中心租约。进程在 Worker 运行中崩溃时，未移动的文件可再次执行，因此更接近至少一次触发，不能据此承诺防重复执行。

### SDK 有依赖图和优先级队列，但状态只在进程内，不能补足持久中心调度

**已确认**：`@claude-flow/swarm` 的 TaskOrchestrator 支持依赖、阻塞、优先级、能力匹配、重试与下游解锁，但 Task、依赖图和反向依赖图均为实例内 `Map`；`getNextTask` 是由调用者拉取的选择接口，不是持久调度服务。[内存状态](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/swarm/src/coordination/task-orchestrator.ts#L101-L114)、[下一任务选择](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/swarm/src/coordination/task-orchestrator.ts#L373-L420)、[依赖解锁](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/swarm/src/coordination/task-orchestrator.ts#L521-L543)

**已确认**：另一个名为 WorkerQueue 的导出服务虽在注释中称为 Redis-based，但实际构造的是 `InMemoryStore`，配置中的 Redis URL 没有形成外部 Redis 连接；在本次定点检查中，它仅由 services index 导出，未成为规范 Task 或 Workflow 的运行底座。[WorkerQueue 实现](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/services/worker-queue.ts#L267-L299)、[出队与处理](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/services/worker-queue.ts#L361-L388)

### 外部工具可直接管理 Task，但不能作为有原子领取语义的标准 Worker 接入

**已确认**：CLI 与 MCP 共用 Task/Workflow handler；MCP 支持 stdio、HTTP 与 WebSocket，HTTP/WebSocket 可配置 Bearer token，非回环监听默认要求认证或显式放行。因此外部工具可以绕过官方交互客户端创建、查询、分派和更新 Task。[MCP 传输与鉴权](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-server.ts#L61-L86)、[HTTP 准入](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-server.ts#L1102-L1135)

**改造影响**：外部 Worker 若通过轮询 `task_list` 后调用 `task_assign` 来自行领取，只得到普通状态写入，没有租约、超时回收或跨 Worker 原子抢占。桥接管理层可以直接复用 MCP；可靠执行接入则需新增调度协议与状态所有权，而不是仅写一个客户端适配器。

### Windows 与 macOS 都有原生 CLI 路径，但桌面产物、完整卸载和离线交付不足

**已确认**：两个平台都可使用 Node.js 20+ / npm 9+，通过 `npx ruflo@latest` 或全局 npm 包运行 CLI/MCP；macOS 另有 shell 安装器。Windows 原生 PowerShell 不能使用该 shell 安装器，旧 shell Daemon 也不支持 Windows，需使用跨平台 Node Daemon。[安装 Wiki](https://github.com/ruvnet/ruflo/wiki/Installation)、[Daemon 平台边界](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/docs/USERGUIDE.md#background-daemons)

**已确认**：当前没有 Ruflo 原生 Windows `.exe/.msi` 或 macOS `.dmg/.pkg` 发布路径，最新 Release 无桌面附件；`ruflo tui` 是终端界面，`ruflo-console` 是 Claude Code 内 cockpit，不是独立原生桌面应用。[v3.88.1 Release](https://github.com/ruvnet/ruflo/releases/tag/v3.88.1)

**选型缺陷**：没有当前统一的全清理卸载文档；删除 npm 包和 MCP 注册不会证明已清理项目脚手架、插件、用户配置、记忆和 npx 缓存。Discussion [#5432](https://github.com/ruvnet/ruflo/discussions/5432) 还显示官方离线 bundle 与校验和交付尚未形成明确答案。TUI 文档对 Windows、macOS 和 Node 20 的验证不足，不能把 CLI 可运行外推为所有界面均已验证。

### Local 编排可成立，但默认模型出口和可选云服务必须单独纳入数据边界

**已确认**：Task、Workflow、Autopilot 和 Daemon 状态均在工作机文件系统，核心调度不强制外置数据库或 Ruflo 账号。Agent 执行可配置 Anthropic、OpenRouter 或 Ollama；没有模型 Provider 时会报错，自托管 Ollama 端点未固定本地模型时也会拒绝回退到云端模型名。[Provider 选择](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-tools/agent-execute-core.ts#L169-L271)、[自托管模型边界](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/mcp-tools/agent-execute-core.ts#L356-L410)

**Local 优先判断**：主体编排和状态可本地运行，不属于云端桌面壳；但默认云模型路径会把提示词与上下文发往第三方 API，完整离线能力取决于宿主 Agent、模型及启用插件。AI Team、Managed Agents、Flow Nexus、x.ruv.io 和远端 Federation 均为显式外部边界，不能把「本地 CLI」直接等同于「数据不离开工作机」。

### 改造重点是新增统一调度核心，而非打开现有配置项

**架构判断**：可保留本地 MCP 工具层、Agent 执行和文件态单机能力，但必须新增统一持久 Task/Plan 对象、依赖与状态机、调度判定、执行者租约、结果与检查点所有权、崩溃调和及跨机原子领取。现有 Daemon 的 supervisor/lease 只协调同一用户目录下同一仓库的周期 Worker，不是通用任务租约。[Repository supervisor](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/services/repo-supervisor.ts#L1-L40)、[Workspace lease](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/services/workspace-lease.ts#L1-L29)

## 调研目标

- 判断是否持久拥有工作对象、对象关系、任务生命周期与执行归属。
- 说明任务摄取、分派、持续推进、失败恢复及人工介入方式。
- 核验 Windows 与 macOS 工作机的安装、接入与完整运行形态。
- 判断 Local 优先适配程度、云端依赖及数据与权限边界。
- 明确架构范式、最小部署成本与私有化改造边界。

## 产品调研

### 产品定位与目标用户

**已确认**：正式名称为 Ruflo，由 Claude Flow 更名而来；官方源码仓库为 [ruvnet/ruflo](https://github.com/ruvnet/ruflo)，npm 包为 [`ruflo@3.88.1`](https://www.npmjs.com/package/ruflo/v/3.88.1)，许可证为 [MIT](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/LICENSE)。核心 CLI/MCP 源码可见，本次未发现基础路径必须绑定闭源核心或 Cognitum 云的证据。

**产品判断**：Ruflo 是围绕 Claude Code、Codex 等宿主运行的 Agent meta-harness／多智能体编排层，补充工具、hooks、记忆、swarm、工作流、权限控制与跨机通信；它不提供替代商业模型的模型权重。[官方说明](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/docs/ruflo-explained.md#2-four-pieces-that-are-easy-to-confuse)

目标用户是已经使用 Claude Code、Codex 或 MCP 客户端的开发者与团队，尤其适合需要分工审查、测试、持久记忆、跨环境协作和执行证据的场景。官方「100+ agents」「self-learning」「enterprise」等表述只作为能力地图，不等同于所有能力默认启用或已经生产验证。

官方主页存在多个入口：npm 指向 `ruv.io`，仓库主页指向独立 ruPro 工作面。本报告只调研 Ruflo 开源产品，不把 ruPro、ruOS 等外围产品的功能、许可证或桌面质量归入 Ruflo 核心结论。

### 核心流程

官方推荐的单机流程是：

1. 在项目中初始化 Ruflo，写入 agents、hooks、memory、MCP 等宿主配置。
2. 用户继续在 Claude Code/Codex 中提出目标；需要结构化分解时，由 GOAP/Workflow 等能力生成 Task 或步骤。
3. hooks/router 检索记忆并选择执行方式，宿主模型和工具完成文件、命令或审查操作；直接 API 路径则由 `agent_execute` 调用配置的 Provider。
4. Task/Workflow/会话状态按需写入本地，用户检查日志、代码 diff、测试命令与结果，而不是只接受 Agent 的完成声明。
5. 需要持续工作时，再启用 Autopilot、Daemon 或 Federation，并配置预算、停止条件、权限与人工复核。[首个任务](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/README.md#run-your-first-task)、[验证边界](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/docs/ruflo-explained.md#13-what-i-verified-and-what-you-should-verify)

**边界**：完整 CLI 初始化与轻量插件安装不是同一功能面，后者不必然安装完整 hooks、项目脚手架或 MCP。能力目录也不等于当前环境已启用或验证成功。

### 功能地图与边界

| 功能域 | 当前形态与成熟度 | 与本议题有关的边界 |
|---|---|---|
| CLI / MCP / Mission Control | 已发布核心入口；Console 可查看 agents/workflows/logs/cost 并控制权限 | 是管理与执行入口，不自动构成中心调度 |
| Task / Goals / Workflow | 已发布；Task 与 Workflow 使用不同对象和存储 | GOAP 的依赖顺序由 Agent 解释，Workflow 是局部持久编排 |
| Swarm / Native Workflow | 已发布多 Agent 协作面；部分 SDK 调度为内存态 | 拓扑、共识和 Agent 数量不能替代持久任务生命周期 |
| Autopilot / Loop / Watchers | 已发布自治入口；CronCreate 为 session-scoped，watchers 随会话停止 | 持续运行依赖宿主心跳或 Daemon，不是独立可靠任务中心。[Loop 边界](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/plugins/ruflo-loop-workers/README.md#L12-L18) |
| Node Daemon | 已发布的跨平台固定 Worker 调度 | 不等同于通用 Task DAG 调度；旧 shell Daemon 仅 Linux/macOS |
| Federation / x.ruv.io | 已发布点对点与开放 swarm 入口；WireGuard mesh 仍有实验和人工运维成分 | 传递消息、状态与资源 Claim，不证明共享持久 Task 池 |
| Managed Agents | 可选云执行，文档标为 beta，部分多 Agent 能力为 research preview | 云容器、文件与 transcript 位于提供商边界。[状态说明](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/plugins/ruflo-agent/README.md#managed-cloud-runtime--anthropic-cloud) |
| AI Team | hosted MCP 的团队任务、记忆和证据记录 | 官方明确不运行 Agent、不执行 shell、不部署或批准外部动作。[边界](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/plugins/ruflo-ai-team/README.md#rufo-ai-team) |
| SDK 本地完整权限 runtime | ADR-116 仍标为 planned | 不能把当前本地 WASM 与云端 Managed backend 外推为该规划已完成 |

### 维护状态与版本演进

**已确认**：截至证据日，最新正式 Release 为 [`v3.88.1`](https://github.com/ruvnet/ruflo/releases/tag/v3.88.1)，发布于 2026-12-22，非 draft、非 prerelease；tag 与 main 顶端均指向 `497369c`。该版本修复项目目录对 npm 安装来源的影响及 `eject` 未实际写文件的问题。

近期与架构和运行有关的少量演进包括：

- [`v3.85.5`](https://github.com/ruvnet/ruflo/releases/tag/v3.85.5) 为 Federation 握手增加可选 hybrid X25519 + ML-KEM，默认关闭。
- [`v3.86.0`](https://github.com/ruvnet/ruflo/releases/tag/v3.86.0) 加入 watchers，并明确其不是 Daemon、会话结束即停止。
- [`v3.87.0`](https://github.com/ruvnet/ruflo/releases/tag/v3.87.0) 与 [`v3.88.0`](https://github.com/ruvnet/ruflo/releases/tag/v3.88.0) 扩展 embedding 配置、恢复下载和 appliance 修复，随后修正 Provider usage 与 embedding 维度等问题。

**维护判断**：项目处于活跃发布、活跃修复状态；但文档与分发一致性仍有债务。例如 [`docs/STATUS.md`](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/docs/STATUS.md) 仍停留在 `ruflo@3.10.2` / 2026-05-25，插件文档中的工具数量、存储位置和生命周期也与当前实现存在差异。因此不能以仓库活跃度替代目标版本核验。

### 生态与反馈

**生态入口**：标准接入是 CLI、MCP、TypeScript SDK 和插件；Mission Control 提供本地观察与控制，Federation/x-gateway 提供跨机入口，AI Team 提供团队共享记录，MetaHarness/eject 支持审计与独立分发。它们分别属于执行、记录、通信和改造层，不能合并理解为一个调度中心。

以下只是围绕跨机、部署和生态接入的公开小样本，不代表普遍发生率：

- [Issue #5156](https://github.com/ruvnet/ruflo/issues/5156) 报告 Federation 1.0.7 子命令均为新进程、缺少 `serve/start/daemon`，使文档中的持续节点路径难以成立；Issue 截止日仍开放，但不能直接外推为 1.0.8 已复现。
- [Issue #5244](https://github.com/ruvnet/ruflo/issues/5244) 记录 Federation `alpha=1.0.3`、`latest=1.0.8` 的分发通道差异；影响使用 `@alpha` 的部署，官方评论称 `@latest` 不受影响。
- [Issue #5029](https://github.com/ruvnet/ruflo/issues/5029) 显示邀请撤销工具与 relay 部署版本仍需协调，说明开放 swarm 的线上运维状态不能仅由仓库代码推断。
- [Discussion #5432](https://github.com/ruvnet/ruflo/discussions/5432) 询问官方离线包，截止日仍无维护者明确答案；它反映离线交付需求，不是已承诺路线图。

## 技术架构调研

### 系统全貌与运行形态

Ruflo 的默认系统边界如下：

```text
Claude Code / Codex / 外部 MCP 调用者
                  │ stdio；可选 HTTP / WebSocket
                  ▼
        本地 Ruflo CLI + MCP tool registry
          ├─ Task / Workflow / Autopilot JSON 状态
          ├─ Agent 执行 ── HTTPS ── 云模型或本地模型端点
          ├─ Node Daemon ── 文件队列 ── 固定维护 Worker
          └─ 可选 Federation ── WSS/HTTP ── Peer 或 x.ruv.io

可选独立形态：浏览器 Chat UI ── 自托管 MCP Bridge ── MongoDB
可选云执行面：Managed Agents / Flow Nexus / hosted AI Team
```

**已确认**：核心 CLI/MCP 不要求 Docker、MongoDB、Redis 或 Ruflo 中心账号。Docker 分为核心 CLI 容器和带 MongoDB 的 Chat UI 自托管栈两种用途，不能用容器形态替代 Windows/macOS 原生工作机说明。[核心 CLI Docker](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/docker/docker-compose.yml)、[Chat UI Compose](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/ruflo/docker-compose.yml)

### 主要组件与核心链路

#### 链路一：目标形成 Task，调用者负责分派和完成

1. 用户或 GOAP planner 调用 `task_create`，规范 Task 写入项目 JSON store。
2. 调用者调用 `task_assign` 指定已注册 Agent，Task 变为 in_progress，Agent store 标记 busy；这一步不是自动选择执行者，也不等于 Agent 已实际运行。
3. Agent 执行是独立调用路径，完成后由 `task_complete` 或 `task_update` 写回进度和结果并释放 Agent 状态。
4. 失败后的 `task_retry` 是人工/上层 Agent 触发的新记录克隆；没有中心后台循环持续驱动该链路。

#### 链路二：Workflow 定义驱动顺序 Agent 调用

1. `workflow_run` 从模板或文件创建 ready 记录，并不立即分派；`workflow_execute` 才锁定状态并开始执行。
2. 执行器按步骤数组解释 task/condition/wait，task 步骤读取指定 `agentId` 并调用模型 Provider。
3. 每步后持久化 `currentStep`、输出和状态；pause 在步骤边界生效，resume 可继续。
4. 任一步失败使整个 Workflow failed；没有自动重试、并行 DAG 或已确认的硬崩溃调和。

#### 链路三：周期或 MCP 触发固定 Worker

1. Daemon 按本地周期定时器，或 MCP `hooks_worker-dispatch` 写入文件队列。
2. 单Daemon 按并发和资源约束运行固定 Worker，结果与历史写回本地状态。
3. 队列项完成后移入 `.processed/`；周期 Worker 崩溃后等下一周期，文件队列在异常中断时可能重放。

这三条链路分别拥有状态与触发语义，没有共同经过统一调度中心。

### 工作对象模型与调度判定

| 对象 | 当前确认形态 | 调度含义 |
|---|---|---|
| Workspace / Project | 项目根目录用于定位 JSON 状态，Git repository/worktree 身份用于 Daemon lease | 是存储与隔离边界，未见独立调度生命周期 |
| Issue | 本次中心调度路径未见持久 Issue 对象 | 不能作为调度输入关系已成立的证据 |
| Plan / Goal | GOAP skill 生成行动序列、逐项调用 `task_create`，并将成功 Plan 写入 `goap-plans` memory namespace | Plan 是规划产物/记忆记录，依赖顺序由 Agent 提示词解释，不是中心拥有的编排对象。[证据](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/plugins/ruflo-goals/skills/goal-plan/SKILL.md#L15-L48) |
| Task | 规范 JSON Task；另有不同的 SDK Task 模型 | 规范 Task 持久但无依赖调度；SDK Task 有依赖但为内存态 |
| Workflow | 持久定义、步骤、currentStep 与运行状态 | 是最接近持久编排对象的部分，但只支持顺序/条件/等待 |
| Swarm / Agent | 保存拓扑、成员、能力、忙碌状态与执行记录 | 可支持协作和手工分派，不自动形成持久任务归属恢复 |
| Claim | Federation 对资源的第一有效声明，支持释放或交接 | 防止资源冲突，不拥有 Task 生命周期或结果。[证据](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/docs/ruflo-explained.md#L354-L378) |

**调度判定**：持久 Task 缺少关系解释和调度器，SDK DAG 缺少持久化，Workflow 缺少通用任务池和崩溃恢复，Daemon 缺少通用 Task 对象，Federation 缺少中心任务账本。因此任何单一局部能力都不足以改变总体分类。

### 主要依赖

- **核心硬依赖**：Node.js 20+、npm 9+、项目目录写权限；实际 Agent 任务另需兼容宿主/执行入口和一个模型 Provider。普通 CLI 不需要管理员权限，全局 npm 目录权限由工作机配置决定。
- **本地状态依赖**：规范 Task/Workflow/Autopilot/Daemon 使用 JSON、文件锁与用户目录，不需要外置数据库。核心最小部署不需要 Docker、MongoDB 或 Redis。
- **模型依赖**：云 API key/账号，或额外安装本地模型后端。没有 Provider 时，模型任务无法执行，但本地状态与非模型工具仍可运行。
- **可选增强依赖**：AgentDB、better-sqlite3、RuVector、ONNX/embedding、keyring 等服务于记忆、学习或加速，不是规范 Task 调度硬依赖。官方 minimal profile 可使用 `npm install -g ruflo@latest --omit=optional` 裁剪。
- **独立 Chat UI 依赖**：仅自托管 Web 栈需要 Nginx/Chat UI、MCP Bridge 与 MongoDB；不能把 MongoDB 算作核心 CLI 的依赖。[Docker 指南](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/ruflo/docs/DOCKER.md)

### 接口形态

- **CLI**：初始化、Task、Workflow、Agent、Daemon、插件与运维入口；CLI 通过共享 MCP handler 执行核心操作。
- **MCP**：标准客户端接入面，默认 stdio；可选 HTTP/WebSocket，默认 localhost:3000，支持 Bearer token。外部工具可直接管理 Task/Workflow，但没有独立 Worker claim 协议。
- **TypeScript SDK**：可嵌入 Swarm/TaskOrchestrator 等能力；其进程内状态不等于连接到一个已运行的中心服务。
- **Federation**：私有 peer 使用 WSS、签名 manifest、信任等级和预算门控；开放 swarm 使用 x.ruv.io/Nostr relay 与签名消息。公开协议文档仍含 draft/proposed 部分，不能把提案当成已实施保证。[协议边界](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/docs/protocol/README.md#L1-L28)
- **云接口**：Managed Agents 使用 Anthropic REST；AI Team、Flow Nexus 和部分云工作面使用各自 MCP/账号体系，均不是核心 Task store 的统一远程协议。

### 持久化方式

| 状态 | 实际所有者与位置 | 证据边界 |
|---|---|---|
| 规范 Task | 项目 `.claude-flow/tasks/store.json`，带文件锁的 JSON 更新 | 非工具描述中所称 `.swarm/memory.db` |
| Workflow | 项目 `.claude-flow/workflows/store.json` | 实际运行不依赖插件 README 所述 `workflows-state` AgentDB namespace |
| Autopilot | 项目 `.claude-flow/data/autopilot-state.json` 与日志 | 保存开关、迭代与来源；任务本体来自其他文件。[证据](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/autopilot-state.ts#L20-L79) |
| Daemon | 项目 `.claude-flow/daemon-state.json` | 保存固定 Worker 历史与周期状态 |
| Worker dispatch queue | 用户 `~/.claude-flow/daemon-queue/<project-key>/` | 按项目哈希隔离，避免仓库自带待执行项 |
| Repository 协调 | 用户 `~/.claude-flow/supervisors/` 与 `leases/` | 同机同用户 worktree 协调，不是共享数据库 |
| 记忆与学习 | 本地 AgentDB/SQLite、RVF、JSON 等按功能选用 | 可选记忆后端不能替代规范 Task/Workflow 的所有权 |
| Chat UI | 部署者 MongoDB 的 conversations、sessions、settings | 属于独立 Web 栈，不是核心 CLI 调度数据库 |
| 云会话与团队记录 | Managed provider、hosted AI Team、Flow Nexus 等各自边界 | 提供商侧留存、区域与删除语义需分别确认 |

**已确认**：Autopilot 可读取 Claude team tasks、项目 swarm-tasks 与文件 checklist；它把 failed、cancelled、skipped 也计入 terminal，因此其「完成度」表示不再待处理的比例，不等于全部成功或通过验收。[任务发现](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/autopilot-state.ts#L253-L345)、[终态定义](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/autopilot-state.ts#L41-L45)

### 通信方式

- 本地宿主与 MCP 主要使用 stdio，不需要入站端口；HTTP/WebSocket 是可选远程/独立服务形态。
- CLI/Workflow 调用模型时使用 HTTPS；是否出网由 Provider 和模型端点决定。
- Daemon 使用进程内定时器，并以五秒文件系统轮询接收 MCP dispatch；没有第三方消息中间件。
- Federation 私有 peer 使用 WSS，私有 mesh 也可通过 HTTP pull；NAT 与网络可达性由 LAN、VPN/Tailscale 或受控公网端点解决。[Federation 指南](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/docs/federation/README.md#L7-L16)
- x.ruv.io 的 roster、claims 和消息跨越工作机边界；Seraphina 只生成分配建议，operator 决定是否发布，不是自动调度命令。[开放 swarm](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/docs/ruflo-explained.md#L354-L378)

### 任务队列

| 队列形态 | 持久性与协调 | 结论 |
|---|---|---|
| 规范 Task store | JSON 持久状态；分派是普通锁定写入 | 无下一任务调度循环、无原子租约、无超时回收 |
| SDK TaskOrchestrator | 内存 Map；优先级/能力过滤，依赖完成后解锁 | 有调度算法片段，无跨进程恢复与中心队列 |
| Daemon 周期队列 | 本地定时器 + 持久 Worker 历史 + 内存 pendingWorkers | 仅固定 Worker；失败后下一周期，不恢复执行现场 |
| Daemon dispatch 文件队列 | 文件持久；单进程防重入；完成后归档 | 崩溃可重放，未证明跨 Daemon 防重复领取 |
| WorkerQueue 服务 | 实际为 InMemoryStore，进程内轮询与重试 | 不是注释所称的真实 Redis 分布式队列，未接入规范 Task |

同机多 worktree 的周期 AI Worker 由 repository supervisor 选出一个进程，heartbeat 超过三分钟或 PID 死亡可接管；workspace lease 十五分钟过期。它们降低固定 Worker 的重复调度风险，但作用域是同机同用户目录，不能扩展解释为跨机器通用任务互斥。[Supervisor 选举](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/services/repo-supervisor.ts#L148-L186)、[Lease 过期](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/v3/@claude-flow/cli/src/services/workspace-lease.ts#L174-L194)

### 部署形态

#### 工作机安装（Windows / macOS）

| 项目 | Windows | macOS |
|---|---|---|
| 主安装路径 | 原生 PowerShell/cmd 使用 `npx ruflo@latest init wizard`，或 `npm install -g ruflo@latest` | 同样支持 npx/npm；另可使用官方 `scripts/install.sh` |
| 运行入口 | Claude Code/Codex 内 MCP、`npx -y ruflo@latest mcp start`、CLI；Node Daemon 可选 | 与 Windows 相同；另有 shell 安装/旧 shell Daemon 路径 |
| 硬依赖 | Node.js 20+、npm 9+、项目写权限；实际任务另需宿主与模型 | 同左；全局 npm 可能受目录权限影响 |
| 后台能力 | 使用跨平台 Node Daemon；旧 shell Daemon 不支持 Windows | Node Daemon；旧 shell Daemon 亦可运行 |
| 网络 | 安装/升级访问 npm；云模型使用出站 HTTPS；stdio MCP 无需入站端口 | 同左；shell 安装器另需 GitHub/jsDelivr |
| 升级 | `npm install -g ruflo@latest`；项目脚手架用 `npx ruflo@latest init upgrade` | 同左 |
| 卸载 | 停止 Daemon、删除实际 npm 包与 MCP 注册；全清理由用户自行核验 | 同左，另需核验 shell 安装器写入内容 |

**已确认**：普通核心 CLI 不需要 sudo；可选 WireGuard/Federation 防火墙安装才明确要求管理员权限。MCP 默认 stdio，主动暴露 HTTP/WebSocket 或 Chat UI 时才需要额外认证与网络控制。

**未决**：官方没有统一说明如何删除 `.claude/`、`.claude-flow/`、用户配置、全部插件、记忆数据库和 npx 缓存。`claude mcp remove` 还需按实际注册名 `ruflo` 或 `claude-flow` 执行，不能只运行一条命令就宣称完全卸载。

**平台缺陷**：CLI 主路径覆盖两个平台，但没有原生桌面安装包；TUI 文档对 Windows/macOS 与 Node 20 的验证不足，离线安装制品和统一清理流程也不完整。源码构建与 Linux 容器可作为补充，不能替代上述工作机结论。

#### 主体功能运行位置

**已确认**：默认是「本地控制面 + 可选云模型」的混合形态。配置、Task/Workflow、记忆索引、调度与工具执行由工作机承担；模型推理通常在提供商云，可改用本地 Ollama/WASM 等路径。核心 CLI 没有必须登录的 Ruflo 账号。

**断网影响（架构推导）**：已安装的 CLI、本地配置、记忆查询、stdio MCP 与非模型工具可继续；未缓存的 npx 安装/升级、云模型、远端 Federation 和云执行不可用。即使配置本地模型，也不能据此认定所有宿主和插件功能都已完整离线验证。

**Local 优先适配**：基础编排无强制厂商云绑定，符合 Local 优先的方向；若选型要求默认完全离线、统一桌面交付和完整本地多 Agent 功能，则默认云模型、宿主账号要求和未验证的插件路径仍是选型缺陷。

#### 云端形态

| 云端/中心组件 | 职责、接口与持久化 | 数据、权限与故障边界 |
|---|---|---|
| 模型 API | Anthropic/OpenRouter 等 HTTPS 推理接口；凭据来自本地配置 | prompt、上下文和工具数据进入提供商账号与保留政策；故障时模型任务失败，本地状态进程仍可运行 |
| Anthropic Managed Agents | 可选 beta 云容器、长任务、动态 workers、云文件和 transcript；REST 创建/控制 session 并写事件 | 需要 API key/beta 权限；云 Agent 的 MCP 必须公网可达，本地 stdio 不可直接复用；会话由提供商组织账号拥有，故障只使云执行失效。[文档](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/plugins/ruflo-agent/README.md#managed-cloud-runtime--anthropic-cloud) |
| Hosted AI Team | `team.ruv.io/mcp` 的 OAuth、tenant 隔离、任务/记忆/证据记录，使用 hosted Firestore | 不执行 Agent 或外部动作；团队记录离开工作机，服务故障不影响本地 CLI，但共享记录不可用。[文档](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/plugins/ruflo-ai-team/README.md#rufo-ai-team) |
| x.ruv.io / relay / Seraphina | 邀请准入的 Nostr relay、签名消息、roster/claims；Seraphina 经 Cognitum gateway 给出协调建议 | 消息与协调数据跨越工作机，密钥留在本地；建议由 operator 发布。gateway/relay 可自托管，但线上留存与撤销部署状态不能仅由源码保证。[自托管说明](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/plugins/ruflo-x-gateway/README.md#self-hosting-a-custom-federation-gateway) |
| Flow Nexus | 独立 `flow-nexus` MCP 的云 swarm、workspace、E2B sandbox 与事件工作流 | 需单独注册/login；不是核心 CLI 硬依赖。当前 Ruflo 文档未充分说明后端区域、IAM、持久化和删除语义，列为未决。[接入说明](https://github.com/ruvnet/ruflo/blob/497369ce8b090225285708bc6aaa2e2f89926465/docs/USERGUIDE.md#getting-started-with-flow-nexus) |
| 自托管 Chat UI / Cloud Run | 浏览器 UI、MCP Bridge、MongoDB；可选 OIDC 与云部署脚本 | Compose 默认绑定回环地址；`MCP_AUTH_TOKEN` 只认证应用到 Bridge，不等于浏览器用户登录，远程部署必须另加 HTTPS 身份代理。部分 Cloud Run 引用文件缺失，不能视为开箱即用生产部署 |

**云端证据边界**：Ruflo 核心未声明闭源，但上述外部服务的内部实现、区域、备份、保留和删除政策不属于本仓库源码可证明范围。AI Team、Managed Agents、Flow Nexus 与开放 swarm 均为可选能力；未启用时，它们不构成核心最小部署依赖。

### 依赖根源与改造边界

**最小可保留核心**：本地 CLI/MCP、JSON 状态与锁、Agent Provider 适配、固定 Worker Daemon。它们可在单工作机上提供任务记录、顺序工作流和局部自动化，无需引入数据库或消息中间件。

**不可仅靠剥离获得的能力**：统一 Task/Plan 对象、持久 DAG、调度时机与执行者选择、失败后的下游策略、跨进程/跨机原子领取、执行租约与恢复、通用结果和检查点账本。这些不是 AgentDB、RuVector 或 Redis 的可选安装问题，而是当前架构缺少统一所有者的问题。

**建议改造边界**：

1. 在 MCP 管理面之下新增独立调度域模型和持久存储，规范 Task 与 Workflow 通过适配器迁入，而非继续扩大两套对象的分歧。
2. 以条件更新/事务实现 Task 原子领取、租约、超时回收和结果写入；外部 Worker 通过明确协议领取，而不是轮询后普通赋值。
3. 为 Workflow 增加启动调和、步骤幂等/重放策略与失败传播规则；将 Daemon 固定 Worker 作为一种执行者，而非把文件队列直接提升为通用调度器。
4. Federation 仅作为签名通信与身份边界；共享 Task 状态必须由明确中心或分布式任务池拥有，Seraphina 建议仍需通过调度器裁决。
5. 保留本地模型和自托管 gateway/relay 选项，将每项云能力做成显式适配器，避免把云 session 或团队记录反向变成核心调度硬依赖。

以上为架构改造范围，不是本专项实施内容。

## 未决项与证据边界

- 本报告以 v3.88.1 官方文档与定点源码为证据，未在真实 Windows 或 macOS 工作机执行安装、升级、卸载和断网测试。
- 未运行 Workflow 崩溃重放、Daemon 文件队列重复领取或跨机 Federation 实验；相关可靠性判断均标明为源码事实或架构推导。
- 文档存在不同版本快照及实现偏差；Task/Workflow 的判断以目标提交中的实际 handler 为准，不以功能宣传或命令参数推断能力。
- Managed Agents、hosted AI Team、Flow Nexus、模型提供商和线上 relay 的数据保留、区域、删除与可用性，需要各自服务资料或运行验证；本仓库不能证明这些内部保证。
- Federation 开放 Issue 针对特定版本和日期，未在 1.0.8 上复现；只作为部署风险样本，不作为普遍故障结论。
- 本次只检查与中心调度、工作机接入和运行边界有关的模块，未展开其他领域插件、遥测、性能 benchmark 或竞品比较；ruPro/ruOS 等外围产品不在本报告主体范围。

## 后续验证建议

1. 在两个平台分别验证干净安装、版本固定、升级、卸载和本地模型断网运行，记录宿主 Agent 的独立账号要求及所有残留路径。
2. 在 Workflow 的 Agent 调用中强制终止进程，确认 running 记录能否通过公开工具恢复，以及当前步骤是否重复产生副作用。
3. 用两个外部 Worker 并发轮询同一 Task，验证重复分派；再验证 Agent 退出后的租约回收与重新排队缺口。
4. 在 Daemon 执行文件队列项时强制终止进程，测量重放语义，并验证多 worktree supervisor 切换期间的重复触发。
5. 对启用的每项云服务记录提示词、文件、记忆、消息和结果的出口、留存与权限策略，再决定 Local 优先部署配置。
