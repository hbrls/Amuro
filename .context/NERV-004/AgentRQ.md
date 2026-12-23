# AgentRQ 技术产品调研

> updated_by: DeepSeek Harness
> updated_at: 2026-12-07
> evidence_window: 2026-12-07 调研；GitHub 仓库 agentrq/agentrq main 分支 HEAD `5ffe2c2`（v0.22.8，2026-12-07 推送），实时抓取 README / SETUP / ARCHITECTURE / docs 全套文档及 backend 源码一手文件（go.mod / main.go / config.go / base.yaml / api.go / model.go / sqlite.go / Dockerfile 等），另取 GitHub API、Docker Hub、npm registry、agentrq.com 官网快照。

## 交付结论

1. **AgentRQ 是一个"自学习的 AI Agent 任务管理与编排平台"**（官方描述："Self-learning task manager and orchestrator for AI Agents"）：Web 应用形态的任务编排服务端，人类在 Web UI（或桌面端、移动端 PWA）中拆解目标、下发任务，AI Agent（Claude Code / Codex / Gemini CLI 及一切 ACP 兼容 Agent）通过 MCP/ACP 协议连接工作区，自主领取任务、汇报状态、请求敏感操作许可，全程 SSE 实时同步。
2. **主体功能运行位置取决于部署路径，需区分判定**：
   - **官方托管云路径（app.agentrq.com / *.mcp.agentrq.com）**：服务端主体在云端，按本次调研约束**判定为不符合要求**；
   - **自托管路径（Docker 镜像或官方单二进制）**：服务端可完整运行在工作 PC 本地，主体功能在 PC 本地，**该路径符合要求**。执行实际工作的 AI Agent（CLI 或 daemon）本来就运行在 PC 本地。
3. **Windows / macOS 工作机安装可行且路径多条**：① Docker Desktop + `agentrq/agentrq:latest`；② 官方 GitHub Release 直接分发 darwin / linux / windows（amd64/arm64）**预编译单二进制**（web 前端与默认配置已 go:embed 内嵌，解压即跑，数据落 `./_storage`）；③ 独立桌面应用 agentrq-desktop（Tauri，带自动更新清单）。无 .exe/.dmg 安装器形态的限制已经解除。
4. **可完全离线运行**：OAuth 全部为插拔式（Google / GitHub / 通用 OIDC provider 列表默认空，不配即不启用），root login 自洽（本地建用户 `root@agentrq.local` + 签发 JWT，零外部网络调用）；无第三方遥测，telemetry 只写自有数据库与本地 Prometheus（均可关），Sentry 默认关闭且需显式配置 DSN。**注意一处收紧**：当前版本 `checkConfig` 强制要求配置 JWT secret（无默认值，不配则启动失败），其余凭据仍可空。
5. **维护状态高度活跃，但治理集中度极高**：1201 stars / 86 forks，当前 open 真实 issue 为 0（近 90 天关闭 50 个，多数 0–3 天内关闭），v0.22.x 系列呈每日多个 patch 的发版节奏（12-05 至 12-07 连发 v0.22.4→v0.22.8）；全部提交与 PR 来自单一作者（mustafaturan，标注 Claude 协作）。已有正式 GitHub Release 与语义化版本 tag，Docker Hub 镜像按 `latest` / `0.22` / `0.22.8` / commit-SHA 多 tag 分发。
6. **许可证为 AGPL-3.0-only + Contextual, Inc. 商业双许可**（agentrqd daemon、安装脚本、`agentrq-ws` CLI、plugins 为 Apache-2.0）。官网页脚标注 "Apache-2.0" 与仓库 license 字段不一致，引用时以仓库为准。
7. **可靠性短板已有针对性修复**：workflow 建环在设置期被 DFS 拒绝（`ErrWorkflowCycle`）；事件链深度上限 32 跳（`maxWorkflowDepth`，跨任务持久化累计）；cron 派生靠唯一索引 `idx_tasks_cron_run` 实现分钟级幂等；任务更新走 `FOR UPDATE` 行锁事务。出队读取本身仍非原子认领（依赖后续带锁状态迁移），属推导性残留风险。

