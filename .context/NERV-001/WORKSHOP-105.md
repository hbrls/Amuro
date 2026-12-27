# Fabro 技术产品调研

> updated_by: Qoder - Qoder
> updated_at: 2026-12-27（Asia/Shanghai）
> evidence_window: 2026-12-27；fabro-sh/fabro main@f4df4ee328ed9b094a94a4b41c079d5d214c7b98；v0.457.0-nightly.0（2026-12-24）；最新非预发布 Release v0.254.0（2026-06-04）

## 交付结论

### Fabro 是单主机 Stateful Run 调度器与工作流执行宿主，不是通用 Issue／Task 中心或分布式任务池

**已确认**：Fabro 服务器持久拥有 Run，后台 scheduler 按 FIFO 和容量限制把 `runnable` 提升为执行中，并启动本机 worker 子进程；worker 内的 Petri 引擎解释工作流图、推进 Stage、选择后续边并写回事件与 checkpoint。具体 Agent、Shell 和人工节点在 Local、Docker 或 Daytona sandbox 中执行。[官方架构](https://docs.fabro.sh/reference/architecture.md)、[FIFO scheduler](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/apps/fabro-server/src/server.rs#L4533-L4576)、[WorkerRuntime](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/apps/fabro-server/src/worker_runtime.rs#L18-L22)

**架构判断**：它满足“持久工作对象、状态、执行归属和中心可执行判定”的 Run 级 Stateful 调度基准，但执行者只有同一服务器的本地 worker，没有远程 worker 注册、能力匹配或跨机任务池。官方部署也明确要求单副本并独占 `/storage`。[部署约束](https://docs.fabro.sh/administration/self-host-docker.md)

### 核心对象是 WorkflowVersion 与 Run；Project、Issue、Plan、Task 不构成另一套中心调度模型

**已确认**：Workflow 以完整、不可变、内容寻址的 WorkflowVersion 保存，Run 引用该版本并承载目标、配置快照、状态、Stage、事件、checkpoint、父子关系和 artifact 引用。父 Run 可以创建 child Run，但父子链接本身不是自动依赖解锁规则。[WorkflowVersion API](https://docs.fabro.sh/api-reference/overview.md#immutable-workflow-versions)、[RunIntent](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/foundation/fabro-types/src/run_intent.rs#L11-L58)、[Child Runs](https://docs.fabro.sh/execution/child-runs.md)

**已确认**：Project 是 `.fabro/project.toml` 配置层；Plan 和 Task 可以是 Agent session 内的计划或待办事件，不能独立领取；GitHub／Linear Issue 属于外围 Tracker 输入，中心 RunIntent 不接收 Issue 对象。图节点是 Run 内的 Stage，也不是独立中心 Task。[Agent Tools](https://docs.fabro.sh/agents/tools.md)、[Tracker 边界](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/components/fabro-tracker/src/lib.rs#L72-L117)

**选型影响**：需要现成工作流运行和定时 Run 时，现有对象模型可直接使用；需要跨项目 Issue、通用 Task 依赖、优先级或工作认领时，必须新增对象和调度语义，不能把 `todo.*` 事件或外部 Issue 的 `blocked_by` 当作已有能力。

### 工作流图支持分支、循环和受控并行，但 Run 间只做 FIFO 与并发容量调度

**已确认**：Petri 工作流是有向图而非严格 DAG，允许修复循环，并以访问上限和失败签名熔断限制失控；fan-out 支持静态分支和运行时 `for_each`，fan-in 等待分支结果。并行分支共享同一 sandbox checkout，不提供文件隔离或写冲突协调。[Workflows](https://docs.fabro.sh/core-concepts/workflows.md)、[Stages and Nodes](https://docs.fabro.sh/workflows/stages-and-nodes.md)

**已确认**：Run 默认最多并发 5 个，`starting/running/blocked/paused` 都占容量；人工等待和暂停不会释放位置。节点声明的 Agent、模型和环境在 Run 内解析，scheduler 不在多个 Agent 或机器之间选择执行者。[容量计算](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/apps/fabro-server/src/server.rs#L3130-L3137)、[Models](https://docs.fabro.sh/core-concepts/models.md)

### 持久恢复存在，但普通 worker 失败、正常停机和 workspace 丢失都不是自动故障转移

**已确认**：节点内支持 LLM、turn、node retry、provider fallback 和图级恢复边；普通 worker 异常退出且没有终态事件时，Run 记为 `failed(terminated)`，不会普遍自动重排队。存储写失败是特例，会在同一服务器以 resume 模式换 worker，单服务器生命周期最多恢复 3 次。[Failures](https://docs.fabro.sh/execution/failures.md)、[worker 退出处理](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/apps/fabro-server/src/server.rs#L4439-L4456)、[存储中断恢复](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/apps/fabro-server/src/server/petri_runs.rs#L582-L702)

**已确认**：异常重启后的 startup reconcile 可恢复无待取消／删除的 `runnable/starting/running/blocked/paused` Run；正常关闭路径则先停 worker，再把未完成 Run 持久化为失败或取消。二者不能混称为“所有重启均无损续跑”。[启动调和](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/apps/fabro-server/src/server.rs#L3327-L3385)、[正常关闭](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/apps/fabro-server/src/server.rs#L3402-L3473)

**已确认**：普通 resume 要求原 workspace 仍存在；丢失 workspace 不会自动重建 sandbox。GitHub-backed fork／rewind 可从已推送 run branch 在新 workspace 恢复，retry 则按保存的 spec 从头新建 Run。[Checkpoints](https://docs.fabro.sh/execution/checkpoints.md)

### 定时 Automation 是持久 Run 生成器，不是带补跑和端到端 exactly-once 保证的可靠触发队列

**已确认**：Automation 存于 SQLite，支持 API 和五字段 UTC cron；触发后解析 Git target、打包 WorkflowVersion，再走统一 RunIntent 管线。触发失败记录 `last_error` 并等下一次 occurrence，不立即重试；前次 Run 未结束也不会阻止下一 occurrence 创建新 Run。[Automations](https://docs.fabro.sh/execution/automations.md)、[重叠触发测试](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/apps/fabro-server/src/server/automation_scheduler.rs#L811-L834)

**已确认／架构推导**：cron cursor 从当前时间后的下一 occurrence 开始，重启不 backfill；源码先在内存推进 cursor，再异步 materialize/create Run，因此两步之间崩溃存在丢触发窗口。GitHub webhook 当前验签并记录 delivery，但不创建 Run。[cron cursor](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/apps/fabro-server/src/server/automation_scheduler.rs#L50-L88)、[触发顺序](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/apps/fabro-server/src/server/automation_scheduler.rs#L91-L212)、[webhook 边界](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/apps/fabro-server/src/server.rs#L2166-L2222)

### 工作机原生支持存在明确缺口：仅 Apple Silicon macOS，Windows 必须进入 WSL2

**已确认**：macOS 仅支持 arm64，可 Homebrew 或 Bash 安装；Intel macOS 不支持原生运行，需 Linux x86_64 容器或 VM。Windows 任何架构均不支持原生运行，官方路径是 WSL2 内使用受支持 Linux 架构。 nightly 安装包也只有 Apple Silicon 与 Linux 资产。[Quick Start](https://docs.fabro.sh/getting-started/quick-start.md)、[v0.457.0-nightly.0](https://github.com/fabro-sh/fabro/releases/tag/v0.457.0-nightly.0)

**选型缺陷**：Windows 侧不是原生客户端或服务，WSL2 的发行版、Docker Desktop、文件权限和浏览器访问仍需部署者自行验证；Intel macOS 同样落在官方原生支持之外。CLI 是 Rust 单二进制，但默认 Docker sandbox 仍要求可用 Docker 环境。[Environments](https://docs.fabro.sh/execution/environments.md)

### Local 控制面完整且不强制 Fabro 云服务，但模型、GitHub 和 Daytona 构成独立数据出口

**已确认**：`fabro server start` 在本机提供同一套 API、scheduler、worker、持久存储和嵌入式 Web UI，状态位于 `~/.fabro/`；官方部署资料只列 Local 与 Self-hosted，本次未发现官方托管 Fabro SaaS。睡眠或关机时工作流暂停，唤醒后继续；24/7 场景需自托管。[Deployment](https://docs.fabro.sh/administration/deployment.md)、[Server Configuration](https://docs.fabro.sh/administration/server-configuration.md)

**Local 优先判断**：核心调度与状态可以本地运行，不属于云端桌面壳。云模型执行推理，GitHub 保存远端分支和 PR，Daytona 提供云 VM，S3 可保存 artifact；这些外部服务分别接收提示词／上下文、代码或 artifact。完整离线流程只在本机服务器、local sandbox、预配置的本地 Ollama 和无网络节点组合下具有推导可行性，官方未承诺通用 air-gapped 模式。[Models](https://docs.fabro.sh/core-concepts/models.md)、[Daytona](https://docs.fabro.sh/integrations/daytona.md)

### 外部系统可直接管理 Run，但标准协议尚不支持外部 worker 领取执行

**已确认**：CLI、Web UI、MCP 和外部程序都可走 `/api/v1` REST，实时事件使用 SSE，OpenAPI 位于 `/api/v1/openapi.json`；因此可以跳过官方 UI 创建、启动、查询、取消和恢复 Run。API 仍标为 active development，仓库内生成的 TypeScript／Rust client 也未形成独立稳定发布包。[API Overview](https://docs.fabro.sh/api-reference/overview.md)、[Client SDKs](https://docs.fabro.sh/api-reference/client-sdks.md)

**改造影响**：普通管理桥接可直接使用 REST；让外部工具作为可靠 worker 则不是写一个 API 客户端即可完成。当前还需要远程凭证下发、worker liveness、可超时租约、日志与控制通道、placement 和丢失 workspace 后的恢复。公开 [Remote workers Discussion #1149](https://github.com/orgs/fabro-sh/discussions/1149) 只是零回复的功能请求，不是官方路线图。

### 单副本 SQLite、明文 vault、全权限用户和 nightly／稳定版断层是主要运维与选型风险

**已确认**：共享状态位于 `<storage_root>/db/fabro.sqlite3`，服务器要求独占存储且不支持多副本；vault 值及迁移备份为静态明文。产品仍是 research preview，没有组织／租户隔离、角色或 ACL，所有认证用户拥有全部 Run、Workflow 和 API 权限。[Server Configuration](https://docs.fabro.sh/administration/server-configuration.md)、[Security](https://docs.fabro.sh/administration/security.md)

**维护判断**：项目活跃，但当前文档和核心能力主要对应快速变化的 nightly；最新非预发布 Release 仍是 2026-06-04 的 `v0.254.0`，不能把本报告结论直接回溯到该稳定版。生产部署需要固定版本、验证迁移备份并自行补齐权限与网络边界。[nightly Release](https://github.com/fabro-sh/fabro/releases/tag/v0.457.0-nightly.0)、[稳定 Release](https://github.com/fabro-sh/fabro/releases/tag/v0.254.0)

## 调研目标

- 判断 Fabro 是否持久拥有工作对象、对象关系、生命周期与执行归属。
- 说明 Run 的摄取、图内编排、分派、持续推进、失败恢复及人工介入。
- 核验 Windows 与 macOS 工作机的安装、接入和完整运行形态。
- 判断 Local 优先适配、外部云依赖及数据与权限边界。
- 明确架构范式、最小部署成本、运维限制与私有化改造边界。

## 产品调研

### 产品定位与目标用户

**已确认**：正式名称为 Fabro，官方主页为 [fabro.sh](https://fabro.sh/)，源码仓库为 [fabro-sh/fabro](https://github.com/fabro-sh/fabro)，采用 [MIT License](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/LICENSE.md)。本次未发现核心服务器路径依赖闭源 Fabro 模块的证据；外部模型、GitHub、Daytona 和部署平台不属于该许可证授予范围。

Fabro 面向专家工程师和小型可信团队，用可版本控制的 Graphviz 图，把 AI Agent、Shell 命令与人工决策组织为可重复的长周期软件生产流程。它不是单纯交互式编程 Agent，也不是自动保证代码正确的质量系统；测试、审查和发布门禁需要在工作流中显式定义。[产品介绍](https://docs.fabro.sh/getting-started/introduction.md)

### 核心流程

1. 用户在项目中定义 `.fabro` 工作流与可选 TOML 配置，注册不可变 WorkflowVersion。
2. CLI、UI、API、MCP、Automation 或父 Run 创建 Run；普通 Run 经 start 进入 `runnable`，需审批的 child Run 先等待人工决定。
3. scheduler 按 FIFO 和容量启动本机 worker，Petri 校验并执行 Agent、Command、Human 等节点，按结果选边、重试或进入修复循环。
4. 每阶段写事件、投影和 checkpoint，代码变化按配置写入 run branch；用户可通过 REST／SSE、CLI 或 UI 观察并回答人工问题。
5. Run 以成功、失败或其他终态结束；需要继续时，按场景选择 resume、fork、rewind 或 retry，而不是由中心无条件重放。[How Fabro Works](https://docs.fabro.sh/core-concepts/how-fabro-works.md)

### 功能地图与边界

| 功能域 | 当前形态 | 与本议题有关的边界 |
|---|---|---|
| Graph Workflow / Petri | 已发布于 nightly；顺序、条件、循环、fan-out／fan-in | 图内节点不是独立中心 Task；并行分支共享 checkout |
| Run Server / Scheduler | 持久 Run、FIFO、并发上限、父子 Run、审批 | 单服务器、本机 worker，不是分布式任务池 |
| Agent / Model | 节点级 API 或 ACP backend、模型 pin、fallback | Agent 是 Stage 内 session，不是自主领取工作的消费者 |
| Human-in-the-loop | 问题、审批、steering、interrupt | 等待与暂停仍占 scheduler 容量 |
| Automation | SQLite 持久定义、API trigger、UTC cron | 不补跑；触发失败等下一周期；GitHub webhook 不直接建 Run |
| Sandbox | Local、Docker、Daytona | Local 无文件系统／网络隔离；Daytona 是云执行边界 |
| Checkpoint / Artifact | 持久事件、CAS、Git run branch、可选 S3 | Git checkpoint 不是 workspace 全备份，也不保证外部副作用 exactly-once |
| CLI / REST / SSE / UI / MCP | 同一服务器与 RunIntent 管线 | API active development；没有公开远程 worker 接入协议 |

### 维护状态与版本演进

**已确认**：main 在证据日固定于 `f4df4ee`，版本 `0.457.0-nightly.0`，提交日期 2026-12-24；同号 nightly Release 已发布。GitHub 最新非预发布 Release 为 `v0.254.0`，日期 2026-06-04。项目未归档，12 月仍有功能合并、nightly 发布和 Issue 修复，属于活跃但快速变化的 0.x 项目。[main 快照](https://github.com/fabro-sh/fabro/commit/f4df4ee328ed9b094a94a4b41c079d5d214c7b98)

近期与部署和架构有关的演进包括：

- `v0.442` 系列引入并行第二套 `/v2/` UI，并默认拒绝宿主 hook 和 stdio MCP，只有显式启用 `server.sandbox.host_processes` 才放行。[v0.442.0-nightly.1](https://github.com/fabro-sh/fabro/releases/tag/v0.442.0-nightly.1)
- `v0.449` 至 `v0.451` 系列调整 sandbox-driver，并补强运行沙箱清理和中断后的重试。[v0.451.0-nightly.1](https://github.com/fabro-sh/fabro/releases/tag/v0.451.0-nightly.1)
- `v0.451` 至 `v0.457` 系列持续把存储迁移到 `sqly` 查询路径。该方向不能外推为 PostgreSQL 已受支持；当前官方运行存储仍是单副本 SQLite。[v0.457.0-nightly.0](https://github.com/fabro-sh/fabro/releases/tag/v0.457.0-nightly.0)

### 生态与反馈

标准入口是 CLI、REST／OpenAPI、嵌入式 Web UI 和 MCP；GitHub、Daytona、Slack 与 S3 是可选集成。生成的 TypeScript 和 Rust client 可用于仓库内开发，但主 CLI/API crate 不发布到 crates.io，TypeScript client 也未给出公共 npm 稳定安装路径，不能把“有 SDK 源码”理解为成熟独立 SDK 产品。

以下仅是影响恢复、升级和扩展判断的公开小样本，不代表普遍发生率：

- [Issue #969](https://github.com/fabro-sh/fabro/issues/969) 在 0.379 nightly 的 Docker 人工门测试中记录：服务器重启后，前三次有效回答返回 409，第四次成功；截至证据日仍开放，无当前 nightly 复测。
- [Issue #1006](https://github.com/fabro-sh/fabro/issues/1006) 记录旧版 Run 升级后保留 summary 但事件不可读，迁移快照与旧二进制可恢复查看；它反映恢复指引不足，不是要求所有历史自动转换。
- [Issue #1158](https://github.com/fabro-sh/fabro/issues/1158) 的 macOS Local wrapper 堆积问题已在 0.449.0-nightly.1+ 修复并经报告者复测，说明 nightly 问题修复可以很快，但也需要跟随版本验证。
- [Discussion #1149](https://github.com/orgs/fabro-sh/discussions/1149) 请求远程 worker、心跳租约和 checkpoint 故障恢复，截止日无维护者回复，只能作为需求样本。

## 技术架构调研

### 系统全貌与运行形态

```text
CLI / Web UI / MCP / 外部 API 调用者
                 │ REST JSON；SSE 订阅事件
                 ▼
       Fabro Server（本机或单副本自托管）
       ├─ Run / WorkflowVersion / Automation API
       ├─ FIFO scheduler + 本机 WorkerRuntime
       ├─ SQLite：Run、事件、投影、Automation、vault、auth
       └─ 每 Run 启动本机 worker 子进程
                 │
                 ▼
              Petri Engine
       ├─ Agent / Command / Human Stage
       ├─ 选边、retry、checkpoint、child Run
       └─ Local / Docker / Daytona sandbox
                 │
        ┌────────┼─────────┐
        ▼        ▼         ▼
    模型 API   GitHub     可选 S3
   或 Ollama  分支 / PR    artifact
```

**已确认**：CLI 的 `fabro run` 同样向服务器提交 Run，没有服务器时会启动本机服务器；`fabro exec` 才是默认直接本地 Agent session。源码 Web 开发命令不属于正式运行的额外必需组件，发布服务器已内嵌 Web UI。[Architecture](https://docs.fabro.sh/reference/architecture.md)、[Server Operations](https://docs.fabro.sh/reference/server-operations.md)

### 主要组件与核心链路

#### 链路一：人工或 API 创建并调度 Run

1. 调用者注册 WorkflowVersion，再以 `workflow_version_id`、target 和可选 environment／parent 创建 `submitted` Run。
2. start 将普通 Run 改为 `runnable`；需审批 child Run 进入 `pending(approval_required)`，approve 后才可调度。
3. scheduler 按 `created_at` FIFO 选择容量内的 Run，改为 starting 并启动 worker。
4. worker 内的 Petri 推进 Stage 并写权威事件，projector 形成 Run／Stage 当前视图；最终进入 succeeded、failed 或其他终态。[状态机](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/foundation/fabro-types/src/status.rs#L59-L203)

#### 链路二：Automation 或父 Agent 生成新 Run

1. Automation API／cron 或父 Run 的授权 run tool 提供工作来源。
2. Automation 重新解析 Git target 和 workflow source，生成不可变版本；child Run 保存单父关系并可配置执行前审批。
3. 新 Run 进入同一 scheduler，不绕过容量限制；父 Agent 可主动 gather／wait 子 Run，但父子关系不自动替代图依赖。

#### 链路三：checkpoint 与人工恢复

1. 节点完成后，Petri 保存上下文、完成节点、retry 计数、失败签名和下一节点；启用 run branch 时同时提交代码 checkpoint。
2. 中断后的 resume 从持久记录重建执行，首个恢复节点不保留原内存对话，原 full fidelity 会降级为 summary。
3. 原 workspace 存活时普通 resume；已推送 GitHub branch 时可 fork／rewind 到新 workspace；只需从头重跑时 retry。[Checkpoints](https://docs.fabro.sh/execution/checkpoints.md)

### 工作对象与任务关系

| 对象 | 持久化与归属 | 调度意义 |
|---|---|---|
| Workspace / Sandbox | 元数据属于 Run；实际文件在 host、容器或 Daytona | 普通 resume 的硬依赖，不是可自由迁移的中心工作容器 |
| Project | 项目 TOML 配置层 | 不形成中心 Project 调度对象 |
| Issue | 外部 GitHub／Linear Tracker 数据 | 可作为外围输入，不进入中心 RunIntent／scheduler |
| Plan / Task | Agent session 内事件或待办投影 | 不能独立领取、阻塞或分派 |
| WorkflowVersion | SQLite 中的不可变内容包，SHA-256 寻址 | Run 的编排定义与版本边界 |
| Run | 服务器拥有的持久聚合对象 | 中心调度、状态、执行归属和结果的基本单位 |
| Child Run | 持久单父关系，禁止环 | 支持动态编排；不自动形成依赖解锁 |
| Stage | Run 内节点的一次执行，循环可产生多次 | 图内执行记录，不是独立 Task |

### 主要依赖

- **最小本机进程**：Fabro Rust 二进制；不要求 Python 或 Node 才能启动 CLI／Server。
- **默认执行隔离**：Docker；镜像需提供 `/bin/bash`。可改 Local 或 Daytona，但 Local 没有文件系统和网络隔离。[Environments](https://docs.fabro.sh/execution/environments.md)
- **模型**：依赖 LLM 的节点至少需要一个可用 provider；可使用云 API、自建代理或本地 Ollama。provider key 存在服务器 vault，shell 中普通环境变量不会自动配置 server-backed workflow。
- **持久化**：SQLite 为运行硬依赖；artifact 默认可在本地对象存储，S3 是可选外置边界。
- **Git／GitHub**：本地或空 target 可不使用 GitHub；私有克隆、推送、PR、Git target Automation 和 GitHub-backed fork／rewind 需要相应仓库与凭证。
- **部署权限**：官方 Compose 挂载 `/var/run/docker.sock`，具有宿主机 root 等价权限，只适合可信单租户环境。[Self-host Docker](https://docs.fabro.sh/administration/self-host-docker.md)

### 接口形态

- **CLI**：Run 创建、start、attach、resume、retry、fork、rewind、cancel、pause，以及 server、sandbox、MCP 和卸载等管理入口。
- **REST／SSE**：`/api/v1` 管理 Run、WorkflowVersion、Automation、Environment、问题和凭证；SSE 提供结构化事件流；OpenAPI 用于发现和生成 client。
- **Web UI／MCP**：都是服务器客户端，不拥有独立调度状态；MCP 通过 stdio 复用 CLI 的服务器选择和认证。
- **SDK**：TypeScript／Rust HTTP client 由 OpenAPI 生成，另有可独立使用的工作流外 Rust SDK；后者不等于中央调度 SDK。
- **鉴权**：dev token Bearer 或 GitHub OAuth session cookie，GitHub 用户名 allowlist 只负责准入，不形成角色权限。worker 使用 Run-scoped token，run tools 另需 `agent:run_tools` scope。[Security](https://docs.fabro.sh/administration/security.md)

### 持久化方式

**已确认**：`<storage_root>/db/fabro.sqlite3` 保存 Run records、Petri events、投影、CAS blob、Automation、Environment、vault、variables 和 CLI auth session。SQLite 使用 WAL、`synchronous=NORMAL`、foreign keys 和 5 秒 busy timeout；artifact bytes 可另放 Local／S3，代码变化在 run branch。[SQLite 配置](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/foundation/fabro-db/src/lib.rs#L83-L103)

迁移前通过 `VACUUM INTO` 生成最近一次 `fabro.sqlite3.pre-migration.bak`，旧 SlateDB 历史不会全部自动导入。vault 与迁移备份为明文，存储卷和备份必须按密钥同级保护。没有持久 `/storage` 会在重建时丢失运行历史、session、dev token 和签名密钥。[Server Configuration](https://docs.fabro.sh/administration/server-configuration.md)

### 通信方式

本机默认使用 `~/.fabro/fabro.sock`，远程客户端使用 HTTP JSON，事件由服务器通过 SSE 推送；CLI 可跟随事件和回答终端问题，浏览器在同源 UI 中回答。Fabro 本身只提供 Unix socket／明文 HTTP，公网 HTTPS 或 mTLS 由反向代理、负载均衡、Tailscale 或平台 ingress 终止。

服务器与本机 worker 之间存在进程控制、Run-scoped HTTP 状态访问和控制通道；外部 sandbox 的终端与文件访问仍由服务器协调。当前没有跨服务器消息中间件或远程 worker 长连接注册协议。Slack Socket Mode 是可选出站集成，不是调度队列。

### 任务队列

中央 scheduler 的候选集是服务器进程内由 mutex 保护的 map，durable Run 状态用于启动时重建；同一进程锁内再次检查 `Runnable` 并改为 `Starting`，避免本进程重复启动。没有数据库 `SKIP LOCKED` 式多调度器领取，官方以单副本和存储独占回避竞争。[scheduler 状态](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/apps/fabro-server/src/server.rs#L4274-L4289)

Petri 另有每 Run writer lease：在 `BEGIN IMMEDIATE` 事务内获取 owner，写入时重新核对 owner和 `(run_id, log, seq)`；相同 seq 与相同 JSON 可作为幂等重试，不同内容或跳号整批冲突。lease 只随 handle drop、观察到 worker exit、operator 或重启恢复释放，**永不因 timeout 自动释放**。[writer lease](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/components/fabro-petri/src/run_store.rs#L26-L54)、[事务获取](https://github.com/fabro-sh/fabro/blob/f4df4ee328ed9b094a94a4b41c079d5d214c7b98/lib/components/fabro-petri/src/run_store.rs#L225-L266)

**边界**：事件 append 幂等不等于 Run 创建具有通用 idempotency key，也不保证 LLM、Git push、PR、Slack 等外部副作用 exactly-once。stall watchdog 默认 1800 秒无事件会取消 Run，不是租约到期重排队；暂停和待人工问题会冻结预算。[Failures](https://docs.fabro.sh/execution/failures.md)

### 部署形态

#### 工作机安装（Windows / macOS）

- **macOS Apple Silicon**：`brew install fabro-sh/tap/fabro-nightly` 或官方 Bash 安装器；首次 `fabro server start` 打开安装向导，也可用 `fabro install`。服务器默认 Unix socket，无需 sudo 的常规用户目录安装路径。
- **macOS Intel**：无原生包；官方建议 Linux x86_64 容器或 VM，不能将 Apple Silicon 支持外推为全 macOS。
- **Windows**：无原生包或原生服务；需在 WSL2 中使用受支持 Linux 架构，再执行 Linux 安装与服务器流程。官方未给出完整 Docker Desktop／防火墙／文件权限步骤。
- **升级**：自管理二进制使用 `fabro upgrade`，支持 SHA-256 校验和原子替换；Homebrew 安装用相应 `brew upgrade`，Docker 用固定版本后 `docker compose pull && docker compose up -d`。[CLI Reference](https://docs.fabro.sh/reference/cli.md)
- **卸载**：`fabro uninstall` 清理本地状态、服务器数据和配置；官方资料未完整枚举项目 `.fabro/`、Homebrew 包、Docker 卷／镜像和保留云 sandbox 的全部残余清理步骤，需按安装形态补充核验。

#### 主体功能运行位置

主体 API、scheduler、worker、Petri、Run 状态和 Web UI 均可运行在 PC 本地，符合 Local 优先的控制面要求；默认 Docker 只改变执行隔离，不改变本地主体位置。睡眠会暂停执行，持续团队服务应把同一服务器放到自托管主机。

外部模型会接收 Agent 上下文，GitHub 会接收分支与 PR，Daytona 会承载代码和执行环境，S3 会保存 artifact。断网时这些路径不可用；中间 checkpoint push 可在后续重试，最终发布失败可令 Run 以 `publish_failed` 结束。

#### 云端与自托管形态（如存在）

本次未发现官方 Fabro 托管控制面。所谓 cloud deployment 是用户把同一 GHCR 镜像运行在自己的 ECS、Cloud Run、Kubernetes 或 Railway，并可选择 Daytona 云 sandbox；这不等于 Fabro SaaS。

自托管要求单副本、持久 `/storage`、开放 `$PORT`（默认 32276），Cloud Run 至少保留 1 个实例，Kubernetes 推荐单副本 StatefulSet。公网认证、TLS、来源 IP 限制、限流和备份均由部署层补齐；所有认证用户在 Fabro 内仍是同一全权限级别。[Self-host Docker](https://docs.fabro.sh/administration/self-host-docker.md)

### 依赖根源与改造边界

**可保留的最小核心**：WorkflowVersion、Run 持久记录、FIFO scheduler、本机 worker、Petri 图执行、事件投影、SQLite writer lease 和本地 sandbox。Docker、Daytona、S3、GitHub、Slack 和特定模型 provider 属于可替换执行或集成边界，不是中心 Run 调度的共同硬依赖。

**管理面接入**：外部系统可直接通过 REST 创建和控制 Run，桥接成本主要是 API 版本、认证和轮询／SSE 处理，不需要复刻官方 UI。

**通用调度改造**：若目标是 Issue／Task 工作池，需要新增持久对象、依赖与优先级、执行归属和幂等创建；若目标是多机执行，还需新的 WorkerRuntime、远程凭证与配置、heartbeat／可超时 lease、placement、日志控制通道，以及无原 workspace 时的恢复。现有 Run writer lease 可防止旧 writer 继续写，但不能单独提供远程 worker 故障检测和自动转移。

**架构判断**：把 scheduler 下沉为普通 Agent 节点会失去中心持久状态、统一容量判定和执行所有权，不是等价改造。更适合保留中央 Run 调度，在外围增加对象适配或正式远程 worker 协议。

## 未决项与证据边界

- 本报告基于官方文档、固定 main 源码、Release 和公开反馈，未执行安装、故障注入或端到端运行；睡眠恢复、正常／异常停机、409 人工门个案和跨版本迁移仍需目标版本运行验证。
- 官方文档与 nightly 演进同步较快，结论不能回溯到 `v0.254.0`；使用其他 commit 或 Release 时必须重新核对调度与恢复语义。
- `Dead` 是合法终态，但本次定点核验未定位正常业务选择 `Dead` 而非 `Failed` 的完整条件；不影响本报告的 Stateful 调度分类。
- 未做全仓 Tracker 扫描，因此只确认中心 RunIntent／scheduler 不依赖 Issue，不断言所有自定义外围 workflow 都不会读取 Issue。
- 官方未承诺通用离线模式，也未完整说明 WSL2、Intel macOS 和所有卸载残余；这些属于部署验证项，不应写成已支持事实。
- 公开 Issue／Discussion 是有限样本，截止证据日的开放或零回复状态不代表当前 nightly 已复现，也不代表官方承诺。

## 后续验证建议

1. 固定同一个 nightly，在 Apple Silicon macOS 与 Windows WSL2 分别验证安装、Docker、模型、GitHub、升级和完整卸载。
2. 对 `runnable/running/blocked/paused` Run 分别执行正常关闭、强制 kill 和主机重启，记录终态、重排队、外部副作用和人工门回答结果。
3. 删除原 workspace 后分别测试 resume、GitHub-backed fork／rewind 和 retry，明确代码、上下文、artifact 与 sandbox 的实际恢复范围。
4. 在 cron 触发 materialization 前后注入停机，验证 missed-fire、重叠 Run、`last_error` 和重复外部副作用，再决定是否新增持久触发 outbox。
5. 若需要多机执行，先做远程 worker 协议与威胁模型验证，包括 scoped credentials、心跳租约、旧 owner fencing、placement 和 checkpoint 重建，不把公开功能请求当作现成接口。
6. 升级前保留独立存储副本，用旧二进制验证迁移快照可恢复，并检查 vault 明文、单副本卷和全权限用户是否符合实际部署边界。
