# OpenMeld（amplifthq/openmeld）技术产品调研

> updated_by: MiniMax Code - MiniMax M3
> updated_at: 2026-12-22
> evidence_window: 调研日期 2026-12-22；amplifthq/openmeld main 分支快照（最近推送 2026-12-21）；npm CLI openmeld@0.3.297（2026-11-23 发布）；仓库 CHANGELOG 覆盖 2026-08-17 至 2026-11-06

## 交付结论

### 调研主体：OpenMeld，官网 openmeld.ai，仓库 amplifthq/openmeld，MIT 许可，主干代码完整可见

官方自述为"The open human-agents collaboration system"：人与 AI 队友在同一个 Space 中共享上下文、分派任务、并行工作（[README](https://github.com/amplifthq/openmeld/blob/main/README.md)）。仓库提供 Web、Desktop、CLI 与云服务的完整源码，未见闭源核心模块；第三方组件另有 CREDITS 与 THIRD_PARTY_NOTICES 声明。仓库元数据快照（2026-12-22）：1,427 Star、86 Fork、30 个开放 Issue、TypeScript 为主，默认分支 main（[仓库元数据](https://api.github.com/repos/amplifthq/openmeld)）。

### 核心功能的官方运行位置全部在 OpenMeld 云端，本地只承载执行载体，不满足 Local 优先选型标准

Space 是云端协作房间，Center Agent 是托管在 OpenMeld 侧的 AI teammate，共享对话、上下文与结果存放在 OpenMeld 云端的 PostgreSQL；本地组件被明确定义为"云端协作与用户电脑上工作之间的本地执行载体与信任边界"，不持有 Space 真相、Agent Profile 身份或最终就绪判断（[product-model.md](https://github.com/amplifthq/openmeld/blob/main/developing/product/product-model.md)、[local-openmeld-service.md](https://github.com/amplifthq/openmeld/blob/main/developing/architecture/local-openmeld-service.md)）。README 写明"Connecting your computer runs local agents there. It does not host the OpenMeld collaboration services."，且本地 Agent 仅在电脑保持连接时工作（[README](https://github.com/amplifthq/openmeld)）。按 Index 的 Local 优先标准，这是明确缺陷。

证据边界：本地电脑断开后云端 Space、Center Agent 与云端任务协作仍可用，本地 Agent 执行不可用；本轮未做断网实测。

### 核心功能实现完整开源在同一仓库，自部署技术上可行，但官方未提供安装器与文档

这是与"运行位置在云端"必须分开判断的一点。仓库自述提供"Source for the Web, Desktop, CLI, and cloud services"（[docs/self-hosting.md](https://github.com/amplifthq/openmeld/blob/main/docs/self-hosting.md)），实测体量与之吻合：云端业务核心 `services/core` 1,043 个源文件、托管 Agent `services/remote-agent` 390 个、`packages/db` 726 个、`packages/space` 83 个、本地执行 `runtime/` 420 个，另有 `clients/web`、`clients/openmeld-cli` 与 `clients/desktop`；`services/` 下含 `auth`、`core`、`gateway`、`remote-agent`。

自建路径在仓库内是存在的：`pnpm dev:postgresql` 会一并拉起 PostgreSQL 18、Web 与 Worker，官方说明该流程"is a team development environment, not a public self-hosting installer"；仓库同时内置 staging 与 production 的受控发布流程（`pnpm staging:plan/deploy/verify`、`pnpm env:doctor:prod`）（[docs/development.md](https://github.com/amplifthq/openmeld/blob/main/docs/development.md)、[environment-and-secrets.md](https://github.com/amplifthq/openmeld/blob/main/developing/engineering/environment-and-secrets.md)）。门槛不是代码，而是配置与凭据：Doppler 项目 `openmeld-web`/`openmeld-auth`/`openmeld-core`/`openmeld-gateway`/`openmeld-remote-agent` 的 `dev` 配置访问权、Cloudflare 账号与 Wrangler 部署、PostgreSQL 18、OAuth 应用、Slack/Lark/飞书凭据，以及 Remote Agent 的模型与 AI Gateway 凭据。

证据边界：本轮未执行自建验证，"可行"由仓库内可运行脚本与运维文档推得；官方自托管状态页明确"official documentation does not yet cover the complete setup process"，发布流程面向 OpenMeld 自己的 Cloudflare 环境。结论是"可做但官方不提供安装器与文档"，而不是"不可自部署"。

### 选型缺陷的准确表述是"官方只运营云端且无自托管产品化"，而非"核心功能闭源"

官方自托管状态页写明：可以使用 MIT 源码自托管，但必须从仓库出发、自行配置基础设施，官方文档尚未覆盖完整安装流程，发布流程面向 OpenMeld 自己的 Cloudflare 环境，独立安装需要自备基础设施、密钥、认证配置与存储（[docs/self-hosting.md](https://github.com/amplifthq/openmeld/blob/main/docs/self-hosting.md)）。因此判定为：核心功能可自建，但缺少官方安装器、文档与升级路径，且官方分发形态把协作、上下文、任务与审计数据绑定在其云端；私有化属于"需自担全部基础设施与凭据工程"的高成本路径。

### Windows 与 macOS 均获得官方支持，Windows 仍为预览形态；Linux 无桌面客户端

macOS 有正式版桌面客户端，Web 端可引导安装自带运行时的独立 CLI，无需升级 Node.js；Windows 桌面客户端标注为 preview，手工 npm 安装路径要求 Node.js 22、24 或 25（推荐 24；23 及 22 以下原生依赖安装可能失败，26 及以上不支持）（[README](https://github.com/amplifthq/openmeld/blob/main/README.md)、[下载页](https://openmeld.ai/downloads)）。本地服务层已具备 Windows 原生实现：进程树采用 Windows job-backed 根，防休眠使用内置原生 helper（`ES_CONTINUOUS | ES_SYSTEM_REQUIRED`），macOS 使用 `caffeinate`，并有独立的 Windows preview CLI 发布通道（[local-openmeld-service.md](https://github.com/amplifthq/openmeld/blob/main/developing/architecture/local-openmeld-service.md)、[changelog entry](https://github.com/amplifthq/openmeld/blob/main/changelog/entries/windows-preview-cli-release-channel.md)）。

证据边界：Linux 在防休眠能力上被官方标注为不支持，下载页仅列出 macOS 与 Windows（preview），未发现 Linux 桌面客户端。

### 持久工作对象与生命周期真实存在，但属"协作式任务台 + Agent 调度引擎"，不构成依赖型 Stateful 调度器

Task 是持久对象，状态机为 To do / In progress / In review / Done / Canceled，具备 assignee、reviewer、结果提交与审阅边界，可关联 Project 及 GitHub、Linear issue（[tasks.mdx](https://github.com/amplifthq/openmeld/blob/main/clients/docs/content/docs/work/tasks.mdx)）。但官方明确把"记录承诺"与"启动执行"分开："A Task records the commitment; a Wake asks an Agent to execute it"，改 assignee 或标 In progress 都不会启动 Agent 执行（[how-work-starts.mdx](https://github.com/amplifthq/openmeld/blob/main/clients/docs/content/docs/concepts/how-work-starts.mdx)）。Routine（指令 + Agent + 计划 + 目的地）与 Run（每次调度的执行与结果）分离，被跳过的 Run 会合并多次错过（[routines-and-runs.mdx](https://github.com/amplifthq/openmeld/blob/main/clients/docs/content/docs/concepts/routines-and-runs.mdx)）。

按 Index 判定基准：Task 状态推进由参与者与 Agent 驱动，而非由依赖解析自动解锁下游；当前文档未发现 Task 之间的父子、前置依赖、阻塞关系或 DAG 描述。执行侧确有调度状态——云端 RuntimeCoordinator 持有 in-flight Wake 真相、准入与 fence，本地以 execution lane 串行化并维护 Host 接管凭证（[local-openmeld-service.md](https://github.com/amplifthq/openmeld/blob/main/developing/architecture/local-openmeld-service.md)）。综合判定为：持久拥有工作对象与执行调度状态，但缺少显式任务依赖模型，归类为"协作式任务台 + 事件/定时触发的 Agent 调度"，不是 Stateful 依赖调度器。

### 消息入口为 Slack 与 Lark/飞书，GitHub 以关联对象与工作副本连接器形式存在

源码与文档证据显示当前只保留 Slack 与 Lark/飞书两类消息频道：Web 侧有 Slack OAuth 与连接流程（`add-to-slack`、`link-slack` 路由与 slack-oauth 模块），Feishu 作为独立 provider 与 Lark 并列、需各自完成配置与回调校验（[changelog entry](https://github.com/amplifthq/openmeld/blob/main/changelog/entries/feishu-channel-setup.md)）。未发现 GitHub、GitLab、Linear、Telegram、Discord、Teams 的 source app 适配器；GitHub 以 working-copy 连接器与 Task 关联 issue 的形式出现。频道请求的权限跟随实际请求者本人，不跟随频道、邀请者或附近最高权限成员，未连接 OpenMeld 账号的内部成员也能用组织上下文发起工作（[product-model.md](https://github.com/amplifthq/openmeld/blob/main/developing/product/product-model.md)）。

### 对外接口为 Web、Desktop 与 `openmeld` CLI，CLI 另内置 MCP server

CLI 为 npm 包 `openmeld`（当前 latest 0.3.297），提供 setup、本地 Service 生命周期、routines 命令等；Space 任务另有 CLI 命令与 MCP server（[workspace-mcp-server.ts](https://github.com/amplifthq/openmeld/blob/main/clients/openmeld-cli/src/mcp/workspace-mcp-server.ts)，对应 2026-11-25 合入的 "Add Space Tasks CLI commands and an MCP server for Spaces"）。目标工具可经 CLI 或 MCP 直接创建与驱动任务，调度状态由云端持有。证据边界：面向第三方的完整 REST 端点清单未在文档层枚举，本轮未做接口清单核验。

### 维护状态活跃，但发布通道在 2026-11 中下旬后停滞，原因未公开

main 分支最近推送 2026-12-21；公开快照为 1,427 Star、86 Fork、30 个开放 Issue、18 位贡献者、6,043 次提交（2026-12-22，来源 GitHub API 与公开镜像）。但 npm 包 `openmeld` 的 232 个版本全部落在 2026-08-11 至 2026-11-23，最后一版 0.3.297 发布于 2026-11-23；仓库 CHANGELOG 最后一条汇总条目停在 2026-11-06；GitHub Releases 只有两条（v0.3.262 于 2026-10-15、v0.3.263 于 2026-10-16）。提交持续而发布停滞约一个月，原因在公开材料中没有说明。

### 凭据与环境变量存在新旧两套命名契约，自建时需按新契约准备

工程文档规定新的 OpenMeld 凭据统一使用 `<PLATFORM>_OPENMELD_<PURPOSE>` 形态，并注明既有 `OPENMELD_*` 与 provider 前缀的环境变量属于过渡期遗留契约，完整的环境变量迁移仍在进行中（[environment-and-secrets.md](https://github.com/amplifthq/openmeld/blob/main/developing/engineering/environment-and-secrets.md)）。对自建者的直接影响是：部署脚本与密钥清单需按新契约核对，不能直接沿用既有变量名。

## 调研目标

- 判定产品是否持久拥有工作对象与任务生命周期，具备 Stateful 调度能力而非仅任务承接。
- 核验 Windows 与 macOS 工作机的安装、运行与接入形态。
- 明确本地、云端或混合运行形态及 Local 优先适配程度。
- 梳理依赖根源与可剥离性，识别改造边界。
- 明确客户端与调度层的接入语义，判断能否跳过官方客户端直接接入。

## 产品调研

### 产品定位与目标用户

OpenMeld 自述为"The open human-agents collaboration system"：人、Agent Profile 与本地编码 Agent 在同一个 Space 中共享上下文、分派任务、并行工作（[README](https://github.com/amplifthq/openmeld/blob/main/README.md)）。官方产品模型把核心承诺定义为"用户在 Space 中请求 Agent 干活 → 正确的本地执行路径运行 → Space 给出一次回复或一次显式失败"（[product-model.md](https://github.com/amplifthq/openmeld/blob/main/developing/product/product-model.md)）。

目标用户是已经在多个编码 Agent 上协作、但缺少统一交接与审阅位置的中小团队；个人可用免费云端计算机起手，但模型用量不包含在免费额度内。

### 核心流程

1. 用户在 Web、Desktop、CLI 或已连接的 Slack / Lark / 飞书频道中发出请求；频道请求以发起人本人身份取用组织上下文与共享能力。
2. Center Agent（托管）或被显式 Wake 的本地 Agent Profile 承接请求；Mention only 只提供上下文、不触发执行（[how-work-starts.mdx](https://github.com/amplifthq/openmeld/blob/main/clients/docs/content/docs/concepts/how-work-starts.mdx)）。
3. 云端 RuntimeCoordinator 完成准入、令牌与 fence 校验，向绑定的电脑投递任务。
4. 本地 OpenMeld Service 在本地执行单元内拉起编码 Agent CLI（Codex、Claude Code、Cursor、OpenCode、Grok Build、Antigravity、OpenClaw、Grok Bot），使用用户既有账号与订阅，本地项目目录与 worktree 不出机器。
5. 结果、进度与失败证据回到 Space，形成一次回复或一次显式失败；待交付项可登记为 Task 并进入 reviewer 审阅。

### 功能地图与边界

- **协作对象**：Space（会话、文件、任务、成员）、Conversation、Task、Routine 与 Run、File 与版本历史、Project、Skill、Plugin、Memory、Audit Log。
- **Agent 侧**：Agent Profile（身份与协作语义）、Agent Controller（本地执行工具）、Binding、Computer 与 lane、Cloud Computer（托管的免费算力）。
- **治理**：Task 的完成条件与 reviewer 审阅、Center Agent 的模型与权限配置、频道授权校验（[center-agent.mdx](https://github.com/amplifthq/openmeld/blob/main/clients/docs/content/docs/work/center-agent.mdx)）。
- **边界**：规划与变更仍归外部系统；Task 状态不是外部 issue 状态，二者需分别核对（[tasks.mdx](https://github.com/amplifthq/openmeld/blob/main/clients/docs/content/docs/work/tasks.mdx)）。

### 生态与反馈

- **形态**：Web 应用、macOS / Windows 桌面客户端、npm CLI、托管云服务与文档站同一 MIT 仓库（TypeScript、React、Electron、Cloudflare、PostgreSQL）。
- **公开反馈样本偏少**：1,427 Star、86 Fork、30 个开放 Issue，CHANGELOG 自 2026-11-06 起无新条目。Star 与 Fork 仅为公开快照，不等同采用率。

## 技术架构调研

### 系统全貌与运行形态

组合形态：**云端协作与调度面（OpenMeld cloud，Cloudflare + PostgreSQL）+ 本地执行面（OpenMeld Service + 编码 Agent CLI）+ 多端客户端（Web / Desktop / CLI）**。云端持有 Space、Agent Profile、Binding、Task、Routine/Run 与 in-flight 执行真相；本地只做执行、隔离工作区与本地凭据。

### 主要组件与核心链路

| 组件 | 职责 | 运行位置 |
| --- | --- | --- |
| Web / Desktop | Space、任务、成员、频道与设置的客户端 | 客户端 |
| `openmeld` CLI（`clients/openmeld-cli`） | setup、本地 Service 生命周期、routines 命令、MCP server | 本地 |
| OpenMeld Service（本地） | 本地执行载体与信任边界：执行单元、串行 lane、适配器、结果外发箱、诊断 | 本地 |
| Cloud Core / RuntimeCoordinator | 准入、令牌与 fence、Wake 生命周期、Space 真相与最终就绪 | 云端 |
| Remote Agent / Center Agent | 托管 Agent 运行时 | 云端 |
| PostgreSQL | 工作对象与执行状态持久化 | 云端 |

核心链路：Space 消息 → Agent Profile Wake → Agent Transport 路由 → RuntimeCoordinator 准入 → 本地 OpenMeld Service 执行 → 结果或失败回到 Space。链路中唯一的数据边界是编码 Agent 自身对其模型服务的访问，以及工作机上本地目录与凭据。

### 主要依赖

- **运行时硬依赖**：Node.js 22 / 24 / 25（推荐 24）；macOS 的 Web 引导安装路径使用自带运行时的独立 CLI，不要求升级 Node.js（[README](https://github.com/amplifthq/openmeld/blob/main/README.md)）。
- **执行器依赖**：本机已安装并登录的编码 Agent CLI；托管 Center Agent 依赖 OpenMeld 侧模型服务与 Cloudflare 环境。
- **平台侧依赖**：Slack / Lark / 飞书的组织授权与回调校验。
- 不盘点完整依赖树。

### 接口形态

- **CLI**：`openmeld setup`、本地 Service 的安装/启动/停止/修复、routines 与 tasks 命令。
- **MCP**：CLI 内置 workspace/Spaces MCP server，供外部 Agent 直接读写任务（[workspace-mcp-server.ts](https://github.com/amplifthq/openmeld/blob/main/clients/openmeld-cli/src/mcp/workspace-mcp-server.ts)）。
- **Web/Desktop API**：Space、Task、成员、频道与本地电脑控制面；未在文档层公开完整端点清单。
- **进程间**：本地 Service 与 Agent Controller 的私有 IPC、执行宿主与执行器之间的受监督进程树与对话续跑协议。

### 持久化方式

- 云端 PostgreSQL 承载工作对象、状态与执行记录（[packages/db](https://github.com/amplifthq/openmeld/tree/main/packages/db)）。
- 本地只保存运行态与元数据（lane 根下的工作副本元数据、进程收据、偏好设置），并明确这些不是云端权威，也不构成操作系统级安全边界（[local-openmeld-service.md](https://github.com/amplifthq/openmeld/blob/main/developing/architecture/local-openmeld-service.md)）。
- 共享对话、上下文与结果存放在 OpenMeld 云端；源代码、本地 checkout、Agent 登录态保留在工作机。

### 通信方式

- 客户端 ↔ 云端：HTTPS/WebSocket（Web 与 Desktop）、CLI 经 Runtime Transport 接入。
- 本地 Service ↔ 云端：常驻 socket，心跳与重连；连接世代与 fencing 记录持久化，断线期间已接受任务留在本地队列，不随 socket 丢失而丢弃。
- 本地 Service ↔ 编码 Agent：受监督的本地进程树与原生对话续跑协议，按 execution lane 串行。

### 部署形态

- **托管 SaaS（官方推荐）**：`app.openmeld.ai`；云端主体，不可拆除。
- **桌面/CLI 客户端**：macOS 正式、Windows 预览；连接云端运行本地 Agent。
- **自托管**：源码公开但无官方安装指南，发布流程面向 OpenMeld 自己的 Cloudflare 环境（[docs/self-hosting.md](https://github.com/amplifthq/openmeld/blob/main/docs/self-hosting.md)）。仓库内的自建路径与所需依赖：
  - 运行时：`pnpm dev:postgresql` 一并启动 PostgreSQL 18、Web 与 Worker（Cloudflare 本地形态），`pnpm dev:doctor` 校验配置连通性。
  - 凭据：Doppler 的 `openmeld-web`、`openmeld-auth`、`openmeld-core`、`openmeld-gateway`、`openmeld-remote-agent` 五个 project 的 `dev` config；另有 `openmeld-open-connector` 与 `openmeld-release`（不注入本地开发）。
  - 外部依赖：Cloudflare 账号与 Wrangler 部署、PostgreSQL 18、OAuth 应用、Slack/Lark/飞书授权、Remote Agent 的 AI Gateway 与模型凭据。
  - 运维脚本：仓库内置 staging 受控发布（`pnpm staging:plan/deploy/verify`）与生产就绪检查（`pnpm env:doctor:prod`），说明自建在工程上是被设计过的，只是未产品化为自助安装器。

#### 工作机安装（Windows / macOS）

**macOS**：Web 端 Computers 页面引导安装独立 CLI 运行时，无需升级 Node.js；桌面客户端为正式版；本地 Service 以 launchd 形态作为系统服务运行；防休眠使用 `caffeinate`；Space 选文件交接能力在 macOS 上可用。

**Windows（预览）**：桌面客户端标注 preview；CLI 走 npm 安装，要求 Node.js 22 / 24 / 25（推荐 24），23 及以下可能因原生依赖安装失败；本地 Service 使用 Windows 原生 helper 维持进程存活与防休眠，进程树以 job-backed 根追踪；CLI 更新走独立的 Windows preview 发布通道。

**Linux**：README 与下载页未提供桌面客户端；本地 Service 的防休眠能力官方标注本版本不支持（[local-openmeld-service.md](https://github.com/amplifthq/openmeld/blob/main/developing/architecture/local-openmeld-service.md)）。本轮未做 Linux 运行验证。

**判定**：Windows 与 macOS 均有官方支持路径；Windows 客户端仍处 preview，Linux 缺桌面端，且所有路径都要求云端在线。

#### 主体功能运行位置

**运行位置在云端**：Space 协作、Center Agent 与 Remote Agent 调度、Task 与 Routine 状态、共享文件与上下文、记忆与审计全部由托管云服务承担；本地只承载编码 Agent 执行。本地断连时协作与调度继续可用，但本地 Agent 工作不可用。**按官方形态不满足 Local 优先选型标准**。

**但实现本身是开源的**：`services/core`、`services/remote-agent`、`services/gateway`、`services/auth`、`packages/db`、`packages/space`、`runtime/` 与全部客户端都在同一 MIT 仓库内，无闭源核心模块；自建所需的是基础设施与凭据，而不是缺失的代码。因此"不能自部署"不成立，成立的是"官方未提供自托管安装器与文档，自建成本由使用方承担"。

#### 云端网关

云端不是简单转发网关，而是产品主体：PostgreSQL 持久化、RuntimeCoordinator 准入与令牌校验、Remote Agent 运行时、频道接入与授权判定、文件与版本管理都在云端。本地电脑只注册为可被调度的执行资源。

## 未决项与证据边界

1. **发布停滞**：2026-11-23 之后 npm 无新版本、2026-11-06 之后 CHANGELOG 无新条目，而提交持续，原因未公开；是否影响可安装版本与缺陷修复节奏未知。
2. **未实测**：本轮全部结论基于文档、仓库、npm 元数据与公开快照，未执行安装、连接云端、断网或自建验证；"自部署可行"是由仓库内可运行脚本与运维文档推得，非实测结论。
3. **自建的实际门槛**：Doppler 项目访问权、Cloudflare 账号、PostgreSQL、OAuth 与频道凭据、Remote Agent 模型凭据是否可用第三方身份自行取得，以及 OpenConnector 上游运行时的自建可行性，均未核验。
4. **任务依赖模型**：未发现 Task 间父子、前置依赖、阻塞或 DAG 的官方描述，其是否存在于未公开实现中无法判定；据此作出的"非依赖型调度器"判定以公开文档为限。
5. **接口面**：REST/GraphQL 端点清单未公开枚举，第三方可接入范围只经 CLI 与 MCP 确认。
6. **Windows preview 的稳定性与功能对齐**：预览定位明确，具体能力缺口未逐项公开。
7. **凭据命名迁移**：`OPENMELD_*` 与 provider 前缀环境变量被标注为过渡期遗留契约，迁移完成度与截止时间未公开。

## 后续验证建议

1. 在 macOS 与 Windows 工作机各执行一次完整链路：`openmeld setup` → 连接电脑 → 创建 Local Agent → 在 Space 中指派 Task → 本地 Agent 执行 → 结果回到 Space，记录 Node 版本、权限提示与失败面。
2. 断开本地电脑连接，验证云端 Space、Center Agent、Task 审阅与频道请求是否仍完整可用，以实测确认 Local 优先缺陷的具体影响面。
3. 复核 npm `openmeld` 的发布节奏各两周，确认发布停滞是阶段现象还是长期策略。
4. 若确定私有化部署，在一台干净机器上按 `docs/development.md` 的自建路径实测一次：`pnpm dev:doctor` → `pnpm dev:postgresql` → 本地 Web + Worker + PostgreSQL 全栈起动；随后用自有的 Cloudflare 账号、OAuth 应用、Slack/飞书授权与 BYOK 模型凭据替换 Doppler `dev` 值，量化"去 Doppler、去托管云"的实际工作量，再作为独立选型输入，不与本轮结论混用。