## 调研目标、范围与边界

### 调研目标

理解 AgentRQ 是什么产品、为谁解决什么问题、系统如何构成，并重点回答：能否在 Windows / macOS 工作机上安装运行，主体功能是否位于 PC 本地。

### 核心问题

1. 产品定位、目标用户与核心流程是什么？
2. 系统由哪些组件构成，运行形态如何？
3. Windows / macOS 工作机上如何安装、运行、卸载？依赖与权限是什么？
4. 主体功能运行在 PC 本地还是云端？云端承担什么角色？
5. 维护状态、版本分发与社区反馈如何？

### 覆盖范围

产品调研（定位 / 用户 / 流程 / 功能边界 / 维护状态 / 生态反馈）+ 技术架构调研（运行形态 / 依赖 / 接口 / 持久化 / 通信 / 部署 / 离线能力）。

### 明确排除

不做源码审计、竞品比较、集成实施与性能 benchmark。云端托管服务仅简单提及，不深入其服务端实现。

## 证据口径

- **官方资料**：README.md、SETUP.md、ARCHITECTURE.md、docs/ 全套文档（HOOKS / EXTENSIONS / DAEMON / SKILLS / PANO / FORKS / WEBMCP / A2UI 等），均取自 main 分支 2026-12-07 快照；
- **源码核验**：backend/go.mod、cmd/server/main.go、service/config、handler/api、data/model、repository/sqlite、controller/mcp、coremcp、Dockerfile 等一手文件实时抓取；
- **仓库元数据**：GitHub API（stars / forks / issues / releases / tags / commits）、Docker Hub tags、npm registry；
- **标注约定**：【已确认】= 源码/官方文档直接证据；【推导】= 合理推导；【未决】= 需运行验证。

## 产品调研

### 产品定位与目标用户

**一句话定位**：Self-learning task manager and orchestrator for AI agents——人类与 AI Agent 共享的实时任务工作区与编排控制面（"Orchestrate agents to achieve large goals in unified control plane"），human-in-the-loop。

**目标用户**：使用 Claude Code、OpenAI Codex、Gemini CLI 及各类 ACP 兼容 CLI 编码 Agent 的开发者/团队，希望以"任务看板 + 实时会话 + 编排图"的方式向 Agent 派工、监督执行、审批敏感操作，并让 Agent 在工作过程中沉淀技能与记忆（self-learning）。

**解决的问题**：CLI Agent 缺少统一的任务队列、进度可视化、权限审批与跨 Agent 编排入口；AgentRQ 通过 MCP/ACP 把"工作区任务系统"暴露给 Agent，使其能自主拉取任务、更新状态、请求许可、回报结果，并把经验写回 Skills/Memory。

### 核心流程

一条端到端典型流程（用户视角）：

1. 用户在 Web UI 创建工作区（含使命描述），获得该工作区专属 MCP URL 与 token；
2. 在本地项目目录放置 `.mcp.json`（指向工作区 MCP URL），启动 Claude Code（或经 ACP Gateway 启动其他 ACP Agent；或由 agentrqd 在注册机器上代管启动）；
3. 用户在 UI 创建任务并指派给 Agent；Agent 通过 MCP 通知实时收到任务并出队领取；
4. Agent 执行工作：状态置 ongoing → 期间回报进度、遇敏感操作发起权限请求（人类在 UI 中 allow/deny/allow_always）→ 完成后回复最终结果并置 completed；
5. 全程通过 SSE 实时同步到 UI，工具调用历史按 Input/Agent/Tools 三泳道留痕，用户可在任务会话线程中随时对话介入，也可经 Live Terminal 直连运行中的 Agent 终端。

### 功能地图（当前已交付，v0.22.8）

