# LoopForge 技术产品调研

> updated_by: Qoder - Qoder
> updated_at: 2026-12-09
> evidence_window: 2026-12-09，Tencent/LoopForge main 分支快照（最近推送 2026-12-09），最新 Release v0.4.5（2026-12-06）

## 交付结论

### LoopForge 具备 Stateful 编排调度能力，不是任务执行宿主

LoopForge 持久拥有工作对象（Requirement、LOOP 定义与版本、Run、节点状态）及其关系，存储于 MySQL；引擎依据节点依赖、条件路由和失败策略判断任务何时可执行、以何种顺序推进，并通过数据库租约（30 秒 TTL、generation 递增）声明执行归属。进程重启后由 `ResumeInterruptedRuns` 恢复中断的 Run（[internal/engine/run_state.go:173](https://github.com/Tencent/LoopForge/blob/main/internal/engine/run_state.go#L173)、[run_recovery.go](https://github.com/Tencent/LoopForge/blob/main/internal/engine/run_recovery.go)）。Run 可在人工门持久等待，由人批准后继续推进。按 Index 判定基准，它属于 Stateful 调度系统，调度粒度为 LOOP Run 内的节点及 Requirement 到 LOOP 的分派。

证据边界：租约、恢复与条件路由有源码与官方文档双重证据（[docs/sop-conditional-routing.md](https://github.com/Tencent/LoopForge/blob/main/docs/sop-conditional-routing.md)）；多实例并发调度的实际表现未做运行验证。

### 主体控制面运行在自托管环境，但核心 Agent 能力依赖外部云端模型 API

平台为自托管单体（Go 进程 + MySQL + Docker 沙箱），无腾讯云端控制面，支持 `LOOPFORGE_OFFLINE=1` 离线安装与私有镜像仓库（[docs/deployment.md](https://github.com/Tencent/LoopForge/blob/main/docs/deployment.md)）。但 Agent 节点的实际智能来自用户自备密钥的云端模型服务（CodeBuddy、Codex、Claude Code 等十种 CLI 的执行器，README Executor 表）；断网后只剩 Script 与人工门节点可用。结论：控制面 Local，能力面云端 BYOK，属于混合形态；对"核心能力完全本地"的选型标准构成缺陷，但不存在厂商托管的平台云端。

### 官方支持 Linux 与 macOS，Windows 工作机支持缺失（选型缺陷）

Compose 安装器官方支持 Linux x86_64/arm64 与 macOS（Docker Desktop，Homebrew 补依赖）；执行机 Runner 二进制只随镜像打包 Linux/macOS 的 amd64/arm64 版本（[docs/deployment.md](https://github.com/Tencent/LoopForge/blob/main/docs/deployment.md) "Workers and runners" 节）。全部官方文档与安装脚本中未出现 Windows 安装、运行或 Runner 形态。按 Index 要求记为明确的平台选型缺陷；Windows 工作机只能通过浏览器访问部署在别处的平台，或自行构建未被官方支持的 Runner。

### 对象模型真实持久：Requirement、LOOP、Run、Role、ScheduleJob；Plan 不作为独立调度对象

Requirement 是一等工作对象，聊天与 LOOP 两条交付路径都挂回需求并计入统计；LOOP 是版本化的持久编排对象（可视化设计器、发布版本、内置四类模板）；Run 是 LOOP 的一次执行，节点类型为 Agent / Script / Human gate / Sub-LOOP / Preview。Issue 主要是从外部系统（GitHub、TAPD、工蜂）读取或同步的输入，不是调度中心原生对象。Plan 不存在为独立的持久调度对象，规划由 Agent 角色节点承担。任务关系支持节点依赖、条件路由与分支汇聚、失败返工边；不支持跨 Run 的任务 DAG。

### Agent 分派为"调度器选择执行环境 + Runner 长轮询认领"的混合形态

引擎按运行归属选择执行位置：平台 worker、Docker 沙箱、用户连接的个人执行机（Runner）或带标签的 Runner 池（[internal/engine/cloud_pool.go](https://github.com/Tencent/LoopForge/blob/main/internal/engine/cloud_pool.go)、[runner_dispatch.go](https://github.com/Tencent/LoopForge/blob/main/internal/engine/runner_dispatch.go)）。Runner 以 35 秒长轮询认领任务、WebSocket 接收控制指令（[internal/runner/client.go:227](https://github.com/Tencent/LoopForge/blob/main/internal/runner/client.go#L227)、[daemon.go](https://github.com/Tencent/LoopForge/blob/main/internal/runner/daemon.go)），数据库 desired_state 为权威。Runner 掉线且工作区有未推送改动时，Run 不会被静默转移，而是报"工作区所在机器已下线"要求人工处置（run_recovery.go 的 `workspaceLost`），属于有界恢复而非自动故障转移。

### 第三方可绕过官方客户端，直接以 REST + Bearer Token 或 MCP 接入调度中心

平台暴露 OpenAPI 描述的 HTTP API（按领域拆分：协作需求、能力注册表、编排运行、定时任务、外部同步）与 `/mcp` MCP 端点，个人 Token（`afp_` 前缀）鉴权（[docs/api/README.md](https://github.com/Tencent/LoopForge/blob/main/docs/api/README.md)）。创建需求、分派/启动 LOOP、审批、查询运行状态均有公开接口，接入语义为"客户端创建并驱动任务"，调度状态由服务端持有。不需要桥接适配层。

### 维护状态活跃，但社区形态以维护者自导为主

仓库 2026-07-28 创建，至 2026-12-09 保持高频提交；v0.3.8 至 v0.4.5 五周内发布约 8 个版本（GitHub Releases）。Issue 样本（#2005–#2014）多为维护者以 Issue+PR 对形式自导的修复与特性，6570 Star / 631 open Issues 的公开快照不能直接等同于外部采用率。许可证为 MIT（含第三方组件声明，[LICENSE](https://github.com/Tencent/LoopForge/blob/main/LICENSE)）。存在腾讯内部上游同步模式：公开仓库为"公开核心 + 部署适配"，同步审计记录不公开（[docs/upstream-sync.md](https://github.com/Tencent/LoopForge/blob/main/docs/upstream-sync.md)、[docs/open-source-scope.md](https://github.com/Tencent/LoopForge/blob/main/docs/open-source-scope.md)），主干代码完整可见、无闭源核心模块，但需求、澄清等部分产品行为跟随内部上游演进。

## 调研目标

- 判定产品是否持久拥有工作对象与任务生命周期，具备 Stateful 调度能力而非仅任务承接。
- 核验 Windows 与 macOS 工作机的安装、运行与接入形态。
- 明确本地、云端或混合运行形态及 Local 优先适配程度。
- 梳理依赖根源与可剥离性，识别改造边界。
- 明确客户端与调度层的接入语义，判断能否跳过官方客户端直接接入。

## 产品调研

### 产品定位与目标用户

LoopForge 是腾讯开源的自托管软件交付平台：团队用自然语言向 Main Bot 描述需求，平台在 Docker 沙箱中检出仓库、调度多种编码 Agent CLI（CodeBuddy、Codex、Claude Code、OpenCode、Cursor CLI、Antigravity、Kimi Code、Pi、DeepSeek Harness、ZCode）完成设计、实现、评审、测试，并以 PR/MR 形式交付；可固化为可复用的 LOOP 工作流（[README](https://github.com/Tencent/LoopForge/blob/main/README.md)）。

目标用户是拥有自己服务器、希望以治理化方式（角色分离、人工门禁、运行留痕）使用编码 Agent 的团队，而非个人开发者；个人单机的 LoopForge Local（`loopforge-cli`）已标记废弃并计划日落，仅平台版持续开发。

### 核心流程

两条端到端路径，均挂回同一 Requirement 对象：

1. **对话路径**：用户在聊天工作台输入需求 → Main Bot 按需开启对话工作区（检出项目仓库的 Docker 沙箱或执行机）→ 调用项目角色作为子代理 → 产出 PR/MR 或直接合并；用户可排队消息、中途打断（Steer）、暂停/接管运行中的 LOOP。
2. **LOOP 路径**：需求绑定 LOOP → 引擎按节点依赖依次执行 Agent / Script / Human gate / Sub-LOOP / Preview 节点 → 人工门处持久等待，批准继续、退回指定步骤或带补充上下文重跑 → 交付 PR、文档或代码及逐节点制品与日志。

### 功能地图与边界

| 功能域 | 内容 | 边界 |
| --- | --- | --- |
| 聊天工作台 | Main Bot、按会话选择执行器/模型/权限模式、@引用角色/需求/LOOP/仓库 | 管理页面中英双语，聊天工作台中文为主（README 注明英文覆盖仍在补齐，0.4.4/0.4.5 持续完善） |
| LOOP 设计器 | 可视化画布、五类节点、条件路由与分支汇聚、失败返工边、版本发布 | 内置 LOOP 为只读蓝图，需复制进项目后编辑运行 |
| 角色 | 提示词、执行器、模型、规则、Skills、MCP 工具、制品与门禁的可复用定义 | 跨 LOOP 节点与聊天子代理共享 |
| 需求→交付 | 需求全程跟踪、PR/MR 状态跟踪、合并检测、直接分支合并 | Issue 主要来自外部 tracker（GitHub、TAPD、工蜂） |
| 定时任务 | cron 触发的 AI 任务与需求自动分派 LOOP（[internal/schedule/service.go](https://github.com/Tencent/LoopForge/blob/main/internal/schedule/service.go)） | 任务模板市场为版本化共享资产 |
| 执行环境 | 平台 worker、Docker 沙箱、连接的个人执行机、Runner 池 | Docker socket 访问意味着信任团队模型，非多租户隔离 |
| IM 集成 | 企业微信、飞书、钉钉 Bot：群内澄清、审批卡片、运行回报（[docs/im-channels.md](https://github.com/Tencent/LoopForge/blob/main/docs/im-channels.md)） | 可选组件，出站连接对应 IM 云 |
| 洞察与成本 | 工程度量、按公开刊例价的 token 成本核算 | — |

明确排除：通用 AI 工作流编排（官方 FAQ 自述区别于 Dify/n8n 类通用产品）；多租户隔离（官方明确"信任团队"模型，所有登录用户可读全实例项目数据）。

### 维护状态与版本演进

2026-07-28 创建，证据窗口内最后推送为调研当日。近期方向性版本（[CHANGELOG](https://github.com/Tencent/LoopForge/blob/main/CHANGELOG.md)）：

- v0.4.3（2026-11-26）：SOP 更名 LOOP；执行机（Runner）体系成熟；**破坏性变更**——移除 `local` 沙箱类型，Docker 沙箱改为内联 Dockerfile。
- v0.4.4（2026-12-05）：条件路由与分支汇聚；知识连接器；英文工作台扩展；项目读权限收紧为成员制。
- v0.4.5（2026-12-06）：英文界面与子 LOOP 状态修复。

0.x 阶段破坏性变更频繁，升级需按版本执行显式 SQL 迁移（migrations/ 目录 72 个迁移文件），属于早期快速演进产品。

### 生态与反馈

生态入口：GitHub Issues/PR、企业微信社区群、GHCR 镜像、OpenAPI/MCP 接口。与选型相关的反馈主题（样本：近 10 个 Issue，2026-12 上旬）：不同项目选择不同模型密钥的诉求（#2007）、新沙箱驱动接入（#2012）——反映多模型配置粒度与执行环境扩展是活跃演进点。样本以维护者自导 Issue+PR 为主，外部用户反馈在当前窗口内占比小，不足以判断真实采用广度（未决项见文末）。

## 技术架构调研

### 系统全貌与运行形态

单一 Go 模块（上游模块名 `agentflow`，[docs/architecture.md](https://github.com/Tencent/LoopForge/blob/main/docs/architecture.md)），进程角色可拆分为 `-role api` / `-role worker` / `-role all`；外加独立二进制 `agentflow-runner`（执行机守护进程）、`agentflow-mcp` / `agentflow-gate-mcp`（MCP 端点）与 `loopforge-account`（运维账号命令）。主要组件：

| 组件 | 职责 | 运行位置 |
| --- | --- | --- |
| API 进程 | HTTP/SSE/MCP 接口、账号、项目、需求、LOOP 定义 | 自托管服务器容器 |
| Worker 进程 | LOOP 引擎：认领 Run、推进节点、租约续约、沙箱生命周期 | 与 API 同容器（all）或独立部署，共享 MySQL |
| MySQL 8.4 | 全部工作对象、状态、租约、制品内容（mediumtext） | Compose 容器或外置 |
| Runner | 在个人/池化执行机上认领并执行任务，回传制品 | 用户的 macOS/Linux 机器 |
| Docker 沙箱 | 节点执行的隔离环境，经宿主机 Docker socket 启动 | 平台宿主机或执行机本地 |
| Web 前端 | 内嵌于平台二进制的 Studio/工作台 | 浏览器 |

### 主要组件与核心链路

**LOOP 运行链路（核心链路）**：用户启动 LOOP → API 写入 Run 与节点初始状态（MySQL）→ worker 认领循环（2 秒 ticker 加 kick 信号，`StartClaimLoop`）经 `acquireLease` 以 instanceID + generation + 30 秒租约抢占 Run → 引擎按 `workflow_graph.go` / `workflow_routing.go` 解析节点依赖与条件路由，依赖完成的就绪分支并行执行 → Agent 节点经 runtime 层拉起对应 CLI（沙箱内或 Runner 上），Script 节点直接执行，Human gate 写等待态后挂起 → 节点结果、日志、制品写回 MySQL → 人工批准后推进后续节点直至交付（创建 PR/MR 或直接合并）。

跨边界点：worker↔MySQL（状态权威）、引擎↔Runner（HTTP 长轮询 + WebSocket）、节点进程↔外部模型 API、交付↔Git 托管 API。关键约束：API 进程不得改写 worker 持有的 Run（租约边界，runner_dispatch.go 注释）；工作区绑定 (host, root)，宿主下线且有未推送改动时不自动转移（workspaceLost）。

**对话链路**：聊天消息 → 对话工作区（沙箱/执行机）→ Main Bot 经平台工具网关与审批检查执行写操作 → 结果挂回 Requirement。两链路共享同一调度与持久化底座。

### 主要依赖

- **MySQL 8.4**（硬依赖）：全部持久化与租约协调；schema 由启动 DDL 与显式迁移共同管理，无替代数据库选项。
- **Docker**（默认执行依赖）：沙箱与工作区依赖宿主机 Docker socket；可改用 native 沙箱在执行机本机运行（0.4.3 起 native 仅携带环境变量）。
- **外部模型 API**（核心能力依赖）：十种执行器 CLI 均需用户自备云端模型凭证；部分 CLI（Claude Code、OpenCode 等）首次使用需访问 npm 安装。
- **Go 1.26.11+ / Node.js**：仅源码构建需要；发布镜像不要求宿主机安装。
- **Python 3**：安装器与运行时健康检查依赖。
- 可选：GitHub（OAuth App 内置，支持 device code，也接受 PAT）、Git SSH（GitLab/Gitea/Gogs 等仅克隆推送）、企业微信/飞书/钉钉出站连接、Chromium 浏览器边车。

### 接口形态

- **HTTP REST + SSE**：OpenAPI 描述，按领域拆分（协作需求、注册表、编排运行、定时任务、外部同步），个人 Bearer Token（`afp_`）与登录 Cookie 双轨鉴权；跨域仅允许同源。
- **MCP**：`/mcp` 端点（`agentflow-mcp`），供编码助手直连平台项目与 LOOP；`agentflow-gate-mcp` 承载人工门结构化结果。
- **Runner 协议**：注册用一次性绑定码，任务认领为 HTTP 长轮询（35 秒），控制指令走 WebSocket；Runner 二进制按 `{os}-{arch}` 模板分发并支持自动更新。
- **IM Bot 协议**：企业微信/飞书长连接、钉钉 Stream 模式，均为平台主动出站。

### 持久化方式

MySQL 为唯一权威存储：需求、LOOP 定义与版本、Run/节点状态与修订号、租约（owner_instance_id、generation、lease_until）、Runner 任务与期望状态、账号与加密凭证（AES-256-GCM，密钥在 `.env`）、运行制品内容。工作区文件在执行机文件系统（`LOOPFORGE_DATA_DIR` 或 Runner 工作区根），经检查点机制在沙箱重建时恢复；Bot 聊天正文有 90/180 天保留期清理。无内嵌数据库或纯内存模式。

### 通信方式

- worker 发现工作：数据库轮询（2 秒）+ 进程内 kick 信号，认领靠 MySQL 行级租约原子更新。
- 引擎→Runner：Runner 长轮询认领 + WebSocket 控制推送；数据库 desired_state 为权威，通知仅用于唤醒。
- API↔worker：同进程直接调用；分离部署时经 `AGENTFLOW_CONTROL_URL` HTTP 中断通知 + `engine_instances` 表寻址。
- 前端：REST + SSE 流式进度；通知发送等并发领取使用 MySQL `SKIP LOCKED`（internal/repo/notifications.go）。

### 任务队列

无独立消息中间件，队列语义由 MySQL 承担：Run 认领 = 租约列原子更新（30 秒 TTL，持有方周期续约，失联后他实例可抢占）；Runner 任务 = `runner_tasks` 表 + 长轮询认领（`ErrRunnerTaskNotClaimable` 防重复，internal/repo/runners.go）；通知投递 = `SKIP LOCKED` 行锁领取。领取、租约、超时回收由中心数据库状态驱动，不依赖单次执行进程；Run 失败后的恢复（ResumeInterruptedRuns）由 worker 启动时与认领循环周期触发。单机 Compose 为最小形态（单容器 all 角色）；多实例需共享 MySQL 并保持租约/工作区主机名配置一致。

### 部署形态

#### 工作机安装（Windows / macOS）

- **macOS**：官方支持。安装 Docker Desktop 与 Python 3（Homebrew 可补），`git clone` 后 `./start.sh` 拉取 GHCR 发布镜像启动 MySQL 与平台容器，浏览器打开 8090 端口建账号。作为执行机：在"执行机"页用绑定码运行 `/runners/install.sh`，Runner 以 launchd 服务常驻，Docker 工作区下使用随附的 Linux helper 处理 Git 与 MCP。卸载：`./start.sh down` 移除容器（保留数据卷），再删数据卷与 checkout 即完成。
- **Windows**：官方不支持。全部文档、安装脚本与 Runner 分发均不含 Windows 形态（证据窗口内 `docs/` 与 `scripts/install.sh` 无 Windows 相关内容；Runner 仅打包 Linux/macOS amd64/arm64）。Windows 工作机只能作为浏览器客户端访问部署在他处的平台。记为选型缺陷。
- 依赖与权限：Docker（socket 访问等同宿主 Docker 控制权，官方定位信任团队）、Python 3、curl；Linux 普通用户经 Docker 组或 sudo 支持；安装与首次 CLI 安装需要联网，离线环境走 `export-images` / `load-images` 搬运。

#### 主体功能运行位置

平台控制面（调度、状态、制品、审批）完全运行在自托管环境；无腾讯托管的平台云端。Agent 智能依赖外部云端模型 API（BYOK），GitHub 交付依赖 github.com（内置 LoopForge OAuth App，客户端直连 GitHub device flow），部分 CLI 首次安装依赖 npm。Local 优先适配判断：**控制面满足 Local 优先，能力面不满足**——断网或不可达模型 API 时，聊天与 Agent 节点不可用，仅 Script + 人工门演示流程可运行。若选型标准要求核心能力本地闭环，此为明确缺陷；若接受自托管控制面 + 自选模型供应商，则无云端绑定风险。

#### 云端形态（外部依赖，非产品组件）

LoopForge 自身无云端组件。数据离开工作机的边界：模型提示词与仓库内容随 Agent 调用发往所选模型供应商；GitHub 授权与 PR 操作发往 github.com；可选 IM Bot 出站至企业 IM 云；管理员访问 Studio 时默认每 6 小时向 `api.github.com` 查询发布元数据（无凭据，`LOOPFORGE_RELEASE_CHECK=0` 可关）。故障影响：模型 API 不可达 = Agent 节点失败可重试；GitHub 不可达 = 仅影响交付环节，Run 状态不受影响。

## 未决项与证据边界

- 多 API/worker 实例并发的实际调度正确性（租约抢占、脑裂行为）仅有源码与测试证据，未做运行验证。
- Runner 池（CloudRunnerPool）的容量、抢占与排队策略细节未深入；`poolBindWait` 10 分钟为源码常量。
- 外部社区采用度：Issue 样本以维护者自导为主，缺乏独立用户反馈样本。
- 英文界面覆盖度存在文档间不一致（README 称聊天工作台暂为中文，CHANGELOG 0.4.4/0.4.5 称已扩展英文覆盖），以最新 Release 实际表现为准（未运行验证）。
- 内置 GitHub OAuth App 的归属与运维策略官方未说明（仅自述"内置、无需 PAT"）。

## 后续验证建议

- 在 macOS 工作机上按官方 Compose 流程实测安装、双路径交付与升级（含显式迁移），验证文档与行为一致性。
- 构造 worker 进程崩溃、Runner 断线、MySQL 重启场景，验证租约恢复与 workspaceLost 处置的实际表现。
- 以 REST/MCP 直接创建需求并分派 LOOP，验证跳过官方 Web 客户端的接入完整性与鉴权边界。
- 如需 Windows 支持，评估自行交叉编译 Runner 的可行性（Go 代码无显式平台阻断的证据未发现，但无官方支持）。
