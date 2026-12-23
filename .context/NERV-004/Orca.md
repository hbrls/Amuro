# Orca 当前产品与技术能力

> 调研日期：2026-12-09
> 状态口径：仅记录目前提供的功能与当前边界，不保留历史版本变更。
> 主要依据：Orca 官方文档、下载页、隐私政策、官方 Changelog 与 GitHub Releases。官方页面可能随产品持续更新。

## 当前结论

Orca 是一款开源桌面开发环境，用于在一个 IDE 中运行和管理多个 AI 编码 Agent。它以 Git worktree 隔离任务，提供 Agent 聊天、终端、代码编辑、浏览器、Git 与 PR 工作流，并可连接 Slack、GitHub、Linear 等服务。Orca 也提供可配置身份、记忆、连接器和自动化的 Bots。

默认情况下，Orca 桌面应用和 Agent 在用户自己的电脑上运行，用户使用自己安装并登录的 Agent 和模型账户。Orca 同时提供远端运行方式：SSH 主机、自托管 Remote Orca Server，以及按 workspace 配置的 Cloud VM/沙箱等运行目标。因此“主体功能都在本地、没有云端服务”已不准确：本地仍是默认运行方式，但账户、设备配对、移动/远程连接、Bots 的外部连接器等在线功能会使用 Orca 运营的服务或 relay；选择托管 sandbox 时，workspace、文件、凭据和 Agent 活动也会进入相应托管环境。

截至 2026-12-09，GitHub Releases 页面显示最新发布版为 **v1.4.299**。本文不复述版本演进，只以当前官方文档和当前发布包描述可用能力。

## 当前功能

### 桌面 IDE 与 Agent 工作流

- 一个项目可包含一个或多个仓库；多仓库项目可在同一项目中为各仓库创建 worktree，并集中查看源码控制与 PR/CI 状态。
- 每个任务可运行于独立 Git worktree，配有 Agent 会话、终端和浏览器上下文；支持并行运行不同 Agent、查看和比较 diff，再由用户决定提交、推送或创建 PR。
- 内置 Chat 支持多种 Agent，包含模型/Agent 选择、推理强度设置、排队消息、回复指定消息、聊天分叉与回退等交互；支持图像标注、将会话交给其他 Agent 等操作。具体 Agent 与功能取决于平台、Agent CLI 和 Orca 当前支持情况。
- 提供代码编辑、文件查看、Git diff/提交、PR 与 issue 工作流、终端分屏、浏览器预览与 Design Mode。Design Mode 可把网页元素上下文交给 Agent；Orca CLI 与技能可供 Agent 操作 Orca 工作区。
- 浏览器支持导入 Chromium 扩展、浏览历史与 Cookie（来源浏览器支持范围不同）；Workspace Cleanup 可预览清理规则与候选项。
- 权限模式沿用各 Agent 支持的能力，可选择请求批准、自动接受编辑、代为批准或完全访问等模式；实际选项因 Agent 不同而异。
- Settings → Accounts 显示部分已保存 Agent 账户的使用量；可选择启用 Beta 自动账户切换，在限流时切至合格的已保存账户继续会话。
- Windows 支持 WSL 主机与项目迁移；具体 Agent、账户、聊天与运行功能仍取决于 WSL 发行版和 Agent 的平台支持。

### Bots 与自动化

- Bot 有自己的名称、职责、记忆、聊天、连接器和自动化，可由用户在 Orca 中创建，也可从内置模板开始。
- Bot 使用其所在电脑上的 Agent 和权限运行。工作可来自 Orca 聊天、定时任务，或已配置的 Slack、GitHub、Linear 等连接器；Bot 可把代码工作交给独立 workspace/worktree 中的 worker。
- 自动化支持日程或连接器事件触发；Bot 可要求用户处理审批或决策。用户可设置谁能通过外部连接器请求 Bot 执行工作。
- Bot 不是托管后端任务：所在电脑必须保持唤醒和在线；Slack、GitHub、Linear 请求在电脑离线时最多等待一天。需要持续在线时，可将 Bot 放在用户配对的服务器或其他远端运行环境。
- Bot 自动化和连接器可代表配置者访问其可用服务。应按官方 Bot 安全设置限制请求人、Agent 权限、可访问目录与连接器权限。

### 远端与多端运行