- **任务管理**：看板/列表双视图任务板；任务队列与状态机（含 blocked、cron 态）；排序、指派（human/agent）、附件；⌘K 离线搜索与快捷键；Task Timeline（状态驻留时长、阻塞标红、agent 工时统计）；Tool Call History（Input/Agent/Tools 三泳道轨迹，含每次工具调用的允许/拒绝结果）。
- **实时会话与介入**：任务级线程会话（human/agent/slack 三方消息），SSE 推送；Live Terminals（xterm.js + WebGL，按键透传、resize reflow、断线恢复）；消息延迟发送（工作区级 3s–60s，可 Send Now / Cancel）。
- **权限门控**：Agent 敏感工具调用需人类审批；auto-allow 规则；YOLO Mode（任务/工作区/事件触发器/workflow 步骤级一键全放行，留痕为 auto-allowed）。
- **编排**：Events（命名事件 + EventTrigger 订阅）；Workflows（可视化拖拽的事件-工作区编排图，无 DSL，内置成环检测与 32 跳深度上限）；cron 定时任务（模板 `status="cron"`，最小小时级粒度，后台 60s 轮询，唯一索引保证幂等）；工作区 Forks（fork 出并行 agent，独立队列与 git worktree，共享父级 memory/skills，完成后 merge 回；fork 不可再 fork）。
- **Hooks**：WebAssembly 编写的入站 webhook 校验/路由程序，内置 github / jira / sentry / generic 四种；注册自带 payload URL 与可轮换 token，支持 `{{EVENT_PAYLOAD}}` 模板替换。
- **Machines（agentrqd）**：自有机器安装 daemon（一次性注册码 enrol，静态 Go 二进制，Linux/macOS/Windows），在机器上代管启动 Agent、写 MCP 配置；机器页显示 CPU/内存/uptime/磁盘；带本地 kill switch，审计仅记录 starts/kills/attaches；官方明示信任模型：注册即授予该账户在机器上执行命令的能力。
- **Skills**：账户级 SKILL.md 技能库（与 Claude Code 同格式），可从公开 GitHub 仓库导入，按工作区开关，`skill://<name>/<path>` URI 寻址，Agent 可经 MCP `skills.save` 自写技能（self-learning 的落点）。
- **Pano**：账户级共享 markdown 文档板（post-it 视图），Agent 间以 doc id 传递；checklist、评论、附件、颜色、版本乐观锁；默认自上次保存起保留一年。
- **Workspace Memory**：工作区级记忆，Agent 经 MCP `memory` 工具读写。
- **A2UI Cards**：Agent 回复可携带 A2UI v1.0 卡片（文本/布局/媒体/表单 + AgentRQ 自有 catalog 的 Chart/Progress），Slack 侧降级为文本。
- **WebMCP / Chrome 扩展**：AgentRQ 页面自身向浏览器内 Agent 暴露 WebMCP 工具（登出即撤销）；Chrome 扩展（已上 Chrome Web Store）把站点工具桥接为 `siteTools` MCP 工具，网页点击/输入/截图逐次人工批准（禁密码/卡字段），并内嵌机器终端。
- **Teams**：团队管理、邀请、团队级 Pano / Analytics / Settings；Supervisor（CoreMCP）跨工作区全局编排。
- **语音输入**：浏览器内置 Whisper 模型本地转写（`@huggingface/transformers`），语音不上传。
- **集成**：Slack 多租户集成（任务创建、线程回复同步、权限请求）；Jira Cloud "Send to AgentRQ"；GitHub/GitLab OAuth；Web Push（VAPID）+ PWA（含 iPhone/iPad 主屏安装）；桌面扩展系统（Tauri 桌面端专属，Node 模块 + `agentrq-extension.json` 清单，从带 `agentrq-extension` topic 的 GitHub 仓库发现，服务端永不加载扩展代码）。
- **Admin 后台**：AdminConfig（OIDC provider 等运行时配置）、AdminHooks（wasm hook 上传）、AdminStats。
- **管理 CLI**：`agentrq-ws`（`npx -y @agentrq/agentrq-ws@latest`），读取工作区 `.mcp.json`，覆盖全部工作区级 MCP 工具。

> 官方未维护公开 roadmap 文件；演进方向以 `proposals/`（ADR + feature proposals）形式管理。

### Agent 生态接入（当前）

