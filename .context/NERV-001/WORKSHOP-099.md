# OpenHuman（tinyhumansai/openhuman）技术产品调研

> updated_by: MCode - MiniMax M3
> updated_at: 2026-12-22（Asia/Shanghai）
> evidence_window: 2026-12-22；tinyhumansai/openhuman main@737e798ed9d649fa8f92b3440480c5ac536cf582（2026-12-15）；最近正式 Release v0.64.15（2026-10-09）；官方文档、模块 README 与公开 Issue 状态截至 2026-12-22

## 交付结论

### OpenHuman 是本地单进程的 Agent 执行宿主与持久工作流运行器，不构成 Stateful 中心调度器

**已确认**：产品确实持久拥有一批工作对象——Flow 图（含草稿、修订、检查点）、Cron 作业与运行记录、对话线程、Agent 定义（`agent.toml`）、分离子 Agent 的类型化任务账本，以及外部任务源的摄取账本。这些对象写入本地存储后跨进程重启可恢复，不依赖单次会话上下文。

**架构判断**：按本 Index 的判定基准，它不满足 Stateful 调度系统条件，归类为**「持久化工作流运行器 + Agent 执行宿主」**：调度决策（谁在何时可执行、按什么顺序推进）被完整下沉到一个**不属于本仓库的原生模块**（`tinyflows`）内，核心仓库只保留触发、策略、审批回调与结果投影；同时产品**没有面向外部调度中心的任务领取协议**——既不暴露可供外部调度的任务队列，也没有让工作机主动向中心认领工作的接入面。

**证据边界**：「调度引擎不在本仓库」是源码与官方文档双重确认的事实；「因此不能把该产品当作可自证的调度内核」是架构推导，不是运行验证。

### 最接近持久编排对象的是 Flow 图，但它不是通用任务对象

**已确认**：Flow 是「保存的、类型化的步骤图」，有 22 种节点类型（画布当前开放 15 种），支持扇出、汇合、有界循环与子工作流。它有完整的持久生命周期：创建/编辑/启用/运行/恢复/取消、图修订历史与回滚、草稿提升、乐观并发（`version_conflict`）。运行侧有 run 行、检查点、审批停驻（`pending_approval`）与 `flows_resume` 续跑。

**已确认**：Flow 的图校验、编译、执行、run 行、检查点、取消与 dedup 结算**全部由 `tinyflows` 模块拥有**，OpenHuman 只做推理就绪与兼容性预检、策略与审批回调、可信工作流来源、事件投影与导出。[flows 域 README](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/crates/openhuman-core/src/flows/README.md)、[flows-on-tinyflows](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/developing/architecture/flows-on-tinyflows.md)

**未决**：Flow 的 `shell` 节点没有 runner，`approval` 节点改为停驻等待 `flows_resume` 而不自行弹卡；`webhook` 触发器在启用时只记录告警，**收到的 webhook 请求被观测但从不启动运行**。这三处在官方文档中明确写为「尚未接线」，本报告未做运行验证。[官方 Workflows 文档](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/features/workflows.md)

### 工作对象之间没有依赖关系模型，生命周期由各自领域分别持有

**已确认**：依赖与顺序只存在于**单个 Flow 图内部**（节点边、phase DAG、map-reduce 扇出）。Flow、Cron 作业、对话线程、分离子 Agent 任务之间**不存在** `blocks`/前置依赖/统一状态机/阻塞关系；`Loop`/`scatter`/`gather` 等并行原语也只在图内成立。

**已确认**：调度意义上的「计划对象」缺位。官方在 Goals and to-dos 页明确写明：会话待办清单**只存在于进程内存中**，是 Agent 自己的步骤清单，不是可管理的任务看板，也没有 `thread_goals`/`todos`/`threads_task_board` 这类 RPC 端点；`goal_set`/`goal_get`/`goal_complete` 是线程内目标而非调度对象。[Goals and to-dos](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/features/goals-and-todos.md)

**已确认**：外部任务摄取（GitHub/Notion/Linear/ClickUp）当前**功能不完整**：拉取阶段是桩，`ComposioProvider::fetch_tasks` 已在 tinymemory v1.13.4 上游删除且无替代，`pipeline::fetch_tasks_unavailable` 拒绝所有 toolkit；去重、富化、路由、存储、对账等外围阶段仍存活，因此 `preview_filter` 与 `list_databases` 恒报错。[task_sources README](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/crates/openhuman-core/src/integrations/task_sources/README.md)

### 崩溃后的恢复是「结算为终态」，不是重新排队或转交；共享后端下连清扫都不执行

**已确认**：分离子 Agent 的类型化生命周期账本（Pending → Running → Completed/Failed/Cancelled）落在 TinyAgents 的 `DriverTaskStore` 上，写入存储后端的 `orchestration_*` 文档集合，按 workspace + 作用域缓存。开机时 `reconcile_orphaned_tasks_on_boot` 调用 TinyAgents 的 `reconcile_orphaned_tasks` 对孤儿任务做**终态结算**，OpenHuman 侧只负责补写孤儿原因与投影终态事件。[task_ledger.rs](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/crates/openhuman-core/src/agent/orchestration/running_subagents/task_ledger.rs)、[orchestration README](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/crates/openhuman-core/src/agent/orchestration/README.md)

**已确认**：该清扫在共享后端上**被显式跳过**。源码注释写明：多个 core 共享后端时，账本里的非终态任务可能属于另一个存活进程，结算它会中断仍在运行的工作，只有本进程独占的后端（文件、SQLite、内存）才能清扫。存储层文档同样写明「开机恢复（如孤儿运行清扫）在共享后端上被跳过」。[storage README](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/crates/openhuman-core/src/storage/README.md)

**选型影响**：产品内**不存在**「Agent 退出/断线后由原 Agent 恢复、转交其他 Agent 或重新排队」的机制；恢复语义是「结算失败」。账本本身还有降级路径：后端不可达时退化为内存账本，即崩溃后的恢复证据也可能不存在。

### Cron 是产品内唯一的中心化定时调度器，但调度器所有权被限制在本进程

**已确认**：调度运行时不在核心内。`tinyflows` 模块拥有调度器运行时（轮询遍、**进程级运行认领**、带退避的重试、完成与再调度）、Cron 作业与运行存储、以及时间表达式计算；核心只通过 `tinyflows-bus` 的 schedule 契约（v6）访问，并保留回调、文档端口、作业类型处理器注册表、投递、限额与 RPC/工具面。核心的常规依赖图明确排除 TinyFlows 引擎、Catalog、Copilot、drivers 与 schedule 实现。[cron README](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/crates/openhuman-core/src/cron/README.md)

**已确认**：防重复领取由模块维护的「每调度作用域 + 作业 ID 的 occurrence claim」实现，主机调度器与手动运行共用稳定的 `DocScope` 身份，因此同一文档作用域内的作业不会重叠，不同 workspace 或 Agent 作用域彼此独立；文档明确指出两个进程的 pass 不会让同一 occurrence 跑两次。轮询间隔为 `reliability.scheduler_poll_secs`（不低于 5 秒），重试由 `reliability.scheduler_retries` 控制、指数退避从 `reliability.provider_backoff_ms` 起（至少 200 ms），作业自身 `policy.retries` 优先。