| 运行方式 | 当前用途与边界 |
| --- | --- |
| 本地桌面 | 默认方式。Orca、Agent CLI、工作区和文件在本机运行；需要本地安装 Agent 并登录相应账户。 |
| SSH hosts | 在用户管理的 SSH 主机运行 Agent/worktree，桌面 Orca 提供工作界面。需要配置并可访问目标主机。 |
| Remote Orca Server | 用户在远端机器运行 Orca Server，桌面、浏览器或移动客户端连接到该运行环境。主机由用户管理。 |
| Cloud VM / workspace 环境 | 可按仓库/workspace 的运行配方启动按需环境，包括用户云账户中的云沙箱/VM 或本地 Docker。相关界面在设置中属于实验性能力；用户选择并管理 provider 与账单，Orca 不提供托管 VPS。 |
| 移动客户端 | 与配对主机协作：继续支持的会话、处理待办/通知、查看和评论 diff、搜索或编辑 workspace 文件、管理项目与 Bots。功能取决于移动端版本和配对主机；不等同于完整桌面 IDE。 |

## 系统与数据边界

- **本地工作流**：项目文件、Git 操作和本地 Agent 工作由用户电脑承担；Agent 推理请求会按用户配置发送到相应模型服务商，并受该服务商的账户、条款和数据处理政策约束。
- **Orca 在线服务**：外部连接器（Slack、GitHub、Linear）需要登录 Orca；Bot 本地聊天、日程和 Google 连接器不要求 Orca 登录。配对、会话连接、通知、relay 与启用的连接器会处理所需的连接和消息数据。隐私政策说明，依据功能和连接方式，移动或远程连接数据可能经过 Orca 运营的 relay；不能再概括为“没有云服务/没有云中继”。
- **遥测**：产品使用遥测是可选项，可在 Settings → Privacy 关闭，也支持 `DO_NOT_TRACK=1` 或 `ORCA_TELEMETRY_DISABLED=1`。遥测与账户、安全、连接、集成等在线功能的数据流相互独立；关闭遥测不等于关闭这些功能所需的数据处理。
- **远端运行环境**：选择 Cloud VM 或其他 sandbox 后，所选基础设施会处理该环境中的 workspace、文件、凭据及 Agent 活动。Cloud VM 由用户配置 provider 账户并承担账单，不是 Orca 托管的 VPS。
- **开源与模型边界**：Orca 是开源产品，但不提供底层模型；Agent/模型由用户选择。代码或 prompt 会按所请求推理需要交给配置的 Agent/模型服务商。Orca 隐私政策称不会用客户代码或 prompt 训练 Orca 自有模型。

## 安装与支持平台

官方提供 Windows、macOS 与 Linux 桌面发行版；具体架构、安装包格式和当前最低系统要求应以 [下载页](https://api.onorca.dev/download) 与对应安装文档为准。使用 Agent、Git、SSH 或云运行目标时，还需满足所选工具/主机自身要求。Orca 的桌面应用与服务端/移动客户端能力不同，不应将某平台上的功能直接外推到其他平台。

## 当前边界

- Orca 是 Agent 工作环境和编排界面，不是模型服务，也不取代 Git。
- 默认本地使用与远端/托管执行是不同运行模式；云 VM 不是 Orca 默认的唯一执行环境。
- Agent 支持、会话恢复、权限选项、账户用量读取和跨平台行为由 Agent 本身及 Orca 当前构建共同决定。
- Cloud VM 相关设置仍标为实验性；其可用性与行为可能变化。
- 不将版本历史、旧版架构推断、历史 Star 数、旧下载包清单或未验证的实现细节作为当前产品能力结论。

## 官方资料

- [What is Orca?](https://api.onorca.dev/docs)
- [Install / Download](https://api.onorca.dev/download)
- [Ways to run Orca](https://api.onorca.dev/docs/ways-to-run)
- [Settings reference](https://api.onorca.dev/docs/settings)
- [Bots quickstart](https://api.onorca.dev/docs/bots)
- [Bot security](https://api.onorca.dev/docs/bots/security)
- [Privacy & Telemetry](https://api.onorca.dev/docs/telemetry)
- [Privacy Policy](https://api.onorca.dev/privacy)
- [Orca Changelog](https://api.onorca.dev/changelog)
- [GitHub Releases](https://github.com/stablyai/orca/releases)