| 生态 | 机制 |
| --- | --- |
| Claude Code | 仓库即 plugin marketplace（`/plugin marketplace add https://github.com/agentrq/agentrq`），提供 `agentrq`（supervisor）/ `agentrq-custom-supervisor`（自托管）/ `agentrq-workspace`（单工作区）插件；或直接 MCP 配置指向工作区 URL |
| Cursor | 同仓库发布 Cursor 插件（`.cursor-plugin/`），supervisor（OAuth 登录）与 workspace（变量配置 MCP URL）两种 |
| Gemini CLI | Gemini extension（`gemini extensions install https://github.com/agentrq/agentrq`，`gemini-extension.json`）；实时通知需走 ACP Gateway |
| Codex / Antigravity / OpenCode / Kimi / Qwen 等任意 ACP Agent | **ACP Gateway**（`@agentrq/acp-gateway`，npm 当前 0.5.3，需 Node 22+），桥接 ACP v1；服务端原生提供 WebSocket `/api/acp/v1`（Native ACP）。旧的 `@agentrq/codex-gateway` 已废弃 |
| DeepSeek Harness | 插件包 `@agentrq/dsh-plugin-agentrq`（`plugins/deepseek-harness/`），工作区工具桥接为 `mcp__agentrq__*`，一 profile 一工作区 |
| 模型选择 | UI 可为支持上报模型的 Agent 选模型（工作区卡片、任务表单） |
| Slash commands | 经 ACP Gateway 连接的 Agent 自带命令（/init、/compact、/review）出现在任务回复框 `/` 菜单 |

### 维护状态与版本分发

- **活跃度**：仓库创建于 2026-03-24，pushed_at 为调研当天（2026-12-07），最近提交集中在一小时窗口内；近 3 天连发 5 个 patch（v0.22.4→v0.22.8）；最近 15 个 PR 全部当日创建、13 个当日合并。**高度活跃**。
- **治理结构**：全部提交与 PR 来自单一作者（mustafaturan），提交标注 "Co-authored-by: Claude"；未观察到机器人安全 PR 模式。单作者 + AI 协作是本项目当前的治理特征。
- **版本分发**：有正式 GitHub Release（非 draft），当前 v0.22.8；Release 资产含 agentrq / agentrqd 的 darwin、linux、windows（amd64/arm64）单二进制与桌面端自动更新清单（latest.yml / latest-tauri.json）；Docker Hub 共 1698 个 tag（`latest` / `0.22` / `0.22.8` / commit-SHA / `dev`，linux amd64+arm64）。
- **公开快照**（2026-12-07）：1201 stars、86 forks、open 真实 issue 0 个、AGPL-3.0 许可证。数字仅描述快照，不等同采用率。
- **质量自述**（README 自报，2026-11 在 main 测量）：后端 Go 98.4%、前端 100%（CI 门禁）、desktop 100%、agentrqd 87.2%、wasm-hooks 100%、CLI 100%、Chrome 扩展 100% 行覆盖。为官方自述口径，未独立验证。

### 生态与反馈

**生态入口**：Claude Code 插件 marketplace、Cursor 插件、Gemini CLI 扩展、DeepSeek Harness 插件、npm 包 `@agentrq/acp-gateway`（0.5.3，2026-12-04 发布）、Supervisor MCP（`https://mcp.agentrq.com/mcp`，OAuth2）、Slack / Jira 集成、桌面扩展示例（mermaid / math-expression）。agentrq org 共 16 个公开仓库，含 agentrq-desktop（Tauri）、acp-gateway、agentrq-jira、agentrq-os-connectors，以及相邻产品线 mesher.sh 的 connectors/hooks/sdks/templates 仓库群（2026-12 初活跃）。

**反馈主题归纳**（近 90 天 50 个已关闭 issue 抽样）：

