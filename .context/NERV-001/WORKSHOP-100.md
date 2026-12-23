# QM 技术产品调研

> updated_by: MiniMax Code - MiniMax M3
> updated_at: 2026-12-22 23:52:00
> evidence_window: 2026-12-22；仓库默认分支 `main` 快照（`3bdabda4e564f5735759664fe72785cc3ba3a6fd`，2026-12-22）；npm 包 `@yc-software/qm` v0.1.20（2026-11-26 发布）；桌面端 v0.1.16（2026-12-17 发布）

## 交付结论

### QM 具备 Stateful 调度能力，但其调度单元是「Turn/Run」而非「Task 看板对象」

已确认：QM 持久拥有工作对象、对象关系、任务状态与执行归属，并由中心侧决定工作何时进入可执行状态。运行队列是 Postgres 中的 `runs` 表，领取动作使用 `SELECT ... FOR UPDATE SKIP LOCKED` 并写入租约（`lease_token` / `lease_expires_at` / `worker_id`），领取即成为该会话唯一的 turn 锁并 fence 该轮写入（[src/runs/postgres-run-store.ts](https://github.com/yc-software/qm/blob/main/src/runs/postgres-run-store.ts)）。官方规格明确表述该机制：「a worker claims a queued run from the run queue; that run claim is the session's only turn lock and fences the turn's writes」（[docs/SPEC.md](https://github.com/yc-software/qm/blob/main/docs/SPEC.md)）。

已确认：调度器是 core 的必备组件而非可选插件——「Every deployment has core (the API, turn workers, **the scheduler** and the front door...)」（[docs/SPEC.md](https://github.com/yc-software/qm/blob/main/docs/SPEC.md)）。

未决且需在选型时明确：QM 不是任务看板式调度器。仓库中不存在 `Issue`、`Plan` 或通用 `Task` 对象（见下文对象模型）；工作的最小单元是一次 Agent 轮次（Run）及其会话（Session）。因此 QM 满足 Index 的 Stateful 判定基准，但不能直接承担「按依赖关系推进一组具名任务」的调度职责。

### 工作对象模型：Scope 与 Session 是核心，Project 已被移除，Issue 与 Plan 从未存在

已确认：QM 的持久对象与 Index 列举对象的对应关系如下。

| Index 列举对象 | QM 中的实际对应 | 状态 |
| --- | --- | --- |
| Workspace | 部署实例 / `tenants` 行（单组织部署即一个 tenant） | 存在 |
| Project | 无。迁移 `0037` 已将 Project 整体迁入 Bot，`public.projects` 表保留但被 trigger 写入围栏 | **已废弃** |
| Issue | 无。全仓库无 Issue 对象 | **不存在** |
| Plan | 无持久化编排对象。最接近的是 `session_goals`（objective/floor/token_cap/governor）与 Loop 的 playbook revision | **不存在** |
| Task | 无同名对象。实际执行单元为 `runs`；周期/事件类工作在 `crons`、`loops`、`monitors`、`webhooks` | 语义替代 |

已确认：Project 的移除是官方文档化的一次性迁移。迁移 `0037` 会锁表、把每个 Project 迁移为独立 Bot、写入 `project_bot_map` 映射，并在 `public.projects` 上安装拒绝增删改的 statement trigger；迁移后校验要求 `SELECT count(*) FROM public.projects;` 返回 0（[db/README.md](https://github.com/yc-software/qm/blob/main/db/README.md)）。

未决（文档与实现不一致）：官方文档站 FAQ 仍写有「the same agent also works with you in shared channels, group messages and projects」（[labs.ycombinator.com/qm](https://labs.ycombinator.com/qm/)），而主干代码已完成上述移除。该表述应视为文档滞后，不应据此认定 Project 能力可用。

### 任务关系与生命周期推进由中心调度侧持久化并解释

已确认：任务状态机完整落在 `runs` 表，字段覆盖 `status`（pending/running/done/failed）、`attempts` / `max_attempts`、`lease_token` / `lease_expires_at` / `worker_id`、`retry_after`、`claim_priority`、`preemptions`、`handbacks`、`last_stop`、`returned_at`（[db/schema.sql](https://github.com/yc-software/qm/blob/main/db/schema.sql)）。

已确认：把「等待」推进为「可执行」的责任方是调度器，不是客户端。触发源包括 cron 调度器 tick（带 leader lease，`TICK_LEASE_KEY = "cron:scheduler:tick"`）、Loop runner、Monitor poller、Webhook ingress；触发后统一向 `runs` 写入 pending 行（[src/cron/scheduler.ts](https://github.com/yc-software/qm/blob/main/src/cron/scheduler.ts)、[src/cron/job-queue.ts](https://github.com/yc-software/qm/blob/main/src/cron/job-queue.ts)）。

已确认：任务间关系由会话树与触发器绑定承载，而非独立的任务依赖图。`sessions.parent_session_id` 与 `forked_from_session_id` 表达父子与 fork 关系；`Cron.loopId` 表达定时任务与 Loop 的绑定；Swarm 以 `peers`/ancestry 表达成员关系；`session_goals` 承载跨轮次的目标下限与 token 预算。

未决：仓库中未见以任务依赖（前置依赖、阻塞、DAG）为核心的调度结构。跨会话的先后顺序仅体现为「同一 session 内 pending 行的 `seq` 与 sibling 阻塞条件」，不能等同于工作流 DAG 引擎。

### 执行者选择是「任意 Worker 竞争领取」，不是调度器指派

已确认：`claim` 语句按 `claim_priority ASC, created_at ASC, seq ASC` 排序后 `FOR UPDATE SKIP LOCKED LIMIT n`，任何 worker 均可领取任何符合条件的 pending run（[src/runs/postgres-run-store.ts](https://github.com/yc-software/qm/blob/main/src/runs/postgres-run-store.ts)）。因此 run 层面是**无指派、竞争领取**模型；不存在「Task → 特定 Agent」的持久归属。

已确认：Swarm 是个例外但规则相反——spawn 时成员与固定 computer 一次性分配并落库，worker 只能领取属于自己的 swarm 消息。

已确认：失败与断线恢复由中心状态驱动。租约过期后由 reaper 将 run 改回 pending；`releaseLease` 触发 handback 并累加 `preemptions`/`handbacks`；`attempts` 超过 `max_attempts` 后置为 parked 以阻断崩溃循环；`fail` 可重排。所有这些状态在 Postgres 中，进程重启后仍可恢复（[src/runs/postgres-run-store.ts](https://github.com/yc-software/qm/blob/main/src/runs/postgres-run-store.ts)、[src/runs/reaper.ts](https://github.com/yc-software/qm/blob/main/src/runs/reaper.ts)）。

### Windows 工作机不受支持：这是硬性选型缺陷，且不可用 Linux 容器支持替代

已确认：官方自托管文档的适用范围被明确限定为 Mac 与 x86-64 Linux——「Run QM at http://localhost:8082 on a Mac or x86-64 Linux computer」（[docs/self-hosting.md](https://github.com/yc-software/qm/blob/main/docs/self-hosting.md)）；README 的自托管入口同样写明「for Mac and Linux」（[README.md](https://github.com/yc-software/qm/blob/main/README.md)）。全仓库文档中未出现 Windows 安装说明。

已确认：本地沙箱后端在代码层面硬性拒绝非 Unix Docker socket——`hostDockerSocket()` 在 `DOCKER_HOST` 不以 `unix://` 开头时直接抛出 `sandbox.backend "local" requires a Unix Docker socket`，默认路径写死 `/var/run/docker.sock`，容器挂载亦为 `-v /var/run/docker.sock:/var/run/docker.sock`（[cli/src/backends/docker.ts](https://github.com/yc-software/qm/blob/main/cli/src/backends/docker.ts)）。Windows 上的 Docker Desktop 使用命名管道（`npipe://`），因此 `qm up` 在启用本地沙箱时会直接失败。

已确认：桌面客户端在实质上是 macOS 专用。下载接口只接受 `.dmg` 并返回 `filename="Install QM.dmg"`（[src/api/routes/desktop-download.ts](https://github.com/yc-software/qm/blob/main/src/api/routes/desktop-download.ts)）；发布打包要求 `process.platform === "darwin"` 且 `process.arch === "arm64"`（[desktop/package.mjs](https://github.com/yc-software/qm/blob/main/desktop/package.mjs)）；computer-use 的 Rust helper 全部代码以 `#[cfg(any(target_os = "macos", test))]` 编译（[desktop/desk/src/main.rs](https://github.com/yc-software/qm/blob/main/desktop/desk/src/main.rs)）；安装器为 Swift 实现的 `InstallQM.swift`；命令沙箱依赖 macOS Seatbelt 策略 `desktop/shell.sb`，并需要 Accessibility、Input Monitoring、Screen Recording 授权（[adrs/desktop-shell.md](https://github.com/yc-software/qm/blob/main/adrs/desktop-shell.md)）。仓库中不存在 `.exe`、NSIS 或任何 Windows 安装产物。

影响：在 Windows 为主的工作机上，QM 的可用形态退化为「浏览器访问别处部署的实例」，没有第一方 Windows 客户端，也没有「在本机自托管」路径。这不构成停止其余调研的理由，但必须作为明确选型缺陷写入结论。

### macOS 支持完整，但桌面端只是远端部署的客户端，不提供本机 Agent 执行

已确认：macOS 上一等支持。Electron 桌面端为「an Electron client for an existing QM web deployment」，并明确声明「It connects to a running server; it does not bundle the QM backend or provide offline agent execution」（[desktop/README.md](https://github.com/yc-software/qm/blob/main/desktop/README.md)）。因此桌面端在架构上属于**客户端接入载体**，而非本地运行时。

已确认：macOS 自托管路径可用，但带平台约束。官方文档说明 QM 0.1.18 的 core 与 sandbox 镜像目标为 `linux/amd64`，Apple silicon 需依赖 Rosetta，且「The steps below were tested on x86-64 Linux, not on Apple silicon」（[docs/self-hosting.md](https://github.com/yc-software/qm/blob/main/docs/self-hosting.md)）。依赖为 Node.js ≥24.22.1、npm ≥11.10.0、Docker Engine ≥28（需 Buildx 与本地 Unix socket）。

已确认：桌面端的 macOS 专有能力（computer use、会议录音与本地 Whisper 转写、Install QM 磁盘映像）均不构成跨平台能力。

### 主体功能运行在本地/自有基础设施：Local 优先适配度高，唯一强制外发是模型推理

已确认：QM 的核心能力完整运行在运营者自己的基础设施上。官方口径为「In your cloud, not ours」与「core, Postgres, and self-hosted sandboxes run in your own infrastructure under your own keys」（[README.md](https://github.com/yc-software/qm/blob/main/README.md)）。core、Postgres、沙箱、Slack 插件与 Web UI 均在运营者控制之下，无 QM 运营的 SaaS 依赖；Slack 为可选，Web UI 为默认表面。

已确认：Local 优先适配判断为**满足，但带一个可消除的外发点**。默认模型供应商（Anthropic/OpenAI/OpenRouter）会接收提示与相关上下文；QM 提供原生本地模型路径（Ollama），可在自有机器上完成推理且无需付费 API key（[docs/ollama.md](https://github.com/yc-software/qm/blob/main/docs/ollama.md)、[docs/self-hosting.md](https://github.com/yc-software/qm/blob/main/docs/self-hosting.md)）。

未决（部署侧事实）：QM 官方不运营托管实例，但存在第三方托管供给（Agent 37）与一键模板（DigitalOcean、E2B、Render）。这些是可选路径，不改变主体形态判断。

### 存在云端组件时的边界：无自建云端，但存在强绑定外部服务（模型供应商）与可选第三方

已确认：QM 不部署自有云端服务。唯一强绑定的外部依赖是模型供应商 API（推理与可选的 computer-use 浏览器流量），其数据边界为「Model providers receive prompts and browser providers receive traffic」（[README.md](https://github.com/yc-software/qm/blob/main/README.md)）。

已确认：Slack 为可选的进程内插件，若启用则 Slack 成为数据与身份边界的一部分；Slack 未连接时部分人员管理界面存在功能缺口（见反馈主题）。

已确认：断网影响可界定——本地部署在无外网时仍可运行本地推理（Ollama）路径，但所有依赖供应商的推理能力不可用；调度、持久化、审批与沙箱不依赖外网。

### 调度能力不可等价下沉为普通 Agent 任务节点

已确认：QM 调度逻辑与 Postgres 中的持久任务状态、租约、依赖解析（sibling 阻塞、顺序）与执行归属深度耦合。若把「领取 run」下沉为某个 Agent 自己的任务步骤，则会同时失去租约、fencing、重试计数、parked 保护和跨实例协调（[src/tenants/claim.ts](https://github.com/yc-software/qm/blob/main/src/tenants/claim.ts)、[src/persistence/leader-lease.ts](https://github.com/yc-software/qm/blob/main/src/persistence/leader-lease.ts)）。

已确认：多实例协调依赖 Postgres 原语——advisory lock、leader lease、LISTEN/NOTIFY 总线、instance registry（[src/persistence/](https://github.com/yc-software/qm/tree/main/src/persistence)）。因此调度层不可剥离出独立进程集群，除非替换整套持久化与协调机制。

### 唯一强制性持久依赖是 Postgres 16；pgvector 为可选扩展

已确认：Postgres 是唯一硬依赖，承载会话、记忆、运行队列、定时任务、Loop、审计日志与全部 durable state（[docs/SPEC.md](https://github.com/yc-software/qm/blob/main/docs/SPEC.md)）。开发与 schema 生成要求 Postgres 16（`pg_dump` 版本需为 16），官方 Docker 镜像为 `pgvector/pgvector:0.8.1-pg16`（[cli/src/backends/docker.ts](https://github.com/yc-software/qm/blob/main/cli/src/backends/docker.ts)、[db/README.md](https://github.com/yc-software/qm/blob/main/db/README.md)）。

已确认：pgvector 是**可选**扩展。`db/vector.sql` 仅在服务端提供 pgvector 时被迁移命令应用，运行时通过 `pgvectorAvailable()` 探测（[src/persistence/pg-pool.ts](https://github.com/yc-software/qm/blob/main/src/persistence/pg-pool.ts)、[db/README.md](https://github.com/yc-software/qm/blob/main/db/README.md)）。官方镜像预置了该扩展，但自建 Postgres 无扩展时语义记忆的向量检索能力降级而非崩溃。

已确认：其余依赖均为可选项——S3（缺失时文件留在本地磁盘）、Slack、Composio、模型网关、egress proxy、内容审查、外部登录供应商。基础设施层硬依赖与上层增值能力依赖边界清晰。

### 任务队列为 Postgres 内嵌的持久队列，无需独立消息中间件

已确认：定时触发使用 `pg-boss`，其队列后端即 Postgres（`db.executeSql` 复用同一连接池），队列名 `cron-fire`，策略 `short`，`notify: true`（[src/cron/job-queue.ts](https://github.com/yc-software/qm/blob/main/src/cron/job-queue.ts)）。Agent 轮次队列为自建的 `runs` 表。两者均不引入 Redis/RabbitMQ/Kafka。

已确认（样本证据）：社区反馈指出 pg-boss 的 `notify: true` 在未开启 `useListenNotify` 时失效，队列在空闲时以每秒轮询 Postgres 访问数据库。这说明队列的实时唤醒依赖 Postgres LISTEN/NOTIFY 的正确启用，属已知性能反馈点（见反馈主题）。

已确认：Swarm 使用独立于 `runs` 的 durable outbox 与执行租约，通知状态机为 `pending` → `mailbox` → `queued`（带 durable `runId`）→ `handed` / `failed`（[docs/swarms.md](https://github.com/yc-software/qm/blob/main/docs/swarms.md)）。

## 调研目标

- 围绕 AI 调度产品形成可追溯的独立技术调研，明确其是否具备 Stateful 调度能力。
- 核验工作对象模型、任务关系、生命周期推进方与执行归属。
- 核验 Windows 与 macOS 工作机支持情况及主体运行形态（本地/云端/混合）。
- 识别调度核心职责的硬依赖与不可剥离边界，输出改造范围判断。
- 形成对部署、接入与私有化适配有直接影响的选型缺陷结论。

## 产品调研

### 产品定位与目标用户

一句话定位：QM 是面向团队的「多人 Agent harness」——把常驻 Agent 以隔离作用域的形式部署到使用者自己的基础设施上，通过 Slack 与 Web 触达，让 Agent 以某个人的身份持续工作。

目标用户是需要给团队每人配一个常驻 AI 助手、且要求自托管与自有模型密钥的组织。官方给出的动机说明了这个场景的来源：「Before QM, YC hosted 50+ OpenClaw-style agents for its employees. This quickly became complicated, and instead we built QM to deliver an always-on personal assistant agent to every employee」（[labs.ycombinator.com/qm](https://labs.ycombinator.com/qm/)）。因此首批用户是 YC 自身的工程与运营团队。

隔离模型是产品的核心设计：每个人、每个频道、每个共享会话、每个 Bot 都有独立的记忆、文件、密钥链、定时任务、应用与专属沙箱计算机。跨作用域访问必须通过显式且可审计的 grant（[README.md](https://github.com/yc-software/qm/blob/main/README.md)、[docs/SPEC.md](https://github.com/yc-software/qm/blob/main/docs/SPEC.md)）。

### 核心流程

用户视角的一条端到端链路：

1. 用户在 Slack、Web 或桌面端发出消息，消息落到某个作用域的会话（Session）上。
2. 系统把这次请求写成一条 pending 的运行记录（Run）落库；同一会话的并发请求被 sibling 阻塞条件串行化。
3. Worker 进程原子领取该运行并取得租约；领取即成为该会话唯一 turn 锁。
4. 编排器组装上下文（系统提示、按作用域检索的记忆、技能、指导语），由 Pi（多供应商 Agent 循环）驱动模型。
5. 工具调用在该作用域的沙箱计算机中执行；涉及权限的动作弹出审批卡片，由人确认后执行那一步。
6. 结果写入会话的 item 日志（`items` 表，即写前日志），再由投递层分发到对应表面。
7. 若消息来自定时器、Loop、Monitor 或 Webhook，第 2 步由中心调度侧在条件满足时触发，人不在场时链路不变。

从系统视角，同一条链路也是后台工作的执行路径：cron、watch、webhook、loop、swarm 都会产生同样的 Run，因此「人工触发的对话」与「无人值守的持续推进」共用同一套执行与持久化机制。

### 功能地图与边界

已发布能力：个人与共享作用域；Slack 与 Web 双表面且身份/记录/设置互通；管理员安全姿态（Strict / Auto / Dangerous）、共享姿态（isolated / open）、命令策略与内容审查；内部 Web 应用发布（可按人或 capability link 授权）；作用域级技能包与 MCP/Composio 连接器；后台工作（cron、watch、webhook、Loop、Swarm）；auto-pilot（PR 审查与合并门禁）；会话目标（goal）与 turn 中断/委派协议；iOS 客户端；桌面客户端。

明确的边界与限制（官方自述）：QM 是「early, experimental software」；作用域隔离、审批与审查是纵深防御而非形式化的非干扰保证，也不是加固过的多租户公网 SaaS 边界；交互表面假设组织内为已认证内部用户，模型输出不构成披露过滤器（[README.md](https://github.com/yc-software/qm/blob/main/README.md)、[SECURITY.md](https://github.com/yc-software/qm/blob/main/SECURITY.md)）。

从架构上看，Slack、Composio 应用连接、模型网关、S3、egress proxy 与内容审查都属于「可能缺席」的可选件；最小部署是 Web UI、邮件登录、单一模型供应商与本地磁盘（[docs/SPEC.md](https://github.com/yc-software/qm/blob/main/docs/SPEC.md)）。

功能边界上需注意：QM 不是项目管理工具，不承载 Issue/Plan/看板语义；其持久工作对象是会话、运行与触发器。

### 维护状态与版本演进

已确认：维护活跃。仓库最后推送 2026-12-22，与本调研同日；主干提交节奏为每日数十条量级，提交信息以 PR 编号 + 主题形式（如 `#5335`、`#5359`）。npm 包最新版本 v0.1.20 发布于 2026-11-26；桌面端 v0.1.16 发布于 2026-12-17。

已确认：项目仍处 0.1.x 早期阶段。仓库创建于 2026-07-29，约五个月历史；README 自述「QM is early, experimental software」。

关键版本演进方向（按可辨识的方向性变化归纳，非穷举）：从「个人助手」扩展为「团队多用户」——Slack 表面、Bot、共享会话、Team 与目录（directory）同步进入模型；从「单 Agent 对话」扩展为「持久化执行」——`runs` 租约队列、cron/Loop/Monitor/Webhook 触发体系与 durable outbox 成为一等公民；从「本地脚本」扩展为「多形态部署」——Package / Platform-hosted / Source-built / Multi-tenant 四种形态并存，`--target` 支持 docker、fly、aws、render；从「执行」扩展为「交付」——auto-pilot 的 PR 审查与合并门禁、goal 循环、sandbox 资源管理与自动伸缩逐步补齐。

值得注意的是 Project 体系被整体移除并迁往 Bot，这是本窗口内最重要的对象模型破坏性变更，且迁移过程涉及权限、受限环境、记忆绑定、Loop/Monitor 归属等多类一致性处理（[db/README.md](https://github.com/yc-software/qm/blob/main/db/README.md)）。

### 生态与反馈

生态入口：npm 包 `@yc-software/qm`（含 `qm` CLI 与部署目录契约）、官方文档站 labs.ycombinator.com/qm、镜像清单与 digest 固定发布、源码 fork 工作流与 `adrs/` 提案机制、`.claude/skills/` 中的 `update-qm` 与 `upstream-pr` 上游同步技能、第三方托管与一键模板（Agent 37、DigitalOcean Marketplace、E2B、Render、Superserve）、Porter 托管平台、桌面端与 iOS 客户端。

已确认：项目采用「只接受自然语言提案、不接受代码 PR」的特征贡献流程——提交者在 `adrs/` 下新增 `.txt`/`.md` 文件，由官方实现（[README.md](https://github.com/yc-software/qm/blob/main/README.md)、[CONTRIBUTING.md](https://github.com/yc-software/qm/blob/main/CONTRIBUTING.md)）。这对外部参与者的改造路径有直接影响：无法通过常规 fork PR 直接贡献核心代码。

反馈主题（证据边界：2026-12-22 抽样公开 tracker 中最近 25 条 closed 与 25 条 open issue 的标题；单次抽样、单一时窗，不代表整体用户满意度，未做标签聚合统计）：

- **Postgres 集中度带来的运行成本**：「Cron queue polls Postgres every second at idle: useListenNotify is never set, so notify:true is inert」；「Session list and getRun scan the whole primary-key index after tenant-prefixed keys」。这两条共同指向单一 Postgres 既是状态库又是队列库后的空闲轮询与索引效率问题。
- **Slack 可选带来的表面不一致**：「Credential editor's people picker is empty on deployments without Slack」；「Without Slack: teammate DMs queue forever, never reach Microsoft Teams」。部署在无 Slack 环境下会出现人员目录与消息投递的功能缺口。
- **网络暴露面**：「Fly target always gives core a public address -> no supported way to run QM only behind a tunnel」。对私有化部署而言，这直接影响「只在内网暴露」的能力。
- **企业集成覆盖**：「Meetings: read the agenda and calendar match from Microsoft 365, not only Google Calendar」。日历与会议能力目前偏 Google 生态。
- **上游工程重心**：「Continue oversized Auto-pilot reviews with stacked PRs」、「Patch cron-parser and require the production audit before merge」。上游关注点集中在 auto-pilot 审查规模与 cron 解析正确性，属于与调度正确性直接相关的维护信号。

公开快照数据：16,695 stars、2,070 forks、1,426 open issues、75 watchers（2026-12-22）。Star/Fork/Issue 数只描述公开快照，不直接等同产品质量或采用率；该仓库的 issue 计数包含 Pull Request。

## 技术架构调研

### 系统全貌与运行形态

系统以**中心化特权服务 + 无状态 Worker 池 + 共享 Postgres** 的组合形态运行，属于典型的 Stateful 调度器架构范式。

部署形态有四种，由设置组合而非开关决定（[docs/SPEC.md](https://github.com/yc-software/qm/blob/main/docs/SPEC.md)）：

| 形态 | 部署物 | 运行位置 |
| --- | --- | --- |
| Package | npm 发布包与所固定的镜像 digest | 运营者自有 AWS/Fly 账号，或单机 Docker |
| Platform-hosted | Git 分支头，由平台在每次 `qm up` 构建 | 运行服务、Postgres、对象存储与沙箱的平台（target `render`） |
| Source-built | 源码 checkout 或源码 fork | 同上目标，或 Kubernetes（Helm chart / Porter） |
| Multi-tenant | 同一套代码，每组织为 `tenants` 一行 | 需能隔离租户的沙箱后端 |

进程与角色划分：core 是唯一有状态服务进程（同时承载 API、身份、策略、调度器、前门），`worker` 是同镜像的独立进程（`npm run worker` → `src/runs/worker-main.ts`），持续 drain 运行队列；`egress-proxy` 是声明式服务之一（`SERVICE_NAMES = ["core", "egress-proxy"]`）；`slack` 与 `auth` 是虚拟服务，运行在 core 进程内（Slack 通过 Bolt 的 Socket Mode 由 core 直接启动与监管）。

运行形态上的关键区分：core 与 worker 可独立扩缩，调度状态全在 Postgres，因此多 core/多 worker 依靠数据库原语而非外部协调服务保持一致（advisory lock、leader lease、LISTEN/NOTIFY 总线、instance registry）。

### 主要组件与核心链路

主要组件与职责边界：

- **core（Node 24 + TypeScript + Fastify）** — HTTP API、身份与授权、策略与审批、调度器、Agent 编排器、Worker 池、Slack 插件、前门（登录、内置 auth broker、静态 Web UI）。Web UI 由 Vite + Lit 构建为静态包，在 S3 部署下通过 `qm ui publish` 独立更新而不重启 core（[docs/combined-services.md](https://github.com/yc-software/qm/blob/main/docs/combined-services.md)）。
- **Pi** — 被 vendored 的多供应商 Agent 循环（`vendored-pi-ai-0.82.0-qm.*` 标签），负责模型目录、effort、速度系数与价格，并实际驱动每一轮。
- **Postgres 16** — 唯一的强制持久依赖，承载会话、item 日志、运行队列、cron、loop、monitor、webhook、swarm、memory、审批、审计。
- **沙箱后端** — 可插拔：local(Docker)、e2b、modal、render、superserve、aws(Lambda MicroVM)、do-managed-agents、fly(Sprites)、porter、smolmachines。Agent 的命令在此执行；沙箱本身的创建与回收由 Agent 决定，平台不按负载拒work。
- **pg-boss** — 基于同一 Postgres 的定时触发队列。
- **egress-proxy** — 出网代理与出网策略执行点。

核心链路一：人工消息到 Agent 回合（已在核心流程给出）。此处仅补充跨边界与约束：模型调用为跨网络边界；沙箱执行可能跨机器；审批卡片跨越 core 与表面；最终结果经投递层落回表面。

核心链路二：无人值守的周期工作。cron 定义（`crons` 表）持有 owner、schedule（cron 表达式/时区/everyMs/until/firstFireAt）、`nextFireAt`、目的会话与可选 script；调度器 tick 在 leader lease 保护下计算到期项，经 pg-boss 队列投递 fire job，再写出一条 pending run，Agent 以 cron owner 的权威执行；产出写回触发器定义的 destination。迁移与责任方在触发器定义中显式存在（`owner`/`ownerScopeId`/`createdBy`），重写共享 cron 的任务即成为其新 owner。

核心链路三：Agent 分派与连续性（Swarm）。根会话 spawn 出 worker pool，响应 `202` 并给出 reserved 成员；durable outbox 负责为其分配 computer、建会话、排队初始轮次；provisioning 有三次尝试，终态失败回收 computer 并移除空会话；未决清理保持记录并重试。worker 拥有独立的持久 transcript、run、身份与可编辑 JSON 上下文；消息带受众选择（成员列表或 `all`），默认唤醒收件人，`wake:false` 仅入信箱。目标（goal）可附于 spawn 或 send，由 goal governor 判定完成或暂停。控制面支持 pause/active/stopped，stopped 为终态。

跨边界与关键约束：Swarm 记录由所有服务该 swarm 的 core 共享（含蓝绿部署期间的旧 core）；写入在数据库事务内重检执行租约；被替换 attempt 的凭据不能授权新工作；swarm 消息的投递与 run 绑定拒绝他人写入的 swarm。

### 主要依赖

只记录影响安装、运行、部署或关键能力的依赖。

运行时硬依赖：Node.js ≥24.22.1、npm ≥11.10.0（[package.json](https://github.com/yc-software/qm/blob/main/package.json)）、Postgres 16、Docker Engine ≥28 + Buildx + 本地 Unix socket（仅本地沙箱后端需要）。

强制但可选化的扩展：pgvector（缺失时语义记忆的向量检索降级，见上文）。

上层可选项：S3（无则文件落本地磁盘）、Slack、Composio、模型网关、egress proxy、内容审查、外部登录供应商、对象存储。

关键判断：任务锁、事务与状态一致性的**根本依赖是 Postgres 本身**（行级锁、SKIP LOCKED、advisory lock、LISTEN/NOTIFY、租约语义），而向量检索、记忆路由等属于上层附加能力依赖，可通过外部 provider 替换（[docs/memory-providers.md](https://github.com/yc-software/qm/blob/main/docs/memory-providers.md)）。

### 接口形态

系统边界上的接口类型：

- **REST/HTTP**（Fastify）：`/v1/*` 为对外 API，含 `/v1/apis` 能力目录与 `/v1/swarm` Agent API（使用 `x-agent-capability: $AGENT_API_TOKEN` 头）；`/api/*` 面向 Web UI 与 portal；`/v1/admin/*` 为管理面（权限模型、命令策略、模型白名单）；另有 `crons`、`loops`、`loop-items`、`monitors`、`webhooks`、`swarms`、`turns`、`approvals`、`meetings` 等资源路由。
- **SSE**：`/v1/.../events` 与 web events 均以 `text/event-stream` 返回，15 秒心跳（[src/api/routes/run-events.ts](https://github.com/yc-software/qm/blob/main/src/api/routes/run-events.ts)、[src/api/routes/web-events.ts](https://github.com/yc-software/qm/blob/main/src/api/routes/web-events.ts)）。这是 Agent 回合流式回传的主通道。
- **WebSocket**：`src/api/server.ts` 存在 upgrade 处理，但服务于 deployment proxy（已发布应用子域代理），不是 Agent 执行通道。
- **CLI**：`qm`（npm `@yc-software/qm`），覆盖 `init / setup / up / down [--purge] / status / logs / check / doctor / secrets / admin-login / plan / rollback / migrate / infra / db / sandbox / ui / tenant / slack / dev / outputs / proof / conformance / layer / config / version`。
- **桌面客户端**：Electron 44.4.3，通过 HTTP(S) 连接既有部署；含 `qm-desktop` URL scheme 与浏览器 `/auth/desktop` 一次性换码登录。
- **Slack**：Socket Mode（进程内 Bolt），可选。

鉴权与准入：桌面端使用浏览器签发的一次性 code（绑定 app proof key 与随机 state），redeem 时经 core 的 durable claim store 防重放；Slack 与个人应用授权在浏览器完成；Agent API 使用与 session/run attempt/执行租约绑定的能力 token；Agent 请求体不得设置身份、授权与来源字段，这些字段会被拒绝而非忽略。

### 持久化方式

主要状态全部存放于 Postgres，由 core 与 worker 共同拥有，无独立状态存储服务。

- **会话与 WAL**：`sessions`（含 `scope_id`、`thread_ref`、父会话与 fork 关系、`runtime`、`persona_id`）与 `items`（会话的 item 日志，系统的写前日志）。`items` 是回合结果与工具轨迹的权威落点。
- **调度状态**：`runs`（队列与租约）、`run_signals`、`run_activity`、`session_goals`、`session_mailbox`。
- **触发器**：`crons` + `cron_fires`、`loops` + `loop_items` + `loop_outputs` + `loop_ingress`、`monitors`、`webhooks`、`webhook_history`。
- **协作对象**：`teams` / `team_members` / `team_rooms`、`swarms`、`participants`、`personas`、`skills` / `skill_packs`、`file_artifacts`、`approvals` / `approval_grants`、`audit_log`、`deliveries`。
- **多租户**：`tenants` 为根表，绝大多数业务表带 `tenant_id uuid DEFAULT public.qm_bound_tenant() NOT NULL`，并配套 claim 函数与 RLS 风格约束；多租户部署只要求沙箱后端能隔离租户。

外置存储：S3 用于文件与 blob（可选，缺失时落本地磁盘）；沙箱的持久文件在沙箱后端自身。

版本与扩展约束：schema 由 `db/schema.sql` 生成并由 CI 校验不可手改；变更通过 `db/migrations/NNNN-*.sql` 按序应用；迁移一旦合入不可修改。

依赖可关闭性评估：Postgres 不可关闭也不可替换——运行队列、租约、调度、审批、审计与记忆全部依赖它。pgvector 可缺失（降级）。S3、Slack、Composio、模型网关可缺失。

### 通信方式

整体模式是**数据库驱动的短轮询 + LISTEN/NOTIFY 唤醒**，而非消息中间件。

- Worker ↔ 队列：短轮询 + 原子领取（`FOR UPDATE SKIP LOCKED`）；租约心跳由 worker 周期续期。
- 调度器 ↔ 实例：通过 Postgres advisory lock 与 leader lease 选出 tick 持有者（`createPostgresLeaderLease`），并以 `postgres-notify-bus` / `postgres-listener` 做状态变更广播（`runs` 表更新时附带 `NOTIFY_SESSION_AVAILABLE`）。
- Web UI ↔ core：SSE 长连接（15s 心跳），配合 REST 命令。
- Slack ↔ core：Socket Mode 长连接（进程内）。
- 桌面端 ↔ core：HTTP(S) 请求 + SSE 流。
- Swarm 内部：durable outbox 承载资源供给，消息通过 `/v1/swarm` 的 `read`/`waitMs` 轮询式读取（默认 `waitMs` 上限 10,000ms），不使用长连接订阅。
- 进程间/跨机器：core 与 worker 同镜像独立进程；沙箱执行可能跨机器；模型调用跨公网。

已知薄弱点（样本证据）：pg-boss 的 `notify: true` 因未启用 `useListenNotify` 而失效，导致 cron 队列空闲时仍每秒轮询 Postgres。这说明唤醒通道在当前实现中并未真正缩短延迟，而是以轮询兜底。

### 任务队列

任务队列有两条，均为持久化形态，最小依赖只有 Postgres。

Agent 轮次队列（`runs` 表）：
- 形态：行级持久队列，状态列于 `runs.status`，配 `attempts`/`max_attempts`、`retry_after`、`claim_priority`、`seq`。
- 领取与并发协调：`SELECT candidate.id FROM runs candidate WHERE <claimable> ORDER BY claim_priority ASC, created_at ASC, seq ASC FOR UPDATE SKIP LOCKED LIMIT n`，随后 `UPDATE runs SET status='running', lease_token=gen_random_uuid()::text, lease_expires_at=..., worker_id=...`。原子抢占由 SKIP LOCKED 保证，多 worker 无需额外协调服务。
- claimable 条件包含 sibling 约束：同一 session 若已有 running run，则该 session 的其他 pending run 不可领取——这正是「run 领取即该会话唯一 turn 锁」的实现。
- 租约与超时回收：`heartbeat` 续期；租约过期后由 reaper 将 run 置回 pending 或 failed（区分 max age 与 lease expired 两种原因）；`releaseLease` 产生 handback 并累加 `preemptions`/`handbacks`；`fail` 可按 `max_attempts` 重排。
- 崩溃循环保护：反复领取却未完成的 run 被标记为 parked，不再自动重试。
- 领取与超时回收均由**中心状态驱动**（状态在 Postgres），而非由单次执行进程在本地判断。

定时触发队列（pg-boss，队列名 `cron-fire`）：
- 形态：基于同一 Postgres 的持久化队列，策略 `short`，`notify: true`。
- 调度器以 leader lease 保护 tick，逐项计算 `nextFireAt`（`advanceNextFireAt`），经该队列投递 fire job；每次 fire 记入 `cron_fires`。
- 最小依赖：单机与分布式场景均只需 Postgres，无 Redis。

Swarm 供给队列（durable outbox）：
- 形态：durable-map 表 `swarms` + `durable-map/swarms/*` 迁移；spawn 响应 `202` 并给出 reserved 成员。
- 防重复领取：以 `requestId` 为幂等键，重复的 spawn/send 返回原预留或原消息；重启后恢复同一预留而非另分配 computer。
- 并发协调：每次 outbox sweep 最多选取 16 个待处理 swarm、最多并发协调 4 个资源；投递使用独立的 4 槽池与 per-swarm 锁；每阶段 30 秒协调截止、单次 provisioning 10 秒截止；未结算操作保留其执行槽与 swarm 锁直到副作用完成。
- 内存实现不可替代生产：文档明确「Memory stores implement the same contract for tests; they are not a production durability substitute」，且混合 memory/Postgres 存储下 swarm 不可用。

### 部署形态

#### 工作机安装（Windows / macOS）

**macOS**

- 安装方式：`npm exec --yes --package=@yc-software/qm@0.1.18 -- qm init . --org personal --target docker` 生成部署目录，`npm install` 后 `qm up` 起栈。需要 Node.js ≥24.22.1、npm ≥11.10.0、Docker Desktop（需 Buildx 与默认 Unix socket 可用）。
- 运行入口：core 监听 `http://localhost:8080`（API）与 `http://localhost:8082`（Web UI）；容器网络绑定 `127.0.0.1` 以免暴露到 LAN；健康检查 `GET /healthz` 返回 `{"ok":true}`；`qm admin-login` 打印 5 分钟一次性管理员登录链接。
- 依赖与平台约束：core 与 sandbox 镜像目标 `linux/amd64`；Apple silicon 需 Rosetta 或 Docker Desktop 虚拟化设置；官方明确「tested on x86-64 Linux, not on Apple silicon」。
- 权限：QM core 通过 Docker socket 控制引擎，官方要求在受信计算机上运行；compose 中以 `--group-add <docker.sock gid>` 授权。
- 网络：默认仅回环；配置 Ollama 时通过 `PRIVATE_NETWORK_ALLOWED_ORIGINS` 允许同网络内的 `http://qm-ollama:11434`；使用云端模型时出网到模型供应商。
- 卸载：`npm exec qm -- down` 停止并保留数据库与数据卷；`--purge` 删除 Docker/Render 数据；备份需同时复制 `~/my-qm`（含 `.env`）、`~/.config/qm/deployments/personal` 与 `qm-personal-pgdata`、`qm-personal-coredata` 两个卷。
- 桌面客户端（可选）：从 Web UI 的 **Download for Mac** 链接获取 `Install QM.dmg`，内含 Swift 安装器 `InstallQM.swift`，下载并校验签名/校验和后安装到 `/Applications`（无管理员权限时安装到 `~/Applications`），随后启动并弹出映像。签名与公证构建需在 macOS 上安装 Developer ID 证书并设置 `QM_MAC_SIGN_IDENTITY`，命令为 `npm run package:release`。卸载方式为删除应用及其数据目录。

**Windows**

- 安装方式：**官方未提供**。`docs/self-hosting.md` 明确限定为「a Mac or x86-64 Linux computer」，README 的自托管入口限定为「for Mac and Linux」，仓库内无 Windows 安装文档、无 `.exe`/NSIS 产物、无 Windows 容器路径。
- 运行入口：无第一方 Windows 入口。桌面客户端的下载接口只接受 `.dmg`，打包发布要求 `darwin`+`arm64`，`desk` helper 仅在 `target_os = "macos"` 编译。
- 依赖与硬阻断：本地沙箱后端在 `DOCKER_HOST` 非 `unix://` 时直接抛错（`sandbox.backend "local" requires a Unix Docker socket`），容器挂载写死 `/var/run/docker.sock`。Windows Docker Desktop 默认提供命名管道，因此启用本地沙箱时 `qm up` 无法完成。
- 权限与网络：Windows 侧无官方说明；可推断的仅有浏览器访问远端部署的路径。
- 卸载：不适用（无官方安装）。
- 补充事实：`qm` CLI 本身为 Node 实现，理论上可跨平台运行；但本调研未在 Windows 上运行验证，且本地沙箱后端的 Unix socket 校验构成可证实的阻断点。

**Linux**：作为部署与沙箱运行环境的官方支持平台（Docker Engine 后端、x86-64 验证环境、Kubernetes/Porter 目标）。但依 RUNBOOK 要求，Linux 支持不替代 Windows 工作机支持，Windows 缺失仍作为明确选型缺陷记录。

#### 主体功能运行位置

- 主体功能运行在**自有基础设施**（本地 Docker 主机或运营者的云账号）。core、Postgres、沙箱、调度器、Web UI 与 Slack 插件均在运营者控制之下，模型密钥归运营者。
- Local 优先适配判断：**满足**。QM 不依赖任何 QM 运营的云端服务即可运行全部核心能力；Slack 为可选；Web UI 为默认表面；提供原生本地模型（Ollama）路径以消除对模型供应商的依赖。
- 选型缺陷登记：
  1. **Windows 工作机缺失**（最高优先级）——无第一方 Windows 客户端与自托管路径。
  2. **桌面端非本地运行时**——桌面端仅连接既有部署，不打包后端，也不提供离线 Agent 执行；macOS 侧的 computer use、会议录音与本地 Whisper 能力全部绑定在 Electron 客户端内。
  3. **模型推理默认出网**——非缺陷但为强制数据外发边界，可用 Ollama 消除。
  4. **桌面端发布成熟度**——开发态的 macOS 构建被描述为「unsigned local prototype」。

#### 云端形态

QM 无自建云端组件，因此不适用「云端形态调研」的完整展开，但仍存在下列需登记的边界。

- 职责边界与组件：无 QM 运营的云端服务；不存在闭源核心模块，主干代码完整可见，MIT 协议。
- 接口、持久化与通信：全部在自有部署内闭环；对外仅两处边界——模型供应商 API（OpenAI 兼容/Anthropic 协议/网关/Ollama）与可选的 Slack 及第三方连接器（MCP、Composio）。
- 部署或托管形态：官方支持 docker（本地）、fly、aws（ECS Fargate amd64 + Lambda MicroVM agent computer）、render（平台托管）、porter（Kubernetes Helm）；第三方提供 DigitalOcean Marketplace、E2B、Superserve 与 Agent 37 托管。托管形态均为「他人托管你的自托管实例」，不改变数据归属。
- 数据、权限与网络边界：Prompts 与相关上下文发给模型供应商；computer use 的浏览器流量发给浏览器供应商；Slack 启用时身份与消息经 Slack；组织管理员可读取内容用于运维修复且每次读取被审计（[labs.ycombinator.com/qm](https://labs.ycombinator.com/qm/)、[README.md](https://github.com/yc-software/qm/blob/main/README.md)）。
- 故障影响：模型供应商不可达时，使用云端模型的回合失败；使用本地 Ollama 时推理不受影响。Slack 不可达时 Slack 表面停摆，Web 表面不受影响。Postgres 不可达时调度、记忆、审批、审计与队列全部停摆——这是单点。

## 未决项与证据边界

未决项：

1. **未做任何运行验证**。全部架构结论来自官方文档、仓库快照与定点源码阅读，未实际启动 QM、未执行一次端到端回合、未压测运行队列。
2. **Windows 的完整边界未穷尽**。已证实的阻断点是本地沙箱后端的 Unix socket 校验；`qm` CLI 在 Windows 上对 fly/aws/render 等非本地目标是否可运行未验证。
3. **桌面端是否可产出 Windows/Linux 构建未验证**。`@electron/packager` 理论上可打包当前平台，`desktop/package.mjs` 中存在 `process.platform === "darwin"` 的分支，但代码存在不等于受支持，更不等于功能可用（`desk`、Seatbelt、Swift 安装器均为 macOS 专属）。
4. **运行队列的并发承载与延迟未测量**。已确认机制，未确认规模表现。
5. **Loop 子系统在高压下的语义未验证**，尤其是 governor 阈值与 item 队列深度。
6. **文档站与主干在 Project 能力上的表述不一致**，无法判断是文档滞后还是存在未在主干暴露的过渡路径。
7. **Desktop 0.1.16 与 npm 包 0.1.20 的版本错位**（自托管文档固定 0.1.18，桌面端 package.json 为 0.1.16）提示版本序列并非单一主干推进，未核实其对应关系。

证据边界：

- 仓库快照为默认分支 `main` 于 2026-12-22 的浅克隆（`--depth 50`），因此提交历史统计仅覆盖最近 50 条提交；提交频率结论基于该窗口。
- 公开反馈为单一时窗的 50 条 issue 标题抽样，未做标签聚合，未读取讨论区，未覆盖 issue 正文；不构成整体用户反馈的代表性结论。
- 「未发现」型结论均限于本次证据窗口：未发现 Windows 安装路径、未发现 Issue/Plan 对象、未发现非 Postgres 的持久化依赖。
- 本次未调研遥测、监控、指标与错误上报；未开展任何竞品比较或选型矩阵。

## 后续验证建议

1. **Windows 最小验证（优先级最高）**：在 Windows 工作机上安装 Node 24 与 Docker Desktop，执行 `qm init --target docker` 并在 `sandbox.backend: local` 与 `sandbox.backend` 留空两种配置下各跑一次 `qm up`，记录失败点与错误文本，固化选型结论。
2. **非本地沙箱后端在 Windows 上的可行性**：确认 CLI 是否存在完全绕过 `hostDockerSocket()` 的执行路径（例如 `qm up` 时不启用 local backend），以及 `DOCKER_HOST` 的实际读取位置。
3. **运行验证**：以 `qm init --target docker` 起一套本地实例，执行一次人工回合与一次 cron 触发回合，观察 `runs` 表状态迁移与 `items` 写入，验证租约、领取与恢复路径与源码判断一致。
4. **规模与延迟基线**：在受控并发下测量 run 队列的领取延迟、cron 队列空闲期的 Postgres 轮询频率，并复核 `useListenNotify` 未启用对 LISTEN/NOTIFY 通道的实际影响。
5. **对象模型缺口核对**：针对 Index 关注的 Issue/Plan/Task 语义，检索是否存在尚未在主干暴露的实验分支或 ADR 提案，避免以「不存在」误判为「尚未实现」。
6. **版本线对应关系**：梳理 npm 包版本、桌面端版本与 Git tag 的发布对应关系，确认桌面端与 core 的兼容矩阵。
7. **文档一致性核对**：就 docs 站对 Project 的表述与迁移 0037 的不一致，向官方确认当前用户可见的产品表面。
