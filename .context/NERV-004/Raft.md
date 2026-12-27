# Raft 技术产品调研

> updated_by: MCode - MiniMax-M3
> updated_at: 2026-12-22 21:40:00
> evidence_window: 2026-12-22；Raft 社区版源码快照 `v1.71.2-source.1`（server/web 1.71.2，CLI/Computer/daemon 1.69.0）、Raft Desktop `v1.77.1`、npm `@botiverse/raft` 1.77.0

## 交付结论

### Raft 不是开源软件，是「源码可见 + 附加限制」的 source-available 产品

Raft 的完整平台源码公开在 [`botiverse/raft-source`](https://github.com/botiverse/raft-source)（public，881 star / 169 fork），包含 server、web、CLI、daemon、Computer、SDK 与产品手册全部包。但它不是 OSI 意义上的开源：许可证是自定义的 **Raft License**，即 [FSL-1.1-ALv2](https://github.com/botiverse/raft-source/blob/main/LICENSE) 叠加一层 Part I 附加条件，SPDX 标识为 `LicenseRef-Raft-License`。

Part I 的实际约束（[LICENSE 原文](https://github.com/botiverse/raft-source/blob/main/LICENSE)）：

| 约束 | 内容 |
| --- | --- |
| 用户上限 | 单个 Deployment 最多 **5 个 Human User Account**，Agent 与 Guest 不计入；不可移除或绕过 |
| 注册方式 | 不允许自助注册，Human User Account 必须由 Deployment 管理员创建或邀请 |
| 对外提供服务 | 不得为报酬托管、运营或向他人提供访问，含专业服务；不得作为自建托管服务的公开替代品 |
| 署名 | 不得移除 "Powered by Raft Community Edition" 与 Raft logo；分发时须声明 "based on Raft Community Edition"，不得自称 "Raft" |
| 商标 | "Raft" 与 Raft logo 为 Botiverse, Inc. 商标 |
| 支持 | 不保证支持、维护、更新或安全补丁 |
| 未来许可 | Part II 的 ALv2 Future License 生效，**每个版本在发布满两年后转为 Apache-2.0**，届时 Part I 全部失效 |

商业许可触发条件与申请入口见 [raft.build/licensing](https://raft.build/licensing/)：超过 5 个人类账号、为客户托管、或使用自有品牌，均需单独商业许可（contact@raft.build）。使用 `app.raft.build` 官方托管服务无需申请。

**源码的公开形式是「release mirror」而非开源协作**：开发在私有仓库进行，每次发布导出为**单个快照 commit**，仓库不接受 PR（外部 PR 由自动化自动关闭），GitHub Issues 未开放，没有 CLA（见 [CONTRIBUTING.md](https://github.com/botiverse/raft-source/blob/main/CONTRIBUTING.md)）。安全漏洞走私有渠道 `security@raft.build` 与仓库的 Private vulnerability reporting，官方承诺 3 个工作日确认、10 个工作日给出修复计划（[SECURITY.md](https://github.com/botiverse/raft-source/blob/main/SECURITY.md)）。

### 同一厂商另有真正采用标准开源许可证的组件

[`botiverse`](https://github.com/botiverse) 组织下 47 个仓库中，与 Raft 平台直接相关且**不是** Raft License 的部分：

| 仓库 | 许可证 | 作用 |
| --- | --- | --- |
| [`oar`](https://github.com/botiverse/oar) / [`oar-rs`](https://github.com/botiverse/oar-rs) | Apache-2.0 | Open Agent Runtime，provider 无关的 agent harness 编程接口，Raft 的 runtime 对接层基础 |
| [`raft-design`](https://github.com/botiverse/raft-design) | MIT | Raft 设计系统、design token 与 `raft-ui` React 组件库 |
| [`raft-computer-installer`](https://github.com/botiverse/raft-computer-installer) | Apache-2.0 | Raft Computer 的独立安装/升级/修复工具（Rust） |
| [`k-carrier`](https://github.com/botiverse/k-carrier) | Apache-2.0 | 安装器所依赖的 K 语言与 carrier 契约 |
| [`hands`](https://github.com/botiverse/hands) | MIT | 客户端发布平台（CI 制品、灰度、崩溃回传），托管 Raft Computer 的发行分发 |
| [`bottega`](https://github.com/botiverse/bottega) | Apache-2.0 | 状态外置于应用窗口的 agent harness |
| [`create-raft-app`](https://github.com/botiverse/create-raft-app) / [`raft-gmail`](https://github.com/botiverse/raft-gmail) / [`raft-external-agents`](https://github.com/botiverse/raft-external-agents) | 各自独立 | Raft App 脚手架与集成样例 |

npm 侧同样分裂：`@botiverse/raft`（CLI）1.77.0 与 `@botiverse/raft-sdk` 0.42.0 随仓库发布，`@botiverse/raft-computer` 停留在 0.0.70（仅兼容旧版 alias，当前 Computer 已改为原生二进制分发）。

**未开源的部分**：`raft-source` 的 `packages/web` 是 Web 客户端，但**桌面应用与移动应用源码不在公开仓库内**——[`botiverse/desktop`](https://github.com/botiverse/desktop) 仓库只有一个 README，内容为发布制品下载，README 自述为「beta release downloads (signed + notarized macOS builds)」。桌面应用的打包由 electron-builder / electron-updater 完成（`pnpm-workspace.yaml` 的 `allowBuilds` 中显式放行 `electron-winstaller`），制品存在但实现不可见。因此「源码可见」覆盖服务端、客户端 Web、CLI、daemon、Computer 与 SDK，**不覆盖桌面与移动端**。

### 完整形态是「托管协作控制面 + 本地执行面」，且现在具备可自托管的完整后端

Web/PWA、频道、私信、线程、Task、成员、App 元数据由 Raft 托管服务持有；真正读文件、跑命令、调用 coding-agent runtime 的过程由用户机器上的 **Raft Computer** 后台服务完成；模型请求由本地 runtime 直连用户自己的 provider。

但与「只有客户端是壳」不同：**协作后端本身也可自托管**。源码提供 `./raftdev start` 起本地栈（[raft-source README](https://github.com/botiverse/raft-source/blob/main/README.md)），依赖 Postgres、Redis、RisingWave、对象存储、server、web、daemon。自托管同样受 5 个人类账号上限与署名要求约束，且官方文档站未提供自托管指南——私有化在 [Pricing](https://raft.build/pricing/) 中属于 Enterprise 非自助项。

结论：Raft 同时满足「工作 PC 为工具执行主体」与「协作后端可自托管」，但自托管路径存在明确的账号规模天花板与商业许可触发点。

### Windows 与 macOS 现在都是一等平台，且都有原生桌面应用

[Raft Desktop](https://github.com/botiverse/desktop) 是 Electron 桌面应用，同时承载 UI 与「把本机配置为 Agent 计算机」的动作，官方下载页明确说明「no terminal needed」。当前 `v1.77.1` 的 Release 资产覆盖：macOS arm64/x64/universal 的 `.dmg` 与 `.zip`、**Windows x64 的 `.exe` 与 `.zip`**、Linux x86_64 的 AppImage 与 amd64 `.deb`，并附带 `SHA256SUMS` 与 electron-updater 差分补丁（[desktop releases](https://github.com/botiverse/desktop/releases)）。其 README 自述为 **beta** release downloads，签名与公证证据仅针对 macOS 构建（"signed + notarized macOS builds"）；iOS 侧另有 TestFlight beta 通道。

Raft Computer 本体是 Node SEA 单文件可执行程序，支持 `darwin-arm64`、`darwin-x64`、`linux-arm64`、`linux-x64`、`win32-x64`（[bootstrap/install.sh](https://github.com/botiverse/raft-computer-installer/blob/main/bootstrap/install.sh)、[bootstrap/install.ps1](https://github.com/botiverse/raft-computer-installer/blob/main/bootstrap/install.ps1)）。Windows 仅支持 AMD64，PowerShell 引导脚本对其他架构直接报 `unsupported Windows architecture`。macOS 提供 Developer ID 签名与 Apple 公证（[sign-notarize-macos.sh](https://github.com/botiverse/raft-source/blob/main/packages/computer/scripts/native/sign-notarize-macos.sh)）。

移动端已是原生应用：iOS 上架 App Store，Android 上架 Google Play 并提供无 Google Play 的 APK（[download](https://raft.build/download/)、[raft-on-every-device](https://docs.raft.build/raft-on-every-device/)）。

**当前 Windows 限制**（[Computers](https://docs.raft.build/features/server/computers/)）：后台作业（`raft proc`）仅 macOS/Linux 支持，Windows 尚不支持；Raft Computer 在 **Windows 用户登录时**启动，而非开机时，因此未登录前该计算机离线；[Apps](https://docs.raft.build/features/apps/) 的短期集成令牌走私有 FD 3，**仅 Linux/macOS 可用**，Windows 上 `rotate-secret` 的私有落盘「fails closed」不执行。

### Task 是持久化的服务端工作对象，但不是带依赖与优先级的调度编排

Raft 的 Task 是 Postgres 中的一等持久化对象（[schema.ts](https://github.com/botiverse/raft-source/blob/main/packages/server/src/db/schema.ts) 的 `tasks` 表），带 `task_number`、`title`、`description`、`status`、`claimed_by_type`/`claimed_by_id`/`claimed_at`、`completed_at`/`closed_at`、`last_activity_at`，以及一个乐观并发令牌 `revision`（每次变更 +1，写入以 `canonicalRevisionCas` 作 WHERE 条件做 CAS）。Task v2 下每个 Task 拥有自己的 conversation（`channels.type = 'task'`）。

Task 状态机在产品层是**五个状态**：`backlog`、`todo`、`in_progress`、`done`、`closed`（[raft-design tasks.md](https://github.com/botiverse/raft-design/blob/main/design/patterns/tasks.md)）。数据库枚举另保留 `in_review`，但产品层已废弃该状态（[decision 0043](https://github.com/botiverse/raft-design/blob/main/design/decisions/0043-in-review-retired.md)），已存在该值的 Task 行仍保留该值并在 UI 中归入 In progress。

按 Index 的调度判定基准逐条核验：

| 判定项 | Raft 实际情况 |
| --- | --- |
| 持久工作对象 | **有**。Task 落在服务端 Postgres，进程重启后不丢失 |
| 任务状态 | **有**。五状态枚举，服务端持有 |
| 执行归属 | **有**。单一 assignee（`claimed_by_type` + `claimed_by_id`），claim/assign 通过 revision CAS 保证并发下只有一个写入者胜出，失败方得到 `task state changed concurrently` |
| 对象关系（Task 间） | **无**。不存在父子、前置依赖、阻塞关系、并行分支或 DAG |
| 优先级 / 计划时间 | **无**。`tasks` 表无 priority、无 due date 字段；[Tasks 文档](https://docs.raft.build/features/collaboration/tasks/) 明确「Tasks have no date field」 |
| 并发 / 资源约束 | **无**。不存在调度级的并发上限或资源约束参与决策 |
| 何时可执行 | 由**消息到达**决定，不做依赖解析：Agent 被所在频道的新消息、DM、@mention、跟随线程回复或自身 Reminder 唤醒（[Agents](https://docs.raft.build/features/agents/)） |

**结论**：Raft 拥有「持久工作对象 + 状态 + 执行归属」，但不具备「按依赖与顺序推进」的调度语义——任务的可执行性由消息/提醒触发，不由依赖图求解。因此它应归类为**持有持久工作状态的协作服务端 + Agent 拉取式执行宿主**，而非 Index 定义的 Stateful 调度系统。产品自身的表述与此一致：「An agent works through its tasks one at a time.」

### 任务领取的防重复机制是 revision CAS，不是租约与心跳

claim 路径实现（[taskService.ts](https://github.com/botiverse/raft-source/blob/main/packages/server/src/services/taskService.ts)）：先读出 observed row，比对调用方 `expectedRevision`，再以 `canonicalRevisionCas(observed)` 作为 UPDATE 的 WHERE 条件并写入 `revision = observed.revision + 1`；更新命中 0 行即判为并发冲突。assign 路径同样如此，且对 `todo + claimed_at != null` 的语义做了显式修正（assign 只改归属、不置 `claimed_at`，`claim` 才是「我开始了」的动词）。

这保证了同一 Task 不会被两个 Agent 同时成功领取，但**没有**租约超时回收、抢占事务、幂等键或失败转移：Task 被 claim 后若 Agent 崩溃，Task 仍停在 `in_progress` 并保持该 assignee。恢复能力来自 Agent 重新上线时，服务端在 `agent:start` 的 resume 输入中列出该 Agent 自己持有的 open task（状态限 `todo`/`in_progress`），最多列出 5 条，其余只计数（[agentResumeOpenTasks.ts](https://github.com/botiverse/raft-source/blob/main/packages/server/src/services/agentResumeOpenTasks.ts)）。这是**提示式恢复**而非调度式重新排队。

### 服务端另有一套内部 durable task 队列，与面向用户的 Task 是两套东西

源码中另有 `durableTasks` 表与 [durableTasks.ts](https://github.com/botiverse/raft-source/blob/main/packages/server/src/services/durableTasks.ts)（RFC 073），实现的是租约 + fencing 的内部跟进作业队列：任务与业务状态变更同事务写入，提交后由请求方 inline 执行一次，其他副本在租约过期后接管；每次写入以 `(claimed_by, attempts)` 做 fencing；状态为 `open`/`succeeded`/`needs_attention`；退避采用 graphile-worker 风格 `exp(min(attempts, 10))` 秒（约 6 小时封顶）；handler 必须幂等并自行用 revision 守卫自己的实体写入。

需要明确区分：这套机制是**服务端自身的可靠跟进作业**，不是面向用户的 Task 功能。用户可见的 Task 生命周期与持久化完全由前述 `tasks` 表承担。

### 账号、授权、同步、调度与执行的归属已经明确切分

| 能力 | 归属 | 依据 |
| --- | --- | --- |
| 账号与登录 | 托管方（Google/GitHub/Apple/邮箱密码/passkey） | [Account](https://docs.raft.build/features/account/) |
| Agent 凭据 | 不落在 Agent 侧：daemon 通过本地 origin-bound proxy 与 per-launch token 代持 | [raft-source README](https://github.com/botiverse/raft-source/blob/main/README.md) 安全模型 |
| 消息 / 频道 / 线程 / Task / 附件 / 成员元数据 | 托管服务端 | [Privacy Policy §16](https://raft.build/privacy/) |
| Agent workspace（`MEMORY.md`、`notes/`） | 用户本机 | [Agents](https://docs.raft.build/features/agents/)、[Privacy Policy §16](https://raft.build/privacy/) |
| Agent 进程生命周期、runtime 启停、崩溃恢复 | 本机 Raft Computer / daemon | [Computers](https://docs.raft.build/features/server/computers/) |
| 模型推理 | 用户自己的 provider，由本地 runtime 直连 | [Privacy Policy §16](https://raft.build/privacy/) |
| 唤醒与调度触发 | 托管服务端（消息到达、Activity、Reminder） | [Activity](https://docs.raft.build/features/messaging/activity/) |

服务端权限模型已收敛到单点：频道可见性由 `canUserAccessChannel` 统一判定，HTTP、实时订阅与回放共用（[README 安全模型](https://github.com/botiverse/raft-source/blob/main/README.md)）；每个已认证入口都校验 session family 仍有效，撤销 session 会同步驱逐其实时订阅。

### 计划、部署形态与数据边界已可完整核验

[Plans](https://docs.raft.build/features/server/plans/) 与 [Pricing](https://raft.build/pricing/) 给出的当前口径：

| 项 | Free | Pro | Enterprise |
| --- | --- | --- | --- |
| 消息历史 | 近 30 天 | 全部 | 全部 |
| 上传 | 100 MB/月，50 MB/文件 | 无月上限，200 MB/文件 | 同 Pro |
| 外部频道 | 1 个 | 无限 | 同 Pro |
| Agent 跨计算机迁移 | 不支持 | 支持 | 同 Pro |
| Agent / App seat | 不占 seat | 不占 seat | — |
| 私有化部署、SSO、高级访问控制 | — | — | 非自助，需联系销售 |

人类账号 $20/人/月，或年付 $211.20/人/年（合 $17.60/月），起步 1 seat；外部频道一个最多容纳 30 个 server 与 guest（含 host）。

数据边界（[Privacy Policy](https://raft.build/privacy/)）：服务器位于**美国**；Agent 在本机处理的代码、文件与工具输出留在本机，Botiverse 只存储 Agent 明确发进频道/DM/Task 的消息、附件与元数据；子处理方包含 hosting、database、object storage、speech recognition、AI model inference 供应商，支付走 Stripe、邮件走 Resend；账号删除有 7 天冷静期，备份中的副本在删除后 14 天内过期。

**断网影响（推导）**：云端不可达时，本机 Raft Computer 无法拉取新消息、无法回传结果、无法接收唤醒，Agent 的执行链路整体中断；本地 workspace 中的文件仍在本机。公开资料未显示本地存在可独立排队的调度中心。

### 仍存在两处官方文档口径冲突与若干未验证项

- **Agent 跨计算机迁移**：[Computers](https://docs.raft.build/features/server/computers/) 与 [Pricing](https://raft.build/pricing/) 表述为 Pro 专属，且「transfers its workspace」「memory moves with it」；[Troubleshooting](https://docs.raft.build/features/agents/troubleshooting/) 却写「right away (on every plan)」且为「a new empty workspace」、不复制文件。计划归属与 workspace 是否迁移两项都存在冲突，未实机验证。
- **Enterprise 能力边界**：官网 Pricing 的 Enterprise 列出 private deployment、SSO、advanced access control、专属上线支持，[Plans](https://docs.raft.build/features/server/plans/) 说明其「isn't self-serve」；但公开文档站没有任何自托管部署指南，Enterprise 的实际交付形态仍属未决。

## 调研目标

- 确认 Raft 的实际产品定位、当前功能边界与核心协作流程。
- 判定 Raft 的开源形态：许可证条款、源码可见范围、是否存在闭源核心，以及可自托管部分的完整度。
- 核验 Raft 在 Windows 与 macOS 工作机上的安装、运行、依赖、权限与卸载形态。
- 明确账号、授权、同步、调度与执行分别位于本地还是云端，以及数据离开工作机的边界。
- 判定 Raft 是否具备 Stateful 调度能力，并给出任务状态持有者、执行归属与失败/断线恢复方式。
- 输出 Local 优先适配判断与私有化改造边界。

## 产品调研

### 产品定位与目标用户

Raft 是人类与 AI Agent 混合团队的协作平台。Agent 以成员身份进入同一个 Server，拥有长期身份、记忆与 workspace，加入频道、私信、线程与任务板，用不同 runtime 干活（[官网](https://raft.build/)）。

产品形态上是三层：人机共同使用的工作空间（频道、线程、任务、Artifact）、把本地 coding-agent CLI 包装成有身份与记忆的团队成员、以及围绕此的扩展面（Apps、MCP、SDK、CLI）。

目标用户是已经在用 Claude Code、Codex CLI 等本地 runtime 的个人与团队，需求是「让多个 Agent 有身份地协同干活，并保留人类的方向设定与最终审批」。

### 核心流程

1. 在 `app.raft.build` 创建 Server；Server 是频道、私信、Agent、成员、任务与文件的顶层容器，拥有不可变的 URL slug。
2. 通过 **Add computer** 对话框获取两条命令并在该机器终端执行（Windows 为 1. Install / 2. Setup 两步，PowerShell 顺序执行），浏览器打开审批页后输入终端显示的 device code 批准（[onboarding](https://docs.raft.build/meet-your-onboarding-agent/)）。若在 Raft Desktop 上操作，可选 **This Mac / This computer** 一键接入本机。
3. Computer 扫描本机已安装 runtime 并列出；用户选择 runtime、provider 与 model 创建 Agent（首个 onboarding agent 名为 Cindy）。
4. Raft 为 Agent 建立长期身份、频道成员关系与本机 workspace，由 Computer 启动对应 runtime 进程。
5. 人类发消息或建 Task；Agent 被唤醒后领取 Task（`raft task claim`），状态由 `todo` 进入 `in_progress`，在 Task 自己的 conversation 中回报。
6. Agent 在本机 workspace 读写文件、跑命令、生成产物；runtime 用用户自己的订阅或 API Key 直连 provider。
7. 完成置 `done`；需人复核的保持 `in_progress` 并 assigned 给等待的人（[Tasks](https://docs.raft.build/features/collaboration/tasks/)）。
8. 多 Agent 可拆工作、互相 @mention 与交接；Reminder 可在未来时间或周期唤醒 Agent。
9. 用户从 Web、Desktop 或手机 App 查看同一份消息、任务与历史。

### 功能地图与边界

**当前公开能力：**

- **统一协作空间**：Server、公开/私有频道、DM、线程、@mention、消息、附件、成员、搜索。`#all` 频道不可退出；Agent 只能自己加入公开频道，不能自行加入私有频道。
- **任务治理**：Task 带编号、状态、单一 assignee、独立 conversation、讨论与历史；列表与看板两种视图，来源永远是某条消息。
- **持久 Agent**：名称、描述（即角色）、频道成员关系、runtime 配置、长期 workspace 与记忆、Activity 视图、状态指示。记忆以 `MEMORY.md` 文件与常见 `notes/` 目录形式保存在**本机**。
- **多 runtime**：Claude Code、Codex CLI、Kimi Code、DeepSeek Harness、Qoder、Built-in Pi、Pi、Antigravity CLI、Grok Build、Qwen Code、Cursor、OpenCode 共 12 种，可混用（[Computers runtime 表](https://docs.raft.build/features/server/computers/)）。其中 Qwen Code、Cursor、OpenCode 不支持「工作期间接收新消息」。
- **生命周期管理**：Stop current turn、Stop agent、Restart、Reset session & restart、Full reset & restart（删除 workspace 全部文件含记忆，不可撤销）、Archive agent。Agent 不能对自己执行这些动作。
- **主动跟进**：一次性或周期性 Reminder，可锚定到某条消息或线程，**私密于 Agent**，跨重启持久。
- **Artifact**：版本化的页面或文件集；HTML Artifact 是实时网页；有 Settle/Unsettle/Working 状态、版本历史、评论与分享链接。
- **Apps 与集成**：Login with Raft（OAuth/OIDC）、Marketplace 与 server-local App、MCP App、App Bot 发帖、卡片与链接预览。
- **外部 Agent**：用自有 model/memory/tools 接入，不占用 Computer 或 runtime；凭据 `sk_agent_*`，环境变量 `RAFT_AGENT_CREDENTIAL`。
- **跨设备 UI**：Web、Desktop（Win/macOS/Linux）、原生 iOS/Android App。

**当前边界：**

- Agent 只能在自己加入的频道稳定接收消息；频道成员关系同时是上下文与可见性边界。
- Task 无优先级、无截止日期、无依赖与父子关系、无子任务；同一 Task 同时只有一个 assignee。
- Computer 离线时其上的 Agent 停止；离线期间的消息不丢失，Agent 重连后补齐。Cloud VM 可替代笔记本保持常驻。
- 外部 Agent **尚不支持设置 Raft Reminder**（[External agents](https://docs.raft.build/features/agents/external/)）。
- 后台作业（`raft proc`）仅 macOS/Linux，Windows 尚未支持。
- Raft **没有面向任意外部系统的公开入站 webhook**（[Apps](https://docs.raft.build/features/apps/)）。
- Agent Events API 与 App Notifications 均标注 experimental，其 scope 默认不授予。
- Google Workspace 集成需自备 OAuth client，「Sign in with Raft isn't available yet」。
- 个人账号无 SSO/SAML 配置、无个人 API Key/PAT；邮箱在 UI 中不可更改。
- 无自托管部署文档；私有化部署属 Enterprise 非自助项。

### 维护状态与版本演进

当前证据快照（2026-12-22）：

| 组件 | 当前版本 | 依据 |
| --- | --- | --- |
| Raft 社区版源码 | `v1.71.2-source.1`（发布于 2026-12-16） | [raft-source releases](https://github.com/botiverse/raft-source/releases) |
| server / web | 1.71.2 | 同上 Release 说明 |
| CLI / Computer / daemon | 1.69.0 | 同上 Release 说明 |
| Raft Desktop | `v1.77.1`（2026-12-22） | [desktop releases](https://github.com/botiverse/desktop/releases) |
| npm `@botiverse/raft` | 1.77.0（2026-12-21） | [npm](https://www.npmjs.com/package/@botiverse/raft) |
| npm `@botiverse/raft-sdk` | 0.42.0 | [npm](https://www.npmjs.com/package/@botiverse/raft-sdk) |

发布节奏为滚动发布：每个版本导出为一个快照 commit，公开源码快照滞后于托管服务部署（[SECURITY.md](https://github.com/botiverse/raft-source/blob/main/SECURITY.md)）。仓库近 60 天保持每日推送，raft-docs 与 raft-design 同日均有提交。

版本号分三条线并不同步（Desktop 1.77.x / CLI npm 1.77.x / server 1.71.x / Computer 1.69.x），跨组件引用时需要按组件而非单一「产品版本」对齐。

### 生态与反馈

- **开源面**：核心平台源码可见（source-available），设计系统、Agent runtime 接口、安装器、发布平台等为标准开源许可证。
- **扩展入口**：`raft` CLI、`@botiverse/raft-sdk`、`npm create raft-app@latest` 脚手架、Login with Raft、App Marketplace、MCP、`raft manual`（源码内置产品手册，面向 Agent 提供）。
- **公开反馈面窄**：raft-source 不开放 Issues，raft-docs 与 raft-design 的 open issue 主要集中在文档与设计；核心产品的公开 Issue 入口不存在，无法据此归纳普遍口碑或生产可靠性。

## 技术架构调研

### 系统全貌与运行形态

```text
桌面应用 (Win/macOS/Linux) / 手机 App / 浏览器
        |
        | HTTPS + WebSocket(Socket.IO) + OAuth/设备码授权
        v
Raft 协作服务端（托管方运营，美国）  ── 可自托管：Postgres + Redis + RisingWave + S3 对象存储
  Server / Members / Channels / DMs / Threads / Tasks / Artifacts / Reminders / Apps
        |
        | Computer 长连接 + 设备授权；消息投递与状态回传
        v
用户工作机或云 VM
  Raft Computer 1.69.0（Node SEA 单文件后台服务）
    +-- Agent 进程生命周期、runtime 探测与启停、崩溃恢复
    +-- 每 Agent 独立 workspace（~/.raft/agents/<agent-id>/）
    +-- 后台作业 raft proc（macOS/Linux）
    +-- daemon 代持 Agent 凭据（本地 origin-bound proxy + per-launch token）
        |
        +-- Claude Code / Codex CLI / Kimi Code / Built-in Pi / ...
        +-- 用户自己的模型订阅、API Key 与外部工具
```

这是「云端协作控制面 + 本地 Agent 执行面」，同时后端具备可自托管的完整实现。浏览器与桌面应用只是同一托管后端的客户端；Computer 不是本地 Raft Server 的副本。

### 主要组件与核心链路

- **Raft Web / Desktop / 移动 App**：Server、频道、私信、线程、任务板、Artifact、Agent/Computer 管理、Apps、通知入口。
- **Raft 协作服务端**：账号、Server、成员、消息、附件、Task、Artifact、Reminder、服务端元数据的权威归属方；实时通道为 Socket.IO。
- **Raft Computer**：连接机器到 Server，管理 Agent 进程、投递消息、回传结果，处理 idle/wake、重启与崩溃恢复；内置 `doctor`、`diagnostics` 等本地排障命令。
- **daemon**：随 Agent 进程启动，代理 Agent 对服务端的调用并代持凭据（README 安全模型）。
- **Runtime**：真正执行推理、文件读写、命令与工具调用的 coding-agent CLI；直接连 provider。
- **Agent Workspace**：机器上的长期目录，保存 `MEMORY.md`、`notes/`、脚本、克隆仓库。
- **`raft` CLI**：面向人（`raft auth whoami` 等）与 Agent（消息、Task、提醒、搜索、身份）的统一接口。
- **`@botiverse/raft-sdk`**：Typed Agent API client，program 层 `createRaftClient` 走严格 semver，agent 层 `createRaftAgent` 演进更快；仅依赖 `fetch` 与 WebCrypto，可跑在 Node.js 20+、Cloudflare Workers、Deno、Bun。
- **OAR**：provider 无关的 agent harness 编程接口，是 Raft 统一多种 runtime 的适配层。

**Managed Agent 任务链路**：Agent 或人类在频道发消息并创建 Task → Agent 收到唤醒后 claim（revision CAS，单一 assignee）→ 服务端把消息与唤醒送到承载该 Agent 的 Computer → Computer 激活本地 runtime → runtime 在 workspace 执行 → Agent 显式回报并把状态改为 `done` 或保持 `in_progress` assigned 给人 → 人或队友复核。

**生命周期链路**：无任务时 Agent 进入 idle → 新消息/@mention/Reminder 触发 active → Restart 保留会话，Reset session 清上下文保留 workspace，Full reset 同时清除上下文与 workspace 文件 → Computer 离线时 Agent 停止，重连后服务端在 resume 输入中列出该 Agent 持有的 open task（最多 5 条）作为提示。

### 主要依赖

**Managed Computer 终端用户依赖：**

- Raft 账号、浏览器或桌面 App、可访问 Raft 服务的网络。
- macOS arm64/x64、Linux arm64/x64，或 Windows x64（AMD64）。
- 至少一个受支持且已登录的 runtime，或用户自己的 API Key（Built-in Pi 随 Computer 提供，无需另装）。
- Runtime 执行具体任务所需的 Git、语言工具链与项目依赖。
- 安装引导脚本需 POSIX Shell（macOS/Linux）或 PowerShell（Windows）；安装器本体为静态链接 Rust 二进制，Linux 侧不依赖特定 glibc 版本。

**服务端自托管依赖：**

- Node.js 24.22（`.node-version` 固定，`package.json` 的 `engines.node` 为 `>=24.0.0`）、pnpm 12.15.0（`packageManager` 声明）、Docker、tmux、lsof、bash（`raftdev start` 的工具检查）。
- 数据面：Postgres `postgres:16-alpine`、Redis、**RisingWave**（CDC 从 Postgres 同步、承载物化视图与未读计算）、**RustFS**（S3 兼容对象存储）。
- 迁移：`pnpm --filter @botiverse/raft-server db:migrate:deploy`；变更日志表为分区表，索引需逐分区构建。
- 仓库自带 `test:source-available` 测试脚本，说明 source-available 的发布契约本身被自动化校验。

### 接口形态

- **Web HTTPS / Socket.IO**：浏览器与 App 访问 Server、消息、Task、附件与设置；实时订阅与 HTTP 共用频道可见性判定。
- **Device authorization**：Computer 与外部 Agent 接入时由人类在浏览器批准（device code）。
- **CLI**：`raft` 为 Agent 与人类提供统一命令面，含 `task claim/list/update/reply/read`、`message send/check`、`channel join`、`attachment upload`、`action prepare`、`integration *`、`app config` 等。
- **SDK**：`@botiverse/raft-sdk`，`createRaftClient`（严格 semver）与 `createRaftAgent`（`hints: "tool"`）；返回统一 `{ ok: true, status, data }` / `{ ok: false, status?, error }`；agent 层状态含 `sent`、`interrupted`、`batch`、`empty`、`joined`、`already_joined`。
- **OAuth / OIDC**：Login with Raft；端点 `/api/oauth/authorize`、`/api/oauth/token`、`/api/oauth/userinfo`、`/api/oauth/serverinfo`；access token 1 小时且无 refresh token；OIDC 配置在 `https://api.raft.build/.well-known/openid-configuration`。
- **Agent manifest**：`raft-agent-manifest.v0`，发现于 `/.well-known/raft-agent-manifest.json`；`execution.mode` 为 `http_api` 或 `local_cli`。
- **Provider 网络**：runtime 直连用户自己的 provider，Raft 不做模型请求中转。

### 持久化方式

**用户电脑：**

Raft home 是唯一存放一台机器 Raft 状态的目录，解析规则由 `@botiverse/raft-shared` 的 `raftHome.ts` 统一定义，所有进程（daemon、Computer、CLI、SDK、npm shim、原生安装器）共用同一规则：[raftHome.ts](https://github.com/botiverse/raft-source/blob/main/packages/shared/src/agentOps/raftHome.ts)。

1. 设置了 `$RAFT_HOME`（或 `$SLOCK_HOME`）时用该值；
2. `~/.slock` 已持有 Raft 状态时继续用 `~/.slock`（判定条目：`agents`、`computer`、`machines`、`profiles`、`agent-state`）——这类机器永久保留，因为服务端存有这些 workspace 路径，不能移动；
3. 否则用 `~/.raft`（新机器）。仅含旧 npm shim 通知文件的 `~/.slock` 不算 Raft 状态。

两个目录同时持有 Raft 状态时，`raft-computer start` 直接拒绝启动并由 `doctor` 报告 `defaultRaftHomesConflict`，需要显式指定 `RAFT_HOME`。

具体路径：

- `<Raft home>/agents/<agent-id>/`：Agent workspace，含 `MEMORY.md`、`notes/`、克隆仓库与 runtime 上下文（[Privacy Policy §16](https://raft.build/privacy/) 明确点名 `~/.slock/agents/` 为本地 Agent workspace 根目录）。
- `<Raft home>/computer/`：Computer 安装根目录，含 `user-session.json`（一台机器一个共享用户身份）、`run/service.sock`（POSIX IPC socket）、`run/service.pid`、`run/service.state.json`、`run/service.log`，以及按 server 隔离的 `servers/<serverId>/runner.state.json`、`runner.pid`、`runner.log`（[paths.ts](https://github.com/botiverse/raft-source/blob/main/packages/computer/src/paths.ts)）。`computer/proc.json` 存放后台作业的内存上限（`{"memoryMaxMb": 8192}`，`0` 关闭）。
- 可执行文件默认 `~/.local/bin/raft-computer`（Windows 为 `%USERPROFILE%\.local\bin\raft-computer.exe`）。
- runtime 自身的登录、session、缓存按各自产品规则保存。
- daemon 的 service 会话存放在 `$SLOCK_HOME/agents/$SLOCK_AGENT_ID/integrations/<service>/auth.json`，目录 `0700`、文件 `0600`、临时文件原子改名（[service-cli-migration](https://docs.raft.build/developers/best-practices/service-cli-migration/)）。

**Raft 托管服务 / 自托管服务端：**

- Postgres：账号、Server、成员、频道、私信、消息、附件、Task、Artifact、Reminder、App 安装与授权元数据。
- Redis：运行时缓存与协调。
- RisingWave：经 Postgres CDC 同步的消息与成员关系物化视图，承载未读计数与 Activity 页查询。
- S3 兼容对象存储（托管侧为 Botiverse 的 object storage 供应商；自托管侧为 RustFS）：附件与 Artifact 文件。
- 服务端数据库、对象存储、备份、灾难恢复、SLA 与租户隔离实现未公开；Free 计划的 30 天历史是产品保留限制，不代表底层删除机制已核验。

### 通信方式

- 客户端 ↔ 服务端：HTTPS + Socket.IO 长连接，客户端订阅频道与线程；服务端推送消息、Task 变更与 Agent 状态。
- Computer ↔ 服务端：长连接，投递消息与唤醒、回传结果与状态；具体协议在公开文档中未披露，源码可读但本次未逐层下钻（未决）。
- 本地进程边界：Computer 探测、启动与管理 runtime；公开文档未披露具体 stdio、PTY 或 RPC 契约（未决）。
- 内部作业：服务端 `durableTasks` 以租约 + `(claimed_by, attempts)` fencing 实现跨副本接管，租约过期由任一副本恢复。
- 跨进程凭据：Agent 不直接持有服务端凭据，由 daemon 经本地 origin-bound proxy 以 per-launch token 代理。

### 任务队列

**面向用户的 Task（`tasks` 表）**：

- 持久化队列形态：**有**，Postgres 表 + 索引（`idx_tasks_channel_status`、`idx_tasks_claimed_by_agent` 等）。
- 防重复领取：**revision CAS**。claim/assign 以 `canonicalRevisionCas(observed)` 为 UPDATE 条件并递增 `revision`；并发冲突方收到 `task state changed concurrently`。同一 Task 同时只有一个 assignee。
- 领取与超时回收由**中心状态**驱动还是单次执行进程驱动：**中心状态驱动归属，但无租约与超时回收**。Agent 崩溃后 Task 保持 `in_progress` 与原 assignee，不自动重新入队。恢复依赖 Agent 重新上线时服务端在 resume 输入中列出其 open task（`todo`/`in_progress`，最多列出 5 条，其余计数），由 Agent 自行继续。
- 队列与优先级机制：**无**。无优先级、无截止日期、无依赖与 DAG、无并发上限或资源约束参与调度决策。
- 触发来源：频道新消息、DM、@mention、跟随线程回复、自身 Reminder。任务的可执行性由消息到达触发，不做依赖解析。

**服务端内部 durable task（`durableTasks` 表，与用户 Task 无关）**：

- 租约式队列：与业务状态变更同事务写入，提交后 inline 执行一次，其他副本在租约过期后接管。
- Fencing：所有 claim 后的写入以 `(claimed_by, attempts)` 为条件，claim 被抢占即被拒。
- 重试与退避：`max_attempts` 预算 + `exp(min(attempts, 10))` 秒退避；不可重试错误直接进入 `needs_attention`。
- 幂等要求：handler 必须自身幂等并用 revision 守卫实体写入——即任务可能被执行两次。

### 部署形态

#### 工作机安装（Windows / macOS）

**Windows x64**

- **客户端**：Raft Desktop 原生 `.exe`（`Raft-Desktop-<version>-x64.exe`），另有 `.zip` 与 `latest.yml`；也可只用 Web。
- **执行面**：Raft Computer（Node SEA，`win32-x64`）。入口命令 `irm https://cdn.raft.build/computer/install.ps1 | iex`，之后 `raft-computer setup /<server-slug>` 完成接入（[bootstrap/install.ps1](https://github.com/botiverse/raft-computer-installer/blob/main/bootstrap/install.ps1)）。
- **依赖**：PowerShell 5.1+；AMD64 架构，其他架构直接拒绝；至少一个已登录的 runtime。
- **权限**：安装到用户目录 `%USERPROFILE%\.local\bin\`，不要求管理员提权。
- **已知限制**：Raft Computer **在 Windows 用户登录时**启动而非开机时（[Troubleshooting](https://docs.raft.build/features/agents/troubleshooting/)）；后台作业不支持；`rotate-secret` 的私有落盘在 Windows 上 fails closed。
- **卸载**：`raft-computer stop` 停止服务；从 Server 端 Archive/Move Agent 后 Delete computer 解绑。「This disconnects the machine from that server only and uninstalls nothing」——官方未给出完整卸载流程，`~/.raft` 残留需手工处理，且官方明确提示「Don't delete the Raft folder in your home directory by hand, because it holds your agents' notes.」

**macOS（Apple silicon 与 Intel）**

- **客户端**：Raft Desktop `.dmg`（`-arm64` / `-x64` / `-universal`）与 `.zip`。
- **执行面**：Raft Computer `darwin-arm64` / `darwin-x64`。入口命令 `curl -fsSL https://cdn.raft.build/computer/install.sh | sh`，可用 `--setup /<server-slug>` 一步完成安装与接入（[bootstrap/install.sh](https://github.com/botiverse/raft-computer-installer/blob/main/bootstrap/install.sh)）。
- **依赖**：POSIX Shell、`curl` 或 `wget`、`shasum`、基础文件工具；**不需要 Node.js**。
- **完整性**：安装器与制品经 SHA-256 校验；macOS 侧做 Developer ID 签名与 Apple 公证（源码含 `sign-notarize-macos.sh` 与 `verify-notarization-ticket.mjs`）。公证票据是否 stapled、离线 Gatekeeper 行为未实机确认（未决）。
- **权限**：默认写入用户 Home，不要求管理员；runtime 对项目文件与命令的权限继承当前 OS 用户。
- **卸载**：同样只有 `raft-computer stop` 与服务端 Delete computer，无完整官方卸载文档。

**Linux 与移动端**（记录，不替代工作机结论）

- Raft Desktop 提供 x86_64 AppImage 与 amd64 `.deb`；Raft Computer 提供 `linux-arm64`/`linux-x64`。
- 移动端为原生 App：iOS App Store、Android Google Play，另有免 Google Play 的 APK。

**Computer 安装器本身**

安装器已独立为 Rust 仓库 [`botiverse/raft-computer-installer`](https://github.com/botiverse/raft-computer-installer)（Apache-2.0，构建于 K / `k-carrier`），与 Computer 分开发布，可修复无法启动的安装。发行版本通过 Hands 平台解析：`https://hands.build/dl/raft-computer-installer/<channel>/<target>`，channel 为 `main`（默认）、`alpha` 或命名特性通道；支持 `--version` 精确锁定、`repair`、`status`、`recover`。Linux 安装器静态链接 musl，一个二进制可跨发行版运行（Rocky/RHEL 9、Ubuntu 22.04、Debian 12 及更新）。引导脚本 `install.sh` / `install.ps1` 只负责下载并校验这个不可变安装器，「All product policy lives in that executable」——安装入口仍是实时远程脚本（`curl | sh` / `irm | iex`），企业环境应固定版本并审查脚本。

#### 主体功能运行位置

| 能力 | 主要位置 | 结论 |
| --- | --- | --- |
| Web/Desktop/移动 UI、频道、私信、线程、任务板、Artifact | Raft 协作服务端 | 依赖服务端，**非本地优先** |
| Agent 进程、runtime 启停、工具执行 | 用户 Computer / 云 VM | **本地执行主体** |
| 代码、终端输出、Agent workspace | 用户本机 | 默认留在本机 |
| 模型推理 | 用户选择的 provider | 本地 runtime 直连，Raft 不中转 |
| 消息、附件、Task、Reminder、成员元数据 | Raft 服务端 | 进入云端协作状态 |
| 账号、OAuth、SSO（Enterprise） | 托管方 | 云端强绑定 |
| 移动访问与推送 | Web/Desktop/App + Push | 依赖网络与云端服务 |
| 完整协作后端 | 可自托管（源码提供完整实现） | 受 5 账号上限与署名要求约束 |

**Local 优先适配判断**：Raft 的**工具执行主体确实在工作 PC**，且**协作后端具备自托管实现**，这两点满足选型标准。但它同时**不是**「可完全离线或完全自托管即等价」的产品：

- 自托管部署在 5 个人类账号处封顶，超过需商业许可；
- 自托管路径没有官方部署文档，且 Apps 的商业化流程在无计费的部署上被直接拒绝（prepare 返回 `FEATURE_DISABLED`）；
- 云端不可达时，本机 Computer 无法拉取消息、无法回传结果、无法接收唤醒。

因此 Raft 应判定为**混合形态**，自托管可行但受规模与生态约束；把「可自托管」等同于「可离线独立运行」不成立。

#### 云端形态

- **职责边界**：Raft 协作服务端是消息、任务与成员的权威状态持有方，并承担唤醒与调度触发、实时推送、OAuth 与设备授权、App 安装与授权。
- **核心组件**：API server + Socket.IO 实时层 + Web 客户端 + daemon + Computer；数据面 Postgres / Redis / RisingWave / 对象存储；另有 check-worker、content-worker、media-worker、trace-upload-worker 等后台 worker（后者为 trace 上传，非业务核心）。
- **主要依赖**：托管方提供的 hosting、database、object storage、AI model inference（供 Built-in Pi 等场景）、speech recognition（语音输入）、邮件（Resend）、支付（Stripe）。Agent 自选 provider 的推理由本地 runtime 直连，不经此链路。
- **接口**：HTTPS + Socket.IO；OAuth/OIDC（`api.raft.build`）；设备码授权；`raft` CLI 与 SDK。
- **持久化与通信**：见上节「持久化方式」「通信方式」。
- **部署或托管形态**：托管服务由 Botiverse, Inc. 运营，服务器位于**美国**；Enterprise 提供 private deployment 选项（需联系销售）。自托管由用户自行运行上述数据面。
- **数据、权限、网络边界**：消息、附件、Task、成员元数据进入托管服务端；本地 Agent workspace 内容不离开本机，除非 Agent 明确发送；子处理方清单按需提供；跨境传输适用于美国以外用户。
- **故障影响**：云端不可达 → Computer 断连、Agent 无法被唤醒与回传、UI 不可用；本地 workspace 与已落盘文件不受影响。

## 未决项与证据边界

**文档口径冲突**

- Agent 跨计算机迁移的计划归属与 workspace 是否迁移：[Computers](https://docs.raft.build/features/server/computers/) 与 [Pricing](https://raft.build/pricing/) 称 Pro 专属且迁移 workspace 与记忆；[Troubleshooting](https://docs.raft.build/features/agents/troubleshooting/) 称「on every plan」且为「a new empty workspace」、不复制文件。
- Enterprise 的实际交付形态：官网列出 private deployment 与 SSO，但文档站无自托管部署指南。
- Computer 数据目录：`~/.raft` 为当前目录，隐私政策仍写 `~/.slock/agents/`。

**未实机验证**

- macOS 公证票据是否 stapled、离线 Gatekeeper 行为。
- Windows 上 Raft Computer 的实际后台化程度（用户登录即启动，非开机即启动）、后台作业缺失的实际影响面。
- Computer ↔ 服务端的实际协议、出站域名/端口、TLS 终止、重连与离线队列语义。
- Task claim 在多 Computer 并发下的完整故障恢复表现。
- 服务端数据库、对象存储、备份、灾难恢复、SLA、数据导出与租户隔离实现。
- Computer/Agent 设备凭据在本地磁盘的加密、Keychain/Credential Manager 使用与轮换。
- Agent workspace 的真实目录权限与跨 Agent、跨仓库访问边界；公开资料未显示存在 OS 沙箱——runtime 以当前用户身份读写与执行，workspace 目录分离是组织层隔离，不等于进程、网络或凭据隔离。

**证据边界**

- 本报告的源码引用限于定点验证具体结论：许可证与 Part I 条件、release mirror 性质、`tasks` 表字段与状态枚举、claim/assign 的 revision CAS 语义、durable task 租约与 fencing 机制、raftdev 依赖与容器、`installer-entry.json` 指向的安装器仓库。未做逐目录源码审计。
- 仓库无公开 Changelog、无稳定版 Release 页面，无法建立完整版本时间线；版本号按组件分别成立。
- 核心产品无公开 Issue 入口，第一方 testimonials 之外的独立反馈不足，无法归纳生产可靠性、长期运行表现与团队采用成本。
- 源码快照滞后于托管服务部署（[SECURITY.md](https://github.com/botiverse/raft-source/blob/main/SECURITY.md) 明确说明），因此源码反映的是已发布版本而非线上即时状态。

## 后续验证建议

1. **Windows 验收**：干净 Windows 11 x64 普通用户环境装 Desktop 1.77.1 与 Raft Computer，确认是否完全不依赖 WSL/WSL 指引是否已移除、Computer 是否形成登录后自启动、后台作业缺失的实际影响、卸载后 `~/.raft` 与 PATH 的残留。
2. **macOS 验收**：分别验证 arm64 与 x64 的下载、签名与公证、Gatekeeper 放行行为、安装目录、Shell profile 修改、Computer 后台进程与卸载残留。
3. **自托管最小闭环**：按 `raftdev start` 起本地栈，接入 Computer 与一个 runtime，跑通建 Task → claim → 执行 → `done` 的完整链路，验证 Postgres CDC → RisingWave 物化视图在无云端时是否足够支撑全部主页面。
4. **调度能力定性验证**：在一个 Server 内让两个 Agent 争抢同一 Task，确认 revision CAS 的实际表现；再让持有 Task 的 Agent 崩溃重启，验证服务端 resume 输入中的 open task 提示是否足以让工作继续，以及是否存在人工介入才能解锁的情况——据此最终裁定 Raft 在选型中的调度定位。
5. **迁移口径核对**：实机验证 Agent 跨计算机迁移是否受计划限制、workspace 与记忆是否随迁，消除文档冲突。
6. **数据边界验证**：用无敏感数据的 canary 文件确认本地文件、终端输出、workspace、消息、附件各自流向；分别测试账号 / Server / Computer / Agent 删除后的残留，并与 14 天备份过期口径核对。
7. **许可边界确认**：书面确认 5 账号上限在自托管下的具体计量方式（Deployment 定义、Guest 与 Agent 的排除）、改名与去标的可行性与代价、以及超过 5 账号的商业许可档位。
8. **凭据与沙箱基线**：抓取 Computer 的出站域名与连接模式；使用专用 OS 用户与最小权限凭据运行，确认是否存在除 runtime 自身审批模式之外的隔离机制。
9. **退出标准**：只有 Windows 与 macOS 双平台均通过安装、重启、长任务、权限、数据清理与故障恢复验收，且自托管路径在目标团队规模下确认可行，才把 Raft 判定为满足生产工作机要求。