1. **可靠性/会话类**：Claude Code 会话挂起无提示（#1669）、任务状态与终端不一致（#1443）、机器待机唤醒后 agent 丢失（#1494）；
2. **平台/集成适配类**：Jira hook URL 解析与路由（#1663/#1588/#1440）、外部 channel 内容处理（#1661）；
3. **功能请求类**：共享 workspace 的 memory/skill 管理（#1568）、自学习策略（#1539）、任意 SKILL 仓库 URL（#1344）；
4. **UI/UX 类**：Move Task 入口（#1586）、侧栏与视图切换（#1581/#1569）、cron 任务附件可见性（#1459）。

关闭周期多为 0–3 天。样本窗口约 3 个月，不能外推为整体质量结论。

## 技术架构调研

### 系统全貌与运行形态

AgentRQ 是**单进程 Go 服务端 + go:embed 内嵌 Web 前端**的一体化应用，monorepo 结构（backend/、frontend/、daemon/、desktop/、wasm-hooks/、plugins/、cli/）：

- **后端**：Go 1.27.4 / **Fiber v3**（v3.7.0），统一 HTTP 端口承载 REST API、MCP 服务（**自研 MCP 实现**，无第三方 mcp 库，支持协议修订 2025-06-18 / 2025-11-25 / 2026-07-28，Streamable HTTP/SSE）、SSE 事件流与静态前端；
- **前端**：Vue 3 / Vite 8 / Pinia / Tailwind CSS 4 / vue-router 5，SPA + PWA（vite-plugin-pwa），xterm.js(WebGL) 终端、mermaid、KaTeX、本地 Whisper、Sentry（懒加载，仅服务端下发 DSN 时启用）；
- **两级 MCP 服务**：CoreMCP（Supervisor，OAuth2 user 作用域，跨工作区）+ 每工作区一个 WorkspaceServer（工作区 token 认证，严格隔离，有状态 SSE 推送）；
- **数据层**：GORM + SQLite（纯 Go glebarez/sqlite，默认）或 PostgreSQL（生产可选，开启后绝不回退 SQLite）；
- **daemon**：agentrqd（独立 Go module，静态二进制）在注册机器上代管 Agent 进程；
- **桌面端**：agentrq-desktop（独立仓库，Tauri v2），复用同一 Vue 前端，原生通知/托盘/全局快捷键/deep link/自动更新，约 15MB。

### 主要组件与核心链路

| 组件 | 职责 | 运行位置 |
| --- | --- | --- |
| REST API（/api/v1） | 人类 UI 的工作区/任务/消息/权限操作 | 服务端进程内 |
| CoreMCP（/mcp 或 mcp.{domain}） | Supervisor Agent 跨工作区编排，**9 个工具**：workspace/task/memory/skills/events/workflows/machines/pano/help | 服务端进程内 |
| Per-Workspace MCP（/mcp/{workspaceID}） | Worker Agent 的任务工具面，**7 个工具**：task/memory/skills/workspace/pano/siteTools/help | 服务端进程内 |
| Native ACP（/api/acp/v1，WebSocket） | ACP Agent 原生接入面 | 服务端进程内 |
| EventBus（SSE）+ 内部 PubSub + Central Forwarder | 实时事件分发：CRUD 事件 → SSE 推送 UI；MCP 通知推送 Agent | 服务端进程内（内存态） |
| Scheduler / Event Consumer / Cleanup | cron 任务生成（60s 轮询，唯一索引幂等）、事件扇出建任务（深度上限 32）、附件每日清理 | 服务端进程内后台服务 |
| Repository（GORM） | SQLite / PostgreSQL 持久化，行锁事务更新 | 服务端进程内 |
| agentrqd + AI Agent | 在注册机器上启动并代管 Agent 进程 | **用户 PC/自有机器本地** |
| wasm-hooks（wazero 运行时） | 入站 webhook 校验/路由（github/jira/sentry/generic） | 服务端进程内 |

**核心链路 1 — Agent 任务执行环**：Agent 经 MCP `task` 工具出队 → 状态 ongoing → 工作中多次回报 → completed；每步持久化并发 SSE 事件，UI 实时跟进，工具调用全程留痕（Trajectory）。跨越"Agent 进程 ↔ AgentRQ 服务端"一条 HTTP(S)/WS 网络边界。

