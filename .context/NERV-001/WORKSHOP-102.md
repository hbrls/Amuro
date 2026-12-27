# Odysseus（odysseus-dev/odysseus）技术产品调研

> updated_by: MCode - MiniMax M3
> updated_at: 2026-12-22（Asia/Shanghai）
> evidence_window: 2026-12-22；odysseus-dev/odysseus dev@a529df63045b273d92e1d3450ad2dcb6955bdec8（2026-12-22）；仓库默认分支 dev，唯一标签 v1.0.4-dev.s1，无 GitHub Release；官方 specs/ 与 website/ 文档快照截至 dev@c74f475（2026-10-15）

## 交付结论

### Odysseus 具备 Stateful 调度器的对象与持久化要件，但它是一个自调度、自执行的单进程调度器，不是可接入外部执行者的中心调度中心

**已确认**：产品持久拥有完整的工作对象与执行账本。`scheduled_tasks` 表持有任务本体（标识、归属、调度表达式、`next_run`、状态、执行模型、端点、输出目标、最大步数、结果投递开关），`task_runs` 表持有每一次执行的独立记录（`queued`/`running`/`success`/`error`/`skipped`/`aborted`、起止时间、结果、错误、token 消耗、工具调用步骤 JSON、实际执行模型），`notification_logs` 持有投递记录。这些对象写入本地数据库后跨进程重启可恢复，不依赖单次会话上下文。[core/database.py:918-964](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/core/database.py#L918-L964)、[core/database.py:1029-1049](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/core/database.py#L1029-L1049)、[core/database.py:1052-1066](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/core/database.py#L1052-L1066)

**已确认**：调度职责确实存在且落在服务端。调度器判断任务何时可执行（`next_run`）、按什么顺序推进（`next_run` 升序扫描 + 单槽位串行）、由谁执行（任务的 `owner` 决定权限与端点）、失败后如何继续（`error` 状态 + 重算 `next_run`），并持久化执行归属与运行结果。

**架构判断**：按本 Index 的判定基准，产品满足 Stateful 调度系统的核心要件（持久工作对象、对象关系、任务状态、执行归属、调度判定），**但形态是「单节点、单进程、单槽位、闭环自执行」的调度器**——它既不暴露可供外部执行者领取的任务队列，也不接受外部调度中心派单；调度与执行是同一个进程内的两段代码。

**证据边界**：「满足 Statefulness 要件」是源码与官方 spec 双重确认的事实；「因而不构成可接入外部执行者的中心调度中心」是架构推导，不是运行验证。

### 任务领取靠进程内内存集合，不是数据库原子租约；多进程部署会重复执行

**已确认**：领取机制是 `TaskScheduler` 实例上的 `self._executing` 集合，由进程内 `threading.RLock` 保护；调度扫描时把到期任务加入该集合即视为"已领取"。数据库侧不存在领取字段——`scheduled_tasks` 没有 `claimed_at`、没有 `lease`、没有 `owner_worker` 列，扫描语句是无条件的 `status == "active" AND next_run <= now`。[src/task_scheduler.py:418-442](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L418-L442)、[src/task_scheduler.py:894-931](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L894-L931)

**已确认**：官方 spec 直接写明这一限制——「the in-process scheduler is gated by `ODYSSEUS_INPROCESS_TASKS`, and multiple enabled app processes can double-run work」。同页记录任务运行状态集合为 `queued/running/success/error/skipped/aborted`，并记录 `ODYSSEUS_INPROCESS_TASKS=0` 的用途是「for deployments where an external worker drives task firing」。[specs/calendar-tasks-notes.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/calendar-tasks-notes.md)、[website/configuration-reference.md:42](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/website/configuration-reference.md#L42)

**已确认**：官方启动方式为单进程 uvicorn（`launcher.py` 的 `uvicorn.run(app, ...)` 未设置 workers），因此默认部署下"多进程重复执行"不会自然发生；它是横向扩展时的显式阻断点。

**改造影响**：要把调度状态交给外部调度中心或做多节点部署，必须把领取语义从内存集合换成数据库条件更新（带状态比对）——**该模式在同仓库内已有现成先例**：邮件定时发送使用 `UPDATE scheduled_emails SET status='sending' WHERE id=? AND status='pending'` 做原子条件领取，丢失领取的轮询者直接跳过该行。[routes/email/email_pollers.py:1690](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/routes/email/email_pollers.py#L1690)、[specs/email-contacts.md:92](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/email-contacts.md#L92)

### 任务之间只有一条线性 chain 关系，没有依赖图、阻塞、并行分支或优先级

**已确认**：任务间唯一的持久关系是 `then_task_id` 自引用外键（`ON DELETE SET NULL`），语义为"A 成功后触发 B"。路由层在创建/更新时校验 chain 必须同 owner，调度执行时再次拒绝跨 owner 或成环的 chain，环检测深度上限 10。[core/database.py:947-959](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/core/database.py#L947-L959)、[src/task_scheduler.py:1315-1331](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L1315-L1331)、[src/task_scheduler.py:2480-2495](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L2480-L2495)

**已确认**：chain 只在**上游成功**时推进（`run.status == "success"`）；上游失败或被跳过时，下游不会解锁也不会被标记阻塞，而是保持 `active` 等待自己的 `next_run`。任务间不存在前置依赖、阻塞关系、DAG、并行分支；调度决策不消费优先级、并发限制或资源约束。

**已确认**：并发是硬编码串行。`self._run_semaphore = asyncio.Semaphore(1)`、`self._concurrency_cap = 1`，源码注释写明「Strict serial execution — exactly one task runs at a time … This is a hard guarantee, not configurable」。[src/task_scheduler.py:430-439](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L430-L439)

### 崩溃恢复语义是"结算为终态"，不是重新排队或续跑

**已确认**：启动时把所有残留的 `running` / `queued` 运行记录改为 `aborted`，错误信息为「Server restarted while task was …」；同时把 `next_run` 已过期的 active 任务的 `next_run` 统一推后 60 秒，避免同一次过期在每个轮询周期重复触发。[src/task_scheduler.py:610-635](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L610-L635)、[src/task_scheduler.py:637-663](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L637-L663)

**架构判断**：这意味着产品**没有"Agent 退出/断线后由原 Agent 恢复、转交其他 Agent 或重新排队"的机制**。恢复语义是"承认失败"。同时**没有租约、没有心跳、没有超时回收**：一次运行从 `queued` 走到终态完全依赖进程存活；进程死掉时该运行的进度与检查点不可恢复。检查点只存在于 Agent 会话内部（`task_runs.steps` 记录工具调用步骤 JSON，但不构成可续跑的检查点）。

**未决**：任务执行中途进程被杀、且任务处于"本应重试"语义的场景下，官方是否有补偿路径（如 `policy.retries` 一类的重试配置）——本次证据中 `ScheduledTask` 模型无重试次数字段，未发现重试配置项，因此记录为"当前证据未发现"。

### 外部接入只有"创建/管理任务"与"Webhook 触发"，没有可供外部执行者领取任务的协议

**已确认**：任务对外接口是 `/api/tasks` 前缀的 REST 资源（列表、创建、更新、删除、暂停、恢复、手动运行、停止、运行历史、元数据、webhook token 轮换、调度表达式解析），鉴权走会话 Cookie 或 Bearer API token。[routes/task/task_routes.py:308](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/routes/task/task_routes.py#L308)、[routes/task/task_routes.py:359-1202](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/routes/task/task_routes.py#L359-L1202)

**已确认**：Webhook 是唯一的无鉴权入站触发面——`POST /api/tasks/{task_id}/webhook/{token}`，token 即凭据，路由校验任务处于 `active` 且 token 匹配，然后调用 `run_task_now`；任务已在运行则返回 409。该路径在应用中间件层是唯一豁免的 task 路径。[routes/task/task_routes.py:1158-1184](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/routes/task/task_routes.py#L1158-L1184)、[specs/calendar-tasks-notes.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/calendar-tasks-notes.md)

**已确认**：CLI 侧提供 22 个直连数据库的运维脚本（`scripts/odysseus-tasks`、`odysseus-notes`、`odysseus-calendar`、`odysseus-mail`、`odysseus-webhook` 等），其中 `odysseus-tasks` 只提供 `list / show / pause / resume / runs`——**没有触发任务的子命令**。因此 `ODYSSEUS_INPROCESS_TASKS=0` 所暗示的"外部 worker 驱动任务触发"在任务侧没有现成实现，只有邮件侧有等价驱动（`scripts/odysseus-mail poll-scheduled`）。[scripts/odysseus-tasks](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/scripts/odysseus-tasks)、[specs/email-contacts.md:92](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/email-contacts.md#L92)

**已确认**：面向外部 Agent 的接入面是 Codex/Claude 插件桥（`routes/codex_routes.py`，约 30 个端点，按 scope 划分为 `chat`、`todos:*`、`documents:*`、`email:*`、`calendar:*`、`memory:*`、`cookbook:read|launch`），它是**作用域化数据读写接口**，不是任务领取协议；API token 只能由管理员签发，Bearer 调用者被收敛为伪用户 `api` 并单独记录真实 owner。[routes/codex_routes.py:1-40](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/routes/codex_routes.py#L1-L40)、[routes/api_token_routes.py:15-32](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/routes/api_token_routes.py#L15-L32)

**选型影响**：目标工具若要跳过官方客户端直接接入调度中心，**不可行**——没有任务领取协议、没有面向非管理员的契约化任务状态查询接口、没有执行归属的外部登记位。适配层要么把外部工作映射成"通过 REST 创建任务 + Webhook/事件触发"，要么在服务端补一层"可领取任务队列"，后者是新增能力而非改造。

### 触发源有三种：时间计划、事件计数、入站 Webhook；其中事件触发的持久化语义最弱

**已确认**：任务的 `trigger_type` 区分 `schedule` 与 `event`；`schedule` 侧支持 `once/daily/weekly/monthly` 四种档位、五段 cron 表达式（`cron_expression`）与时区（`crew_members.timezone` 的 IANA 名），`compute_next_run` 负责推算下一次执行。`event` 侧使用 `trigger_event` + `trigger_count` 计数器 + `trigger_counter` 计数。[core/database.py:929-946](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/core/database.py#L929-L946)、[src/task_scheduler.py:153-274](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L153-L274)

**已确认**：事件总线是进程内的轻量实现——`fire_event` 通过 `loop.call_later(1.0, …)` 把事件处理推到当前事件循环的下一个 tick，命中阈值的任务在交给调度器前先持久化计数与 `next_run`。[src/event_bus.py:35-48](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/event_bus.py#L35-L48)、[specs/calendar-tasks-notes.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/calendar-tasks-notes.md)

**已确认**：事件触发任务在执行后 `next_run` 被置空（不再自动复燃），需要外部再次产生同类事件才会重新武装。

**架构推导**：事件触发依赖进程内事件循环，进程重启期间产生的事件不会累积到持久计数器，因此"事件驱动"在本产品中是**尽力而为的触发**，不是可靠事件流。

### 调度器与 Agent 执行体在同一进程内，运行形态是单体 Web 服务

**已确认**：调度器是 `app.py` 中的模块级单例，随 FastAPI lifespan 启动；调度器触发执行时直接调用同进程的 `stream_agent_loop` → `stream_application_turn` 进入 Agent 运行时，没有独立的 worker 进程、没有消息中间件、没有跨进程 RPC。[app.py:958-963](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/app.py#L958-L963)、[app.py:1547-1552](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/app.py#L1547-L1552)、[src/task_scheduler.py:2174-2240](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L2174-L2240)

**已确认**：产品没有为 Agent 提供独立执行面——不存在"客户端领取任务"的路径，也不存在服务端唤起远端客户端执行的路径。所有执行都在服务端进程内完成，Agent 拥有 shell、文件读写、MCP、浏览器等本地工具权限。

### 主体能力完全运行在工作机本地，不存在任何厂商运营的云端组件

**已确认**：仓库中不存在 Odysseus 运营的控制面、云 API、账号体系、托管推理或云端同步；全部状态落在操作者本机的 `DATA_DIR` 下（默认源码运行是仓库 `data/`，冻结构建是 `~/.odysseus/data`，`ODYSSEUS_DATA_DIR` 可覆盖）。产品自述为「A self-hosted AI workspace」与「Odysseus is a self-hosted AI workspace with privileged local access」。[README.md:6](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/README.md#L6)、[THREAT_MODEL.md:3](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/THREAT_MODEL.md#L3)、[specs/persistence.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/persistence.md)

**已确认**：手机伴侣（companion）桥是纯局域网配对——配对载荷只是 `{v, host, port, token}` JSON，服务端用 UDP-connect 取本机出口地址推断 LAN IP，客户端契约只接受 RFC1918/CGNAT/环回/链路本地 IPv4、单标签主机名或 `*.local` mDNS 名，并显式拒绝 HTTPS 与公网主机名；没有中继、没有 TURN、没有 WebRTC。[companion/README.md:3-4](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/companion/README.md#L3-L4)、[companion/pairing.py:40-67](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/companion/pairing.py#L40-L67)、[companion/pairing.py:96-97](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/companion/pairing.py#L96-L97)

**Local 优先适配判断（符合，无选型缺陷）**：
- 调度、状态、凭据、工具执行、审批、搜索（RAG/SearXNG）、向量库（ChromaDB）全部可选本地化；Compose 默认栈只含 `odysseus` + `chromadb` + `searxng` + `ntfy` 四个自托管服务。
- 唯一强制的外部依赖是**模型推理端点**——默认栈不内置任何推理服务，必须由用户提供本地 Ollama / vLLM / llama.cpp，或自备第三方 API key。这属于用户自选，不是厂商云绑定。
- 密钥加密落本地：Fernet 对称加密，主密钥在 `data/.app_key`（0600，原子生成）；API key 另有一把 `data/.key`；API token bcrypt 哈希存储。[src/secret_storage.py:4-9](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/secret_storage.py#L4-L9)、[specs/persistence.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/persistence.md)
- 网络出口默认关闭：监听地址默认 `127.0.0.1:7011`，容器内监听 `0.0.0.0:7000` 但宿主机端口仍按 `127.0.0.1` 发布；TLS 由反向代理或私有接入层终结，产品不内置证书。[src/app_cli.py:16-17](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/app_cli.py#L16-L17)、[docker-compose.yml:14](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/docker-compose.yml#L14)

### Windows 与 macOS 都有原生运行路径，但没有任何可下载的安装产物，也没有卸载路径

**已确认**：两个平台都是"本机服务 + 浏览器 UI"，不是原生桌面 GUI 应用。Windows 提供 `launch-windows.ps1`（参数 `-Port 7000`、`-BindHost 127.0.0.1`）与手动 venv + `uvicorn app:app` 两条路径；macOS 提供 `start-macos.sh`（端口 7860，规避 macOS AirPlay Receiver 占用 7000）与 `build-macos-app.sh` 生成的 `.app`/`.dmg` 包装器——后者明确"不打包 Python"，只是驱动仓库 venv 并用 `--app` 模式打开浏览器。[website/setup.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/website/setup.md)、[launch-windows.ps1:16-19](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/launch-windows.ps1#L16-L19)、[start-macos.sh:35](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/start-macos.sh#L35)、[build-macos-app.sh:11-13](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/build-macos-app.sh#L11-L13)

**已确认（重要边界）**：CI **不发布任何 Release 资产**——`/releases` API 返回空数组，仓库内没有 release workflow，唯一对外产物是 `ghcr.io/odysseus-dev/odysseus` 多架构容器镜像（仅 linux/amd64 与 linux/arm64）。Windows 与 macOS 的可执行产物必须**从源码本地构建**，且构建脚本不执行 `codesign`/`notarize`，没有签名与公证步骤。Windows 的 PyInstaller 产物是 `--onedir` 目录，必须整体分发。[.github/workflows/docker-publish.yml](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/.github/workflows/docker-publish.yml)、[build-windows-portable.ps1:76-82](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/build-windows-portable.ps1#L76-L82)、[build-macos-app.sh:167-183](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/build-macos-app.sh#L167-L183)

**已确认**：**卸载流程在两个平台上都没有文档**——仓库内没有卸载脚本，`website/`、`docs/`、`README.md` 中检索 `uninstall` 无结果；也没有 launchd / Windows 服务 / 计划任务等开机自启机制（systemd 单元只存在于 Linux）。

**选型缺陷（工作机形态）**：
1. 无可下载安装包（无 `.msi`/`.exe` 安装器、无 `.pkg`/`.dmg` 发布物），工作站部署必须能拉源码并构建。
2. 无卸载与数据清理说明，卸载后 `data/`（含 `app.db`、`auth.json`、密钥文件）残留路径未定义。
3. Windows 侧缺少原生 ChromaDB 供给路径——macOS 脚本会下载带 SHA-256 校验的独立 Chroma CLI，Windows 脚本没有等价实现，也没有 Windows 文档提到本地 Chroma 服务。
4. 端口在文档间不一致：README 写 7011、`website/setup.md` 写 7000、macOS 脚本用 7860、冻结版 `launcher.py` 默认 7011。
5. macOS `.app` 在构建时固化仓库绝对路径，移动仓库需重新构建。

### 调度状态的载体是本地 SQLite，可换 PostgreSQL 但迁移覆盖不完整

**已确认**：默认数据库是 `DATA_DIR/app.db` 的 SQLite；`DATABASE_URL` 可切换到 PostgreSQL（`postgresql://` 自动映射到打包的 `psycopg2-binary`）。调度相关表（`scheduled_tasks`、`task_runs`、`notification_logs`）在 SQLite 与 PostgreSQL 上都有启动迁移。[core/database.py:95-137](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/core/database.py#L95-L137)、[specs/persistence.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/persistence.md)

**已确认（边界）**：项目**不使用 Alembic**，迁移是 `init_db()` 里手写的 `_migrate_*` 函数，且 spec 明确记录「Older helpers for some other schema changes still use SQLite-specific migrations」——即换库并不能保证全量 schema 升级路径一致。

**已确认**：调度状态与业务数据同库，没有独立的调度存储；SQLite 连接参数 `check_same_thread=False`、超时 30 秒，文件级权限在 POSIX 下被收紧到 `0600`（含 `-wal`/`-shm` 伴生文件）。

**已确认（隐性持久化前提）**：每条 SQLite 连接在建立时执行 `PRAGMA foreign_keys=ON`、`busy_timeout=30000`、`journal_mode=WAL`。[core/database.py:223-231](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/core/database.py#L223-L231) 原生文档写入器进一步要求 WAL、至少 `synchronous=FULL` 与外键开启——Issue #7529 记录了一次 CI 侧性能优化（在 pytest 进程内把 `synchronous` 降为 `OFF`）破坏该前提、导致两个 CI 分片共 29 例失败的回归。这说明**该项目的持久化正确性对 SQLite 的 WAL 与同步级别有显式依赖**，是"换库"或"调参"类改造必须优先核验的隐性约束，而不是可以随手放宽的性能旋钮。[#7529](https://github.com/odysseus-dev/odysseus/pull/7529)

**改造影响**：调度状态无法与业务库分离部署，也没有把"任务状态"抽象为可替换的存储端口；换 PostgreSQL 只解决容量与并发，不改变"内存集合领取"这一根本约束。

### 权限与执行边界在调度链路上是显式强约束

**已确认**：定时任务携带服务端准入快照 `request_authority_json`，执行前用 `restore_task_authority` 复原并校验账号是否仍然有效；账号被删除则任务被置为 `paused` 且清空 `next_run`。[src/task_scheduler.py:1044-1058](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L1044-L1058)

**已确认**：`run_local`、`run_script`、`ssh_command`、`cookbook_serve` 四类动作是 admin-only；webhook 与调度执行时若发现 admin-only 动作属于非管理员 owner，会暂停任务并清空 `next_run`，webhook 返回 403。[src/task_action_policy.py:5-40](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_action_policy.py#L5-L40)、[src/task_scheduler.py:1060-1080](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L1060-L1080)、[routes/task/task_routes.py:1169-1176](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/routes/task/task_routes.py#L1169-L1176)

**已确认**：非管理员 owner 的 Agent 工具集被硬裁剪（shell、文件读写、`grep`/`glob`/`ls`、邮件工具一律不可用，任何 `mcp__*` 工具同样禁用）；只有管理员与显式单用户部署（`AUTH_ENABLED=false`）可获得完整工具集。调度器在组合任务可用工具集时还会主动补回 shell/文件组，避免因工具向量索引为空导致管理员任务失去执行能力。[src/tool_security.py:45-56](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/tool_security.py#L45-L56)、[src/tool_security.py:257-307](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/tool_security.py#L257-L307)、[src/task_scheduler.py:47-62](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L47-L62)

**已确认**：调度执行受"前台静默门"约束——用户在浏览器里有活跃操作时，到期任务被推后 15 分钟；已经开始运行的后台任务在前台活动恢复时会被取消或推迟。[src/task_scheduler.py:901-923](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L901-L923)、[specs/runtime.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/runtime.md)

## 调研目标

- 判断是否持久拥有工作对象、对象关系、任务生命周期与执行归属。
- 说明任务摄取、分派、持续推进、失败恢复及人工介入方式。
- 核验 Windows 与 macOS 工作机的安装、接入与完整运行形态。
- 判断 Local 优先适配程度、云端依赖及数据与权限边界。
- 明确架构范式，并给出选型缺陷与私有化改造边界。

## 产品调研

### 产品定位与目标用户

**已确认**：Odysseus 是一套自托管的 AI 工作台，把聊天、Agent 编排、研究、文档、邮件、笔记、日历与本地模型工作流放在同一个服务里。官方定位句是「A self-hosted AI workspace for chat, agents, research, documents, email, notes, calendar, and local model workflows」；威胁模型中的定位是「a self-hosted AI workspace with privileged local access」。[README.md:6](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/README.md#L6)、[THREAT_MODEL.md:3](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/THREAT_MODEL.md#L3)

**已确认**：目标用户是希望把自己的模型算力、私有邮件与日历、文件系统放在本机、同时需要多用户协作与审计的个人与小团队。证据来自多用户账号体系（管理员 + 普通 owner 的权限位集合）、按 owner 分区的数据域、共享与委派凭据机制，以及维护者手册中明确的角色治理（Product Owner、Release Maintainer、Platform Tester）。[core/auth.py:69-96](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/core/auth.py#L69-L96)、[docs/maintainers/README.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/docs/maintainers/README.md)

**已确认**：产品明确面向"本地优先"的部署姿态，同时支持单人模式（`AUTH_ENABLED=false`）与多用户模式。

### 核心流程

**已确认**：典型端到端流程是——用户在浏览器打开本机服务并登录 → 在聊天或 `/tasks` 页面创建任务（自然语言时间描述经 `do_manage_tasks` 解析为 `once/daily/weekly/monthly` 或五段 cron，或直接走事件触发/Webhook）→ 任务写入 `scheduled_tasks` 并计算 `next_run` → 服务端调度器在下一轮扫描中领取到期任务 → 创建 `task_runs` 记录并串行执行 Agent 回合 → 结果按 `output_target` 投递到聊天会话、通知、邮件或 MCP → 成功后重算 `next_run`，一次性任务置为 `completed`，有 `then_task_id` 时触发下一个任务。[specs/calendar-tasks-notes.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/calendar-tasks-notes.md)、[src/task_scheduler.py:1262-1331](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L1262-L1331)

**已确认**：人工介入点是任务 CRUD、暂停/恢复、手动运行与停止（`POST /api/tasks/{id}/run`、`/stop`），以及非管理员工具裁剪下的能力降级。

### 功能地图与边界

**已确认**：官方 README 的功能分区为 Chat + Agents、Cookbook、Deep Research、Compare、Documents、Email、Notes/Tasks/Calendar、Extras（图像、主题、上传、搜索、预置、会话、2FA）。[README.md:50-59](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/README.md#L50-L59)

**已确认**：与调度相关的功能域边界清晰：
- **属于调度域**：定时任务 CRUD 与运行历史、链式任务、事件触发、Webhook 触发、通知投递、任务输出目标（会话/通知/邮件/MCP）、"任务"文件夹归类。
- **属于工作容器而非调度**：Project（`projects`/`project_members`/`session_projects` 三张表，承载会话归属与成员角色，不承载调度语义）、Session、Note（笔记/待办/提醒，带 due date 与重复状态）、CalendarEvent。[core/database.py:999-1026](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/core/database.py#L999-L1026)、[specs/calendar-tasks-notes.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/calendar-tasks-notes.md)

**已确认（缺失项）**：产品**没有 Issue 对象，也没有 Plan 对象**。`core/database.py` 的模型族中不存在 `Issue`/`Plan`/`PlanItem`/`Todo` 表；Agent 工具里的 `update_plan` 是会话内供 Agent 自述步骤清单的 markdown 回写，参数以 `plan_mode`/`approved_plan` 传入 Agent 回合，不是可调度、可持久化的产品对象。[src/agent_tools/interaction_tools.py:61-88](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/agent_tools/interaction_tools.py#L61-L88)

**已确认（边界）**：Product Owner 兼有的 Workspace 概念是**Agent 的文件系统工作目录**（浏览器可选择服务器目录，执行受限由工具层收敛），不是调度对象；另有实验性的 protected workspace broker（本地 Unix `SOCK_SEQPACKET` socket，无监听端口，需可信 Linux 启动器引导），官方文档明确写其处于实验状态且不建立 peer 角色。[docs/workspace-broker.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/docs/workspace-broker.md)、[specs/runtime.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/runtime.md)

### 维护状态与版本演进

**已确认**：项目处于**高频活跃维护**状态。仓库创建于 2026-05-31，默认分支 `dev`，最近推送 2026-12-22；GitHub 公开快照为 96,525 star、2,141 fork、1,664 open issue，主语言 Python，许可证 AGPL-3.0。近期提交密度极高（2026-12-21 单日即可见十余次合并提交），提交者包含多位不同身份的维护者与外部贡献者。维护者手册有完整的角色治理、发布检查清单与平台测试责任划分。[docs/maintainers/testing-and-releases.md:5](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/docs/maintainers/testing-and-releases.md#L5)、[docs/maintainers/README.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/docs/maintainers/README.md)

**已确认**：**版本演进方式不是 GitHub Release**，而是分支提升制——`dev` 是集成与稳定分支，`main` 是发布目的地，发布流程是"把验证过的 `dev` 修订提升到 `main`"。仓库当前只有**一个标签** `v1.0.4-dev.s1`，`/releases` API 返回空数组；对外可消费的版本标识是容器镜像 tag（`:X.Y.Z-<sha>` 形式不可变）。[docs/maintainers/testing-and-releases.md:5](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/docs/maintainers/testing-and-releases.md#L5)、[README.md:42-46](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/README.md#L42-L46)

**已确认**：近期的方向性变化体现在四处——运行时与数据库的持续拆分（`refactor(database)`、`refactor(cookbook)`、路由包规范化 `routes/<domain>/` 与兼容 shim 机制）、Harness V2 持久化域的引入（`src/agent_runtime/durability/`，含 operation fence、ownership、transaction guard）、任务与邮件执行面的后台化与投递闭环（`BackgroundToolJob` 表 + 一次性投递语义）、以及文档从"运行时"向"规范（specs/）"的迁移（`specs/` 目录下 25 个主题文档（另有 1 份 `_readme.md`），修订标注 `dev@c74f475 | 2026-10-15`）。[src/agent_runtime/durability/](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/agent_runtime/durability/)、[docs/BACKGROUND_TOOL_JOBS.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/docs/BACKGROUND_TOOL_JOBS.md)、[specs/](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/)

**证据边界**：star/fork/issue 数只描述公开快照，不等同于产品质量或采用率；上述"方向性变化"由近期提交标题与目录结构归纳，未逐一核对每次重构的运行时效果。

### 生态与反馈

**已确认**：一手扩展面有三类——① 内置 MCP server（本地 stdio 子进程：`email_server.py`、`memory_server.py`、`rag_server.py`、`image_gen_server.py`）与浏览器 MCP（本地 `npx @playwright/mcp`）；② 用户自配 MCP（支持 stdio / SSE / Streamable HTTP 三种传输，可作为 OAuth 客户端，但远程 MCP 在权限上 fail-closed，只有显式配置的 stdio server 享受本地 MCP 豁免）；③ 一方集成预设（`miniflux`、`gitea`、`linkding`、`homeassistant`、`ntfy`、`discord_webhook`、`vaultwarden`、`freshrss`），全部是对用户自建 `base_url` 的通用 HTTP 客户端，**没有任何一个预设要求 Odysseus 账号**。[src/mcp_manager.py:44](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/mcp_manager.py#L44)、[src/mcp_manager.py:185-208](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/mcp_manager.py#L185-L208)、[src/integrations.py:28-158](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/integrations.py#L28-L158)

**已确认**：面向外部 Agent 工具的官方接入载体是 Codex 与 Claude Code 的技能包，它们通过 `ODYSSEUS_URL` + 用户自签的作用域 token 访问**自托管的 Odysseus**，不依赖任何厂商云。[integrations/claude/README.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/integrations/claude/README.md)

**已确认（贡献者流程信号）**：项目对 AI 编码代理参与有显式规定——PR 模板要求「coding agents open an issue before a PR」，并声明「bulk auto-generated PRs that don't match the project's visual style are closed on sight」；CONTRIBUTING.md 把「fresh-install testing, provider setup bugs, mobile/editor polish, docs」列为最佳切入点。近期公开 Issue 中确实存在由自动化代理提交、经人工复核后进入维护流程的报告。[CONTRIBUTING.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/CONTRIBUTING.md)、[README.md:67](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/README.md#L67)

**已确认（反馈样本边界）**：公开 Issue 抽样窗口为 2026-12-21 至 2026-12-22，按创建时间倒序取最近 25 条（含 PR），**样本量小、时间窗极窄，只覆盖两天，不能代表整体用户反馈分布**。窗口内可确认的、与部署/接入/架构相关的重复主题有四类：
1. **上游模型供应商目录漂移**——#7538 指出 OpenAI 策展模型列表缺少 `gpt-6` 前缀，导致当前 GPT-6 全系被降级到 `extra`，同时列表仍包含已被 OpenAI 弃用的 id；同类形状也出现在 Anthropic 条目（无 `claude-...-5` 前缀）。该 Issue 由自动化代理提交但**未运行 Odysseus**，只静态复现了 `routes/model_routes.py` 的策展函数。
2. **外部传输层的无界缓冲**——#7536 / #7537 指出集成 `api_call` 与 webhook 投递的 pinned transport 用无上限 `b"".join(...)` 拼接整个响应体，恶意或故障端点可持续拉高内存直至 OOM 整个应用；修复 PR 已给出分档上限（集成 10 MiB、webhook 64 KiB）。
3. **本地模型协议细节不匹配**——#7514 / #7535 指出 Qwen-Omni 系列的 chat template 没有 thinking 开关，统一下发 `chat_template_kwargs.enable_thinking` 会让 llama.cpp 返回空或回显回复。
4. **SQLite 持久化前提被优化破坏**——#7529 记录了一次 CI 侧性能优化（pytest 进程内 `PRAGMA synchronous=OFF`）导致原生文档写入器所需的 WAL + `synchronous=FULL` + 外键前提失效，在 CI 分片 3/6 与 4/6 造成 29 例失败。该例直接说明**该项目的持久化正确性依赖 SQLite 的 WAL 与同步级别设置**，这对"换库/改参数"类改造是必须核验的隐性约束。

**证据边界**：以上四条是窗口内出现的**具体问题**，不是问题类别在全部用户中的分布占比；与本次结论直接相关的是第 4 条（持久化前提）与第 2 条（外部传输层影响整个应用的故障域）。

## 技术架构调研

### 系统全貌与运行形态

**已确认**：系统以**单体 Web 服务**形态运行。FastAPI 应用（`app.py`，约 72 KB 的编排入口）同时承担静态资源服务、SPA 路由、REST API、SSE 流式聊天、中间件链（安全头、请求超时、CORS、GZip、鉴权）与 lifespan 启停；Agent 运行时、任务调度器、邮件轮询器、MCP 管理器、浏览器自动化全部在**同一进程内**。[app.py](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/app.py)、[specs/runtime.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/runtime.md)

**已确认**：运行形态可分三种，主体逻辑完全相同：
- **容器形态（官方默认）**：`docker compose up -d --build` 拉取 `ghcr.io/odysseus-dev/odysseus` 多架构镜像（linux/amd64、linux/arm64），Compose 默认栈含 `chromadb`、`searxng`、`ntfy` 三个附加自托管服务，另有 `docker/host-docker.yml`、`host-workspace.yml`、`host-network.yml`、`gpu.{nvidia,amd}.yml` 等显式 opt-in 叠加层。
- **原生源码形态**：venv + `pip install -r requirements.txt` + `uvicorn app:app`，Python ≥ 3.11.5。
- **冻结产物形态**：PyInstaller `--onedir`（Windows）或手工 `.app` + `.dmg`（macOS），本质是"启动器 + 浏览器"，不打包 Python 运行时。

**已确认**：系统边界为**单机**。不存在独立的前端构建产物（`static/` 直接以原始 ES 模块提供），不存在 gRPC 服务，不存在消息中间件依赖。唯一的"客户端"是浏览器 SPA、局域网手机伴侣与通过作用域 token 接入的外部 Agent 工具。

### 主要组件与核心链路

**已确认**：主要组件与其职责、运行位置：

| 组件 | 职责 | 运行位置 |
|---|---|---|
| `app.py` | HTTP 编排、路由注册、lifespan、中间件 | 服务端进程 |
| `src/task_scheduler.py` | 任务调度：到期扫描、领取、串行执行、chain 推进、通知、运行记录 | 服务端进程（模块级单例） |
| `src/agent_runtime/` | Agent 回合执行：能力目录、路由、工具策略、效果账本、Harness V2 持久化域 | 服务端进程 |
| `core/database.py` | SQLAlchemy 模型与启动迁移（无 Alembic） | 服务端进程 + 本地数据库文件 |
| `routes/*` | REST 表面（task/chat/note/calendar/email/mcp/codex/companion 等） | 服务端进程 |
| `src/event_bus.py` | 进程内事件分发，驱动事件触发任务 | 服务端进程 |
| `src/interactive_gate.py` | 前台活动探测，压制后台任务 | 服务端进程 |
| `companion/` | 局域网配对与只读发现桥 | 服务端进程 |
| `chromadb` / `searxng` / `ntfy` | 向量库 / 搜索 / 推送 | 同机容器 |

**核心链路一（定时任务推进）**：
1. `TaskScheduler._loop` 启动后先 sleep 10 秒，随后每轮计算到最近 `next_run` 的时间差，睡眠区间被夹在 1–60 秒之间（避免每分钟 cron 迟到整分钟）。[src/task_scheduler.py:865-892](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L865-L892)
2. `_check_due_tasks` 在进程内锁保护下取 `_executing` 快照，扫描 `status == "active" AND next_run <= now` 的任务（并排除合成 fixture owner），若检测到前台活动则把这些任务的 `next_run` 推后 15 分钟，否则加入 `_executing` 并派发。[src/task_scheduler.py:894-931](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L894-L931)
3. `_dispatch` 创建 asyncio 任务并把句柄登记到 `_owned_tasks`/`_task_handles`，保证从派发到取消清理全程可被追踪。[src/task_scheduler.py:768-794](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L768-L794)
4. `_execute_task` **先写 `task_runs` 行（状态 `queued`）再等信号量**，让 UI 能显示排队原因；取得单槽位后进入 `_execute_task_locked`。[src/task_scheduler.py:933-995](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L933-L995)
5. `_execute_task_locked` 做准入校验（账号仍有效、动作是否 admin-only）、等待前台静默、把运行记录翻为 `running`，然后按 `task_type` 分派到 LLM 回合、内置动作、check-in 或研究执行。[src/task_scheduler.py:1018-1113](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L1018-L1113)
6. 结果经 `_deliver_task_result` 投递（会话 / 通知 / 邮件 / MCP），成功后重算 `next_run`，`once` 任务置 `completed`，事件触发任务清空 `next_run`。[src/task_scheduler.py:1262-1300](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L1262-L1300)
7. 成功且有 `then_task_id` 时校验同 owner 与无环，再派发下游任务。[src/task_scheduler.py:1315-1331](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L1315-L1331)

**核心链路二（外部入站触发）**：`POST /api/tasks/{id}/webhook/{token}` → 中间件豁免 → 路由校验 token 与 active 状态 → `run_task_now` 抢占 `_executing` → 与定时路径汇合到同一条执行链；已在运行返回 409。[routes/task/task_routes.py:1158-1184](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/routes/task/task_routes.py#L1158-L1184)、[src/task_scheduler.py:2586-2596](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L2586-L2596)

**核心链路三（重启恢复）**：lifespan 启动 → `TaskScheduler.start()` 把残留 `running`/`queued` 运行记录结算为 `aborted` → 把过期 `next_run` 推后 60 秒 → 清理重复的默认 assistant crew 及其孤儿任务 → 启动 `_loop` 与 note reminder 扫描器。[src/task_scheduler.py:600-742](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L600-L742)、[app.py:1477-1502](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/app.py#L1477-L1502)

**关键边界与约束**：唯一跨网络边界在浏览器/客户端与本机 HTTP 之间；调度与执行之间没有边界（同一进程）；执行与外部世界的边界是模型端点、SMTP、CalDAV、MCP server 与浏览器进程。

### 主要依赖

**已确认（硬依赖）**：Python ≥ 3.11.5（安装器强制检查）；FastAPI + uvicorn；SQLAlchemy；SQLite（默认）或 PostgreSQL（可选）；httpx、numpy、`fastembed`（本地 ONNX embedding）；`grpcio`、`psycopg2-binary`；ChromaDB（向量检索，缺失时降级为关键词模式）。安装前需从 `files.pythonhosted.org` 做带哈希校验的引导安装。[setup.py:14](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/setup.py#L14)、[requirements-bootstrap.txt](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/requirements-bootstrap.txt)、[requirements.txt](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/requirements.txt)

**已确认（可选依赖，影响部署而非调度）**：`tmux` 与 `llama.cpp`/`apfel`（Cookbook 本地推理）；Windows 上的 Git for Windows（`bash.exe`，供 Agent shell 与 Cookbook 使用）；vLLM/SGLang 需要 Linux/WSL2；`requirements-optional.txt` 中的 OCR、语音、PDF/PSD 解析等。容器形态自带 Node.js 与 Chromium。

**架构判断**：**调度最小核心不依赖向量库与搜索引擎**。调度链路的强制依赖只有：Python 运行时、SQLAlchemy、数据库（SQLite 或 PostgreSQL）、以及一个可达的 OpenAI 兼容模型端点。ChromaDB 缺失时 RAG 降级、SearXNG 缺失时搜索报告 `DISABLED`，两者都不阻断任务调度。

### 接口形态

**已确认**：系统边界上的接口类型有四类：
- **REST/JSON**：`/api/tasks`（任务）、`/api/chat`（对话）、`/api/notes`、`/api/calendar`、`/api/email`、`/api/mcp`、`/api/runtime`、`/api/health`、`/api/ready` 等；`/api/tasks/{id}/webhook/{token}` 是唯一的无鉴权入站任务接口。
- **SSE（服务器推送）**：聊天流式输出与研究后台任务回填采用 SSE；浏览器通过 owner 作用域的 `/api/research/chat-jobs/{chat_id}` 轮询追加未投递消息。**应用协议未使用 WebSocket**（仓库中唯一的 websocket 客户端是给浏览器自动化用的 CDP 最小实现）。[src/browser_identity.py:295-357](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/browser_identity.py#L295-L357)、[docs/BACKGROUND_TOOL_JOBS.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/docs/BACKGROUND_TOOL_JOBS.md)
- **CLI**：22 个 `scripts/odysseus-*` 运维脚本，直连数据库（绕过路由层）；对外集成还有 Claude/Codex 技能包调用 HTTP API。
- **进程间**：内置 MCP server 以 stdio 子进程方式启动；protected workspace broker 用本地 Unix `SOCK_SEQPACKET` socket。

**已确认（鉴权与准入）**：三种主体——会话 Cookie（`httponly`、`samesite=lax`、7 天 token，落 `data/sessions.json` 0600）、Bearer API token（`Bearer ody_…`，bcrypt 哈希校验，作用域化，**仅管理员可签发**）、以及任务 webhook token（任务专属、URL 路径内、免中间件鉴权）。另有 `AUTH_ENABLED=false` 单用户模式与 `LOCALHOST_BYPASS`（仅限真实环回、无代理转发头）的开发旁路。[routes/auth_routes.py:233-243](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/routes/auth_routes.py#L233-L243)、[routes/api_token_routes.py:101-144](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/routes/api_token_routes.py#L101-L144)、[app.py:445-459](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/app.py#L445-L459)

### 持久化方式

**已确认**：调度状态与全部业务数据同库。默认 SQLite 文件位于 `DATA_DIR/app.db`（源码运行为仓库 `data/`，冻结构建为 `~/.odysseus/data`），PostgreSQL 通过 `DATABASE_URL` 切换。迁移策略是 `Base.metadata.create_all()` + 手写幂等 `_migrate_*` 函数，**不使用 Alembic**，且官方 spec 记录部分 schema 变更的迁移仍是 SQLite 专用。[core/database.py:95-137](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/core/database.py#L95-L137)、[specs/persistence.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/persistence.md)

**已确认**：调度相关的三张表——`scheduled_tasks`（任务本体与 `next_run`）、`task_runs`（执行账本）、`notification_logs`（投递记录）——均为 SQLAlchemy 表，跨重启可恢复。

**已确认**：另有独立于主库的第二个 SQLite（`data/scheduled_emails.db`，归属邮件模块），以及若干 JSON 存储（`data/auth.json`、`data/sessions.json`、`data/api_keys.json`、`data/vault.json`、`user_prefs.json`）。密钥以 Fernet 加密列或 JSON 存储落盘，主密钥在 `data/.app_key`（0600）。

**已确认（边界）**：不存在外置的调度队列存储、内存队列与持久队列的切换开关、或把"任务状态"抽象为可替换端口的抽象层。

### 通信方式

**已确认**：组件间通信全部为**进程内 asyncio 直接调用**，无跨进程/跨机器消息中间件：
- 调度器 → Agent 运行时：同进程函数调用（`stream_agent_loop` → `stream_application_turn`）。
- 调度器 → 执行状态：直接读写数据库行（`TaskRun`）。
- 事件总线 → 调度器：`loop.call_later(1.0, …)` 延迟一个 tick 后在同一事件循环内处理，属**进程内、非可靠事件**。
- 服务器 → 浏览器：SSE 推送 + REST 轮询（后台研究任务由浏览器每 20 秒带 ETag 轮询任务列表）。
- 进程 → 外部：MCP stdio 子进程、浏览器 CDP（本地 loopback）、模型端点 HTTP、SMTP/IMAP、CalDAV HTTP。

**已确认（总体模式）**：主交互模式是"**服务端轮询数据库 + 浏览器轮询服务端**"的双轮询结构，没有长连接推送协议。

### 任务队列

**已确认（形态）**：产品**没有真正的任务队列**。任务是一个带 `next_run` 的持久行，不是入队元素；到期的判定靠扫描。执行顺序由 `next_run` 升序决定，但实际执行被单槽位信号量串行化，因此顺序语义上更接近"按到期时间依次执行"而非"优先级队列"。

**已确认（防重复领取与并发协调）**：
- 领取 = 把任务 ID 加入进程内 `_executing` 集合（`threading.RLock` 保护）。这是**进程内互斥**，不是数据库原子抢占；数据库侧没有条件更新语句参与领取。
- 因此：同一进程内不会重复领取；**多个应用进程会重复执行**——官方 spec 明确写明这一点。
- 同一进程内，多个入口（定时扫描、手动运行、webhook、chain）都通过同一个 `_executing` 集合与 `_run_chained` 的二次检查互斥。

**已确认（租约与超时回收）**：**不存在**。没有租约列、没有心跳、没有超时回收机制。一次运行从 `queued` 到终态依赖进程存活；进程死亡时由启动清扫把运行记录结算为 `aborted`。被用户主动停止时，运行记录被标为 `aborted`；排队中被取消时，任务 `next_run` 被推后 15 分钟以避免下一轮重复派发。[src/task_scheduler.py:478-531](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L478-L531)、[src/task_scheduler.py:980-1016](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/task_scheduler.py#L980-L1016)

**已确认（中心状态 vs 单次执行进程）**：调度状态由**中心进程**（即服务端单进程内的调度器）持有；没有把领取/租约/超时回收下沉到单次执行进程的机制，也没有可被外部 worker 使用的队列协议。

**已确认（对照）**：同一仓库的邮件定时发送路径已经实现了数据库级原子领取（条件 UPDATE + 领取失败即跳过），说明该模式在产品内已被验证过，只是未被调度任务路径采用。[routes/email/email_pollers.py:1690](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/routes/email/email_pollers.py#L1690)

### 部署形态

#### 工作机安装（Windows / macOS）

**Windows 安装方式与入口**：
- **官方文档路径一（容器）**：Docker Desktop + `docker compose up -d --build`；`update_windows.bat` 自动化 `git pull --ff-only` + `docker compose up -d --build` + `docker image prune -f`。注意该脚本虽名为 update，实际只针对 Docker 部署。[update_windows.bat:19-45](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/update_windows.bat#L19-L45)
- **官方文档路径二（原生源码）**：`powershell -ExecutionPolicy Bypass -File .\launch-windows.ps1`；脚本参数 `-Port 7000`、`-BindHost 127.0.0.1`，会创建 venv、做哈希校验的引导安装、检测 `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA`、并把服务以 `uvicorn app:app --host $BindHost --port $Port` 拉起；也可手工 `py -3.11 -m venv venv` 后 `python -m uvicorn app:app --host 127.0.0.1 --port 7000`。[launch-windows.ps1:16-19](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/launch-windows.ps1#L16-L19)、[launch-windows.ps1:291](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/launch-windows.ps1#L291)
- **原生桌面产物（需自建）**：`build-windows-portable.ps1` 产出 `dist\Odysseus\Odysseus.exe`（PyInstaller `--onedir --noconsole`），本质是托盘图标 + 打开浏览器的启动器，必须整体分发该目录；无签名、无安装器。
- **依赖与权限**：PowerShell 5.1+ 且需 `-ExecutionPolicy Bypass`；Git for Windows 提供 `bash.exe`（Agent shell 与 Cookbook 依赖）；vLLM/SGLang 需 WSL2，推荐 Ollama 作为本地模型路径；原生路径不需要提权，所有写入限于仓库内（`venv/`、`data/`、`logs/`、`.env`）。
- **网络要求**：安装需访问 PyPI；模型下载需 Hugging Face；容器路径需拉取 `ghcr.io` 与 `docker.io` 镜像。无文档化的离线/气隙安装流程。
- **卸载**：无文档、无卸载脚本；数据位于仓库 `data/`（冻结构建为 `%USERPROFILE%\.odysseus\data`），残留清理无指引。
- **Windows 专属缺口**：脚本未提供 macOS 那样的独立 ChromaDB CLI 下载路径，也没有文档说明如何在 Windows 上跑本地 Chroma 服务。

**macOS 安装方式与入口**：
- **官方文档路径一（容器）**：Docker Desktop；官方注明 Docker 触达不到 Metal GPU，Cookbook 在容器内只能跑 CPU。
- **官方文档路径二（原生，Apple Silicon 一键）**：`./start-macos.sh` → `http://127.0.0.1:7860`；**强制要求 Homebrew**，且要求 `/opt/homebrew` 下的 arm64 解释器（python.org 的 universal2/x86 安装会产出架构错误的 venv）。脚本负责 venv、哈希引导安装、下载独立 Chroma CLI（`chroma-macos-arm64`/`chroma-macos-intel`，带 SHA-256 校验）、必要时用 `arch -arm64` 启动 uvicorn。[start-macos.sh:35](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/start-macos.sh#L35)、[start-macos.sh:60-85](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/start-macos.sh#L60-L85)、[start-macos.sh:330-343](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/start-macos.sh#L330-L343)
- **官方文档路径三（原生源码）**：venv + `pip install -r requirements.txt` + `python setup.py` + `uvicorn app:app`。
- **桌面产物（需自建）**：`./build-macos-app.sh` 产出 `dist/Odysseus.app` 与 `dist/Odysseus.dmg`；明确"不打包 Python"，只驱动仓库 venv 并以 `--app` 模式打开浏览器；**构建时固化仓库绝对路径，移动仓库必须重建**；脚本不执行 `codesign`/`notarize`，无签名公证步骤。[build-macos-app.sh:11-13](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/build-macos-app.sh#L11-L13)、[build-macos-app.sh:167-183](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/build-macos-app.sh#L167-L183)
- **依赖与权限**：Homebrew 必装；`tmux`/llama.cpp 可选；不需要提权；写入限于仓库 `venv/`、`data/`、`logs/`、`data/bin/chroma` 与 `$TMPDIR/odysseus-*.log`。
- **网络要求**：PyPI、Hugging Face、GitHub Releases（Chroma CLI）、Homebrew、npm（可选 Playwright MCP）。
- **卸载**：无文档、无脚本；数据位于仓库 `data/` 与 `logs/`。
- **macOS 专属缺口**：无签名/公证 → 首次打开受 Gatekeeper 约束；`swift/odysseus-mlx-image-bridge` 存在但**未接入任何构建或安装脚本**，其依赖的 `mlx-lama-swift`/`mlx-ddcolor-swift` 需用户自行构建并置于 PATH；vLLM/SGLang 不支持 macOS。

**两平台共同的部署形态缺陷**：无可下载的发布产物（CI 只发布 linux/amd64+arm64 容器镜像）；无安装器（无 `.msi`/`.exe` 安装器、无 `.pkg`）；无卸载流程；无开机自启（无 launchd、无 Windows 服务、无计划任务）；无文档化的气隙/离线安装。

#### 主体功能运行位置

- **主体功能运行在 PC 本地**。调度、任务状态、执行归属、Agent 回合、凭据、搜索与向量库全部在操作者本机运行；数据不出机器，唯一的对外暴露面是用户自选的模型/搜索/邮件供应商。
- **Local 优先适配判断：符合**。无厂商运营的云端、无强制 SaaS 依赖、无遥测上报通道参与调度链路；唯一的外部必需依赖是模型推理端点，且由用户自选本地或第三方。
- **选型缺陷：无 Local 优先相关缺陷**。需记录的次级缺陷是工作机交付形态（无安装包、无卸载、无自启）与多进程重复执行（与调度架构相关，非平台相关）。

#### 云端形态

**已确认：产品不存在云端形态。** 仓库中没有任何 Odysseus 运营的控制面、云 API、账号体系、托管推理或云端同步；对外唯一的 Odysseus 运营端点是容器镜像仓库 `ghcr.io/odysseus-dev/odysseus`（分发渠道，非运行期服务）。

**职责边界与核心组件**：不存在厂商侧组件。云端能力的"等价物"是用户自选且自托管的组件：ChromaDB（向量）、SearXNG（搜索）、ntfy（推送），三者均在 Compose 默认栈内自托管。

**接口、持久化与通信**：这些组件通过容器内网 HTTP 访问（Chroma v2 HTTP API、SearXNG HTTP、ntfy HTTP），数据落在各自的命名卷（`chromadb-data`、`searxng-data`、`ntfy-cache`）与操作者本机。

**部署或托管形态**：全部与主服务同机同栈部署；官方要求这些内部端口保持内网可见（Odysseus 7000、SearXNG 8080、ntfy 8091、ChromaDB 8100、Ollama 11434）。

**数据、权限与网络边界**：主数据（会话、任务、记忆、凭据、密钥）全部留在 `DATA_DIR`；外部出口只有用户自选的模型/搜索/邮件 API；ChromaDB 不可达时按需失败并降级为关键词检索，不阻断启动。[src/chroma_client.py:29-72](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/src/chroma_client.py#L29-L72)、[specs/runtime.md](https://github.com/odysseus-dev/odysseus/blob/a529df63045b273d92e1d3450ad2dcb6955bdec8/specs/runtime.md)

**故障影响**：厂商侧云端不可用这一情形不存在；真正的故障面是本机进程崩溃（导致运行被结算为 aborted 而非续跑）与本地模型端点不可达（任务转为 error）。

## 未决项与证据边界

1. **未做运行验证**：本报告全部结论来自仓库快照与官方文档/规范的静态证据。调度触发、chain 推进、启动清扫、前台静默门等行为均未在真实实例上复现。官方 spec 的"Current Gaps"章节本身也记录了相关测试覆盖不足（任务 webhook 需保持执行真实路由 token 行为、提醒投递需跨前端/后端/调度器/channel 的测试、任务与备注的 owner 策略在 auth-disabled 模式下存在越权隐患）。
2. **Issue 反馈为窄窗口抽样**：仅取 2026-12-21 至 2026-12-22 按创建时间倒序的 25 条（含 PR），"Windows/macOS 安装失败率""Docker/GPU 问题普遍性""后台任务可靠性投诉占比"均未量化；未按标签或主题做全量检索。
3. **重试与失败转移机制未确认**：`ScheduledTask` 模型中未见重试次数或退避策略字段；本次证据不足以断言"产品无重试"，只记录为"当前证据未发现"。需确认失败任务是否会被下轮 `next_run` 自然重跑（按代码推断会，因为 `next_run` 在 error 后同样被重算），以及这是否构成官方意义上的重试语义。
4. **PostgreSQL 下的调度一致性未验证**：迁移覆盖不完整已由 spec 确认，但"换库后调度行为是否一致"需要实机验证。
5. **多进程/多节点行为未验证**：官方已明确"multiple enabled app processes can double-run work"，但双跑的具体表现与可利用性未做实验。
6. **文档与实现不一致项已记录但未裁决**：端口 7000/7011/7860 三处不一致；`website/setup.md` 的可选依赖表与 `requirements-optional.txt` 不同步；`THREAT_MODEL.md` 声称伴侣 token 可带 `admin` scope，而代码的 `ALLOWED_SCOPES` 无 `admin`、伴侣铸造硬编码 `chat`。
7. **`swift/odysseus-mlx-image-bridge` 的实际可用性未确认**：仓库中无构建/安装说明，仅有运行时探测。
8. **Portainer 等外部编排器场景**未纳入本次证据范围。

## 后续验证建议

1. **实机验证调度语义**（最高优先级）：在本地拉起实例，创建一个 `once` 任务与一对 `then_task_id` 链，确认：链仅在上游成功时推进；上游失败时下游的 `next_run` 与状态；执行期间强杀进程后重启，确认残留运行记录被标为 `aborted` 且任务不自动重排队（对照第 3 条未决项）。
2. **验证多进程重复执行**：以两个 uvicorn worker 启动同一实例，配置一个 1 分钟 cron 任务，观察是否双跑，量化 `TaskRun` 行数——这直接决定该产品能否横向扩展。
3. **验证"外部 worker 驱动任务触发"的可行性**：核对 `ODYSSEUS_INPROCESS_TASKS=0` 后是否存在官方未文档化的驱动路径；若确认缺失，则这是自建调度适配层的必需新增项（可参考仓库内邮件路径的条件更新领取模式）。
4. **验证 Postgres 迁移完整性**：在 SQLite 上建库跑通任务生命周期后，同步到 PostgreSQL 重跑，确认 `scheduled_tasks`/`task_runs` 迁移与调度行为一致。
5. **Windows 与 macOS 工作机各做一次干净安装验证**：Windows 重点验证原生路径下 RAG 降级行为（无本地 Chroma）、`.env` BOM 问题与 `launch-windows.ps1` 的 venv 重建保留策略；macOS 重点验证 arm64 解释器约束、Gatekeeper 首次打开行为、Chroma CLI 下载校验与端口 7860。
6. **补齐卸载与自启缺口评估**：确认 `data/`、`data/.app_key`、`data/.key`、`logs/` 的完整残留清单，为私有化交付定义数据销毁步骤。
7. **若目标是"接入外部执行者"**：需评估在 `scheduled_tasks` 上新增领取位（`claimed_by`/`lease_expires_at`）与条件更新领取的条件式改造，范围集中在 `src/task_scheduler.py` 的 `_check_due_tasks`/`_execute_task` 与启动清扫逻辑，不涉及 Agent 运行时与工具层——这是本产品在调度方向上最小且可行的改造切口。