**已确认**：调度作用域被限定在**本进程内**：操作者与每个活跃嵌入 Agent 各有一个 `JobDispatcher`；主机决定何时运行某 Agent 的作业时只能调 `run_agent_pass(agent_id)` 单独跑该 Agent 的一批，且必须不再跑覆盖同一作用域的调度循环——「循环的调度器拥有该作用域，pass 会被拒绝」。这是**单进程多调度器互斥**，不是分布式多节点协调。

**架构推导**：结合上述，按本 Index 的分类，产品应归为「任务执行宿主 + 持久化自动化运行器」；其 cron 与 Flow 提供了真实的状态持久性与恢复语义，接近「Stateful」，但调度语义本身位于仓库外、作用域限于单进程，且不存在跨对象任务依赖，因此不能判定为本 Index 所寻的 Stateful 调度中心。

### 主体能力运行在工作机本地，云端是可选增值层，但桌面壳默认绑定它

**已确认**：核心仓库**不含任何托管端口、路由或主机名**，CI 用 `scripts/ci/check-core-hosted-free.mjs` 强制这一点；一切托管行为由 `openhuman-tinyhumans` 层通过通用注册表接入。[架构文档](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/developing/architecture.md)

**已确认**：桌面壳与 CLI 默认连接 TinyHumans 后端（`host::desktop` / `host::cli` 使用 connected preset），而 `run_server` / `run_server_headless` 使用 embed 的 cli preset、**不连接后端**。同一文档还写明 `host::desktop` 连接 TinyHumans 后端而 `run_server*` 不连接，且后端鉴权、登录令牌交换与 `/auth/me` 归属 `openhuman-tinyhumans`。[openhuman-rpc README](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/crates/openhuman-rpc/README.md)

**已确认**：桌面形态的核心是**强制登录门**——首次启动第一屏是「Sign in! Let's Cook!」，官方入门流程第 2 步就是登录；没有 TinyHumans 账号时，托管能力返回 `BACKEND_UNAVAILABLE:` 哨兵而不发请求。[入门文档](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/overview/getting-started.md)

**Local 优先适配判断（部分符合，存在明确缺陷）**：
- 符合的部分：配置、会话、工作区、存储、调度、工具执行、审批全部落在工作机；隐私 `local_only` 模式在**推理提供方工厂**处拒绝构建任何外部提供方，并在出口点阻断网络工具、web 搜索、Composio 调用与云端 embedding，只放行本地运行时。[隐私模式文档](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/features/privacy-mode.md)
- 缺陷一：桌面形态默认走托管路由、托管集成 OAuth 与托管工具调用，离线不可用；`local_only` 仍**刻意放行后端控制面往返**（登录、会话、团队、计费、集成连接管理与目录读取）。
- 缺陷二：语音不在 `local_only` 覆盖内——没有本地 STT 引擎，语音识别与转写经托管 STT 代理或第三方 STT 提供方离开设备。
- 缺陷三：记忆引擎默认是 TinyHumans 托管的 CortexDB；不配置任何记忆引擎时「记忆关闭，Agent 每次对话从零开始」。

### Windows 与 macOS 都有官方原生安装包，但发布资产不含 Windows ARM64，也不含 macOS/Windows 的独立 headless core 二进制