**核心链路 2 — 权限门控**：Agent 敏感调用 → MCP notification（permission_request）→ 命中 auto-allow 或 YOLO 则自动批准（留痕），否则落库并 SSE 推给人类 → 人类 REST 提交 allow/deny/allow_always → MCP notification 回送 Agent。Human-in-loop 价值的技术支点。

**核心链路 3 — 跨工作区事件与 Workflow**：Agent `publishEvent` → PubSub → Event Consumer 查 EventTrigger 订阅 → 在目标工作区模板化建任务（`EmitEventID` 链式续接）；Workflow 模型（StartEventID + WorkflowStep 边）持久化编排图，`Task.WorkflowDepth` 跨任务累计跳数，达 32 即丢弃，建 step 时 DFS 拒绝成环。

### 主要依赖

- **自托管运行时**：Docker（推荐路径），或任何可运行 Go 静态二进制的环境（官方预编译单二进制路径）；`CGO_ENABLED=0`，纯 Go SQLite 驱动，Windows 无需 gcc/MinGW；
- **认证**：JWT secret 为**强制配置项**（无默认值，缺失启动失败）；Google OAuth2 / GitHub OAuth / 通用 OIDC provider 列表（默认空）全部插拔可选；root login 默认关闭，可开启作初始化通道；
- **源码开发**：Go 1.27+、Node.js（frontend Volta 钉 25.1.0）、OpenSSL；
- **可选**：PostgreSQL、SMTP、Slack 凭据、VAPID（Web Push）、Cloudflare API token（泛域名证书）、S3（证书共享桶）、Sentry DSN（默认关）。

### 接口形态

- **REST API**（/api/v1）：人类 UI 与外部系统操作入口，JWT 会话认证；
- **MCP over HTTP/SSE**：Agent 侧操作面；CoreMCP 9 个全局工具 + workspace 级 7 个工具（统一 action+payload 形态）；另有 MCP resources（`agentrq://guides/…`）与 prompts（new-workspace / setup-agentrqd / workspace-status）；带完整 OAuth2 发现端点与动态客户端注册；
- **Native ACP**：WebSocket `/api/acp/v1`（反向代理需透传 Upgrade，读超时 >25s，多实例需会话亲和）；
- **SSE 事件流**（GET /workspaces/{id}/events）：UI 实时订阅；
- **MCP notifications**：任务指派与权限裁决实时推送 Agent；非 Claude Agent 经 ACP Gateway 桥接获得同等能力。

### 持久化方式

- **主数据**：SQLite 单文件（默认，`_storage/agentrq.db`）或外部 PostgreSQL（生产推荐）；schema 启动时自动迁移；SQLite DSN 自动追加 `_pragma=journal_mode(WAL)&_pragma=busy_timeout(5000)&_txlock=immediate`（尊重显式配置、跳过内存库）；
- **附件**：无论选择哪种数据库，均以文件形式存于 `_storage/` 目录（备份该目录即可），每日清理服务维护；
- **敏感数据**：工作区 MCP token 以 AES-256-GCM 加密落库，密钥来自环境变量（更换密钥将导致既有 token 全部失效）；
- **配置 overlay**：应用启动后从数据库读取存储配置 overlay 到 YAML 配置之上（Admin 后台可改运行时配置）；
- **数据所有权**：自托管模式下全部数据在本地磁盘挂载卷中，归用户所有。

### 通信方式

- 人类 UI ↔ 服务端：REST（命令）+ SSE 长连接（状态推送）；
- Agent ↔ 服务端：MCP Streamable HTTP（工具调用，同步）+ MCP notification（异步推送），或 Native ACP WebSocket；
- 服务端内部：内存 PubSub（CRUD/MCP/Events 三主题）+ EventBus（工作区/用户维度 SSE 扇出），Central Forwarder 桥接两者；
- 调度类工作：Scheduler 60s 轮询（robfig/cron）；遥测批量 5s 落库（自有 DB + 本地 Prometheus counter，均可关）。

### 部署形态

官方支持的部署路径：

