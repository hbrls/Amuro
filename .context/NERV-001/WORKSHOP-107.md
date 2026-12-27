# Paca 技术产品调研

> updated_by: Qoder - kimi-k3.1-pro-cp
> updated_at: 2026-12-28 10:57:41 +0800
> evidence_window: 2026-12-28；Release v0.24.0（2026-12-23）与 master 6ae5672b75fc0238cb587b5327ee4d5674a13559（2026-12-27）；架构结论以该 master 快照为准

## 交付结论

### Paca 具备中心化 Stateful 调度能力，但不是通用自治多 Agent 编排器

**已确认。** Paca 在 PostgreSQL 中持久拥有 Project、Task、任务关系、Sprint、Automation、Automation Run、Agent Conversation 和执行待派发记录。当前 Automation 是项目级 `active/inactive` 的 Trigger–Condition–Action 有向图，能够依据任务事件、前序完成、到期时间、Cron、Webhook 和 Sprint 事件推进任务或唤起指定 Agent，符合本专项对 Stateful 调度的判定基准，而非仅在 Task 到达后启动一次执行。[Automation 领域模型](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/services/api/internal/domain/automation/entity.go)

**边界。** 核心执行者由人工分派、Automation 的 `update_task` 或 `trigger_ai_agent` 明确指定；它不是多个空闲 Agent 自主争抢统一任务池的分布式调度器。可选 Jev 提供智能分派，但属于上层增值能力。Agent 间委托子任务仍列为 v1.0 后的探索项，不能按现成功能计算。[ROADMAP](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/ROADMAP.md)

### 调度状态可跨重启恢复，但传输重试、业务重试和原执行恢复是三种不同能力

**已确认。** API 内的 Automation worker 使用 Valkey Stream consumer group 接收事件，在 PostgreSQL 中记录 Run、RunStep、Agent 等待和定时等待。未确认消息由 `XAUTOCLAIM` 在空闲 60 秒后回收，采用至少一次投递，重复失败的消息进入死信流；Agent 待派发队列则保存在 PostgreSQL，通过条件状态认领和行锁协调并发。[Automation Consumer](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/services/api/internal/worker/automation_consumer.go) [Stream Reclaimer](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/services/api/internal/worker/stream_reclaim.go) [Agent Queue Service](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/services/api/internal/service/agent/agent_service.go)

**限制。** Agent 进程退出后，心跳和对账机制会把遗留执行标为 `orphaned` 等失败原因；非 Chat 的失败或停止会话可人工 retry，但不是从原进程检查点无缝续跑。Automation 遇到 Agent `failed/stopped` 会失败该节点并停止该分支，不能把这理解为自动业务故障转移。[Agent Runner](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/ai-agent/agent-runner-service.md) [Conversation API](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/ai-agent/api-design.md)

**定时语义差异。** Cron 会把停机期间错过的多次 occurrence 合并为一次，并在执行前记录触发时间；due-date 也在执行前记录，二者偏向 at-most-once，崩溃点可能导致该次业务动作未执行。它们与 Stream 的至少一次重试不能混为一谈。[Cron Scheduler](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/services/api/internal/worker/cron_scheduler.go) [Due-date Scheduler](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/services/api/internal/worker/due_date_scheduler.go)

### Windows 与 macOS 均为正式接入端，但完整中心服务只承诺 Linux 服务器

**已确认。** 两个平台都可使用浏览器、MCP 和原生 `paca` CLI；CLI 的 ACP bridge 能在工作机项目目录运行本地编码 Agent。macOS 有 darwin amd64/arm64 安装脚本，Windows 使用 Release `.zip`。但未发现官方 Windows/macOS 原生桌面中心、生产安装包或完整中心服务支持；生产文档明确为“Linux server with Docker”，Kubernetes 是另一种中心部署形态。[Getting Started](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/guides/getting-started.md) [CLI](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/apps/cli/README.md) [CLI Installer](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/scripts/install-cli.sh)

**选型缺陷。** 若“Local 优先”要求完整调度与数据面直接运行在 Windows/macOS 工作机上，Paca 不满足；它满足的是“自托管中心 + 工作机本地执行”的混合形态。开发 Compose 可在通用 Docker 环境启动，但文档将其定位为贡献者开发环境，不能据此宣称正式工作机支持。[Local Development](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/guides/local-development.md)

### 自托管不等于离线；官方没有 Paca 托管云，但外部服务会形成实际数据边界