**已确认**：v0.64.15 的 21 个发布资产覆盖 macOS（`aarch64.dmg`、`x64.dmg`、两种 `.app.tar.gz`）、Windows（`x64_en-US.msi`、`x64-setup.exe`）、Linux（amd64/arm64 `.deb`、两种 AppImage），以及仅 Linux 的 `openhuman-core-*.tar.gz` 两个 headless 服务端二进制。[v0.64.15 资产列表](https://github.com/tinyhumansai/openhuman/releases/tag/v0.64.15)

**已确认**：平台支持表写明 macOS 为 Intel + Apple Silicon，**Windows 仅 x64**，Linux x64 + ARM64。安装方式为 macOS `.dmg`（或 Homebrew cask，会滞后一个版本）、Windows `.msi`/`.exe`、Linux `.deb`/AppImage；另有 `scripts/install.sh` 与 `scripts/install.ps1`，会下载对应包并核对 GitHub 公布的 SHA-256（脚本本身未签名）。[平台文档](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/features/platform.md)、[INSTALL.md](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/INSTALL.md)

**已确认（重要边界）**：headless `openhuman-core serve` 的官方部署指南以 Linux 服务器为对象（DigitalOcean App Platform、Fly.io、任意 VPS 的 Docker Compose、OCI Terraform），发布资产中的 `openhuman-core` 服务端二进制**只有 Linux 两种目标**。因此在 Windows 与 macOS 工作机上，官方发布渠道没有独立的 headless core 二进制；只能构建桌面应用（其内嵌 core）或从源码构建（Rust 1.99.1、Node.js 24+、pnpm 10.10.0、CMake、Ninja、ripgrep）。[云部署文档](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/features/cloud-deploy.md)

**选型缺陷**：Windows 侧曾长期存在两个生产就绪阻塞项——`%TEMP%` 目录 ACL 使原生模块被拒（导致记忆与连接器不可用），以及十六进制路径超 `MAX_PATH` 且应用未开 `longPathAware`。两者均属 Windows 专属路径问题，且第一个直接决定**调度引擎模块能否加载**。相关 Issue（#6008、#6009）在 2026-09-24 与 2026-10-10 关闭，生产就绪总检查单 #6047 于 2026-10-12 关闭。[#6008](https://github.com/tinyhumansai/openhuman/issues/6008)、[#6009](https://github.com/tinyhumansai/openhuman/issues/6009)、[#6047](https://github.com/tinyhumansai/openhuman/issues/6047)

### 选型缺陷清单与改造边界

1. **调度语义在仓库外**：TinyFlows 以独立发布的原生模块形式存在，调度器、Flow 引擎、记忆引擎、渠道、连接器等 12 个模块都是**运行时从固定 GitHub Release 下载并校验摘要后 dlopen 进同一进程**的 `cdylib`。核心仓库无法自证或替换调度行为，且离线首启需要可达的 Release 源。[模块 README](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/crates/openhuman-core/src/modules/README.md)
2. **模块隔离有限**：模块与核心共享地址空间、权限与崩溃域；tinybus 的超时、有界队列与 panic 捕获只能约束普通行为错误，挡不住段错误；tinybus 永不卸载库，被拒或故障的模块会一直失败到进程重启。
3. **无跨对象任务依赖模型**：无法表达「A 阻塞 B」「A 完成后解锁 B」这类关系，也就无法把外部任务系统的工作映射成产品内的依赖图。
4. **无外部接入协议**：A2A（Agent-to-Agent）集成 Issue #3463 自 2026-06-06 起保持 open，覆盖 agent-card 发现、接受任务、委派外部 Agent、流式推送与多实例协调五个阶段，目前均未落地；因此第三方调度中心无法按标准协议把任务交给 OpenHuman 执行。[#3463](https://github.com/tinyhumansai/openhuman/issues/3463)
5. **多机语义未被官方兑现**：官方编排文档写「跨机器」协调 Agent，但同一份文档的「What is next」列出两项路线图项——「让图能跨实例的 agent-to-agent 协议」与「durable swarm task graphs」。官方路线图同时说明 A2A 伞形 Issue 仍未关闭。文档表述与路线图存在张力，本报告按路线图与 Issue 状态记录该能力尚未提供。[编排文档](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/features/orchestration.md)、[路线图](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/overview/roadmap.md)
6. **「500 个 Agent 跑在 $10 VPS」是单进程内并发，不是分布式**：官方嵌入文档写明 `Runtime::agent(spec)` 在**一个进程内的一个 core** 上实例化任意数量 Agent，并明确要求「不要为每个 Agent 建一个 core」。README 的性能主张应按单进程多 Agent 理解，不能外推为分布式调度能力。[Agent harness 文档](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/developing/architecture/agent-harness.md)
7. **桌面端强制登录**：Windows/macOS 工作机的产品入口是登录门后的桌面应用，离线私有化需要走 headless core + 自带模型/搜索/Composio 凭证的路径，而不是直接装桌面版。

## 调研目标

- 判断是否持久拥有工作对象、对象关系、任务生命周期与执行归属。
- 说明任务摄取、分派、持续推进、失败恢复及人工介入方式。
- 核验 Windows 与 macOS 工作机的安装、接入与完整运行形态。
- 判断 Local 优先适配程度、云端依赖及数据与权限边界。
- 识别最小依赖、架构范式及私有化和调度改造边界。

## 产品调研

### 产品定位与目标用户

**已确认**：OpenHuman 是 GPL-3.0 许可、以 Rust 编写核心的桌面 Agent 产品，官方定位是「面向人的桌面应用 + 面向开发者的 Rust 库」，主打单进程内高密度 Agent 运行、低 token 消耗与可嵌入的 typed Rust API。[README](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/README.md)

**已确认（官方自陈）**：仓库带 `early beta` 标记，README 写明「正在积极开发中，预计会有毛刺」。路线图把「去掉 early beta」定义为一张可勾选的检查单，并说明「勾选不等于测试通过」。

**目标用户**：三档并存——(a) 个人用户，用桌面应用管理自己的邮件、代码库、记忆与消息渠道；(b) 想把 Agent 嵌进自己产品的开发者，通过 `openhuman-embed` 的 `Runtime`/`AgentSpec`/`Harness` 以 Rust 库调用；(c) 运维方，把 `openhuman-core` 当无头 JSON-RPC 服务部署到服务器。[嵌入文档](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/developing/embed/README.md)

**边界判断**：它不是组织级工作运营平台，也不是已有的租户/项目/工单资产管理系统。官方的编排层面向「单个用户的一组 Agent」，多用户隔离由 SaaS profile 承担，而不是由项目或任务容器承担。

### 核心流程

1. **人在桌面应用里发起一次工作**：安装 → 登录（社交或 API key）→ 选择托管或自带模型/搜索/连接器凭证 → 在对话线程里提问 → 本地 core 跑 Agent 回合（模型循环 + 工具 + 记忆召回）→ 结果落在对话线程，Agent 产出落到可见的 Files 目录。这是执行宿主流程。
2. **定时工作（cron）**：Agent 或用户用 `cron_add` 建作业（cron 表达式 / 一次性 / 间隔 / 活跃时段），模块的调度器按 `reliability.scheduler_poll_secs` 轮询，取到期作业、认领 occurrence、执行 Agent 回合或 shell，写运行记录并投递结果到渠道。Agent 作业有**至少 5 分钟**的间隔下限，`cron_add`/`cron_update` 会拒绝更密的表达式并指出哪两次运行太近。
3. **事件触发的结构化工作（Flow）**：用户在聊天里描述自动化 → `workflow_builder` 子 Agent 用 `propose_workflow` 起草图（该工具**只能验证和描述，不能保存或启用**）→ 用户在画布上审阅并点「Save & enable」→ 走 `flows_create` RPC → 触发器按类型绑定（`schedule` 绑定成 Cron 作业、`app_event` 由 Composio 触发事件匹配、`manual` 手动跑、`webhook` 未接线）→ 运行在 `tinyflows` 引擎上执行，按审批门停驻/续跑。
4. **外部触发进入 Agent（triage）**：Composio webhook、HTTP webhook、任务源卡片、桌面通知、临时 RPC 都先构造 `TriggerEnvelope`，经 triage 判定为 `drop`/`acknowledge`/`react`/`escalate`，再在审批门拦截后触发 `trigger_reactor` 或 `orchestrator` 子 Agent。判定走**分层链**：先云端、一次 429/瞬时/畸形回复重试、再本地模型臂；预算耗尽或提示守卫拒绝则直接跳到本地臂；本地臂也不可用时返回 `Deferred { defer_until_ms: 30s }` 而不是报错。

以上是文档与源码确认的设计链路，**不是本次运行成功记录**。

### 功能地图与边界

| 能力域 | 当前证据确认的能力 | 不应外推的能力 |
| --- | --- | --- |
| 执行宿主 | 模型循环、20 个工具、MCP、skills、BYOK 与本地模型、26 个提供方、路由 | 分布式任务池、跨机器工作认领 |
| 持久工作流 | Flow 图（22 类节点）、修订、草稿、检查点、审批停驻、恢复、取消 | 跨工作对象的任务依赖图 |
| 定时调度 | Cron 作业、occurrence claim、退避重试、运行记录、渠道投递 | 多节点调度器协调、租约式工作分派 |
| 多 Agent | 子 Agent 至多 3 层、空闲 worker 复用、模型分层路由、map-reduce 扇出、无进展熔断 | 跨实例的 Agent 协议（A2A 未落地） |
| 记忆 | 内置记忆（每回合召回并带引用）、两个记忆引擎、可换引擎 | 引擎之外的第三方记忆适配器（路线图项） |
| 渠道与集成 | 14 个消息渠道、119 个 Composio OAuth 应用、实时触发、Skills 与 Webhooks | 渠道即调度中心 |
| 桌面控制 | 真实 Chrome 驱动与桌面应用控制、无截图点选、支付前停下 | 跨平台的统一远程桌面 |
| 安全 | 审批门、OS 沙箱或 Docker 沙箱、`local_only` 隐私模式、OS keyring 存密 | 完整的组织级权限与审计模型 |
| 库形态 | `openhuman-embed` 的 `Runtime`/`AgentSpec`/`Harness`，单进程多 Agent | 让外部调度中心领取任务的标准接入面 |

对应边界以[官方能力说明](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/README.md)、[flows 域 README](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/crates/openhuman-core/src/flows/README.md)、[cron 域 README](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/crates/openhuman-core/src/cron/README.md)为依据；「未确认」不表示已经审计并证明全仓库不存在。

### 维护状态与版本演进

**已确认快照**：仓库创建于 2026-02-18，最近正式 Release 是 v0.64.15（2026-10-09，21 个资产）；主干最后推送为 2026-12-15（`737e798e`）。即**主干在 Release 之后仍有约两个月的推进，且尚未产出新的正式发行版**。README 的 `early beta` 标记未摘除。

**已确认**：发布流程本身是人工门控的——`v<version>-staging` 标签 → 人工完成冒烟检查单并把勾选块原样贴成提交评论 → `Release-Approval` 审阅者核对后触发 production 流程，**没有 release PR**。这与「主干持续推进但发行节奏滞后」的观察一致。[发布策略](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/developing/release-policy.md)

**关键版本演进**（只记影响部署、接入、Local 优先与架构范式的方向性变化）：

- **v0.64.14（2026-10-08）**：Files 与项目工作区可见化、内存引擎可切换的 memory v2、实时语音 Agent、**会话存储从工作区迁到宿主注入的 session store**、Cron 运行结果可回投到发起对话、Windows 权限状态归一化与沙箱子进程环境转发改进、**移除应用内模型下载与 Ollama 生命周期管理**（改为使用用户自备端点）、macOS 模块包公证与签名验证、headless 部署的 keyring 支持。[v0.64.14](https://github.com/tinyhumansai/openhuman/releases/tag/v0.64.14)
- **v0.64.15（2026-10-09）**：紧接上一版的小版本修订，是当前最新发行版。
- **主干（2026-10 至 2026-12，未发行）**：大量以 `fix(...)` 形式的安全与归属修复落地，含「流程中的每个执行调用都停在需要审批的关口」「浏览器任务在调用开始时确定归属并在流程运行间保持」「本地模式下记忆留在设备上」「频道白名单写入运行时解析后的配置」「SaaS 模式下为每个 profile 限制回合数、请求数与响应大小」「审批与启用绑定到被审阅的流程修订」等——说明多租户与审批边界仍在密集收紧。[主干提交](https://github.com/tinyhumansai/openhuman/commits/main)

**已确认**：vendor 子模块在 2026-12-15 一次性更新到各库最新发行版（`chore(vendor): move vendored modules and libraries to their latest releases`），这是 21 个上游库的集中推进。

### 生态与反馈

**生态入口**：21 个 `tiny*` 家族 git 子模块（tinyagents、tinyflows、tinychannels、tinyhumans-sdk、tinybus、tinymemory、tinywallet、tinyhosts、tinymcp、tinybox、tinydocs、tinyvoice、tinyjuice、tinyconnectors、tinyskills、tinycomputer、tinysearch、tinystoragedrivers、tiny-artifacts、tinyeventqueues、tinysecurity）；独立的 [openhuman-benchmarks](https://github.com/tinyhumansai/openhuman-benchmarks) 公开基准仓库；GitBook 文档、Discord、Reddit、X；GitHub Discussions 与 Issues 开放。

**反馈主题**（只收录影响部署、接入、Local 优先判断、依赖剥离与架构范式的）：

- **Windows 安装链路仍在收敛**：[Issue #8819](https://github.com/tinyhumansai/openhuman/issues/8819)（2026-12-10）报告 Windows 安装器在 GitHub 限流时只显示裸 403、拒绝 32 位 PowerShell、且把 MSI 留在临时目录。单条、无复现记录，不能外推为普遍安装失败，但与 #6008/#6009 同属 Windows 生产就绪主题。
- **记忆引擎对托管计划有绑定**：[Issue #8778](https://github.com/tinyhumansai/openhuman/issues/8778)（2026-11-25）报告 CortexDB 作用域根不可配置，导致自带 key 的用户在 Free 计划下无法存储记忆（402/403）。这是 Local 优先判断的直接反例样本。
- **数据迁移路径存在断点**：[Issue #8832](https://github.com/tinyhumansai/openhuman/issues/8832)（2026-12-08）报告从 OpenClaw 导入的预览因 `openhuman.migrate_openclaw` 未知方法而失败。
- **外部协议缺失被反复提出**：[Issue #8828](https://github.com/tinyhumansai/openhuman/issues/8828)（2026-12-07）请求支持 ACP，与长期 open 的 A2A 伞形 Issue #3463 指向同一缺口。
- **模块生命周期可观测性不足**：[Issue #8851](https://github.com/tinyhumansai/openhuman/issues/8851)（2026-12-10）要求在有界重试后仍 pending 时告知宿主模块 close 未完成。
- **官方路线图文档与 Issue 状态存在滞后**：路线图页把 #6008、#6020 标为 Open，但 API 显示它们分别于 2026-10-10 与 2026-09-09 关闭，#6047 总检查单于 2026-10-12 关闭。路线图页自述「这是对公开 Issue 的阅读，不是承诺」，文档滞后应按文档滞后记录，不能当作能力缺失。

## 技术架构调研

### 系统全貌与运行形态

```text
工作机（Windows / macOS / Linux）
┌─ 桌面形态：Tauri v2 外壳（openhuman-app）
│    ├─ React 前端 webview ──HTTP JSON-RPC(loopback:7788)/Socket.IO──┐
│    └─ 内嵌 core 进程（tokio task，openhuman_rpc::host::desktop）    │
│         ├─ openhuman-core（Rust 领域层，零托管端口）                │
│         ├─ openhuman-tinyhumans（托管层：SDK 传输、BackendClient）  │
│         ├─ 12 个 dlopen 原生模块（tinyflows / tinymemory / …）      │
│         └─ 存储后端（默认 sqlite:<workspace>/storage）              │
└─ 无头形态：openhuman-core serve（JSON-RPC + SSE + WS，默认 7788）
     └─ 可选连接 TinyHumans 后端（run_server_saas 走 SaaS preset）

外部：TinyHumans 后端（api.tinyhumans.ai，Socket.IO + REST）
     Composio（119 个 OAuth 应用 + 实时触发）、CortexDB（托管或自建）
     模型提供方（托管 / BYOK 26 家 / 本地 Ollama·LM Studio·MLX）
```

**已确认的运行形态**：
- 桌面应用**没有 sidecar**：核心以 tokio 任务形式链接进同一进程，前端通过 loopback HTTP 访问 `/rpc`；桌面外壳**独占一份 core**（架构文档明确「There is no sidecar: the desktop bundle links the core in-process」）。
- 三个宿主形态共用 `openhuman_rpc::host`：`host::desktop`（桌面壳内嵌服务）、`host::cli`（`openhuman-core` 二进制）、`host::tui`（ratatui 终端 UI，不开 HTTP）。
- 核心有两段式生命周期：`CoreBuilder::build()` 只做初始化（注册控制器、加载主密钥、播种 bearer、初始化工作区绑定存储），`openhuman_rpc::server::serve(...)` 才绑定监听端口并启动后台服务。
- 三个正交的能力收窄轴：`ServiceSet`（哪些后台服务与传输在跑）、`DomainSet`（哪些领域家族存在）、`ToolGroups`（工具如何暴露）。预设含 `desktop()`、`headless_api()`（仅 HTTP JSON-RPC，无 Socket.IO/cron/频道）、`embedded()`、`none()`。[core/runtime README](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/crates/openhuman-core/src/core/runtime/README.md)
- 「500 个 Agent 跑在 $10 VPS」对应 `DomainSet`/`ServiceSet` 的 `none()` 或 `embedded()` 预设 + 单进程多 Agent，**不是多机**。

**已确认**：核心 crate 明确不依赖 `tinyhumans-sdk`、不含后端模块，CI 用 `check-core-hosted-free.mjs` 强制「无托管端口/路由/主机名」；`scripts/ci/check-crate-chain.mjs` 强制严格的 crate 依赖链 `openhuman-core → openhuman-embed → openhuman-tinyhumans → openhuman-rpc → app/cli/tui`，三个宿主只依赖 `openhuman-rpc`。

### 主要组件与核心链路

**主要组件与职责边界**：

| 组件 | 运行位置 | 职责 | 明确不承担 |
| --- | --- | --- | --- |
| `openhuman-core`（crate 名 `openhuman`） | 进程内 | 领域逻辑：Agent 回合、线程、配置、安全、审批、工具、通道、记忆宿主、cron 宿主策略、flows 宿主适配 | 不含托管端口/路由/主机名；不含 TinyFlows 引擎与 schedule 实现 |
| `openhuman-embed` | 进程内 | 类型化库门面：`Runtime`/`RuntimeBuilder`/`AgentSpec`/`Harness` | 无托管代码、无传输 |
| `openhuman-tinyhumans` | 进程内 + 出网 | 全部托管能力：SDK 传输、`BackendClient`、托管推理/记忆/语音/通道/集成提供方、托管 RPC 代理（计费、团队、用量、公告、webhook 隧道、托管 Telegram/Discord 关联、后端代理 OAuth）、登录会话属主 | 无业务逻辑 |
| `openhuman-rpc` | 进程内（监听可对外） | JSON-RPC 2.0 编解码、axum 路由、Socket.IO、SSE/WS、监听器、`run_server*`、三类宿主启动、SQLite 会话存储 | 不解释任何方法语义（分派归核心） |
| `openhuman-app` | 桌面 | Tauri v2 薄壳 + React 前端，内嵌 core | 不承载领域逻辑 |
| `openhuman-cli` / `openhuman-tui` | 终端 | `openhuman-core` 二进制 / ratatui 终端 UI | 不承载领域逻辑 |
| `tinyflows` 等 12 个原生模块 | **同一进程内 dlopen** | TinyFlows：图校验/编译/执行、Catalog、Runs、schedule 服务、Copilot；其余负责文档、记忆、渠道、连接器、搜索、语音、钱包、MCP、浏览器/桌面、托管部署、事件队列 | 不反向依赖核心；不发布 DomainEvent |

**核心链路一：定时作业到 Agent 执行（cron）**

```text
cron tick（reliability.scheduler_poll_secs，≥5s）
  └─ JobDispatcher.tick → 模块 TickScheduler
       ├─ DueJobs / claim_slot（文档端口，进程级 occurrence claim）
       ├─ claim 后由模块重试循环包裹（scheduler_retries + 指数退避）
       └─ 回调进宿主 ScheduleHost：
            Execute（shell/agent）→ scheduler/executor.rs
            ScheduleTrigger（flow）→ scheduler/run_delivery.rs
                 └─ agent 作业直接跑该作业的 Agent（不经 triage）
  └─ 失败分类（retryable / 永久）→ 健康状态转换事件 → 投递
```

**核心链路二：外部事件到结构化流程（Flow）**

```text
Composio 触发事件 / Cron 调度触发
  └─ bus::FlowTriggerSubscriber
       ├─ 载入 flow，检查 enabled 与触发类型
       ├─ app_event：按 toolkit/slug 匹配
       ├─ try_acquire_dispatch(flow_id)：该 flow 已有触发式运行在飞则跳过（单飞）
       └─ spawn_run → ops::flows_run
            └─ 宿主预检（归属、兼容性、推理就绪、可信输入信封）
                 └─ 模块 Runs.StartRun（模块拥有执行、run 行、检查点、取消、去重结算）
                      ├─ parked(pending_approval) → 保留绑定 + 检查点 → flows_resume 续跑
                      └─ finished → 发布 FlowRunFinished 一次
```

**核心链路三：崩溃后的恢复**

```text
进程启动
  ├─ reconcile_orphaned_tasks_on_boot（仅本进程独占的后端：file/sqlite/memory）
  │    └─ TinyAgents reconcile_orphaned_tasks → 孤儿子 Agent 任务结算为终态 + 投影终态事件
  ├─ Flow 开机恢复与 parked 运行过期 → 调用模块的 Runs 操作，只投影模块真正改动的行
  └─ reconcile_schedule_triggers_on_boot → 为每个 enabled 的 Flow 重新武装 schedule 触发
```

**关键边界与约束**：
- 触发器绑定与安全策略由宿主侧硬规则兜底：无人工的触发（`schedule`/`app_event`/`webhook`）创建的 Flow 一律**创建即禁用**；含副作用节点（`tool_call`/`http_request`/`code`）的 Flow 一律**强制 `require_approval = true`**；触发类型从人工改为自动时更新操作会把 Flow 关掉；`flows_duplicate` 永远产出禁用的未绑定副本。
- Agent 无法自行开启自动化：`propose_workflow` 只能验证与描述；`flows_set_enabled` 不在 Agent 工具表内。
- 子 Agent 深度上限 3 层；子 Agent 继承父的 origin 但**不继承**「定时动作」标记，授予条件严格（`scheduled_actions = true`、工具必须是具名白名单、非 SaaS 模式、子 Agent 必须 `sandbox_mode = "sandboxed"`、且必须跑在根的工作区内）。
- 频道式投递有租户约束：后台输出只投递给产生它的租户。

### 主要依赖

**只记录影响安装、运行、部署或关键能力的依赖**：

- **运行时下载的原生模块（硬依赖）**：核心从**固定的 GitHub Release** 下载 12 个模块产物，核对编译进 crate 的摘要后交给 tinybus 准入，再 `dlopen` 进本进程。模块清单：`tinycomputer`、`tinysearch`、`tinydocs`、`tinywallet`、`tinyjuice`、`tinyvoice`、`tinymcp`、`tinyconnectors`、`tinybox`、`tinychannels`、`tinyflows`、`tinyhosts`。
- **存储驱动**：`tinystoragedrivers` v0.11.0（vendor 子模块），提供 `memory` / `sqlite` / `mongodb` / `file` 四种驱动。`storage-sqlite` 是默认 feature 且随产品发布；`file` 始终编入；`storage-mongodb` 不在默认 feature，**云构建才开启**。URL 缺失驱动时在 `open` 阶段失败并指明所需 feature。
- **SQLite**：`rusqlite = "=0.40.2"`（bundled），root 与 Tauri 两个 Cargo 世界固定同一版本、解析到同一条 `libsqlite3-sys` 链；需 Rust 1.99 工具链（≥1.96）提供构建脚本所需的 `cfg_select!` 宏。
- **传输栈**：`axum` + `socketioxide` + tokio（`server` feature）；`reqwest` + `rustls-tls`（`http-client` feature）。
- **Agent 循环**：`vendor/tinyagents` 子模块家族（tinyagents-harness/-definition/-registry/-session/-runtime/-orchestration）。
- **构建期工具链**（源码构建时）：Git、Node.js 24+、pnpm 10.10.0、Rust 1.99.1（rustfmt 与 clippy）、CMake、Ninja、ripgrep，以及各平台桌面构建前置。
- **外部服务依赖**（按形态可选）：模型提供方、Composio、CortexDB、TinyHumans 后端。

**改造影响**：调度、Cron 执行与 Flow 引擎均依赖运行时下载的模块产物，**无法只通过替换本仓库代码来改造调度行为**；要做私有化调度改造，需要同时承担模块准入链（摘要 + ABI + 目标三元组 + 指针宽度 + 字节序 + feature 位 + 拒绝 `panic=abort`）与模块自身行为的变更。

### 接口形态

**已确认（系统边界上的接口类型与用途）**：

- **JSON-RPC 2.0 over HTTP**：`POST /rpc`，body 上限 64 MiB（为承载四张 base64 图片的 `channel_web_chat` 回合而设），其余路由沿用 axum 的 2 MiB 默认。**成功与失败都用 HTTP 200**，失败以 `error` 成员 + 错误码 `-32000` 表达。鉴权用 `Authorization: Bearer <token>`，token 来自 `OPENHUMAN_CORE_TOKEN` 或首次启动生成的 `{workspace}/core.token`（0o600）；方法语义由核心的 `invoke_method` 解析，服务端不解释方法。
- **Socket.IO**：桌面 webview 的实时通道。同一 socket 既承载 `rpc:request`/`rpc:response`/`rpc:error`，也承载核心向外的 DomainEvent。
- **SSE / WebSocket**：`/events` SSE 流；dictation 与 live-voice 的 WebSocket 会话；另有 OpenAI 兼容的 `/v1` 推理路由、OAuth 回调、`/dev/connect`、`/health`、schema 路由。
- **Origin 与 CORS 策略**：`ALLOWED_ORIGINS_ENV` 决定浏览器来源白名单；loopback 的 Vite 来源自动放行；公开 `http://` 来源不推荐，因为每次 RPC 调用都带 bearer。
- **Rust 库接口**：`openhuman-embed` 的 `Runtime`/`RuntimeBuilder`/`AgentSpec`/`Harness`/`Access`/`Provider`/`Workspace`，`AgentSpec` 完整描述一个 Agent（提供方与模型、访问层级、`action_dir`、MCP、自带工具、技能包、系统提示、工具范围、沙箱模式、允许列表、收窄的 `DomainSet`/`ToolGroups`）。
- **CLI**：`openhuman-core run` / `openhuman-core serve` / `openhuman-core mcp`；ops 二进制；`openhuman-core` 亦作为 MCP server 对外暴露。
- **TUI**：ratatui 终端前端，进程内跑核心，不开 HTTP。
- **调度侧对外接口的判定**：产品**没有**暴露可供第三方读取「可领取任务」的调度接口。`openhuman.flows_*`（36 个控制器）与 `openhuman.task_sources_*` 是面向产品 UI 与 Agent 工具的产品面，不是外部调度契约。

### 持久化方式

**已确认（主要状态的存放位置与属主）**：

- **统一存储后端**：一个 URL 决定全部存储——`OPENHUMAN_STORAGE_URL` > `[storage] url` > 默认 `sqlite:<workspace_dir>/storage`。**默认值属于工作区**，换工作区即换数据库；切换登录用户时 `rebind::rebind` 会为新工作区重解析 URL、重开后端并迁移会话。显式 URL 对所有用户指向同一个后端且不会被替换。
- **作用域语法**：租户/local/cluster/agent/module 五类作用域；每个 Agent 的记录落在 `local/agent:<id>`，SaaS profile 落在 `u:<id>`；集群作用域在启动时准备。
- **SQLite 是事实默认**：仓库的迁移夹具里能直接看到 `storage.db`、`workspace/cron/jobs.db`、`workspace/flows/flows.db`、`workspace/flows/checkpoints.db`、`task_sources/sources.db` 与 `session_db/sessions.db`。**Flow 目录、草稿、检查点、Cron 作业与运行由 TinyFlows 模块按其自有 schema 拥有**；OpenHuman 侧的控制器级持久化是 `running_subagents`、`workflow_runs`、`agent_teams`、`command_center` 等 SQL/JSON 运行账本。
- **会话与转录**：`SqliteSessionStores` 提供经典落盘会话布局（`session_raw/` 转录、运行账本），端口与转录格式归属 `vendor/tinyagents`。
- **小体量运行态**：`tsd.kv` 键值表存放原本每域一个 JSON 文件的状态（记忆域作业、频道线程、待删除项、子 Agent 生命周期记录、工具写回箱分区等），首次读取时从旧文件一次性导入。
- **布局迁移**：v1（`users/<id>/workspace/`）→ v2（`users/<id>/storage.db` + `files/`），带锁、`VACUUM INTO` 快照、校验计数、备份归档与 `.layout` 标记，每步幂等以支持崩溃续跑；`[storage] auto_migrate_layout = true` 时开机自动执行。
- **租约与围栏**：`storage::lease` 提供带过期时间的独占所有权（acquire/renew/release/holder，epoch 递增，`previous_unclean` 标记非正常接管的旧持有者），**用于 SaaS profile 主机保证只有一个 core 进程服务一个 profile**；`LeaseFence` 做 epoch 围栏，存储驱动在同一步原子重读租约记录并拒绝过期写入。围栏依赖驱动支持 `Capability::Fencing`；无事务的 MongoDB 独立节点、MongoDB 的 GridFS blob 写入、命名数据库写入都没有围栏。
- **跨进程原子性**：`backend_has_cross_process_cas` 判断后端是否报告 `Capability::SharedAcrossProcesses`（MongoDB、SQLite），注释直言这是「集群节点租约需要的」；`memory` 与 `file` 驱动只在单进程内协调。

**未决**：本报告未验证 SQLite 与 MongoDB 在具体并发模型下的实际抢占行为；围栏在生产配置下是否生效需运行验证。

### 通信方式

**已确认**：

- **进程内事件总线**：`core::bus::BUS` 是一个自建 Broker 的 `OnceBus`，对外只发 DomainEvent，不交出 Broker；模块总线是**另一条**私有 Broker 跑在 `MemoryBus` 上——因此模块可以服务请求，但**不能发布 DomainEvent**。
- **模块调用**：`runtime.proxy(bus_name, object_path)` 经 tinybus Proxy 调用已加载模块；模块运行在独立线程 `openhuman-module-bus` 自己的多线程 tokio runtime 上，生命周期与进程相同，没有卸载路径。
- **桌面前端 → 核心**：HTTP JSON-RPC 走 loopback（`http://127.0.0.1:<port>/rpc`）；`relay_http_rpc` Tauri 命令只是非 loopback 明文 HTTP 场景的兜底，因为 webview 会拦混合内容。
- **核心 → TinyHumans 后端**：常驻 WebSocket/Socket.IO 链路，带重连循环；连接状态由 `platform::connectivity` 快照暴露（区分「不需要链路」「断开重试中」「已终止需重新登录」）。
- **核心 → 外部渠道**：通过 `tinychannels` 模块的 provider 实现与 relay；消息可双向。
- **触发进入**：Composio webhook 事件经 relay 推到宿主，再由 triage 与 flows 订阅者消费；HTTP webhook 由 `skills/webhooks` 处理。
- **同步/异步模式**：Agent 回合是同步阻塞语义（`flows_run` 阻塞到停驻或终态）；`flows_run_detached` 返回 `run_id` 立即返回；`spawn_subagent` 恒为异步；Cron 调度器是轮询 + 进程内任务。

### 任务队列

**已确认（持久化队列形态与协调机制）**：

- **持久化队列**：Cron 作业与运行、Flow 图与检查点均由 TinyFlows 模块按其自有 schema 持久化（迁移夹具显示 `cron/jobs.db`、`flows/flows.db`、`flows/checkpoints.db`）；分离子 Agent 的任务账本写在存储后端的 `orchestration_*` 文档集合。
- **防重复领取**：Cron 侧由模块维护**进程级 occurrence claim**（每调度作用域 + 作业 ID），主机调度器与手动运行共用稳定 `DocScope` 身份，使同一文档作用域内的作业不重叠、不同 workspace/Agent 作用域相互独立；官方文档明确「两个进程的 pass 不会让同一 occurrence 跑两次」。Flow 侧由 `try_acquire_dispatch(flow_id)` 保证同一 Flow 的触发式运行不并发。
- **原子抢占与并发协调**：存储层提供 `Capability::SharedAcrossProcesses`（SQLite、MongoDB）用于跨进程 CAS；模块的 `claim_slot` 在文档端口上执行领取。**领取后的执行归属由单次执行进程持有**——调度器是一个被动的定时轮询，没有独立的租约心跳式执行者归属记录。
- **领取、超时回收与失败转移的驱动方**：重试与退避由**模块的调度运行时**驱动（`reliability.scheduler_retries` + 指数退避），失败按 `retryable`/永久分类；**超时回收没有对应机制**——没有租约到期回收的执行者再调度。崩溃后的处理是开机把孤儿任务**结算为终态**（且共享后端下不做清扫），而不是重新排队或转交。
- **最小依赖**：单机只需 SQLite（默认）；分布式场景需要能报告 `SharedAcrossProcesses` 的后端（SQLite 或 MongoDB），且 MongoDB 不在默认 feature 中。

**未决**：模块内 `claim_slot` 的具体原子性实现位于 `vendor/tinyflows` 子模块，本报告按 RUNBOOK 边界未下钻其实现；上述结论基于 OpenHuman 侧的契约文档与调用形态。

### 部署形态

#### 工作机安装（Windows / macOS）

**Windows**

- 安装方式与入口：官方推荐从 [tinyhumans.ai/openhuman](https://tinyhumans.ai/openhuman) 或 [最新 Release](https://github.com/tinyhumansai/openhuman/releases/latest) 下载 `OpenHuman_<version>_x64_en-US.msi`（或 `x64-setup.exe`）。也可用 PowerShell 安装脚本 `irm https://raw.githubusercontent.com/tinyhumansai/openhuman/main/scripts/install.ps1 | iex`：脚本识别平台、下载对应包、**核对 GitHub 公布的 SHA-256**、安装，并把 OpenHuman 安装目录加入**用户级 PATH**（需新开 PowerShell/Windows Terminal 才能运行 `OpenHuman`）。脚本本身**未签名**，官方明示建议先下载阅读再执行。
- 依赖与权限：应用为 x64 原生二进制，无独立运行时依赖。首次启动会注册 `openhuman://` URL 协议（`HKEY_CURRENT_USER\Software\Classes\openhuman`），用于 OAuth 回调深链；注册失败会在启动日志中报 `[deep-link] openhuman:// scheme registration unhealthy`。使用桌面控制时系统会请求辅助功能等权限。
- 网络要求：桌面形态默认连接 TinyHumans 后端（登录、托管路由、托管集成 OAuth 与工具调用、web 搜索）；渠道与 Composio 触发需要出网；`local_only` 模式下仍保留后端控制面往返。
- 卸载：**官方文档未提供卸载章节**（未决）。可推断路径为 Windows Installer 的 `msiexec /x`（属推导）；需同时清理 `%USERPROFILE%\.openhuman`（日志与状态目录，路径由[登录排障文档](https://github.com/tinyhumansai/openhuman/blob/737e798ed9d649fa8f92b3440480c5ac536cf582/docs/gitbooks/en/overview/troubleshooting-sign-in.md)给出）与用户级 PATH 项。

**macOS**

- 安装方式与入口：下载 `OpenHuman_<version>_aarch64.dmg`（Apple Silicon）或 `OpenHuman_<version>_x64.dmg`（Intel）；Intel 亦提供 `.app.tar.gz`。另有 Homebrew cask `brew install --cask openhuman`，**官方注明会滞后一个版本**，建议优先用下载或安装脚本。安装脚本 `curl -fsSL .../scripts/install.sh | bash`（macOS 与 Linux 共用）会识别平台、下载对应包并核对 SHA-256；支持 `--dry-run` 预览。
- 依赖与权限：原生 arm64/x64 二进制；首次启动 macOS 会请求辅助功能等权限（桌面控制需要）。凭证走 macOS Keychain。
- 网络要求：同 Windows（桌面形态默认连接后端）。
- 卸载：**官方文档未提供卸载章节**（未决）。合理推导为删除 `/Applications` 下的 `.app` 并按需清理 `~/.openhuman`；仓库提供 `crates/openhuman-app/postinst` 类安装期脚本，但未在文档中给出卸载流程。

**两平台共同点（已确认）**：

- 桌面应用**内嵌核心**，没有 sidecar；`openhuman://` 深链、`Settings > Core connection`（可指向远程 core 的 RPC URL 与 bearer token，并带「Test connection」按钮发 `core.ping`）是两平台一致的工作机接入方式。
- **发布资产不含 Windows ARM64 安装包**（平台文档亦只写 Windows x64）；**也不含 macOS/Windows 的独立 headless `openhuman-core` 二进制**（该二进制仅发布 Linux 目标）。因此在 Windows/macOS 上做「中心 core + 工作机接入」形态，官方分发渠道没有现成的 headless 服务端产物。
- 两个平台都要求 4 GB 内存起步（本地模型场景建议 16 GB 以上）。
- Windows 曾有两条专属阻塞（模块准入 ACL、路径长度），均已关闭，但同主题的安装器反馈仍在（[#8819](https://github.com/tinyhumansai/openhuman/issues/8819)）。

#### 主体功能运行位置

- **主体功能运行在 PC 本地**：Agent 回合、工具执行（shell、文件、浏览器、桌面控制）、工作流执行、Cron 调度、会话与转录、审批门、沙箱、存储，全部在用户工作机进程内完成。核心 crate 本身**不含托管端口、路由或主机名**，CI 强制此约束。
- **混合形态的边界**：桌面壳与 `host::cli` 默认**连接** TinyHumans 后端；`run_server` / `run_server_headless` 使用 embed 的 cli preset，**不连接**后端。因此「是否本地」取决于所选宿主形态与配置，而非取决于产品是否具备本地能力。
- **Local 优先适配判断：部分符合。** 核心路径（执行、调度、存储、审批）完全本地；不符合的部分是：桌面形态强制登录门、默认走托管路由与托管集成、记忆默认托管 CortexDB、语音识别必然出网、调度引擎依赖运行时下载的模块产物（离线首启不可用）。这些应作为**选型缺陷**记录，而非作为排除理由。

#### 云端形态

**已确认**：

- **职责边界与核心组件**：`openhuman-tinyhumans` 是唯一的托管层，拥有 SDK 传输端口与 `SdkBackendTransport`（唯一依赖 `vendor/tinyhumans-sdk` 的 crate）、`BackendClient`、托管提供方（推理、记忆、语音、集成、通道）、以及一组托管 RPC 代理——计费、团队、用量、推荐、公告、**webhook 隧道**、托管 Telegram/Discord 关联、**后端代理的 OAuth**——并以控制器扩展形式注册进核心；它同时是登录会话的属主。`hosted::client::HostedClient` 是这些代理的统一入口。
- **接口**：托管行为通过核心的通用注册表接入（`tools::sources`、`voice::factory::registry`、`inference::registry`、`channels::callback_slot`、`memory::engine_registry`、Composio 路由构造器、连接器代理目标、钱包后端、控制器扩展注册表）。核心与后端之间是常驻 Socket.IO + REST；桌面壳另有到后端的 Socket.IO 链路。例外一处：托管记忆由 `vendor/tinymemory` 自己的 HTTP 客户端直连后端。
- **持久化**：SaaS 形态用 `core::runtime::saas::build` 构建，每个 profile 一个 `u:<id>` 作用域；后端为 MongoDB（`storage-mongodb` 不在默认 feature，由云构建开启）。多 profile 共用一个后端。
- **通信方式**：SaaS profile 主机用 `storage::lease` 保证**只有一个 core 进程服务一个 profile**（防脑裂），配 epoch 围栏阻止失去租约的节点写入。
- **部署或托管形态**：`run_server_saas` 走 SaaS 配置启动；`ServiceSet::headless_api()` 是「仅 HTTP JSON-RPC」的单一 core 云部署形态；官方给出的五条部署路径（DigitalOcean App Platform 一键/手动、任意 VPS 的 Docker Compose、Fly.io、OCI Terraform）全部以 Linux 上的 `openhuman-core serve`（默认端口 7788）为对象。仓库提供 `Dockerfile` 与 `docker-compose.yml`。
- **数据、权限与网络边界**：
  - **权限**：`/rpc` 的 bearer token 等于对整个 core 的完全控制权，官方原话「拿到这个 token 就能驱动 core」。远程部署必须显式设置 `OPENHUMAN_CORE_TOKEN`（容器里不能依赖 `core.token` 文件，临时文件系统会丢）。远程 UI 必须把 origin 加入 `OPENHUMAN_CORE_ALLOWED_ORIGINS`。
  - **数据**：工作区配置与运行时状态留在本机；托管路由下推理、集成调用与 web 搜索出网；`local_only` 模式下推理与外部工具调用全部被拒（推理在提供方工厂处拒绝构建外部 provider，工具在出口点拒绝），但**后端控制面往返仍放行**（登录、会话、团队、计费、集成连接管理与目录读取——官方理由是这些只携带令牌、ID 与路由元数据，不携带用户内容）；语音转写不在 `local_only` 覆盖内。
  - **密钥**：`OPENHUMAN_KEYRING_MASTER_KEY`（64 位十六进制）或其文件形式；无 OS keychain 时 `encrypted_file` keyring 成为默认，**丢失主密钥等于所有密文孤儿化**；服务器上还需 `OPENHUMAN_SECRETS_UNATTENDED_UNLOCK=1` 才能无人值守解锁配置密文。
  - **网络**：公网部署应置于提供方 TLS 之后；私网/回环/tailnet 可用明文 HTTP（前提是 core 不对公网可达）。
- **故障影响**：后端不可达时，登录、托管推理、Composio 连接与触发、托管记忆、渠道关联等功能不可用；本地推理、本地存储、本地工具与已落盘的 Flow/Cron 仍可继续工作，但 Flow 的 `app_event` 触发与托管记忆召回会失效。桌面端在无账号时对托管能力返回 `BACKEND_UNAVAILABLE:` 哨兵。**未决**：桌面外壳能否完全跳过登录使用本地能力，官方文档未明确说明。

## 未决项与证据边界

1. **模块内部实现未下钻**：TinyFlows 的 `claim_slot` 原子性、occurrence claim 的具体存储形态、run 行与检查点 schema 均位于 `vendor/tinyflows` 子模块，按 RUNBOOK 边界本报告只依据 OpenHuman 侧的契约文档与调用形态推断，未读实现。
2. **未做运行验证**：本报告全部结论来自官方文档、模块 README、仓库元数据与公开 Issue 状态；没有实际安装、启动、建 Flow、跑 Cron 或崩溃注入测试。跨进程抢占、超时回收、围栏在具体配置下是否生效，均为文档与源码注释层面的结论。
3. **官方文档与 Issue 状态存在滞后**：路线图页把已关闭的 #6008、#6020 标为 Open；编排文档称「跨机器」协调 Agent，而其自身「What is next」与长期 open 的 #3463 表明跨实例协议与 durable swarm task graphs 尚未提供。两者并存，本报告按路线图与 Issue 状态取后者。
4. **仓库热度未用于质量判断**：43,283 star、4,252 fork、327 个 open issue 只描述 2026-12-22 的公开快照，不作为产品质量或采用率结论。
5. **迁移与兼容策略未评估**：`v0.64.14` 起会话存储迁到宿主注入的 session store，`v0.64.15` 前后模块与子模块集中升级，跨版本升级路径与数据迁移风险未在本轮核实。
6. **Windows/macOS 卸载流程未确认**：两平台均无官方卸载章节。
7. **桌面端是否可完全离线免登录未确认**：文档只说明无账号时托管能力返回 `BACKEND_UNAVAILABLE:` 哨兵，未说明首屏登录门能否跳过。
8. **Windows ARM64 存在文档口径差异**：`developing/architecture.md` 的平台树列出 Windows ARM64，而 `features/platform.md` 的支持表与 v0.64.15 的实际发布资产都只有 x64。以发布资产为准。

## 后续验证建议

1. **在 macOS 与 Windows 工作机上做最小闭环验证**：安装桌面应用 → 本地模型（Ollama）+ `local_only` 模式 → 建一个 `schedule` 触发且含副作用节点的 Flow → 确认它「创建即禁用、需人工启用、启用后必停驻审批」三条硬规则在两平台上都成立。
2. **实测崩溃恢复语义**：在 Flow 运行中与分离子 Agent 运行中强杀进程，重启后观察 run 行与任务账本是否按文档所述**结算为终态**而非重新排队；并确认「共享后端下不清扫」在 SQLite 与 MongoDB 两种配置下的差异。
3. **验证跨进程防重复**：用同一 SQLite 后端起两个 `openhuman-core serve` 进程指向同一工作区，观察 occurrence claim 是否真的阻止同一 occurrence 双跑；再换 MongoDB 配置，验证 `SharedAcrossProcesses` 路径。
4. **确认模块供应链边界**：离线环境启动一次，记录缺失模块导致的失败形态；核对 12 个模块产物的下载源与摘要校验位置，评估私有化部署是否必须预置这些产物。
5. **核实 headless 形态在 Windows/macOS 的可行性**：从源码构建 `openhuman-core`（Rust 1.99.1 + Node 24 + pnpm 10.10.0）并验证 `serve` 在两平台可用，或确认官方是否计划发布非 Linux 的服务端二进制。
6. **实测 A2A/跨机器能力**：等 #3463 的具体阶段落地后，重新评估「外部调度中心能否按标准协议把工作交给 OpenHuman」这一接入口；在其之前，若目标是把 OpenHuman 当调度中心使用，需要按「新增适配层 + 自建中心状态」评估工作量，而非按「接入现有协议」评估。
7. **复核发行节奏**：观察下一版正式 Release 是否解除「主干推进近两个月但未发行」的窗口，并核对发布流程的人工门控在该版本上是否仍然成立。
