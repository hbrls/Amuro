# Prime Agent技术产品调研

> updated_by: Qoder - GLM
> updated_at: 2026-12-28 17:30:00 CST
> evidence_window: 调研日期 2026-12-28；源码快照 `main@1e2bfc6b204c0e788a5d029886ce68ce9935b8fa`（2026-12-24）；最新 Release `v0.10.10`（2026-12-19）

## 交付结论

### 架构原型判定：单机 daemon 监督的多会话 agent 运行时，附带会话内 cron/heartbeat 调度器；不是面向工作对象的 Stateful 调度器

**已确认。** Prime Agent 是 Prime Intellect 开源的编码/研究 agent（MIT），核心抽象是 RLM（递归语言模型：以持久 Python REPL 作为模型工具，`rlm.spawn` 以代码方式派生子 agent）与 Continual Harness（把补充提示、记忆、技能描述、子 agent 规格作为可被 `/refine` 小步修订的持久状态）。运行形态是本机 daemon（supervisor）+ 每个活跃会话一个 worker 进程 + TUI/CLI 客户端，没有服务端多用户模式（[README](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/README.md#L60-L67)、[AGENTS.md](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/AGENTS.md#L119-L121)）。

**已确认。** 它有一个真实的持久化调度器：cron/heartbeat 作业落盘到文件 `jobs.json`，带跨进程目录锁、wake-timer 轮询、claim-due 派发、按会话的派发 lane、连续失败退避（2 分钟起、封顶 1 小时）和启动时的中断派发恢复（[cron/store/mod.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-core/src/cron/store/mod.rs#L1-L4)、[cron/scheduler.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-core/src/cron/scheduler.rs#L1-L21)）。

**已确认。** 它不是工作对象调度器：每个作业绑定到一个既有会话（`session_id`/`session_file`/`cwd`），到点只是把提示词投递进该会话的收件箱；会话文件不存在或已关闭则整个作业集被取消，不会创建新会话，也没有作业间依赖、优先级、执行者能力匹配或跨机器派发（[cron/mod.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-core/src/cron/mod.rs#L51-L87)、[scheduled_jobs.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/scheduled_jobs.rs#L85-L119)）。

**选型影响。** 若需求是"本机常驻、可定时重入既有 agent 会话、终端断开后继续运行"，Prime Agent 直接满足；若需求是"把工作对象派发给多个执行者并按依赖推进"，Prime Agent 只能提供会话内的 Factory 子 agent 状态机（见下），且默认关闭。

### 对象模型：Agent（会话）是核心持久对象，其下有子 agent、cron 作业、goal、inbox、harness 条目与 Factory 运行；没有 Workspace/Project/Issue/Task 层级

**已确认。** 会话以追加写 JSONL 持久化：`<agent-dir>/sessions/<uuid>.jsonl`，首行为 `session` header，条目通过 parent-id 链构成树（会话内分支/检查点）；agent 目录默认 `~/.prime/agent`，可用环境变量覆盖（[session_store.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/session_store.rs#L1-L5)、[paths.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/paths.rs#L11-L64)）。

**已确认。** supervisor 维护 agent roster：按 roster agent id 索引，带活跃会话与规范会话文件两级索引，保证 worker 重启、重新注册后查找收敛；子 agent（RLM children）由 supervisor 持有，拓扑关系来自 ledger 边而非会话文件（[agent_roster.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/agent_roster.rs#L1-L4)、[rlm_roster.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/rlm_roster.rs#L1-L4)）。

**已确认。** 附属持久对象：`AgentCronJob`（id、status active/paused/completed/cancelled、source 为 `cron`/`heartbeat`/`rlm_heartbeat`、schedule once/interval/cron、next_run_at、run_count、last_error）；派发记录（dispatch）；线程 goal（持久化在会话文件最新条目）；会话收件箱条目（durable inbox，带 journal）；Continual Harness 条目（supplemental prompts、memories、skills、subagent specs、factory specs）；Factory 运行快照（`$RLM_SESSION_DIR/factory-runs`，每运行一个 JSON 快照 + mutation journal）。

**当前证据未发现。** 没有 Workspace、Project、Issue、Task 等工作对象实体；"Run" 仅指 Factory 运行或 cron 派发记录，不是可指派的工作单元。

### 计划（Plan）生命周期：Factory 提供持久的子 agent 状态机（DAG/循环/join/foreach），执行器确定性推进，但为会话内编排且默认关闭

**已确认。** Factory 以 Continual Harness 条目（kind `factory`）存储一台"机器"：入口状态、带守卫的状态迁移、有界重入（`max_entries`）；DAG 形式作为语法糖编译成机器（fan-in 节点编译为一条等待全部前驱的 join 迁移）；支持 foreach 扇出、resident 生命周期、`retries` 与 `failure_policy`、运行预算 `budget_ms`/`max_parallel`/`max_transitions`、stall 探测；规格在写入时校验，非法规格不入库（[factory.py](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/prime-agent-runtime/src/rlm/factory.py#L1-L40)、[FACTORY_HELP](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/prime-agent-runtime/src/rlm/factory.py#L7556)）。

**已确认。** 推进者是 Python 内核里的执行器（后台 kernel task），不是 LLM 自述：状态经 `rlm.spawn` 准入，经 `rlm.collect` 结算，结算输出注入后继状态的提示词，驱动到静默；运行状态持久化到会话 artifact 目录，内核重启只丢失控制循环任务，注册表在下次使用时重建并继续运行，因为子 agent 由 supervisor 持有；支持 run/status/stop/resume（[factory.py](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/prime-agent-runtime/src/rlm/factory.py#L18-L28)）。

**已确认。** 限制：Factory 默认关闭，需 `/factory on` 显式开启并重启客户端；带 `wait` 块的等待状态在写入时被拒绝（watch host handlers 尚不存在）；节点是子 agent 而非工作对象，整台机器运行在一个会话的内核内（[skills/factory/SKILL.md](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/skills/factory/SKILL.md#L12-L14)）。

**选型影响。** 这是本次调研对象中最接近"持久 DAG 由确定性执行器推进"的机制，但其边界是一个会话；跨会话、跨机器的工作对象编排仍需外部系统。

### 定时任务队列：文件 `jobs.json` 即队列，claim/锁/退避/中断恢复完整；作业只重入既有会话，忙碌时入收件箱、15 分钟未消费则记为 skipped

**已确认。** 作业来源三种：`prime-agent schedule add <agent> <schedule> -- <message>`、`/heartbeat`（默认 `every 5m`，可设 `steer`/`follow_up` 投递模式）、内核 `rlm_heartbeat`。调度语法支持 `in`/`every`/`at`/五字段 cron（[heartbeat.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-types/src/heartbeat.rs#L1-L16)、[command_registry.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-cli/src/command_registry.rs#L46-L64)）。

**已确认。** 派发语义：Rust 版在下一 turn 边界投递（与 TS 版中途 steer 不同）；会话忙碌时提示词进入会话的持久收件箱，并合并为一条唤醒记录；若 15 分钟结算等待内仍未出队，作业记为 skipped；会话被 kill 时其全部作业按三种身份取消且不可被 heartbeat 复活（[scheduled_jobs.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/scheduled_jobs.rs#L1-L4)、[CHANGELOG 0.10.9](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/CHANGELOG.md#L24)）。

**选型影响。** 作为"重入会话的 cron"可靠且有退避保护；作为工作队列不具备依赖、优先级、并行派发给不同执行者的能力。

### Agent 派发与连续性：每会话一个 worker 进程并由 supervisor 监督重启；会话租约防双宿主；已停止的会话绝不自动复活；agent 间可直连通信

**已确认。** supervisor 通过 JSONL Unix socket（Windows 为命名管道）服务客户端，为每个活跃会话派生独立 worker，以退避重启、有界尝试，并持久化 worker 描述符以便 supervisor 重启后收养（adopt）存活会话（[supervisor.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/supervisor.rs#L1-L4)）。会话租约 `<agent-dir>/session-leases/<sha256(path)>.lock` 以原子 rename 获取，保证一个会话文件只被一个进程宿主，陈旧拥有者可回收（[lease.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/lease.rs#L1-L5)）。

**已确认。** 启动恢复有围栏：boot-revival 门控四种否决，明确被停止的会话不得经自动路径复活；恢复工作在后台限速执行，避免大会话目录一次扇出过多重启（[revival_gate.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/revival_gate.rs#L1-L4)）。

**已确认。** 跨回合推进：`/goal` 在自然回合结束时铸造续跑提示（优先于自主续跑），goal 状态从会话文件重建；`/autonomous` 在 turn/token/时间预算内续跑并可配置质量门（[goal_continuation.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/goal_continuation.rs#L1-L4)）。Agent 间：family roster 发现、`agent_message.send` 走 worker 直连对等传输（supervisor 签发 10 秒单次票据），失败回退 supervisor 路由；`agent_observe` 读取他会话摘要；`rlm.create_session` 可创建新的顶层会话（[agent_messaging.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/agent_messaging.rs#L1-L4)、[peer.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/peer.rs#L1-L5)）。

**选型影响。** 执行者全部在本机 daemon 之下；派发是会话到子 agent 或会话到会话，不存在按能力选择执行节点或跨主机迁移的概念。

### 持久化：纯文件系统（JSONL 会话、JSON 作业表、目录锁、租约文件），无数据库

**已确认。** 所有状态位于 agent 目录：`sessions/*.jsonl`、`jobs.json`、`settings.json`、`session-leases/`、`logs/`、worker 描述符、`factory-runs/`、收件箱 journal。跨进程互斥使用目录锁（与 TS 版 `proper-lockfile` 约定字节兼容），harness 状态锁额外带 owner 文件以便安全回收（[lock_dir.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-core/src/platform/lock_dir.rs#L1-L3)）。

**选型影响。** 零外部依赖、易于备份与检查；代价是不支持多副本并发访问同一 agent 目录，规模受单机文件系统限制。

### 接口与直接接入：TUI 之外有 CLI 子命令、Daemon v7 JSONL 线协议、ACP stdio、A2A 1.0 HTTP；可跳过官方 TUI 直接驱动

**已确认。** 公开 CLI 子命令包括 `agents`、`list`、`sessions`、`attach`、`stop`、`rename`、`send`、`schedule list|add|cancel`、`status`、`doctor`、`shutdown`、`mcp`、`package`、`update`、`model list`、`session export`、`factory list|validate|compile|convert|import|export`、`prompt`、`skills`、`incident`、`telemetry`。无头模式：`--mode acp`（Agent Client Protocol，stdio JSON-RPC）、`--mode a2a`（A2A 1.0 JSON-RPC over HTTP，bearer token 鉴权）（[a2a/mod.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/a2a/mod.rs#L1-L4)、[acp/mod.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/acp/mod.rs#L1)）。

**已确认。** `docs/frontend-contract.md` 定义了 Daemon v7 线协议的稳定子集（协议名 `prime-agent.daemon`、JSONL 帧、握手时比对 schema id），面向前端客户端与"平台网关"（[frontend-contract.md](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/docs/frontend-contract.md#L1-L20)）。

**选型影响。** 第三方调度中心可以通过 daemon socket 或 A2A/ACP 创建会话、投递提示、订阅事件流；但本机 socket 需同用户身份，远程接入需自行前置代理。

### 工作机支持：macOS/Linux 一等；Windows 有安装器、命名管道与 Job Object，但 CI 仅 Ubuntu、验证薄弱

**已确认。** 安装：`curl ... | sh`；Windows 用 PowerShell `irm .../install.ps1 | iex`，下载 x64 构建并校验 checksum（[README](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/README.md#L44-L54)）。Windows 侧实现：命名管道 `\\.\pipe\`（固定 daemon 管道 + 哈希 worker 管道）、Windows Console 处理、Git Bash 作为内核 shell、Job Object 包含 bash 子进程（[platform/paths.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/platform/paths.rs#L1-L4)、[shell.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-core/src/platform/shell.rs#L1-L4)）。

**已确认。** 风险信号：`_winjob.py` 自述 "CI is Ubuntu-only, so all tests mock the kernel32 boundary"；0.10.9 刚修复 Windows 命名管道默认 DACL 过宽与管道名被同机其他用户抢占的问题；issue 搜索提及 Windows 的约 68 条（[_winjob.py](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/prime-agent-runtime/src/rlm/_winjob.py#L1-L8)）。

**选型影响。** Windows 可作为工作机，但应视为次级平台做专项验证；worker/kernel 进程"不是安全沙箱"，模型生成的 Python 与项目命令以用户权限执行（[README](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/README.md#L80-L81)）。

### Local-first 判定：核心功能完全本地运行；云端仅为 LLM provider、更新/安装源与可关闭的 telemetry

**已确认。** daemon、worker、Python 内核、会话、调度全部在本机；LLM 经多 provider（Anthropic OAuth、OpenAI Codex OAuth、GitHub Copilot、xAI、Google/Vertex、Bedrock、Azure、Mistral、OpenAI 兼容端点、Prime Inference 订阅），默认启动模型为 Prime Inference 的 `INTELLECT-4`；模型目录有在线拉取与编译内置回退。Prime Intellect 的沙箱/GPU 等云产品只出现在通用技能文档中，不是执行后端（[skills/prime-intellect](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/skills/prime-intellect/SKILL.md#L1-L30)）。

**架构推导。** 网络出口边界：provider API、安装/更新源 `app.primeintellect.ai`、模型目录、默认开启的采用 telemetry（`prime-agent telemetry off` 或 `DO_NOT_TRACK`）；本报告不展开 telemetry 内容。

**选型影响。** 符合 Local-first；不存在厂商托管的调度中心或多租户服务端，这同时意味着"云端形态"为空。

### 维护状态与选型缺陷：MIT、23k stars、周级发版、Rust 重写后工程纪律严苛；产品边界是单机 TUI 运行时

**已确认。** 仓库创建于 2026-05-08；发布线：TypeScript 版 0.6.0–0.9.8（18 个稳定版），随后 Rust 重写自 0.9.9-beta 起，当前 0.10.10（2026-12-19），GitHub Releases 共 74 个（含滚动 `nightly` 与 `bots-dogfood` 预发布）。快照：23.3k stars / 2.5k forks；缺陷反馈走 GitHub Discussions，open issue 仅 6、closed 472、open PR 164（[legacy-upgrade-contract.md](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/docs/legacy-upgrade-contract.md#L1-L10)）。

**选型影响。** 主要缺陷：单机单用户，无服务端/多租户/Web 界面；定时作业只重入既有会话；Factory 默认关闭且为会话内编排；Windows 验证薄弱；TS→Rust 迁移带来会话文件与线协议的兼容包袱（`PI_*` 等 wire 标识被保留）；默认 telemetry；LICENSE 文件为 MIT 但 GitHub API 识别为 "Other"。

## 调研目标

- 判定 Prime Agent 的架构原型：是会话运行时、调度器，还是面向工作对象的 Stateful 调度器。
- 梳理对象模型（Agent/会话、子 agent、cron 作业、goal、inbox、harness 条目、Factory 运行）及其生命周期与关系，确认是否存在 Issue/Task/Run 等工作对象实体。
- 验证定时任务（schedule/heartbeat）的持久化、claim、锁、退避、中断恢复与会话忙碌时的处理。
- 确认 Agent 派发与连续性机制：supervisor/worker 模型、会话租约、启动恢复围栏、goal/autonomous 续跑、agent 间通信。
- 验证 Windows 与 macOS 工作机支持、Local-first 程度、云端组件形态，以及能否跳过官方 TUI 直接接入。

## 产品调研

### 产品定位与目标用户

**已确认。** 定位为"自我改进的 RLM harness"：面向通用与长时运行的编码/研究工作，强调"一切皆程序化"（持久 Python REPL 是内置模型工具，文件、shell、子 agent、上下文管理都通过代码完成），以及 harness 状态可被 `/refine` 小步修订（不重写不可变的基础系统提示，带快照回滚）（[README](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/README.md#L21-L25)）。

**合理推导。** 目标用户是开发者与研究者个人：需要终端内交互、又要 agent 在后台长时间自主运行、并行派生子 agent、并在多 agent 之间直接协作的人群；配套论文（arXiv 2608.23552、2605.09998）表明研究评估场景是一等用例。

### 核心流程

**已确认。** 交互链路：用户在项目目录运行 `prime-agent` → 客户端连接本机 daemon（无则拉起）→ supervisor 为新会话派生 worker → worker 启动 Python 内核并驱动模型回合 → 终端断开后 worker 继续运行，之后 `prime-agent agents`/`attach` 重连（[README](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/README.md#L86-L92)）。

**已确认。** 定时链路：`prime-agent schedule add <agent> <schedule> -- <message>` 或会话内 `/heartbeat` 写入 `jobs.json` → worker 绑定会话时启动/唤醒调度器 → 到期作业被 claim 并投递到该会话的 lane/收件箱 → 下一 turn 边界进入模型上下文（[scheduled_jobs.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/scheduled_jobs.rs#L451-L489)）。

**已确认。** Factory 链路（opt-in）：`/factory on` → 模型调用 `rlm.harness.create_factory` 存储机器规格（写入时校验）→ `rlm.factory.run()` 在内核后台任务中按状态机 `rlm.spawn` 子 agent、`rlm.collect` 结算、把输出注入后继提示词 → 运行快照落盘，可 stop/resume（[skills/factory/SKILL.md](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/skills/factory/SKILL.md#L6-L10)）。

### 功能地图与边界

**已确认。** 功能：TUI 与 CLI；daemon 后台会话；多 provider 登录（订阅 OAuth 与 API key）；持久 Python REPL 与 `rlm.*` API（spawn/collect/list_subagents/create_session/harness CRUD/heartbeat/goal/refine/compact/board/inbox）；Factory 状态机；MCP 客户端与 OAuth；skills（Markdown 指令与可执行 Python 技能）；goal 与 autonomous 模式；自动压缩与压缩后自动 refine；agent 间消息/观察；会话导出；ACP/A2A 无头模式；`doctor`/`incident` 诊断；`package` 资源管理。

**已确认。** 不在范围内：服务端多用户部署、Web 界面、跨机器执行、工作对象（Issue/Task）建模、作业间依赖与优先级、安全沙箱。

### 维护状态与版本演进

**已确认。** 发版节奏：0.10.1（10-21）、0.10.2（10-28）、0.10.3（11-11）、0.10.4/5（11-17/18）、0.10.6（11-30）、0.10.7（12-01）、0.10.8（12-09）、0.10.9/10（12-19），约每周到两周一版；TS 时代的发布说明单独存档于 v0.9.8 标签（[CHANGELOG](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/CHANGELOG.md#L1-L10)）。0.10.9 集中修复了 Unix socket 对端凭证校验、MCP OAuth token 外泄、A2A 任务表资源耗尽、Windows 命名管道权限等问题，说明安全加固仍在进行中。

### 生态与反馈

**已确认。** 同一组织维护 verifiers、prime-rl 与 `prime` CLI（环境、评估、沙箱、推理、算子）；Prime Agent 通过 `prime-intellect` 技能调用这些产品。仓库要求贡献经 Discussions 筛选后由维护者提升为 Issue，PR 仅接受维护者与受信任贡献者；CI 为 fmt + clippy（pedantic，`-D warnings`）+ 全量测试（[AGENTS.md](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/AGENTS.md#L1-L8)）。

## 技术架构调研

### 系统全貌与运行形态

**已确认。** 进程角色三种：daemon（supervisor，每用户一个）、worker（每活跃会话一个，内含会话引擎与模型回合循环）、客户端（TUI 或 CLI/headless，经 socket 连接 daemon）。worker 内再启动 Python 内核进程执行 `python_repl` 与 `rlm.*`。Rust 工作区 11 个 crate 单向依赖：`pa-types`（共享线/领域类型）→ `pa-ai`/`pa-models`/`pa-agent`/`pa-telemetry`/`pa-factory` → `pa-core`（会话引擎、工具、技能、内核、设置、cron）→ `pa-daemon`（supervisor、worker、线协议、ACP/A2A）→ `pa-tui`/`pa-cli`（组合根）（[AGENTS.md](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/AGENTS.md#L95-L117)）。

**已确认。** 历史形态：v0.9.8 及之前为 TypeScript 实现（npm tarball 经 GitHub Releases 分发），Rust 版自 0.9.9-beta 起逐步替代，会话文件布局与 daemon 线协议保持与 TS 版兼容（"load-bearing"）。

### 主要组件与核心链路

**已确认。** 会话生命周期链路：客户端 `session/new` → supervisor 分配会话 id、获取会话租约、派生 worker 并写入 worker 描述符 → worker 加载/创建 JSONL、绑定 cron 作业到活跃会话 id、启动调度器 → 模型回合循环（工具 `bash`/`edit`/`python_repl`）→ 客户端断开时若会话被"提升"为无主则 worker 继续运行，否则随客户端结束 → supervisor 重启时按描述符收养存活 worker，受 revival 门控约束（[ownership.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/ownership.rs#L1-L4)、[registry.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-daemon/src/registry.rs#L1-L5)）。

**已确认。** 子 agent 链路：模型在 REPL 中调用 `rlm.spawn` → 内核经 host 请求通知 worker → supervisor 记录子 agent（ledger 边）并为其派生执行 → 子 agent 结算后 `rlm.collect` 取回输出；父会话结束或 daemon passivate 后子 agent 仍可见于 `list --all`。

**已确认。** Factory 链路：规格校验（Rust 侧 `check_factory_spec` 干跑）→ 编译为 canonical machine → 执行器作为内核后台任务推进 → 状态变更与结算评估时强制落盘快照，其余节流写入 → 内核重启后重建注册表继续运行。

### 主要依赖

**已确认。** 运行时：Rust 构建的二进制（用户经安装脚本获取，无需本地工具链）；Python ≥ 3.11 内核运行时（`prime-agent-runtime`，依赖 `mcp`、`pyjwt`、`opentelemetry-api`、`tyro`）；bash（Windows 取 Git Bash）；各 provider 凭证。构建：Rust 工具链、`cargo`、`make check`/`make deny`；`vendor/crossterm` 补丁。

### 接口形态

**已确认。** Daemon 线协议：`prime-agent.daemon` v7，JSONL 帧，命令可裸对象或带 envelope，握手比对 `schemaId`；面向前端与平台网关的稳定子集见 `docs/frontend-contract.md`。无头模式：ACP stdio（`initialize`、`session/new|prompt|close|cancel`、`session/update`）、A2A 1.0 JSON-RPC over HTTP（bearer token，客户端名到 token 的 JSON 映射）。Agent 侧：`rlm.*` Python API；工具 `bash`/`edit`/`python_repl`；MCP。CLI 子命令约 25 个（见交付结论）。

**当前证据未发现。** 没有公开的 HTTP 管理 API 供远程创建/列出会话（A2A 面向任务交互，且绑定主机受限）；远程接入需自行反代 daemon socket 或使用 A2A。

### 持久化方式

**已确认。** 纯文件：会话 `<agent-dir>/sessions/<uuid>.jsonl` 追加写（首行 header、parent-id 树）；作业 `<agent-dir>/jobs.json`（读写均经目录锁，损坏条目不在写入时静默丢弃）；租约 `<agent-dir>/session-leases/<sha256>.lock` + `owner.json`；worker 描述符；`settings.json`；Factory 运行快照与 journal 位于会话 artifact 目录；收件箱 journal。无数据库、无向量库。

### 通信方式

**已确认。** 客户端 ↔ daemon/worker：JSONL over Unix socket（macOS/Linux，`SO_PEERCRED` 校验同用户）或 Windows 命名管道（受限 DACL）。worker ↔ worker：对等直连，supervisor 签发 10 秒单次票据，失败回退 supervisor 路由。worker ↔ 内核：Python 子进程协议。A2A 模式：HTTP JSON-RPC。无消息中间件。

### 任务队列

**已确认。** `jobs.json` 即队列。调度器为 wake-timer 循环：计算下一到期时间挂起，变更时唤醒重臂；到期作业一次性 claim 并按会话分发到各 lane；单次运行防重入；连续失败按 2 分钟指数退避、封顶 1 小时；调度错误退避 5–60 秒；调度器首次启动恢复中断的派发；每会话 lane 保证同一会话内顺序；忙碌会话的 fire 进入持久收件箱，15 分钟未消费记 skipped（[scheduler.rs](https://github.com/PrimeIntellect-ai/prime-agent/blob/1e2bfc6b204c0e788a5d029886ce68ce9935b8fa/crates/pa-core/src/cron/scheduler.rs#L15-L140)）。

**当前证据未发现。** 作业间依赖、优先级、并行度、跨会话/跨机器派发、错过触发重放（会话不存在即取消）。

### 部署形态

#### 工作机安装（Windows / macOS）

**已确认。** macOS：`curl -fsSL https://app.primeintellect.ai/prime-agent/install.sh | sh`，或从源码 `cargo build`；需要 bash 与 Python ≥ 3.11。Windows：PowerShell `irm https://app.primeintellect.ai/prime-agent/install.ps1 | iex`，安装器下载 x64 构建并校验 checksum；运行依赖 Git Bash 与 Python ≥ 3.11。更新：`prime-agent update [--check] [--nightly|--stable]`；诊断：`prime-agent doctor [--fix]`、`status`；完全停止：`shutdown [--force]`。

**已确认。** 平台差异：Unix 用 socket 文件 + 对端凭证；Windows 用命名管道 + 受限 DACL + 进程所有者检查；进程树终止在 Windows 走 `taskkill /T` 与 Job Object，内核崩溃时由 OS 关闭句柄连带终止子进程。

#### 主体功能运行位置

**已确认。** 全部在本机：daemon、worker、Python 内核、会话与调度状态。网络访问仅为 LLM provider、模型目录、安装/更新源与 telemetry。

#### 云端形态（如存在）

**当前证据未发现。** 没有厂商托管的 Prime Agent 服务端、Web 控制台或多租户调度中心；Prime Intellect 云产品（沙箱、评估、训练、推理、算力）为独立产品，Prime Agent 仅以技能形式调用。

## 未决项与证据边界

- **运行时行为**：supervisor 收养、租约回收、调度器退避、Factory 重启恢复等机制依据源码注释与 CHANGELOG 阅读，未实际部署复现；调度器在真实负载下的准时性与恢复时长待实测。
- **Windows 验证**：仓库 CI 为 Ubuntu-only，Windows 边界（Job Object、命名管道）在测试中为 mock；issue 中 68 条提及 Windows，具体影响面未逐条核对。
- **A2A 绑定与远程接入**：`a2a/http.rs` 中存在主机名门控测试（localhost/127.0.0.1/0.0.0.0），默认监听范围与是否可安全暴露到局域网未确认。
- **Factory 成熟度**：模块处于 opt-in，`wait` 状态被拒绝，FACTORY_HELP 称完整指南"随 factory-core PR 落地"；正式发布前的行为可能变化。
- **许可证元数据**：LICENSE 文件为 MIT，GitHub API 识别为 "Other/NOASSERTION"，差异原因未核查。
- **lineage**：AGENTS.md 要求清除 "pi" 品牌并声明"不是 pi fork"，同时保留 `PI_*` wire 标识；上游血缘对维护风险的影响未展开。
- **telemetry**：仅作为网络出口边界事实记录，未展开调研内容。

## 后续验证建议

1. 在 macOS 与 Windows 各做一次全新安装，验证 daemon 拉起、会话 detach/reattach、`doctor` 诊断与 Windows 命名管道权限。
2. 创建 `every 1m` heartbeat 与一条 `at` 一次性 schedule，观察忙碌会话下的收件箱排队、15 分钟 skipped 判定与失败退避曲线。
3. 强制 kill supervisor 与 worker，验证会话租约回收、worker 收养与 revival 门控（已停止会话不复活）。
4. `/factory on` 后运行内置 `review-sweep` 机器，在运行中重启内核，确认快照重建与子 agent 输出回收。
5. 通过 Daemon v7 JSONL 协议或 A2A 模式从第三方脚本创建会话并投递提示，评估作为"跳过官方 TUI 的接入路径"的稳定性。