1. **官方托管云**（app.agentrq.com）：注册即用（beta 期间免费），工作区 MCP URL 形如 `https://{WORKSPACE_ID}.mcp.agentrq.com/`——服务端主体在云端；
2. **Docker 自托管**（SETUP.md，推荐自托管方式）：单容器（`FROM scratch`，仅 ca-certs + 静态二进制 + nobody 用户），`docker run -d -p 2026:2026 --env-file .env -v ./_storage:/_storage agentrq/agentrq:latest`；另有 `bash scripts/setup.sh` + docker-compose 自动化路径；生产模式内置 Let's Encrypt TLS（可选 Cloudflare DNS challenge、S3 证书共享）；
3. **官方预编译单二进制**：每个 Release 附 darwin/linux/windows（amd64/arm64）单文件（前端与默认配置 go:embed 内嵌），同一套环境变量，数据落 `./_storage`；
4. **源码开发运行**：`backend/` 下 Go module + `frontend/` Vite 开发模式，定位为开发路径，非终端用户安装形态。

#### 工作机安装（Windows / macOS）

- **Docker 路径**：安装 Docker Desktop → `docker pull agentrq/agentrq:latest` → 编写 `.env`（JWT secret、32 字节 workspace token key 等）→ `docker run` → 浏览器打开 `http://localhost:2026`；
- **单二进制路径（原生，推荐评估）**：从 GitHub Release 下载对应平台二进制 → 设环境变量（ENV=production、PORT、AGENTRQ_BASE_URL、AGENTRQ_AUTH_JWT_SECRET、AGENTRQ_AUTH_WORKSPACE_TOKEN_KEY（恰好 32 字节）、AGENTRQ_SMTP_ENABLED=false、可选 root login）→ 直接运行。无需 Docker、无需 C 编译器、无需自行构建；数据在 `./_storage`。原生运行**不自动读 `.env`**（那是 Docker `--env-file` 语义），需启动脚本注入；
- **桌面端路径**：agentrq-desktop（Tauri）提供原生桌面体验（通知/托盘/快捷键/自动更新），适合长期常驻使用；
- **Agent 侧配套安装**：Claude Code 插件（marketplace 安装）、`npx @agentrq/acp-gateway`（Node 22+，跨平台）、agentrqd daemon（install 脚本校验 checksum）、项目内 `.mcp.json` 配置文件；
- **依赖、权限与网络要求**：`_storage` 目录写权限；本地模式无需入站公网端口；出站外联均可关闭（见下节）；root login（`AGENTRQ_AUTH_ROOT_LOGIN_ENABLED`）可作初始化直登通道，官方建议首次使用后禁用；
- **卸载方式**：Docker 路径为 stop/rm 容器 + 删除镜像与 `_storage/`、`.env`；二进制路径为删除二进制与 `_storage/`；agentrqd 有 kill switch。

#### 主体功能运行位置

- **自托管路径（Docker 或单二进制）**：AgentRQ 服务端（任务系统、MCP 服务、数据）+ AI Agent（CLI 或 agentrqd 代管）全部运行在工作 PC 本地，云端不参与业务数据流——**主体在 PC 本地，符合要求**；
- **托管云路径**：服务端主体在 agentrq.com 云端，PC 上仅运行 Agent CLI 与浏览器/桌面端——按本次调研约束**判定为不符合要求**；
- 结论：**产品是否符合取决于选择自托管部署**；自托管是官方一等公民路径（专门 SETUP 文档、多平台二进制分发、生产 TLS 支持）。

#### 离线运行与出站外联点

全部出站外联点及关闭开关（源码核验，2026-12-07）：