**已确认。** 官方 FAQ 明确表示没有 hosted cloud，任务、账号、权限、Automation 和执行历史由用户部署的中心持有，核心源码以 Apache-2.0 公开。托管云选项仍在路线图的探索阶段。[官网](https://paca-ai.org) [LICENSE](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/LICENSE)

**混合边界。** 可选的外部 PostgreSQL、Redis/Valkey、S3、SSO、Git 提供商和 LLM 提供商会分别接收其职责所需数据。`llm` Agent 的密钥由中心加密保存并注入沙箱；ACP Agent 的模型登录和 Git 凭据留在工作机，Paca 不获取这些凭据，但任务提示、对话事件和结果仍会经 bridge 返回中心。[Agent Overview](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/ai-agent/overview.md)

**故障影响。** 中心或网络不可用时，Web、MCP、任务管理和新执行分派不可用；ACP bridge 虽会自动重连，但离线时的新分派会失败为 `bridge_offline`，不能把本地 CLI 的存在视为完整离线产品。

### 可以跳过官方客户端直接接入调度中心，ACP 则是“中心唤起工作机”而非“工作机自主领任务”

**已确认。** 第三方可直接调用 `/api/v1` REST，使用个人、Agent 或 service-account API key，由同一套 IAM 鉴权；MCP 只是 REST 的协议适配层。创建任务、修改分派、配置 Automation 和触发 webhook 均不必经过官方 Web UI。[Authorization](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/architecture/authorization.md) [MCP](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/apps/mcp/README.md)

**接入语义。** ACP bridge 主动向 Agent Runner 建立认证 WebSocket，中心再把 `start_turn` 推送给它；本地进程通过 ACP stdio 被唤起，事件流回中心。第三方若要替代官方 bridge，需要实现该 WebSocket 协议、OAuth/bridge token、ACP 会话与事件语义，而不是实现一个简单轮询客户端。[CLI Architecture](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/architecture/cli.md)

### PostgreSQL 与 Valkey 是调度硬依赖，Agent Runner 的容器控制权限也是当前硬边界

**已确认。** PostgreSQL 是系统记录，Valkey 同时承担事件 Stream、Pub/Sub、短期协调状态和调度锁，不能在不重写调度与通信核心的前提下剥离。RustFS/S3 主要承载文件对象；外部 PostgreSQL、Redis/Valkey 和 S3 可以替换捆绑实例。Jev、Git、SMTP 和其他插件不是最小调度核心的必需项。[Architecture Overview](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/architecture/overview.md) [Deployment](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/deploy/README.md)

**改造边界。** 即使只用 ACP，当前官方 Agent Runner 仍以 Docker/Kubernetes 为运行基础；社区已提出无 Docker socket 的 ACP-only 模式，维护者认可方向，但截至证据窗口未见落地 Release。[Discussion #994](https://github.com/orgs/Paca-AI/discussions/994) 因此，仅接入工作机执行并不意味着可以把中心缩减成无容器控制权限的轻量服务。

### 项目高度活跃，但 0.x 快速演进与恢复类反馈要求先做题述场景验证

**已确认。** 最新 Release 为 [v0.24.0](https://github.com/Paca-AI/paca/releases/tag/v0.24.0)（2026-12-23），master 在 2026-12-27 仍有合并；v0.23 强化中断会话重试和 Remote MCP，v0.24 增加配置 bundle 并继续修复会话回收。项目创建和版本演进都较新，且旧 Workflow 文档已被明确标记为 superseded，调研不能混用旧架构。

**反馈边界。** 近期样本反复出现 Runner 重启、静态环境会话卡死和 ACP 资源回收主题；[#1182](https://github.com/Paca-AI/paca/issues/1182) 在证据窗口仍报告 Kubernetes 静态环境竞态。它们不能证明所有部署不稳定，但与本专项的恢复结论直接相关，应转化为部署前验证项而非忽略。

## 调研目标

- 判定是否具备持久工作对象、关系、生命周期与执行归属的 Stateful 调度。
- 说明 Task 依赖、执行者选择、队列、失败及重启后的推进方式。
- 核验 Windows/macOS 工作机安装、接入和权限边界。
- 判断本地、云端或混合形态及 Local 优先适配程度。
- 识别硬依赖、直接接入方式、私有化改造范围与风险。

## 产品调研

### 产品定位与目标用户

Paca 是开源自托管的 AI-native Scrum/Scrumban 项目管理和协作平台，让人员与 AI Agent 在同一项目、任务板和文档空间中承担工作。目标用户是希望把任务管理、自动化和编码 Agent 纳入同一工作流的软件团队，尤其是需要自行控制数据、权限和执行基础设施的团队。[官网产品说明](https://paca-ai.org)

正式名称为 **Paca**；[官方主页](https://paca-ai.org)、[官方源码仓库](https://github.com/Paca-AI/paca)均明确，核心仓库采用 Apache-2.0。当前快照可见 Web、API、Realtime、Agent Runner、MCP、CLI 和部署资产，未发现独立闭源核心；该判断不覆盖用户自行安装的第三方插件。

### 核心流程

1. 团队在中心创建 Project，配置 Task 类型、状态、成员和 Sprint，在 Backlog 或 Sprint 中建立 Task、Epic 与子任务。
2. 人员直接工作，或通过分派、评论提及、Chat、Automation 唤起 Agent。API 先创建 Conversation，再按 Agent 并行度立即分派或进入持久等待队列。
3. Agent 在中心沙箱、静态环境或工作机 ACP CLI 中执行；Conversation Event、状态和回复写回中心，看板通过 Realtime 更新。
4. Automation 可等待 Agent 终态后继续后续节点；人员检查结果、修改状态并进行下一轮 Plan–Act–Check–Adapt。

这条链路表明，Agent 是项目成员和执行者，API/Automation 才拥有工作记录和调度状态；单次 MCP 对话本身不是调度中心。[Agent Overview](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/ai-agent/overview.md)

### 功能地图与边界

| 对象或能力 | 当前真实形态 | 对调度的意义 |
| --- | --- | --- |
| Workspace | 产品中的单实例工作空间边界；当前 schema 未见独立 `workspaces` 表 | **合理推导：**更像部署与账号、角色、项目的共同边界，不是多租户调度对象 |
| Project / Project Group | 持久项目及项目分组，拥有成员、状态、视图和 Automation | 工作归属和权限边界 |
| Initiative | 持久的工作空间级成果对象，可跨项目链接 Epic/Task | 规划与进度汇总，不是编排 Plan；跨项目依赖仍属后续阶段。[Initiatives](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/architecture/initiatives.md) |
| Task / Epic / Subtask | 持久工作对象；Epic/Subtask 是系统 Task 类型，支持父子关系和多执行人 | 核心工作记录 |
| Issue | 内部工作项统一为 Task；Git 提供商 Issue 是外部读取和触发对象 | 不应把外部 Issue 当作中心调度对象 |
| Plan | 未发现独立持久 Plan 调度对象；Plan 主要是 PACA 循环阶段或文档内容 | 文档或 Initiative 不能替代任务图与生命周期 |
| Sprint | 持久 `planned/active/completed` 对象，Task 可归属 Sprint | 时间盒与工作分组，不等同于依赖调度 |
| Automation | 当前统一 Trigger–Condition–Action 图，持久 Run/RunStep | 事件、依赖、定时和动作编排核心 |
| Agent / Conversation | Agent 是账号和项目成员；Conversation 是一次触发执行，事件持久化 | 执行归属、进度和结果 |
| 多 Agent 委托 | v1.0 后探索项 | 当前不能据此推断自治分层编排 |

旧 `automation-workflows.md` 所述“节点包装既有 Task 的 Workflow”已被当前 Automation 取代；本报告仅把其中仍被当前代码沿用的概念作为历史背景，不作为现行接口依据。[旧文档的废止说明](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/architecture/automation-workflows.md)

### 维护状态与版本演进

**维护活跃。** [v0.24.0](https://github.com/Paca-AI/paca/releases/tag/v0.24.0) 于 2026-12-23 发布，[master 快照](https://github.com/Paca-AI/paca/commit/6ae5672b75fc0238cb587b5327ee4d5674a13559)于 2026-12-27 仍有合并。近期与本专项相关的方向包括：ACP 工作机接入、静态环境、统一 `paca` CLI、持久队列与中断恢复、Remote MCP、配置 bundle，以及 Automation 从旧 Workflow 向通用图执行演进。

**成熟度边界。** 版本仍为 0.x，apidocs、官网版本标记和部分旧架构文档存在滞后；本报告对现行 Automation 以官方文档指定的领域定义和定点 worker 证据为准。活跃提交证明维护节奏，不等于生产稳定性或接口已经冻结。

### 生态与反馈

官方接入与扩展入口包括 `@paca-ai/paca-mcp`、原生 `paca` CLI、ACP、Agent Skills、REST/Webhook、WASM 后端插件与前端模块、Docker Compose 和 Helm；公开社区入口为[组织级 Discussions](https://github.com/orgs/Paca-AI/discussions)及仓库 Issues。

与改造相关的样本主题如下，均只代表 2026-09 至证据窗口的抽样，不代表全量用户：

- **恢复与多副本风险：**[#1106](https://github.com/Paca-AI/paca/issues/1106)、[#1139](https://github.com/Paca-AI/paca/issues/1139)等涉及会话卡住和回收；[#1182](https://github.com/Paca-AI/paca/issues/1182)仍报告 Kubernetes 环境竞态。
- **精简运行依赖：**[Discussion #994](https://github.com/orgs/Paca-AI/discussions/994)请求 ACP-only、无 Docker socket Runner，说明该需求尚不能按已交付能力计算。
- **依赖替换：**[#478](https://github.com/Paca-AI/paca/issues/478)推动外部 PostgreSQL、Valkey、对象存储和反向代理支持；当前文档已允许替换有状态组件，但升级脚本会沿用既有拓扑，迁移队列和配置仍需自行验证。

## 技术架构调研

### 系统全貌与运行形态

```text
Browser / MCP / paca CLI / third-party REST client
                       │ HTTP / Socket.IO
                       ▼
                 Caddy gateway
                       │
              ┌────────┴─────────┐
              ▼                ▼
        Go API + workers    Node Realtime
              │                ▲
              ├───────────────┬┴───────────────┐
              ▼               ▼                ▼
         PostgreSQL         Valkey        S3 / RustFS
       system of record   events/locks      objects
              │               │
              │               ▼
              │          Go Agent Runner
              │               │
              │       ┌───────┴──────────────┐
              │       ▼                      ▼
              │   Docker/K8s sandbox    authenticated WebSocket
              │   Goose / CLI env              │
              │                                ▼
              │                    Windows/macOS paca agent bridge
              │                                │ ACP stdio
              │                                ▼
              │                         local coding CLI
              └──────── Conversation state/events ────────┘
```

API 是业务规则和大多数持久状态的所有者；Realtime 不拥有业务状态；Agent Runner 是例外，直接写 Conversation 状态与事件。Web 和 MCP 都是客户端，不是调度状态所有者。[Service Boundaries](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/architecture/service-boundaries.md)

### 主要组件与核心链路

| 组件 | 职责与运行位置 |
| --- | --- |
| `apps/web` | 中心 Web UI，任务、Automation、成员、执行监控和权限管理 |
| `services/api` | 中心 Go 服务，REST、IAM、业务事务、Automation worker、定时器和 Agent 队列 |
| `services/realtime` | 中心 Node 服务，把授权后的变化通过 Socket.IO 推给客户端 |
| `services/agent-runner` | 中心 Go 执行器，消费 Agent trigger，管理沙箱或向工作机 bridge 分派 |
| `apps/mcp` | 工作机或服务端的无状态 MCP→REST 适配器 |
| `apps/cli` | Windows/macOS/Linux 原生管理 CLI 与 ACP bridge |
| PostgreSQL / Valkey / S3 | 分别承担系统记录、事件与协调、文件对象 |

**链路一：依赖触发 Automation。** Task 状态变化写入活动流；Automation worker 读取权威 Task，匹配 Trigger，创建 PostgreSQL Run 并逐节点执行。`predecessor_done` 对显式 `WatchedTaskIDs` 重新查询，只有全部处于 `done` 类别才触发；条件与动作可更新任务、创建子任务、调用 API 或唤起 Agent。RunStep 记录每个节点结果。

**链路二：Agent 执行并回写。** 新增 Agent assignee 或 Automation 指定 Agent 后，API 创建 Conversation 和 trigger；无容量时写 `agent_pending_triggers`，有容量时原子认领为 running 并写 Valkey trigger stream。Runner 执行后写 PostgreSQL 事件和终态，终态同时推进 Agent 队列并恢复等待中的 Automation。[Agent Queue Consumer](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/services/api/internal/worker/agent_queue_consumer.go)

**链路三：工作机 ACP。** 用户在项目目录启动 `paca agent bridge`，bridge 与 Runner 建立认证 WebSocket。中心的任务触发到达后，bridge 启动本地 ACP CLI，回传消息、工具调用和状态；停止命令反向传递为 `session/cancel`。本地代码、模型登录和 Git 凭据不进入中心沙箱，但本地进程拥有当前 OS 用户的文件权限，并未被 Paca 沙箱隔离。[CLI](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/apps/cli/README.md)

### 工作对象、任务关系与生命周期

**对象归属。** Task 具有 UUID、项目内递增编号、类型、状态、Sprint、父任务、报告人、多执行人、日期、优先级和自定义字段；状态由项目自定义，但类别固定为 `backlog/refinement/ready/todo/inprogress/done`。人工、Agent、REST 或 Automation 的 `update_task` 都能推动状态，未发现一个脱离项目配置的统一全局状态机。[Database Schema](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/architecture/database-schema.md)

**关系。** Task 支持父子以及 `blocks/is_blocked_by/relates_to/duplicates/is_duplicated_by`。Gantt 的依赖箭头与排期冲突是关系呈现；真正触发后续工作的是 Automation 的 `predecessor_done` 或其他 Trigger，而不是“存在 blocks 边”就自动形成完整 DAG 调度。

**前序完成。** `predecessor_done` 每次基于当前 Task 状态重新求值，不持久保存 join 计数。前序失败、取消或重新打开不会由该 Trigger 自动派生 skip、terminate 或回滚；项目需用状态事件、条件和动作显式建模这些策略。它也不会自行改变下游状态或执行人，后续动作才负责这些变更。[Automation Entity](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/services/api/internal/domain/automation/entity.go)

**执行者选择。** 普通 Task 可有多个 assignee，新增 Agent assignee 会各产生一次触发；Automation `trigger_ai_agent` 指定项目成员中的 Agent，但不改变 Task assignee。核心没有“所有 Agent 自主领取任意 Task”的语义，执行归属持久存在于 Conversation 的 `agent_id`，并与 Task/Trigger 关联。

**失败与重试。** Conversation 具有 `queued/running/paused/finished/failed/stopped`，并记录 `timeout/max_tool_calls/provider_rate_limit/provider_credits/sandbox_start_failed/bridge_offline/runner_shutdown/orphaned/error` 等中断原因。失败或停止的非 Chat Conversation 可人工 retry，重新进入同一 Agent 的并行度队列；没有证据表明会自动转交另一 Agent。[Conversation API](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/ai-agent/api-design.md)

### 主要依赖

| 依赖 | 调度与运行职责 | 替换或剥离影响 |
| --- | --- | --- |
| PostgreSQL | Task、关系、Automation、Run、pending trigger、Conversation、IAM 的系统记录 | **不可在保留现有调度核心的前提下剥离。**开发捆绑 PostgreSQL 16；外部实例最低版本和专属扩展要求未在官方文档中明确 |
| Valkey / Redis-compatible | Activity/Agent/Automation Streams、Pub/Sub、change log、短期状态与调度锁 | **硬依赖。**开发捆绑 Valkey 8；外部服务至少需 Redis 6.2+ 或 Valkey，并支持 `GETDEL`、Stream、Pub/Sub 等。替换实例不会由安装器迁移既有队列 |
| RustFS / S3 | 附件、文件和部分插件对象 | 可用 AWS S3 替换 RustFS；不是任务状态数据库，但完整文件与插件流程依赖它 |
| Docker Engine / Kubernetes | Agent 沙箱、静态环境和部分 CLI 执行 | 不运行 Agent 时可关闭 Runner；完整 AI 能力需要 Docker socket 或专用 namespace RBAC。当前未交付无沙箱 ACP-only Runner |
| Goose / ACP / coding CLI | `llm` 沙箱执行或工作机/静态环境 CLI 执行 | 属于执行层，不是任务状态存储；ACP 可复用工作机现有 CLI |
| Node.js | 独立 MCP 要求 18+；统一 CLI 的 MCP、文档命令及内置 coding CLI 要求 22+ | 主要是工作机接入依赖，不是 Go API 的数据库依赖 |
| Jev、Git、SMTP、其他插件 | 智能分派、Git 协作、邮件及扩展能力 | 可选，不应与中心状态一致性依赖混为一谈 |

### 接口形态

- **REST `/api/v1`：**Web、CLI、MCP 和第三方管理的共同边界，覆盖任务、Automation、Conversation 和权限；支持会话、API key、OAuth 与 service account。
- **MCP stdio：**工作机通过 `npx @paca-ai/paca-mcp` 或 `paca mcp` 接入，适合 Agent 管理项目与任务。
- **Remote MCP：**实例侧 Streamable HTTP，仍标记 experimental；只接受用户 key，缺少本地磁盘/Git 工作区工具、插件工具，并不支持 Agent/service-account key，不能视作本地 MCP 的等价替代。
- **Socket.IO：**Web 实时更新，带项目级顺序 change feed，可从 cursor 恢复。
- **ACP：**Runner 与 Goose 间使用 ACP HTTP+SSE；工作机 bridge 与本地 CLI 间使用 ACP stdio。
- **Agent bridge WebSocket：**工作机主动出站到 Runner，承载分派、事件和控制；中心到工作机不是简单 REST 回调。
- **CLI/Webhook：**CLI 覆盖管理和 bridge；Automation webhook 用节点 secret token 接受外部事件。

所有外部调用最终按 API 的 IAM 评估。默认同角色内 Deny 收窄 Allow、无允许即拒绝；Automation 则以系统身份运行，其写权限必须被视为高权限编排能力，而不是作者权限的普通代理。[Authorization](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/architecture/authorization.md)

### 持久化方式

**PostgreSQL。** 保存 Task 及关系、Sprint、Automation 图、Run/RunStep、pending Agent wait/delay、Agent pending trigger、Conversation、Conversation Event、账号、角色和执行结果。它是重启后恢复业务状态的主要依据。

**Valkey。** 保存事件 Stream、Pub/Sub、项目 change log、短期协调与 scheduler leader lock。Stream 的保留与 consumer group 提供重放语义，但不能把 Valkey 当作 PostgreSQL 的等价系统记录；官方也明确外部 Valkey 切换不会自动迁移既有 queued work。

**对象存储与工作机。** 文件对象进入 RustFS/S3；ACP 登录保存在工作机用户配置目录，工作区文件和 CLI 自有配置留在工作机。模型密钥、MCP secret 和 `call_api` secret 由中心使用 `ENCRYPTION_KEY` 加密，密钥丢失或替换会影响既有秘密的读取。

### 通信方式

Web/CLI/MCP 以 HTTP 请求响应修改状态；API 提交变化后发布事件，Realtime 通过 Socket.IO 推送，项目 change log 用递增序列补齐断线期间的变化。内部异步工作以 Valkey Stream consumer group 分派，主要采用至少一次投递和幂等/条件写入，而非假设恰好一次。

Automation、cron、due-date 和 wait 使用不同通信语义：事件由 Stream 驱动，定时器由 API 副本周期轮询数据库候选并借助 Valkey 锁选主。工作机 bridge 使用长连接并自动重连；Runner 对运行中 turn 和暂停 chat sandbox 的注册表是进程本地的，多副本时 stop/pause 等控制消息只有到达持有该执行的副本才可操作，这是明确的扩展限制。[Agent Runner 多副本说明](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/docs/ai-agent/agent-runner-service.md)

### 任务队列

**Automation 队列。** 任务、Sprint、插件、外部触发和 Agent 终态进入各自 Stream，由 `api.automation_engine` group 消费。业务 Run/Step 和暂停状态在 PostgreSQL；Stream 失败不立即 ack，后台 reclaimer 回收宕机消费者的 pending entry，超过投递上限后写死信。Automation 产生的事件不会再触发其他 Automation，避免级联循环，这意味着跨 Automation 编排需要显式外部事件或重新设计。

**定时等待。** `wait` 把恢复时间和上下文写入 PostgreSQL，WaitScheduler 每 15 秒扫描，并以带 token、可续租的 Valkey leader lock 防止多副本重复恢复。Cron/due-date 每分钟扫描并用锁去重，但采用执行前记录触发的 at-most-once 取舍。[Wait Scheduler](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/services/api/internal/worker/wait_scheduler.go)

**Agent 队列。** 每个 Agent 默认 `parallelism_limit=1`，上限 10；超出容量的 trigger 以 `agent_pending_triggers` 持久保存，按最旧优先分派。`SELECT ... FOR UPDATE SKIP LOCKED` 与 `queued→running` 条件认领用于多副本防重，终态事件每次释放一个位置并推进队列。Runner 另有默认 5 的 worker concurrency，并在进程内串行同一 Conversation 的 trigger。[Agent Queue Service](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/services/api/internal/service/agent/agent_service.go)

**回收与失败。** Runner 对等待或运行中的环境执行定期 heartbeat，对超过宽限期的遗留记录标记 orphaned；SIGTERM 能记录的执行标为 `runner_shutdown`。这保证了中心状态最终能解除队列阻塞，但不保证原 turn 续跑、Task 自动换人或 Automation 自动重试。

### 部署形态

#### 工作机安装（Windows / macOS）

**Windows。**

- 正式中心：未提供官方 Windows 生产中心安装形态；浏览器只连接远端或局域网中心。
- CLI：从[最新 Release](https://github.com/Paca-AI/paca/releases/latest)下载对应 Windows `.zip`，解压 `paca` 并配置 PATH；官方 API 同时给出 PowerShell 的 bridge token 环境变量形式。
- MCP：可直接 `npx -y @paca-ai/paca-mcp`，独立 MCP 要求 Node.js 18+；统一 CLI 的 MCP、文档命令和内置 coding CLI 要求 Node.js 22+。
- 权限与网络：普通用户即可运行，bridge 以该用户权限访问项目目录、文件和 Git 凭据，不具备沙箱隔离；向中心发起 HTTPS/WSS 出站连接，非 loopback 明文 HTTP 必须显式 `--allow-insecure`。
- 升级与卸载：未发现专用卸载器。可重新安装目标版本完成替换；**合理推导的清理步骤**是停止 bridge、执行相应 `paca auth logout`，再删除解压二进制和用户配置目录，具体配置路径应以本机 `PACA_CONFIG_DIR`/系统用户配置目录为准。

**macOS。**

- 正式中心：同样未提供官方 macOS 生产中心安装形态；不能仅以开发 Compose 可启动替代正式支持结论。
- CLI：官方 Bash 安装脚本支持 darwin amd64/arm64，默认安装到 `~/.local/bin/paca`，并创建 `paca-acp-bridge` 链接；需要 curl、tar 和 SHA-256 工具，安装器校验 checksum，存在 cosign 3+ 时可验证签名。
- MCP/CLI 依赖、权限和网络：与 Windows 相同；官方还提示 macOS 上本地进程可能通过 `ps -E` 读取 bridge 环境，敏感 token 应优先使用 OAuth 或受限 token 文件。
- 升级与卸载：可通过 `PACA_CLI_VERSION` 重新运行安装器。未发现官方卸载命令；**合理推导的清理步骤**是停止 bridge、注销后删除 `~/.local/bin/paca`、`~/.local/bin/paca-acp-bridge` 及相应用户配置。

**两平台共同边界。** Web 无独立原生桌面壳；本地执行只是完整系统的一种 Agent 类型。卸载工作机不会删除中心 Task、Conversation 或 Automation，中心卸载也不会自动清理各工作机凭据和项目文件。

#### 中心部署与最小运行成本

**生产 Compose。** 官方 install/upgrade 脚本面向 Linux Docker 主机，镜像支持 amd64/ARM64。完整栈包含 Caddy、Web、API、Realtime、Agent Runner、PostgreSQL、Valkey、RustFS 及辅助服务；可换用外部 PostgreSQL、Redis/Valkey 和 S3。Agent Runner 可关闭以减少资源，但此时 AI 执行不可用，API 仍要求配置内部控制密钥。[Deployment](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/deploy/README.md)

**Kubernetes。** 官方 Helm chart 部署同一组件拓扑，Agent 沙箱改为每 Conversation 一个 Job；需要专用 sandbox namespace 的 Jobs、Pods、Deployments、Services 等权限，沙箱容器以 root 运行，docker-enabled 沙箱还需特权 sidecar。该形态是中心集群部署，不是 Windows/macOS 工作机原生支持的替代。[Helm](https://github.com/Paca-AI/paca/blob/6ae5672b75fc0238cb587b5327ee4d5674a13559/deploy/helm/README.md)

**升级、备份与删除。** Compose 有升级脚本和 PostgreSQL 定时备份；`docker compose down` 停止服务，`down -v` 删除数据卷，Helm 则交由集群工具体系处理备份。生产升级需保留 `ENCRYPTION_KEY` 并同步升级 API 与 Agent Runner，避免秘密加密格式不兼容。

#### 主体功能运行位置

**混合形态。** 主体产品、调度状态、权限、历史和默认 Agent 执行位于自托管中心；ACP 把实际编码执行移至 Windows/macOS 工作机。PC 本地可以持有代码、CLI 登录和 Git 凭据，但不是完整调度中心。

**Local 优先判断。** 对“数据与中心可由团队在私有基础设施控制”的目标适配较好；对“完整产品直接在 Windows/macOS 工作机本地运行、断网仍可使用”的目标不适配，属于明确选型缺陷。

#### 云端形态与外部服务边界

官方没有 Paca 托管云控制面，因而不存在需要另作部署调研的官方 SaaS 组件。实际外部边界取决于配置：

- 外部 PostgreSQL/Valkey/S3 会分别承载系统记录、事件与对象数据，网络故障会直接影响中心对应能力。
- `llm` Agent 把 prompt、项目上下文和工具所需内容发送到所选模型提供商；可配置本地模型端点，但需自行验证所选 Goose/provider 组合。
- ACP 模型登录和 Git 凭据留在工作机，提示与执行事件仍回传 Paca 中心。
- Git provider、SSO、SMTP 和 `call_api` 只在启用相应集成时形成外部数据流。
- 沙箱网络默认不能直达 PostgreSQL、Valkey和对象存储，但可访问 API、网关和互联网；Kubernetes 还需 CNI 真正执行 NetworkPolicy，不能仅凭配置推断隔离已经生效。

#### 客户端接入与改造边界

若目标工具只需创建/更新 Task、配置 Automation 或读取状态，直接 REST 是改动最小的正式边界，无须包装 Web 或 MCP。若目标是成为被中心唤起的执行者，则可接入 ACP bridge 协议；自行实现协议时需覆盖认证、重连、会话、事件与停止语义。

把中心调度“下沉为普通 Agent 任务节点”并不等价：这样做会失去 PostgreSQL 中的依赖求值、Run/Wait、pending trigger、原子容量认领和中心恢复机制。合理改造边界是复用 API/Automation 作为中心，替换执行端或通过插件扩展 Trigger/Condition/Action，而不是把中心状态复制进单次会话。

### 架构范式与扩展限制

Paca 是**中心化特权调度服务 + 每 Agent 持久执行队列 + 多形态执行端**。API 多副本可借助 consumer group、PostgreSQL 行锁和 Valkey 选主协调；Agent 执行可在沙箱、静态环境和工作机之间选择。它不是 Stateless/Serverless 任务消费者，也不是无中心分布式任务池。

主要扩展限制是 Runner 的进程内控制注册表、暂停 chat sandbox 的副本亲和、容器控制权限，以及定时 Trigger 与 Stream Trigger 不同的投递保证。多副本部署前必须验证控制路由与执行恢复，不能只增加 API/Runner 副本数。

## 未决项与证据边界

- 本调研未实际安装或运行 Paca；安装、恢复、性能和平台行为结论来自官方文档、Release、定点源码和公开反馈，未做运行验证或 benchmark。
- 官方开发环境使用 PostgreSQL 16、Valkey 8，但未找到外部 PostgreSQL 最低版本和专属扩展的明确声明，需部署前确认。
- Windows `.zip` 与 macOS 安装脚本均由官方资料确认，但未在对应平台实测 CLI、各 ACP provider 和卸载清理。
- 官网仍显示较早软件版本，部分文档保留旧技术栈或旧 Workflow；本报告已以 v0.24.0 与指定 master 的当前领域定义、worker 和部署文档为准，不能把不同快照的细节无条件混合。
- Workspace 未见独立持久表，其“单实例边界”解释属于合理推导；未验证是否存在产品层多 Workspace  roadmap 设计。
- 公开 Issue/Discussion 是有目的的近期抽样，只能证明样本中的风险主题，不能推导普遍故障率。
- 官方未提供专用 CLI 卸载器，报告中的客户端清理步骤属于基于安装路径和认证文档的推导。

## 后续验证建议

1. 在 Linux 上以 v0.24.0 部署完整栈，分别 kill API、Agent Runner、Valkey 和沙箱，验证 Stream 重投、死信、PostgreSQL pending trigger、orphan 标记及人工 retry 是否符合预期。
2. 构造前序成功、失败、取消、重开和并行 join，验证下游是否只按预期触发；单独验证 Agent 失败后原 Automation 是否终止，以及需要何种人工衔接。
3. 停机跨越多个 Cron 与 due-date 时点，确认合并触发和执行前记录造成的漏执行风险是否可接受；验证 wait 在多副本下不会重复恢复。
4. 在 Windows 与 macOS 安装 CLI 和至少一种 ACP provider，测试 OAuth/token、断网重连、撤销授权、停止执行、升级和清理；同时确认工作机所需权限是否符合安全边界。
5. 对目标 Kubernetes 版本复测 [#1182](https://github.com/Paca-AI/paca/issues/1182) 及多副本 stop/pause 路由；若计划只用 ACP，验证是否仍需完整 Docker/Kubernetes Runner，并跟踪 ACP-only 模式的正式交付。
6. 用目标第三方工具直接走 REST 完成一次“建 Task→分派→读状态→失败重试”链路；只有需要由中心主动唤起自定义本地执行器时，再投入 bridge 协议适配。
