# Mastra 技术产品调研

> updated_by: Qoder - Qoder
> updated_at: 2026-12-27（Asia/Shanghai）
> evidence_window: 2026-12-27；mastra-ai/mastra main@e6a699d373f680dbc07f0c46c717f721b1517555（1.92.0-alpha.19）；@mastra/core@1.91.0（2026-12-18）

## 交付结论

### Mastra 是带 Stateful 执行原语的 Agent／Workflow 框架，不是开箱即用的统一中心调度产品

**已确认**：Mastra 提供 Workflow Run、BackgroundTask、Schedule、Durable Agent、共享存储、PubSub、worker、lease 和 recovery，可组成本地或跨进程 Stateful 执行系统；但它没有统一持有 Project、Issue、Plan、Task DAG 并负责全局 Agent 选择的中心工作模型。[Workflows](https://mastra.ai/docs/workflows/overview)、[Storage](https://mastra.ai/docs/storage)、[Workers](https://mastra.ai/docs/deployment/workers)

**架构判断**：准确定位是「可嵌入应用的 Stateful 工作流与 Agent 执行框架」。默认引擎、evented 引擎、Durable Agent 和 BackgroundTask 各自拥有状态、所有权与恢复机制，不能把这些局部能力叠加后直接称为统一调度中心。Mastra Factory 是同仓但独立的软件交付产品，本报告不把 Factory 的 Issue、Plan 或 work item 归入 Mastra core。[Factory 边界](https://factory.mastra.ai/what-is-factory)

### Run、BackgroundTask 和 Schedule 可有条件持久化；Project、Issue、Plan 和统一 Task 不属于 core 调度模型

**已确认**：Workflow Run 的 snapshot 可保存步骤状态、输出、执行路径和 suspend/resume 数据；BackgroundTask 可保存 status、result、suspension 和 owner lease；Schedule 可保存定义与触发历史。它们能否跨重启取决于所配置的 storage、适配器能力和 persistence policy，未配置 storage 时 main 构造器回退到 InMemoryStore，进程退出即丢失。[Workflow snapshots](https://mastra.ai/docs/workflows/snapshots)、[Background Tasks](https://mastra.ai/docs/harness/background-tasks)、[默认存储回退](https://github.com/mastra-ai/mastra/blob/e6a699d373f680dbc07f0c46c717f721b1517555/packages/core/src/mastra/index.ts#L2087-L2103)

**已确认**：core 没有统一 Project、Issue 或 Plan 工作对象，BackgroundTask 主要绑定 Agent tool call 或其他 namespaced owner，不是任意业务 Task 中心。Workflow 支持顺序、并行、条件、循环和 foreach，但 Dynamic Workflow 顶层 graph 仍按顺序连接，不是通用 `dependsOn` 任意 DAG。[Dynamic Workflows](https://mastra.ai/docs/workflows/dynamic-workflows)、[Dynamic graph 定义](https://github.com/mastra-ai/mastra/blob/e6a699d373f680dbc07f0c46c717f721b1517555/docs/src/content/en/reference/workflows/dynamic-workflow-definition.mdx#L59-L73)

**选型影响**：需要应用内工作流和长任务时可直接使用这些原语；需要跨项目 Issue、通用 Task 依赖、优先级和统一执行归属时，必须在外层新增对象模型和调度规则。

### 默认工作流已支持租约接管，evented 工作流则通过 broker 重投实现跨 worker 推进

**已确认**：默认引擎在支持 run ownership 的存储上持有并续租 Run；启动恢复与周期 recovery loop 会在原执行者停止、lease 过期和 grace 结束后重启中断 Run。旧执行者的后续保存可被 fencing 拒绝，但正在执行的 step 仍可能完成，因此中断 step 会重跑。[Workflow recovery](https://mastra.ai/docs/workflows/overview#recovery-loop)

**已确认**：evented Run 由 orchestration worker 消费事件并推进，未 ack 事件由支持重投的 broker 分配给其他 worker。多实例 evented 执行需要三项条件：可重投未确认事件的分布式 PubSub、带 workflow step guards 的共享存储，以及 evented Agent 所需的共享 server cache；当前分布式 step guards 主要列出 PostgreSQL 和 libSQL。[PubSub requirements](https://mastra.ai/docs/server/pubsub)、[Workers](https://mastra.ai/docs/deployment/workers)

**架构判断**：这构成的是「共享存储 + 对等 worker 的分布式 evented 执行」，不是中心化特权调度服务。recovery-loop leader、schedule CAS winner、run owner 和 thread lease 分别协调局部所有权，没有一个统一调度器解释全部业务对象。

### BackgroundTask 最接近持久任务队列，但 lease 只保证单一提交者，不保证工具只执行一次

**已确认**：BackgroundTask 通过条件更新 claim owner、status 和 lease，支持全局／每 Agent 并发、超时、retry、suspend/resume、优雅关闭回 `pending` 以及死 owner 回收。默认启动和周期扫描会在 lease 过期后恢复；崩溃消耗 retry，优雅部署不消耗 retry。[BackgroundTask recovery](https://mastra.ai/docs/harness/background-tasks#recover-a-task-from-a-dead-owner)

**已确认**：旧 owner 的结果写入带 owner／lease 条件，但工具忽略 `abortSignal` 时可以继续运行；owner 在外部副作用完成后、结果保存前崩溃，也会重放工具。lease 保证的是状态提交所有权，不是外部执行 exactly-once。[BackgroundTask lease](https://mastra.ai/docs/harness/background-tasks#claim-and-renew-a-lease)

### Durable Agent 与 Workers 仍是 Beta，自动崩溃恢复默认关闭且可能重复计费和副作用

**已确认**：Workers 整体标为 Beta；Durable Agent 也为 Beta。普通 `agent.stream()` 不自动获得持久恢复，Durable Agent 默认 `recovery.durableAgents: 'off'`，主要保存 pending、paused、suspended 快照；只有设为 `auto` 后才逐步写 running checkpoint 并在启动时自动恢复孤儿 Run。[Workers Beta](https://mastra.ai/docs/deployment/workers)、[Durable Agent recovery](https://mastra.ai/docs/harness/durable-agents#crash-recovery)

**已确认**：恢复从最后 snapshot 重放，未保存的 tool call 会再次执行，未保存的模型响应会再次请求并计费。run claim 默认每 5 秒续租、15 秒过期；强制接管只发协作式取消，不能回滚外部工作，也不能保证旧工具停止。[Durable Agent ownership](https://mastra.ai/docs/harness/durable-agents#run-ownership)

### 定时调度是 best-effort 发布，不是可靠 occurrence 队列

**已确认**：Schedule 支持 cron 和单次 runAt，多 scheduler 通过 `updateScheduleNextFire` 的 CAS 防止同一 occurrence 被多个实例同时 claim；但 claim 与 publish 不是一个事务，最多三次发布尝试，winner 崩溃或发布失败可跳过 occurrence，跳过的不自动补跑，不同 occurrence 可以重叠执行。[Scheduled Workflows](https://mastra.ai/docs/workflows/scheduled-workflows#delivery-guarantees)、[Scheduler worker](https://mastra.ai/docs/deployment/workers#scheduler-worker)

**已确认**：内建 scheduler 依赖长驻进程的 tick loop；请求结束即冻结的 serverless 环境不能可靠触发。`completed` 只表示 cadence 已耗尽，不证明 Workflow Run 成功。[部署拓扑](https://mastra.ai/docs/workflows/scheduled-workflows#deployment-topology)

**选型缺陷**：需要不丢触发、补跑、统一死信或端到端 exactly-once 时，必须增加持久 outbox、业务幂等键和补账流程；框架没有内建统一 DLQ。

### Windows 与 macOS 都可走 Node 工作流，但没有原生安装包或同等的平台认证矩阵

**已确认**：Mastra 要求 Node.js `>=22.13.0`，也支持 Bun、Deno 和 Cloudflare 运行时。Windows 与 macOS 都可使用 `npm create mastra@latest` 创建项目，通过 `mastra dev` 启动本地 API 与 Studio，`mastra build` 后以 `mastra start` 或 Node 运行自包含 Hono Server。[快速开始](https://mastra.ai/docs)、[部署总览](https://mastra.ai/docs/deployment/overview)、[Mastra Server](https://mastra.ai/docs/deployment/mastra-server)

**证据边界**：官方未提供 Windows `.exe/.msi`、macOS `.pkg` 或 Homebrew 产品安装路径，也未给出两个 OS 分别认证的版本矩阵。相同 npm 工作流不能外推为所有可选 Sandbox、数据库和工具均已双平台验证；手动文档中的 POSIX 命令也需要 Windows PowerShell/WSL 适配。

**选型缺陷**：没有官方 Windows/macOS 卸载指南。npm 包、项目目录、`.mastra/`、本地数据库、Platform 项目和登录凭据是不同生命周期，不能只删除 CLI 就认定清理完成。

### 核心框架可完全本地或自托管，Platform 是可选云服务而非强制控制面

**已确认**：本地开发、生产模式本地 Server 和完全自托管均为正式形态，核心框架不要求 Mastra Platform。当前托管产品名称为 Mastra Platform，旧 Mastra Cloud 已被取代；Platform 可提供托管 Studio、生产 API Server、数据库、Workspace、Connect 和 Gateway。[Deployment](https://mastra.ai/docs/deployment/overview)、[Cloud → Platform](https://mastra.ai/reference/migrations/mastra-cloud)

**Local 优先判断**：核心 Agent、Workflow 和 Storage 可在工作机或私有基础设施运行，不属于云端桌面壳；但默认内存存储不具备重启持久性，生产需配置文件型 libSQL 或外部持久数据库。模型 Provider、工具、数据库、Sandbox 或认证一旦选择远端服务，相应数据和可用性仍依赖网络，官方未承诺默认完整离线运行。[Storage](https://mastra.ai/docs/storage)

**云端边界**：Platform Server 文件系统是临时的，不能将容器内 `file:./mastra.db` 当生产持久化；托管数据库可选 Turso、Neon 或 VPC PostgreSQL。Platform 登录保护托管 Studio，不自动保护应用 API，Server URL 默认可公开，必须单独配置 `server.auth`。[Platform Server](https://mastra.ai/docs/mastra-platform/deploy/server)、[Hosted databases](https://mastra.ai/docs/mastra-platform/database)

### 外部系统可直接调用 Run 与 Schedule API，但不能把专用 worker 当作通用第三方接单协议

**已确认**：Mastra Server 自动暴露 Agent／Workflow REST API，Client SDK 支持 createRun、start、resume、cancel、查询和 Schedule 管理，CLI 与 Studio 也复用服务器 API。因此外部工具可以绕过官方 UI 接入应用定义的调度入口。[Client Workflows](https://mastra.ai/reference/client-js/workflows)、[Server](https://mastra.ai/docs/server/overview)

**改造影响**：Dedicated worker 是部署同一 Mastra 应用并共享 PubSub、storage 和 cache 的对等进程，不是任意 Agent 通过公开协议注册、能力匹配和领取 Task 的服务。需要通用外部 worker 时，应新增业务级领取、心跳、权限和结果协议，或明确把 worker 限定为同应用部署组件。

### 默认认证和双许可证是私有化与再分发的明确边界

**已确认**：未配置认证时，Studio 和 API 默认可公开访问；`server.auth` 可同时保护 API 与 Studio，单独配置 `studio.auth` 不会保护普通 API。Redis／ broker 的访问控制也独立于 API auth。[Auth overview](https://mastra.ai/docs/auth/overview)、[Studio Auth](https://mastra.ai/docs/studio/auth)、[Worker Auth](https://mastra.ai/docs/auth/workers)

**已确认**：仓库采用双许可证，`ee/` 目录之外的大部分代码为 Apache-2.0，`ee/` 为 source-available Mastra Enterprise License。第三方 Provider 的 Studio 登录界面、RBAC、FGA、Agent Builder 和 Agent Identity 在生产需要书面协议与有效 License Key；发布包可能包含被引用的 EE 文件，向第三方分发包含这些文件的产品或镜像需另行处理 EE 许可。[官方 License](https://mastra.ai/docs/license)、[固定许可证映射](https://github.com/mastra-ai/mastra/blob/e6a699d373f680dbc07f0c46c717f721b1517555/LICENSE.md)

## 调研目标

- 判断 Mastra 是否持久拥有工作对象、对象关系、生命周期与执行归属。
- 说明 Workflow、BackgroundTask 和 Agent 的触发、分派、恢复及人工介入。
- 核验 Windows 与 macOS 工作机的安装、接入和完整运行形态。
- 判断 Local 优先适配、Platform 依赖及数据与权限边界。
- 明确架构范式、最小部署成本、运维限制与私有化改造边界。

## 产品调研

### 产品定位与目标用户

**已确认**：正式名称为 Mastra，官方主页为 [mastra.ai](https://mastra.ai/)，官方源码仓库为 [mastra-ai/mastra](https://github.com/mastra-ai/mastra)。核心定位是面向 TypeScript 开发者的 AI 应用、Agent 与 Workflow 框架，可嵌入 React、Next.js、Node 或现有 Web 框架，也可构建独立 HTTP Server。[固定 README](https://github.com/mastra-ai/mastra/blob/e6a699d373f680dbc07f0c46c717f721b1517555/README.md)

目标用户是需要把模型、工具、记忆、显式工作流和长运行 Agent 集成进自有应用的开发者与团队。Mastra Studio 是连接 Server 的浏览器 UI，可本地、自托管或托管运行，不是独立 Agent 运行时；Mastra Platform 是可选在线服务；Mastra Factory 是独立的软件交付产品，三者不能互相替代。[Studio](https://mastra.ai/docs/studio/overview)、[Platform](https://mastra.ai/docs/mastra-platform/overview)

### 核心流程

1. 通过 `npm create mastra@latest` 创建项目，在 `src/mastra/index.ts` 注册 Agent、Workflow、Tool 和 Storage。
2. `mastra dev` 在 `localhost:4111` 同时提供 Studio 与 REST API，开发者直接触发 Agent／Workflow并处理挂起。
3. 需要跨重启时配置文件型 libSQL 或生产持久数据库；需要多进程时，再配置共享 PubSub、cache 和适配器 guards。
4. `mastra build` 生成 `.mastra/output` 自包含 Server，通过 `mastra start` 或 Node 在自有基础设施运行，也可用 `mastra deploy` 发布到 Platform。
5. 生产按需要启用独立 worker、Durable Agent recovery、认证和备份，而不是把开发服务器默认配置直接当成生产保证。[Develop](https://mastra.ai/docs/develop)、[Deployment](https://mastra.ai/docs/deployment/overview)

### 功能地图与边界

| 功能域 | 当前形态与成熟度 | 与本议题有关的边界 |
|---|---|---|
| Workflow / Run | 顺序、并行、条件、循环、snapshot、retry、恢复 | 不是任意业务 DAG；持久与接管依赖存储能力 |
| Evented Workflow | 跨进程事件执行、broker 重投、step guards | Workers 为 Beta；需要共享基础设施；无统一 DLQ |
| BackgroundTask | 持久任务记录、并发、lease、retry、死 owner 回收 | 绑定 tool call／owner；外部工具可重复执行 |
| Durable Agent | checkpoint、claim、人工恢复和可选自动恢复 | Beta；自动恢复默认关闭；重放可重复模型请求与工具副作用 |
| Schedules | 持久 cron／runAt、CAS claim、触发历史 | best-effort；不补跑；serverless 内建 tick 不可靠 |
| Agent / Subagents | 显式 agentId 或 supervisor 模型 delegation | 不是全局优先级、负载和能力匹配调度器 |
| Studio / Client / CLI | 触发、查询、resume、Schedule 管理 | UI 不是状态权威；认证需单独配置 |
| Platform | 可选托管 Studio、Server、数据库和 Workspace | 不是 core 强制依赖；云资源有独立数据与权限边界 |

### 维护状态与版本演进

**已确认**：截至证据日，最新核心稳定 Release 为 [`@mastra/core@1.91.0`](https://github.com/mastra-ai/mastra/releases/tag/%40mastra/core%401.91.0)，发布于 2026-12-18；固定 main 为 `e6a699d`，核心包已进入 `1.92.0-alpha.19`。CLI 稳定版为 `mastra@1.44.1`。项目处于活跃发布和活跃修复状态，但稳定、alpha 与 main-only 改动必须分开。[main 快照](https://github.com/mastra-ai/mastra/commit/e6a699d373f680dbc07f0c46c717f721b1517555)

近期与调度和部署有关的方向性变化包括：

- `1.87` 增加 tenant-aware schedules 和外部 `runScheduleTick`，扩展跨进程调度入口。[1.87.0](https://github.com/mastra-ai/mastra/releases/tag/%40mastra/core%401.87.0)
- `1.88` 增加按 step drain 的滚动部署交接，`1.89` 固定 Run 级配置解析，减少跨服务器恢复和审批后的配置漂移。[1.88.0](https://github.com/mastra-ai/mastra/releases/tag/%40mastra/core%401.88.0)、[1.89.0](https://github.com/mastra-ai/mastra/releases/tag/%40mastra/core%401.89.0)
- `1.90` 扩展持久 Vault 与通知幂等，`1.91` 集中修复 Redis／Valkey Streams 的丢步、接管、重试和关闭行为，并允许清理已确认事件。[1.90.0](https://github.com/mastra-ai/mastra/releases/tag/%40mastra/core%401.90.0)、[1.91.0](https://github.com/mastra-ai/mastra/releases/tag/%40mastra/core%401.91.0)

**版本边界**：main 的 storage v2 默认策略、部分 recovery 修复和 `1.92` alpha 行为不能回溯到 1.91.0；混合版本共同恢复同一批 Run 的兼容性未在本次验证。

### 生态与反馈

标准接入包括 Core SDK、Client JS／React、CLI、Studio、REST、MCP 和 server adapters；存储、PubSub、部署和 Workflow runner 均可替换。`@mastra/temporal` 标为 experimental，不能将 runner 集成目录等同于全部生产成熟。[Workflow runners](https://mastra.ai/docs/deployment/workflow-runners)

以下仅是影响调度、恢复和部署判断的公开小样本，不代表普遍发生率：

- [Issue #34096](https://github.com/mastra-ai/mastra/issues/34096) 在 1.91.0 复现 schedule claim 已推进、publish 未发生且 occurrence 不再重试；维护 triage 将其视为已文档化 best-effort 限制，持久恢复方案仍待批准，不是已修复回归。
- [Issue #32666](https://github.com/mastra-ai/mastra/issues/32666) 记录启动时 scheduler 首次 tick 早于 consumer 订阅导致到期任务丢失；修复已进入 1.90.0，当前 1.91.0 已包含。
- [Issue #33469](https://github.com/mastra-ai/mastra/issues/33469) 涉及冷恢复时 tools 重建失败仍继续执行，部分修复只进入 `1.92.0-alpha.13/.14`；不能宣称 1.91.0 已修复所有相关路径。

## 技术架构调研

### 系统全貌与运行形态

```text
应用代码 / Client SDK / CLI / Studio / 外部 REST 调用者
                         │
                         ▼
              Mastra Server（应用自有进程）
              ├─ Agent / Workflow / Schedule API
              ├─ 默认 engine：当前进程推进 + lease recovery
              ├─ Evented engine：发布 Run／Step 事件
              └─ Storage：Run、Task、Schedule、Thread 状态
                         │
          可选共享 PubSub + Cache + Storage Guards
                         │
              ┌──────────┴──────────┐
              ▼                     ▼
       Orchestration Worker   Scheduler / Background Worker
       （同应用对等进程）       （claim、retry、恢复）
              │
              ▼
       Agent / Tool / 外部模型与业务系统

可选边界：Mastra Platform 托管 Studio / Server / DB / Workspace
```

**已确认**：默认 worker 与 API 同进程，使用内存 PubSub，适合轻量单机但不能从进程崩溃中恢复事件，也不支持多实例 evented 部署。分离部署才把 orchestration、scheduler 和 background processing 放到独立进程。[Workers](https://mastra.ai/docs/deployment/workers)

### 主要组件与核心链路

#### 链路一：默认 Workflow 的持久执行与接管

1. 调用者显式选择 workflow 并创建 Run，默认引擎在当前进程逐步执行。
2. snapshot 保存步骤状态、输出和路径；支持 ownership 的存储同时记录 Run lease。
3. 进程崩溃后，启动恢复或 recovery-loop leader 在 lease 过期后接管；旧 owner 的保存被 fencing 拒绝。
4. 中断 step 重跑，业务必须使用 `workflowId + runId + stepId + effect/item` 等幂等键约束副作用。[Workflow recovery](https://mastra.ai/docs/workflows/overview)

#### 链路二：evented Run 的跨 worker 推进

1. Run 初始为 `pending`，事件写入分布式 PubSub；consumer group 中的 orchestration worker 领取后改为 `running`。
2. worker 每步写 storage guards 并 ack；未 ack 或失联 worker 的事件由 broker reclaim／redeliver。
3. 另一 worker 从持久状态继续，已保存结果的 step 可被 guard 去重，未保存的 step 仍可能重放。
4. Redis／Valkey 默认 `maxDeliveryAttempts=5`，没有内建统一 DLQ；外部副作用仍需幂等。[Redis Streams](https://mastra.ai/reference/pubsub/redis-streams)、[Valkey Streams](https://mastra.ai/reference/pubsub/valkey-streams)

#### 链路三：Schedule 或人工输入触发工作

1. scheduler 通过 CAS claim 到期 occurrence，再发布启动事件；orchestration 或默认引擎负责实际 Run。
2. 人工审批和工具挂起由应用、Studio、Client 或 REST 提供 `resumeData` 并调用 resume，框架不自行决定审批结果。
3. 自定义 webhook／业务事件可调用 Workflow 或 Agent；共享 PubSub 是内部传输，不自动成为业务输入的 system of record。[Suspend and Resume](https://mastra.ai/docs/workflows/suspend-and-resume)

### 工作对象与任务关系

| 对象 | 实际形态 | 调度意义 |
|---|---|---|
| Workspace | 运行期文件／sandbox；持久性由 provider 决定 | 不是统一持久工作容器；外部 filesystem 可延长文件生命周期 |
| Project | Platform 资源或 Factory 配置概念 | 不是 core 统一调度实体 |
| Issue / Plan | core 无统一对象；属于 Factory 等上层应用 | 不进入 core Run／Task 调度 |
| BackgroundTask | 可持久 status、result、suspension、owner、lease | 支持局部任务队列与恢复，不是任意业务 Task DAG |
| Workflow | 代码注册定义；Dynamic Workflow 可在支持的存储中持久化 | 提供结构化编排，不自动提供业务依赖模型 |
| Run | 条件持久的执行记录与 snapshot | 默认／evented 引擎的执行与所有权单位 |
| Schedule | 持久定义、next fire 和 trigger history | 产生 Run，不证明每次 occurrence 已发布或成功 |
| Thread / Signal | Agent 会话与路由状态 | thread lease 是 legacy 局部协调，不是通用工作流调度 |

### Agent 分派与连续性

外部调用通常显式指定 `agentId`，Workflow step 也显式引用注册 Agent。Supervisor 模式由父模型根据 instructions 和 subagent description 决定 delegation，属于 Agent loop 内的模型路由，不是中心调度器按全局规则选择执行者。[Subagents](https://mastra.ai/docs/subagents)

跨进程转移的是持久 Run、snapshot 和 step 状态，不是 JavaScript 调用栈、闭包或单次请求上下文。其他进程必须注册相同 Agent、Tool 和配置；per-call hooks、auth context 和非静态 executor 不一定随恢复重建。evented orchestration worker 还可通过 HTTP 把实际 step 执行交回 API，因此“worker 接管”不必然意味着业务代码迁移到该 worker。[Workers](https://mastra.ai/docs/deployment/workers)

### 主要依赖

- **基础运行时**：Node.js 22.13+，或官方列出的 Bun、Deno、Cloudflare；TypeScript 项目使用 npm／pnpm／yarn／bun 包管理。
- **最小本地持久化**：文件型 libSQL；默认可不启动独立数据库，但必须显式配置才能跨重启。
- **生产状态**：推荐持久 PostgreSQL 等共享数据库；schedules、fencing、step guards、storage v2 和 pending-signal sharing 是不同适配器能力，不能由“支持 Mastra Storage”一并推导。
- **跨进程 evented**：可重投的 PubSub、支持 guards 的 storage、共享 cache；Redis／Valkey Streams 可提供传输、consumer group、重投和 lease，但不替代业务状态数据库。
- **模型与工具**：由应用选择 Provider 和业务集成，网络与凭证边界独立于 Mastra 部署位置。
- **长驻调度**：内建 cron 需要持续运行的 Node 进程；serverless 需要外部调度入口或其他 runner。

### 接口形态

- **Core SDK**：注册 Agent／Workflow，createRun、start、stream、resume、restart、recover 和 BackgroundTask 管理。
- **REST**：应用 Agent／Workflow／Schedule API 与自定义路由；Swagger／OpenAPI 可用于检查具体应用接口。
- **Client SDK**：`@mastra/client-js` 和 `@mastra/react` 调用 Server，不替代 Core SDK；Responses／Conversations 适配仍有 experimental 边界。
- **CLI**：dev、build、start、worker、studio、API workflow 操作和 Platform deploy；自托管 auth 与 Platform token 是不同体系。
- **Studio**：通过同一 Server API 触发、查看和恢复 Run，可独立连接本地或远端 Server。
- **鉴权**：Simple Auth、JWT、custom 和第三方 Provider；worker 调 API 使用 Bearer token，broker 另需自身 ACL。RBAC／FGA 涉及 EE 生产许可。[Auth](https://mastra.ai/docs/auth/overview)

### 持久化方式

Storage 按域拆分，与本议题直接相关的包括 `workflows`、`backgroundTasks`、`schedules`、`threadState` 和 `memory`。本地推荐文件型 libSQL，生产推荐持久数据库，多进程必须共享合适存储；Composite Store 可把不同域路由到不同后端。[Storage](https://mastra.ai/docs/storage)

**已确认**：run fencing 的适配器范围大于 evented step guards。Redis／Valkey 可支持 run fencing，不代表其满足分布式 evented step guards；后者当前主要列出 `@mastra/pg` 和 `@mastra/libsql`。storage v2 默认策略也不能跨版本和适配器一概推定。[PubSub](https://mastra.ai/docs/server/pubsub)

### 通信方式

默认使用进程内 EventEmitterPubSub；多进程 evented 使用 Redis Streams、Valkey Streams 或其他支持 pull／redelivery 的 PubSub。Redis Streams 使用 consumer group 和 `XREADGROUP`，worker 通过 heartbeat／extend 维持长事件所有权，失联后由 reclaim 重投。[Redis Streams](https://mastra.ai/reference/pubsub/redis-streams)

客户端与 Server 使用 HTTP／流式响应，worker 在拆分部署中也可通过 HTTP 调用 step execution endpoint。thread lease 用于 signal 路由和会话单所有者协调，官方已标为 legacy；它不是通用调度通信层，进程内 signal queue 也可能在崩溃时丢失。[Signals across processes](https://mastra.ai/docs/signals/running-across-processes)

### 任务队列

Mastra 存在多组局部队列，而非单一权威任务池：

- **默认 Run**：持久状态与 lease ownership，boot／recovery loop 负责停止执行者的恢复。
- **Evented Run**：PubSub consumer group 负责领取与重投，storage guards 负责部分重复写入防护。
- **BackgroundTask**：条件 claim、owner lease、并发与 backpressure，死 owner 扫描和 retry。
- **Schedule occurrence**：CAS 防多 scheduler 同时 claim，但 claim＋publish 非事务。
- **Durable Agent**：独立 claim、fencing 和 opt-in recovery，不与普通 Agent 自动共享保证。

**统一边界**：这些机制整体提供 at-least-once 倾向的执行语义。lease、fencing 和 guards 能减少冲突写入，却不能阻止模型、工具和业务外部副作用重复，也没有跨所有引擎的统一 timeout、重试、DLQ 或全局执行者选择。

### 部署形态

#### 工作机安装（Windows / macOS）

- **安装**：两个平台均以 Node 22.13+ 和 `npm create mastra@latest` 为入口，无原生桌面安装包；项目依赖安装在本地目录，通常不需要全局 CLI。
- **开发入口**：`npm run dev` 或 `npx mastra dev`，默认 `localhost:4111` 同时提供 API 与 Studio。
- **生产入口**：`mastra build` 后用 `mastra start` 或 `node .mastra/output/index.mjs`；持续 worker 和 cron 需要长驻进程。
- **权限**：没有统一 sudo／管理员要求，实际取决于全局 npm 目录、项目文件、数据库、Sandbox 和网络绑定；生产容器通常需显式设置监听地址。
- **网络**：依赖下载、云模型、远端工具／数据库和 Platform 部署分别需要网络；本地 Server 不等于这些依赖全部本地。
- **升级**：通过包管理器升级 `mastra`／`@mastra/core`，涉及存储变化时执行官方迁移；不能混用 1.91 与 1.92 alpha 的恢复语义。
- **卸载**：官方无双平台完整卸载指南；需分别处理项目包、全局 CLI、`.mastra`、数据库、Platform 资源和 `~/.mastra/credentials.json`。

#### 主体功能运行位置

核心 Agent、Workflow、Worker 和 Storage 可在 PC 本地或完全自托管环境运行，符合 Local 优先的框架要求。默认内存存储只适合测试；完整本地持久化需文件数据库，完整本地可用性还取决于模型、工具和认证是否同样本地可达。

#### 云端形态（如存在）

Mastra Platform 可托管 Studio 和生产 Server，并提供环境、部署历史、托管数据库、Workspace、Connect 和 Gateway。`mastra deploy` 在本地构建和预检后上传产物，Platform 承担构建部署与运行；其文件系统临时，生产状态需托管或外部数据库。[Platform deployment](https://mastra.ai/docs/mastra-platform/deploy/overview)

Platform 组织成员与 Access Token 管理云资源，但应用 API 的认证仍由 `server.auth` 决定。专用 worker 等托管能力可能有逐步开放和 Persistent Server 限制，不能假设所有项目默认可用持续后台执行。[Platform Server](https://mastra.ai/docs/mastra-platform/deploy/server)

### 依赖根源与改造边界

**可直接复用**：应用内 Agent／Workflow、持久 Run、BackgroundTask、Schedule、Client API，以及按适配器能力选择的 lease／recovery。单机最小成本是 Node + 文件型 libSQL；跨进程成本则上升到共享数据库、PubSub 和 cache。

**需要新增的统一调度职责**：Project／Issue／Plan／Task 对象、任意依赖 DAG、优先级、业务执行者能力模型、统一队列视图、可靠 occurrence outbox、跨引擎 DLQ，以及端到端副作用去重。把调度逻辑写成一个普通 Agent 节点不会自动获得这些中心职责。

**外部接入**：管理面可直接使用 REST／Client SDK；执行面若采用 Mastra dedicated worker，应把它视为同应用基础设施组件。若要第三方 Agent 自由领取工作，需另建公开 worker 协议、鉴权、租约、心跳和结果所有权，而不是复用内部 PubSub 就完成接入。

**私有化许可**：Apache 核心可自托管，但生产启用 EE 功能或向第三方分发含 EE 文件的产品时，必须单独审查 Enterprise License 和书面协议；不能用 npm 包可下载推断所有功能均可无限制生产使用。

## 未决项与证据边界

- 本报告基于官方文档、固定源码、Release 和公开 Issue，未执行安装、集群故障注入或网络分区验证；lease 接管延迟、时钟偏差和连续崩溃行为仍需运行验证。
- main 为 `1.92.0-alpha.19`，稳定版为 `1.91.0`；报告已区分两者，但未验证混合版本共同恢复同一批 Run 的兼容性。
- 未逐一运行所有 Storage 适配器。持久化、run fencing、step guards、storage v2 和 pending-signal sharing 必须按目标版本逐项核验。
- Workers、Durable Agents 为 Beta，部分 client API 和 runner 为 experimental；文档中的能力目录不等于生产成熟度承诺。
- 官方未提供 Windows／macOS 等价认证矩阵、完整卸载指南或默认完整离线保证，这些均保持未决。
- 公开 Issue 是有限样本；开放、关闭或 alpha 修复状态不能外推为当前稳定版的普遍表现。
- 本报告未把独立 Factory 的 Issue／Plan／work item 能力并入 Mastra core，也未展开 Platform 的非调度服务。

## 后续验证建议

1. 固定 `@mastra/core@1.91.0`，在 Windows 与 macOS 分别验证创建项目、文件型 libSQL、构建、升级、凭据清理和目标工具链。
2. 对默认 Workflow 注入进程崩溃和事件循环阻塞，测量 lease 过期、recovery-loop 接管和旧 owner fencing，并验证业务幂等键。
3. 使用 PostgreSQL + Redis／Valkey + 共享 cache 验证 evented worker takeover、连续崩溃、delivery 上限和无 DLQ 时的运营处置。
4. 分别验证 BackgroundTask 的优雅关闭、崩溃 retry、死 owner 扫描和工具忽略 `abortSignal` 时的重叠副作用。
5. 对 Durable Agent 比较 recovery off／auto，确认 checkpoint 写放大、模型重复计费和工具重放，再决定是否启用自动恢复。
6. 在 schedule claim 后与 publish 前注入故障，验证 occurrence 丢失、重复发布和重叠执行；若业务不允许，增加持久 outbox 与人工补跑。
7. 部署前逐项确认目标适配器能力、Server／Studio／broker 认证覆盖及 EE 功能与分发许可，不以默认配置上线。