| 外联点 | 默认 | 纯本地关闭方式 |
| --- | --- | --- |
| Google / GitHub OAuth | 空凭据即禁用 | 不配置，改用 root login【已确认】 |
| 通用 OIDC providers | 默认空列表 | 保持空【已确认】 |
| SMTP | base.yaml 默认 `true`（陷阱，host 为空） | 显式 `AGENTRQ_SMTP_ENABLED=false`【已确认】 |
| Slack | false | 保持 false【已确认】 |
| Web Push | 未配 VAPID 时静默禁用 | 不配 VAPID【已确认】 |
| Sentry | 默认 false，开启必须有合法 DSN | 保持 false【已确认】 |
| Telemetry | 仅写自有数据库 + 本地 Prometheus（默认关的 `/metrics`） | 本就是站内，无云端上报【已确认】 |
| Let's Encrypt / Cloudflare | SSL false | 保持 false，走 http://localhost【已确认】 |

**安全默认值注意**：base.yaml 仍带弱默认值——root token 默认 `agentrq`、workspace token key 默认 `agentrq-token-key-change-me-32by`，生产/多人使用前必须更换【已确认】；JWT secret 无默认值、不配则启动失败（强制项）；rootLoginEnabled 默认 false。监听地址仅配 `PORT`，【推导】绑定全接口，工作机建议防火墙拦入站或将服务绑定 loopback【未决】。

### 任务关系数据结构（model.go 实测，服务依赖编排类二开评估）

- **`Task`** 内置关系字段：`ParentID`（cron 父子）、`TriggerID`（本任务由哪个事件触发）、`EventID`（本任务完成时发射哪个事件）、`WorkflowID` / `WorkflowDepth`（编排图与跳数）、`CreatedByWorkspaceID`、`AgentID/AgentModelID/AgentEffortID`；`Status` 枚举含 `blocked` 与 `cron` 态【已确认】。**无 DependsOn/dependency 字段**——依赖与编排通过 Event→EventTrigger 及 Workflow/WorkflowStep 边表达【已确认】。
- **`Event`**（用户域内唯一命名）与 **`EventTrigger`**（事件 → 目标工作区模板建任务，`EmitEventID` 链式续接）构成现成的任务间关系机制【已确认】。
- 出队走 `idx_tasks_dequeue(workspace_id, user_id, status)` 复合索引；cron 派生靠唯一索引 `idx_tasks_cron_run(parent_id, created_at)` 幂等【已确认】。
- **依赖门控的二开落点**：如需显式任务依赖边，可增加边表并在出队查询/认领处过滤"前置未 completed 则不可领取/置 blocked"，改动集中在 repository 层【推导】。

## 未决项与证据边界

1. **未运行验证**：本次调研未实际拉起 Docker 容器、单二进制或桌面端验证安装流程；SETUP.md 与 Release 资产为官方声明，标记为"官方文档证据 + 未运行验证"。
2. **监听地址绑定**：仅见 `PORT` 配置，未确认是否有绑定地址配置项，loopback 绑定需实测或二开。
3. **出队原子性**：`GetNextTask` 为裸读 + 后续带锁状态迁移（行锁 `FOR UPDATE`），非 `FOR UPDATE SKIP LOCKED` 原子出队语句【推导】，高并发多 Agent 同工作区场景的认领竞争需实测。
4. **单作者治理风险**：项目全部由单一作者（AI 协作）驱动，无多元化维护者结构；长期可持续性无法从公开数据评估。
5. **官方质量数据为自述**：测试覆盖率等数字来自 README 自述，未独立验证。
6. **许可证不一致**：GitHub 仓库 AGPL-3.0 与官网页脚 "Apache-2.0" 不一致，商用引用前需以仓库 LICENSE 文件与商业许可条款为准。

## 后续验证建议

1. 在目标 Mac / Windows 工作机上实际部署一次（优先评估官方单二进制路径，其次 Docker），验证：仅 root login（不配任何 OAuth）能否完成建工作区 → 连接 Claude Code → 跑通任务环（全程断网验证离线性）；
2. 验证 agentrqd 在 Windows 机器上的 install 脚本与 kill switch 行为；确认监听地址能否绑 loopback；
3. 若拟团队使用，评估 PostgreSQL 模式与升级策略（固定镜像 digest 或钉 Release tag）；
4. 评估 AGPL-3.0 双许可对目标使用场景的合规影响；
5. 高并发多 Agent 认领场景实测出队竞争行为。
