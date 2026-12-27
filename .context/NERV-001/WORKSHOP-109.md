# MiroFish技术产品调研

> updated_by: Qoder - GLM
> updated_at: 2026-12-28 11:30:00 CST
> evidence_window: 2026-12-28；`main` 快照 `7657031ac01184afe2cb220f5ee3545573b5e843`（2026-10-02）；最新 Release `v0.1.2`（2026-03-07，提交 `985f89f`）

## 交付结论

### MiroFish 不是 Stateful 调度器，而是面向单用户的仿真推演流水线执行宿主

**已确认。** MiroFish 是基于 OASIS 社会仿真引擎的多 Agent 预测产品：用户上传种子文档，系统构建知识图谱、生成 Agent 人设、启动 Twitter／Reddit 双平台并行仿真，再由 ReportAgent 生成预测报告。系统只有一条由前端向导固定的线性流程（Project → 图谱 → 仿真 → 报告），不存在工作发现、任务认领、分派或重试推进机制。[README Workflow](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/README.md#-workflow)、`frontend/src/components/Step1GraphBuild.vue`～`Step3Simulation.vue`

**已确认。** 代码中的 `Task` 是进程内存中的进度记录（单例字典加线程锁），用于跟踪"图谱构建""报告生成"这类长操作，服务重启即丢失；`Simulation` 是持久化的运行记录，但其启动完全由用户点击触发，没有任何调度器决定它何时可执行、由谁执行。[backend/app/models/task.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/models/task.py#L58-L80)

**选型影响。** 按本专项判定基准，MiroFish 应归类为"固定流水线的任务执行宿主"，而不是 Stateful 调度系统。它不能作为 Agent 工作中心接入；若复用，只能作为被外部调度器唤起的仿真执行节点。

### 对象模型只有 Project 与 Simulation 两类持久对象，Task 内存态、Plan 与 Issue 缺失

**已确认。** Project 以 `project.json` 持久化在 `backend/uploads/projects/<id>/`，状态为 `created → ontology_generated → graph_building → graph_completed | failed`，持有上传文件、本体、Zep `graph_id` 与仿真需求文本。[backend/app/models/project.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/models/project.py#L14-L21)

**已确认。** Simulation 由 `SimulationManager` 以 JSON 落盘并同时缓存在内存字典，状态为 `created → preparing → ready → running → stopping | paused → stopped | completed | failed`，引用 `project_id` 与 `graph_id`；运行态由 `SimulationRunner` 另存 `run_state.json`。[backend/app/services/simulation_manager.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_manager.py#L24-L35)

**当前证据未发现。** 没有 Plan 对象："本体"与"仿真配置"是 LLM 生成的 JSON 产物，供单次仿真脚本消费，不是可编排的持久对象。没有 Issue 对象。Project 与 Simulation 之间只有一对多引用，没有父子、前置依赖、阻塞、优先级或计划时间；Task 之间也没有任何关系字段。此"未发现"限于 `backend/app/models` 与三个 API 蓝图的阅读范围。

### 仿真是子进程批处理，后端重启即终止且无法续跑

**已确认。** 启动仿真时，`SimulationRunner` 对每个平台执行 `subprocess.Popen([python, run_parallel_simulation.py, --config, ...])`，以 `start_new_session=True` 建立独立进程组，并由守护线程监控进程与 `actions.jsonl` 日志。[backend/app/services/simulation_runner.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_runner.py#L515-L566)

**已确认。** Flask 进程在 SIGTERM／SIGINT／SIGHUP 及 `atexit` 时调用 `cleanup_all_simulations`，终止全部仿真子进程（Unix 用 `killpg`，Windows 用 `taskkill /T`）。重启后状态文件仍可读取历史，但没有恢复运行中仿真的逻辑；社区 Issue #688"希望加上断点继续功能，大项目失败率太高了"自 2026-06 起保持开放。[simulation_runner.py#L1554-L1622](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_runner.py#L1554-L1622)、[Issue #688](https://github.com/666ghj/MiroFish/issues/688)

**选型影响。** 仿真进度、检查点和结果都不属于可恢复的调度状态；失败后只能从头重跑，而单次仿真消耗大量 LLM 与 Zep 配额。

### 没有任务队列、租约或并发协调，整体按单进程假设设计

**已确认。** 没有持久化队列、内存任务队列、原子抢占、租约或超时回收机制；仿真启动是请求线程直接 `Popen`，图谱构建与报告生成是 Flask 进程内的守护线程。运行器、监控线程、日志队列全部以类级字典保存在进程内存。[simulation_runner.py#L227-L238](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_runner.py#L227-L238)、[graph.py#L638-L819](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/api/graph.py#L638-L819)

**已确认。** `zep_lifecycle.py` 文档字符串明确说明其进程内锁"补充但不能替代多 worker 部署下的分布式锁"；`run.py` 以 `threaded=True` 启动单进程 Flask 开发服务器，Docker 镜像也直接运行 `npm run dev`。[backend/app/utils/zep_lifecycle.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/utils/zep_lifecycle.py#L1-L7)、[Dockerfile](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/Dockerfile)

**边界。** 本次未发现并发上限或同时运行仿真数量的限制；该结论基于运行器入口与状态存储结构，未逐一核查所有 API 分支。

### 知识图谱与 Agent 记忆强绑定 Zep Cloud，无法本地化，构成 Local 优先选型缺陷

**已确认。** `Config.validate()` 在缺少 `ZEP_API_KEY` 时拒绝启动，并显式拒绝 `ZEP_API_URL`，注释写明"MiroFish 仅连接 Zep Cloud"。种子文档切块、本体、实体关系、Agent 记忆全部写入 Zep Cloud 的 Standalone Graph；仿真过程中的 Agent 活动由 `zep_graph_memory_updater` 回写 Zep；ReportAgent 的检索工具（`search_graph`、`insight_forge`、`panorama_search`、`interview_agents`）全部读取 Zep。[backend/app/config.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/config.py#L82-L91)、[zep_tools.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/zep_tools.py#L457-L1270)

**已确认。** LLM 通过 OpenAI 兼容接口调用，`LLM_BASE_URL` 可指向任意兼容端点，因此可替换为本地模型；Zep 则是硬依赖，`zep-cloud==3.25.0` 被图谱构建、仿真准备、报告生成多个服务直接引用。[backend/pyproject.toml](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/pyproject.toml)

**反馈样本。** 维护者本人于 2026-01 开设"Zep 本地化实现方案交流专贴"（Issue #56），至 2026-11 仍开放；"Zep 免费计划 429 限流导致图谱构建失败"（#60）、"有没有开源替换 zep，消耗太快了"（#23）、"新增 openzep 可选支持"（#183，被标记重复关闭）反复出现。[Issue #56](https://github.com/666ghj/MiroFish/issues/56)、[Issue #60](https://github.com/666ghj/MiroFish/issues/60)

**选型缺陷。** 主体能力（知识层与记忆层）运行在云端，本地只承载流程编排与 OASIS 仿真进程；断网或 Zep 配额耗尽时核心流程不可用。剥离 Zep 需要重写图谱存储、检索与记忆回写三类服务，不是配置级替换。

### Windows 与 macOS 均可通过源码或 Docker 运行，但无安装包、无平台文档，依赖体量沉重

**已确认。** 官方只提供两种部署方式：源码部署（Node.js 18+、Python ≥3.11 ≤3.12、uv）与 Docker（`ghcr.io/666ghj/mirofish:latest`，映射 3000／5001 端口，挂载 `backend/uploads`）。没有原生安装包、桌面客户端或平台专属说明。[README Quick Start](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/README.md#-quick-start)

**已确认。** Windows 有明确的代码级处理：控制台 UTF-8 重配置、子进程 `PYTHONUTF8=1`、`taskkill /T` 进程树终止、SIGHUP 仅在 Unix 注册并注释 macOS／Linux。[run.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/run.py#L9-L18)、[simulation_runner.py#L909-L961](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_runner.py#L909-L961)

**边界。** macOS 没有专门文档或测试证据，仅由 Unix 路径覆盖；`camel-oasis` 带入 `torch`、`transformers`、`sentence-transformers`、`neo4j` 等共 185 个锁定包，安装体积与平台 wheel 可用性未在官方资料中说明。[backend/uv.lock](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/uv.lock)

**选型影响。** 两平台都不存在能力缺失，但"可运行"依赖用户自行准备 Python 3.11／3.12 环境并承担大型依赖下载；Docker 形态运行的是开发模式服务器，不适合作为常驻服务。

### 对外接口只有无鉴权的 REST 加前端轮询，没有 CLI、SDK 或流式通道

**已确认。** 系统边界只有 `/api/graph`（10 条路由）、`/api/simulation`（31 条）、`/api/report`（18 条）与 `/health`；前端为 Vue 3 + Vite + axios，以 2～3 秒 `setInterval` 轮询状态，没有 WebSocket 或 SSE。[backend/app/__init__.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/__init__.py#L56-L59)、[Step3Simulation.vue#L470-L474](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/frontend/src/components/Step3Simulation.vue#L470-L474)

**已确认。** API 层没有登录、令牌或权限校验，CORS 对 `/api/*` 开放 `origins: "*"`；开放 Issue #942 指出错误响应泄露完整 Python 堆栈、通配 CORS 与无限流。[backend/app/__init__.py#L46](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/__init__.py#L46)、[Issue #942](https://github.com/666ghj/MiroFish/issues/942)

**选型影响。** 外部系统可以直接调用 REST 创建 Project、触发仿真、获取报告，不需要模拟前端；但必须自行补齐鉴权与访问边界，并以轮询方式获知进度。

### 持久化全部为本地文件与 SQLite，无外部数据库或消息中间件

**已确认。** Project 元数据、提取文本、本体、配置、人设均为 JSON／文本文件；每个仿真目录下由 OASIS 生成 `twitter_simulation.db` 与 `reddit_simulation.db`（SQLite），动作日志为 `actions.jsonl`，另有 `simulation.log`、`state.json`、`run_state.json`。没有数据库服务、消息代理或对象存储依赖。[simulation_runner.py#L1375-L1404](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_runner.py#L1375-L1404)、[run_parallel_simulation.py#L519-L531](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/scripts/run_parallel_simulation.py#L519-L531)

**选型影响。** 调度最小核心（文件记录 + 子进程运行器）依赖极轻，可剥离；真正不可剥离的是云端 Zep。

### 产品处于早期阶段：三个 0.1.x Release 后主干持续演进但九个月未发版

**已确认。** 仓库创建于 2025-11-26，AGPL-3.0，2026-12-28 快照为 88,922 Star、13,442 Fork、119 个开放 Issue、164 个开放 PR。Release 仅 v0.1.0（2025-12-22）、v0.1.1（2026-01-22，新增 Docker）、v0.1.2（2026-03-07，Latest）；主干最新提交为 2026-10-02，之后未再发版。[Releases](https://github.com/666ghj/MiroFish/releases)

**边界。** Release 说明是 README 复述，没有变更日志；CI 只有打标签时构建 Docker 镜像，没有测试或 lint 门禁，Issue 区存在大量垃圾信息，维护者于 2026-07-20～21 批量关闭重复 Issue。Star 数只描述公开快照，不等同采用率。

## 调研目标

- 判断 MiroFish 是否持久拥有工作对象、依赖、状态与执行归属。
- 梳理 Project、Task、Simulation 的生命周期、分派与恢复方式。
- 核验 Windows 与 macOS 工作机部署、接入及平台差异。
- 明确本地、云端与混合形态及 Local 优先适配程度。
- 识别最小依赖、架构范式与私有化改造边界。

## 产品调研

### 产品定位与目标用户

MiroFish 自我定位为"简洁通用的群体智能引擎，预测万物"：从现实种子材料（新闻、政策草案、财报或小说）中提取实体与关系，在 OASIS 社交平台仿真中让大量带人设与记忆的 Agent 交互演化，再由 ReportAgent 对比仿真结果生成预测报告。官方将目标用户描述为宏观层面的决策者（政策、公关预演）与微观层面的个人用户（推演小说结局等创意沙盘）。[README Overview](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/README.md#-overview)

产品由盛大集团战略支持孵化，仓库首页指向 `mirofish.ai`，社区入口为 QQ 群、Discord 与 X；这些信息只说明运营主体与渠道，不影响部署判断。[README](https://github.com/666ghj/MiroFish#-join-the-conversation)

### 核心流程

**已确认。** 一次完整使用经历四个前端步骤，每一步对应后端一组 REST 调用：

1. **图谱构建**：创建 Project 并上传 PDF／MD／TXT，LLM 生成本体（实体类型与属性），文本切块后写入 Zep Cloud Standalone Graph。此步在 Flask 进程内以守护线程执行，进度通过内存 Task 记录并由前端轮询。[graph.py#L638-L819](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/api/graph.py#L638-L819)
2. **环境搭建**：从 Zep 读取实体，生成 Agent 人设，由配置生成器产出仿真参数；用户可下载脚本与配置。[simulation.py#L389-L1427](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/api/simulation.py#L389)
3. **开始模拟**：启动 Twitter／Reddit 双平台并行子进程，前端每 2～3 秒轮询运行状态、动作流与时间线；仿真活动实时回写 Zep。[simulation.py#L1501-L2118](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/api/simulation.py#L1501)
4. **报告生成与深度互动**：ReportAgent 以 ReAct 循环调用 Zep 检索工具（图谱搜索、洞察锻造、全景搜索、Agent 采访）生成分段报告，用户可持续对话。[report_agent.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/report_agent.py#L1-L10)

流程严格线性：后端通过 Project 状态字段校验前置步骤，未构建图谱的 Project 不能进入仿真准备。

### 功能地图与边界

| 功能域 | 当前可用 | 边界 |
| --- | --- | --- |
| 种子解析与图谱构建 | 本体生成、文本切块、Zep 图谱写入、图谱删除 | 依赖 Zep Cloud；单文件上限 50MB |
| 仿真环境 | 人设生成、配置生成、脚本下载 | 参数由 LLM 生成，可手工编辑 |
| 仿真运行 | 双平台并行、停止、动作流、时间线、Agent 统计、帖子与评论查询 | 无暂停恢复、无断点续跑、重启即终止 |
| 深度互动 | 单个／批量／全体 Agent 采访、采访历史 | 采访记录存于本地 SQLite |
| 报告 | 分段生成、工具检索、对话式追问 | 依赖 LLM 与 Zep；生成在内存 Task 中跟踪 |
| 多语言 | 中英文界面与日志 | 不影响架构 |

**当前证据未发现。** 没有多用户、工作区隔离、权限、配额、定时触发、Webhook、外部系统对接或编程接口（CLI／SDK／MCP）。README 提及的金融、时政示例标注为"陆续更新中"，属于规划而非已发布能力。

### 维护状态与版本演进

**已确认。** 三个 Release 的方向性变化：v0.1.0 建立源码部署与四步流程；v0.1.1 回应 Issue #5 新增 Docker 部署与国内镜像加速，并加入盛大品牌标识；v0.1.2 新增在线 Demo 与《红楼梦》演示。主干在 v0.1.2 之后持续合入（最新提交 2026-10-02，内容为更新 Star 历史图），但没有新的 Release。[Releases](https://github.com/666ghj/MiroFish/releases)

**边界。** 本次未逐条比对主干与 v0.1.2 的差异，主干是否已包含行为变化需另行核对；没有变更日志可用。

### 生态与反馈

**已确认。** 仿真引擎为 CAMEL-AI 的 OASIS（`camel-oasis==0.2.5`、`camel-ai==0.2.78`），记忆层为 Zep Cloud SDK，前端为 Vue 3，均为开源或公开服务依赖，没有插件或扩展机制。[backend/pyproject.toml](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/pyproject.toml)

**反馈样本（按评论数排序的 Issue 抽样，截至 2026-12-28）：**

- **Zep 云端依赖与配额**是最高频主题：#56（维护者开贴，开放）、#60、#23、#183、#156 均指向希望本地化或跳过 Zep。
- **长流程稳定性**：#444"polling forever"（22 评论）、#174 环境搭建卡住或超时（17 评论）、#688 请求断点续跑（开放）、2026-12-09 新报"图谱构建切块死循环"。
- **LLM 接口兼容**：#299、#339、#180 为不同 OpenAI 兼容端点下本体生成 JSON 解析失败导致 500。
- **费用与配额**：#496 报告生成 402、#257 Agent 采访 504。
- **安全**：#942 指出堆栈泄露、通配 CORS、无限流（开放）。
- **工程门禁**：2026-12-14 Issue 指出 PR 不运行任何检查；#779 指出生成的配置字段未被运行器读取。

单个 Issue 不代表普遍反馈；Issue 区混有大量无关内容，上述主题只反映有技术内容的样本。

## 技术架构调研

### 系统全貌与运行形态

**已确认。** MiroFish 是一个单机 Web 应用，由三个本地部分和两个外部云服务组成：

| 部分 | 运行位置 | 技术 |
| --- | --- | --- |
| 前端 | 工作机，端口 3000 | Vue 3 + Vite，开发服务器 |
| 后端 API | 工作机，端口 5001 | Flask（`threaded=True` 开发服务器），单进程 |
| 仿真子进程 | 工作机，由后端按需拉起 | `run_parallel_simulation.py`，内嵌 OASIS 引擎 |
| LLM API | 云端（可指向本地兼容端点） | OpenAI 兼容协议，默认阿里百炼 qwen-plus |
| Zep Cloud | 云端 | Standalone Graph、图检索、记忆 |

**已确认。** 前后端不是必须分离部署：Docker 形态在单容器内以 `npm run dev` 同时启动两者；源码形态由根目录 `package.json` 的 `concurrently` 并行启动。[package.json](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/package.json)

**架构推导。** 前端只是后端 REST 的消费者，没有本地业务逻辑；后端是唯一的编排与状态持有者。因此"桌面客户端是否只是壳"的问题在 MiroFish 上表现为：本地 Web 应用本身是完整的流程编排层，但知识层完全在 Zep Cloud。

### 主要组件与核心链路

**已确认。** 后端组件按职责分为四组：

- **API 蓝图**：`graph.py`（项目、本体、图谱）、`simulation.py`（准备、启动、停止、状态、动作、采访）、`report.py`（报告与对话）。
- **流程服务**：`graph_builder`（切块、写 Zep）、`ontology_generator`、`oasis_profile_generator`、`simulation_config_generator`、`simulation_manager`（仿真元数据）、`simulation_runner`（子进程与运行态）、`report_agent`。
- **Zep 适配**：`zep.py`（客户端与重试）、`zep_tools.py`（检索工具）、`zep_entity_reader`、`zep_graph_memory_updater`（仿真回写）、`zep_lifecycle`（进程内图锁）。
- **模型**：`Project`（文件持久化）、`Task`（内存）。

**已确认。** 核心链路"启动一次仿真"穿过以下边界：

1. 前端 `POST /api/simulation/start` → Flask 请求线程。
2. `SimulationRunner.start_simulation` 校验 `run_state.json`，组装命令行，`Popen` 拉起子进程（跨进程边界）。
3. 守护线程 `_monitor_simulation` 轮询子进程与 `actions.jsonl`，更新内存态并落盘 `run_state.json`，同步 `state.json`。
4. 子进程内 OASIS 引擎调用 LLM API（跨网络边界）决定每个 Agent 动作，写入本地 SQLite。
5. `ZepGraphMemoryManager` 将动作回写 Zep Cloud（跨网络边界）。
6. 前端每 2～3 秒 `GET /api/simulation/<id>/run-status` 与 `/actions` 获取进度。
7. 进程退出后监控线程判定 `completed` 或 `failed`，释放资源。

[simulation.py#L1501](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/api/simulation.py#L1501)、[simulation_runner.py#L371-L620](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_runner.py#L371-L620)

**关键约束。** 仿真推进本身对后端是黑盒：后端只通过退出码、日志文件与 SQLite 判定结果。唯一的反向控制是 `simulation_ipc.py` 提供的基于文件系统的命令／响应通道，仅用于运行中采访 Agent 与关闭环境：Flask 写入 `commands/`，子进程轮询并写入 `responses/`，Flask 再轮询读取。[simulation_ipc.py#L1-L8](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_ipc.py#L1-L8)

### 主要依赖

| 依赖 | 类型 | 能否剥离 |
| --- | --- | --- |
| Zep Cloud（`zep-cloud==3.25.0`） | 运行时硬依赖，云端 | 否，启动校验强制 |
| OpenAI 兼容 LLM | 运行时硬依赖，云端或本地 | 可指向本地兼容端点 |
| `camel-oasis`／`camel-ai` | 仿真引擎硬依赖，本地 | 否，产品核心 |
| `torch`、`transformers`、`sentence-transformers` | 由 camel 系带入，本地 | 随引擎存在 |
| Flask、flask-cors、httpx、PyMuPDF | 基础库，本地 | 随代码存在 |
| Node.js 18+、Python 3.11～3.12、uv | 构建与运行环境 | 否 |

**边界。** 上表只列影响安装与运行的能力级依赖，不是完整依赖树；`neo4j` 出现在锁文件中但本次未核验其是否在运行时被使用。

### 接口形态

**已确认。** 系统边界接口只有 HTTP REST，全部挂在 `/api/*` 下，另有 `/health`。三类接口语义：

- **客户端创建或管理对象**：Project、仿真、报告的创建、查询、删除、停止。
- **客户端轮询进度**：`prepare/status`、`profiles/realtime`、`config/realtime`、`run-status`、`run-status/detail`。
- **客户端触发执行**：`start`、`stop`、`interview`、报告生成。

**当前证据未发现。** 没有 CLI、SDK、MCP、Webhook、gRPC、WebSocket 或 SSE。没有鉴权、准入或权限模型；CORS 允许任意来源。

### 持久化方式

| 状态 | 位置 | 持有者 | 形态 |
| --- | --- | --- | --- |
| Project 元数据与文件 | `backend/uploads/projects/<id>/project.json` 及同目录 | `ProjectManager` | 本地 JSON／文件 |
| 仿真元数据 | `backend/uploads/simulations/<id>/state.json` | `SimulationManager` | 本地 JSON |
| 仿真运行态 | 同目录 `run_state.json` | `SimulationRunner` | 本地 JSON |
| 社交平台数据 | 同目录 `twitter_simulation.db`、`reddit_simulation.db` | OASIS 子进程 | 本地 SQLite |
| 动作日志 | 同目录 `actions.jsonl`、`simulation.log` | 子进程写、后端读 | 本地文件 |
| Task 进度 | Flask 进程内存 | `TaskManager` | 不持久 |
| 子进程句柄、监控线程、日志队列 | Flask 进程内存 | `SimulationRunner` 类属性 | 不持久 |
| 知识图谱、实体、Agent 记忆、仿真回写 | Zep Cloud | 云端服务 | 云端 |

**已确认。** 没有数据库服务、迁移或事务；一致性依赖先写内存再落盘的顺序，以及进程内的 `threading.Lock`。

### 通信方式

**已确认。** 前端与后端为同步 HTTP 请求加定时轮询，没有推送通道。后端与仿真子进程之间以文件为媒介：正向由配置文件与命令目录传递，反向由日志文件、SQLite 与响应目录传递，双方各自轮询；没有管道、socket 或共享内存通道。后端与 Zep、LLM 为出站 HTTPS 同步调用，`zep.py` 提供重试封装。

**边界。** 断线恢复完全依赖前端重新轮询；后端重启后前端可重新读取落盘状态，但运行中的子进程已被清理。

### 任务队列

**已确认。** 没有任务队列。`SimulationRunner` 中的 `Queue()` 是线程间传递日志行的内存队列，与任务领取无关。并发协调只体现在每个仿真的 `_finalization_lock`，用于让停止操作与监控线程的收尾互斥，不涉及多执行者竞争。[simulation_runner.py#L241-L246](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_runner.py#L241-L246)

**选型影响。** 领取、租约、超时回收、重试、失败转移全部不存在；若要作为被调度节点，这些语义必须由外部调度器提供，MiroFish 只接受"启动／停止／查询"三类指令。

### 部署形态

#### 工作机安装（Windows / macOS）

**Windows 安装方式与入口**

- 源码：安装 Node.js 18+、Python 3.11 或 3.12、uv；复制 `.env.example` 为 `.env` 并填入 `LLM_API_KEY`、`ZEP_API_KEY`；执行 `npm run setup:all` 后 `npm run dev`，浏览器访问 `http://localhost:3000`。
- Docker：`docker compose up -d`，镜像 `ghcr.io/666ghj/mirofish:latest`，需要本机 Docker Desktop。
- 入口为终端启动的 `npm run dev`，没有服务注册、开始菜单项或托盘程序。
- 代码级 Windows 适配：UTF-8 控制台与子进程环境、`taskkill /T` 终止进程树、不注册 SIGHUP。[run.py#L9-L18](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/run.py#L9-L18)

**macOS 安装方式与入口**

- 安装步骤与 Windows 完全相同，官方文档没有 macOS 专属说明。
- 进程管理走 Unix 路径：`start_new_session=True` 加 `os.killpg`，信号处理注册 SIGHUP；源码注释明确提到 macOS。[simulation_runner.py#L1579](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_runner.py#L1579)

**依赖、权限与网络要求**

- 两平台共同要求：Node.js 18+、Python 3.11～3.12、uv、可访问的 LLM API 端点与 Zep Cloud（`api.getzep.com`）出站 HTTPS。
- 不需要管理员权限、系统服务或入站端口；后端默认监听 `0.0.0.0:5001`，前端 `3000`。
- 安装体量：`uv.lock` 锁定 185 个包，包含 `torch`、`transformers`、`sentence-transformers`；官方未说明是否需要 GPU 或具体磁盘占用。

**升级与卸载**

- 升级方式为拉取主干或拉取最新镜像；没有版本迁移脚本，`project.json` 结构变更的兼容性未在资料中说明。
- 卸载为删除源码目录（含 `backend/uploads` 下全部项目与仿真数据）或删除容器与挂载目录；不写注册表、不创建系统服务。

#### 主体功能运行位置

**已确认。** 主体功能运行在**混合环境**：流程编排、文件持久化、OASIS 仿真进程在 PC 本地；知识图谱、实体与关系存储、Agent 记忆、仿真结果回写、报告检索全部在 Zep Cloud；Agent 决策与报告生成依赖 LLM API。

**Local 优先适配判断。** 不满足 Local 优先：

- 知识层无法本地化，启动校验明确拒绝自托管 Zep。
- 断网后除 `/health` 外的任何流程都不可用；Zep 配额耗尽时图谱构建与报告生成失败（#60、#496）。
- LLM 可替换为本地兼容端点，这是唯一可以完全本地化的云端依赖。

**选型缺陷。** 云端承担核心能力（知识图谱与记忆），本地形态在缺少 Zep Cloud 时不完整。

#### 云端形态

**Zep Cloud**

- **职责边界**：Standalone Graph 存储（实体、边、时序记忆）、混合检索（语义 + BM25）、图统计，以及作为 ReportAgent 工具的数据源。
- **核心组件与依赖**：MiroFish 侧为 `zep-cloud==3.25.0` SDK；云端内部组件未公开，本次不展开。
- **接口**：出站 HTTPS，由 `zep.py` 封装客户端、重试与分页；`zep_tools.py` 暴露 `search_graph`、`get_all_nodes`、`get_entities_by_type`、`get_simulation_context`、`insight_forge`、`panorama_search`、`interview_agents` 等操作。
- **持久化与通信**：图谱数据持久在 Zep 侧；MiroFish 本地只保存 `graph_id` 引用。仿真进行中由 `zep_graph_memory_updater` 持续写入，停止时需等待写入排空。
- **部署或托管形态**：SaaS，按月免费额度；不可自托管（代码明确拒绝 `ZEP_API_URL`）。
- **数据边界**：离开工作机的数据包括种子文档切块、本体、实体关系、Agent 人设、仿真动作、采访结果与报告检索请求。
- **权限与故障影响**：仅以 `ZEP_API_KEY` 鉴权；Zep 不可达或配额耗尽时，图谱构建、仿真准备（需读取实体）、记忆回写与报告生成全部失败。

[config.py#L82-L91](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/config.py#L82-L91)、[zep_tools.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/zep_tools.py#L457-L1270)

**LLM API**

- 通过 OpenAI 兼容协议调用，用于本体生成、人设生成、配置生成、Agent 动作决策、报告生成；可配置可选的"加速模型"分离部分负载。
- 职责是推理，不持久化业务状态；`LLM_BASE_URL` 可指向本地端点。[.env.example](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/.env.example)

### 架构范式与改造边界

**已确认。** 架构范式为"单进程编排器 + 按需子进程 + 文件持久化 + 云端知识层"，没有中心特权调度服务、分布式任务池或执行者池。Agent 在 MiroFish 中是仿真对象（OASIS 人设），不是可被分派工作的执行者；系统不会选择、唤起或重新唤起任何 Agent 去完成 Task。

**合理推导。** 若要把仿真封装为普通调度节点，需要外部系统提供：触发（替代前端点击）、状态轮询（`run-status`）、结果提取（报告文件／SQLite）、失败判定（`failed` 状态或进程退出）、重试（从头重跑）。MiroFish 自身在这些环节不提供持久任务状态、依赖解析或执行归属，因此封装后不等价于调度能力。

**依赖剥离评估。**

- 可剥离：文件持久化、子进程运行器、REST 接口——与调度最小核心重叠部分很薄，接入成本低。
- 不可剥离：Zep Cloud 渗透 `graph_builder`、`zep_entity_reader`、`zep_tools`、`zep_graph_memory_updater`、`report_agent` 与仿真准备接口，替换需要重建图谱存储、混合检索与记忆回写三类能力。
- 许可证：AGPL-3.0，修改后对外提供网络服务需开放源码；私有化改造需评估合规成本。

## 未决项与证据边界

- **macOS 实际运行验证**：本次只有源码层面的 Unix 路径证据，没有在 Apple silicon 或 Intel Mac 上安装运行的记录；`torch` 等 wheel 在 macOS 上的可用性未核验。
- **Windows 大型依赖安装**：`camel-oasis` 依赖链在 Windows 上的安装成功率与耗时没有官方说明，社区 Issue 未抽样到相关报告。
- **并发上限**：未发现同时运行仿真的数量限制，但未逐一核查 `start` 接口的全部分支。
- `neo4j` 出现在 `uv.lock` 中，是否在运行时被引用未核验。
- **主干与 v0.1.2 差异**：主干最后提交晚于最新 Release 七个月，行为是否变化未比对。
- **Zep Cloud 内部架构**：作为第三方 SaaS，其内部组件、持久化与部署不在本次可验证范围。
- **Docker 镜像实际内容**：本次只读了 Dockerfile 与 compose 文件，未拉取镜像验证。
- 源码证据均来自 `main` 快照 `7657031`，不代表其他分支或未来版本。
- Issue 反馈为按评论数排序的抽样，Issue 区含有大量无关内容，不能代表整体用户分布。

## 后续验证建议

1. 在 Windows 与 macOS 上分别按源码步骤完成一次安装与小于 5 轮的仿真，记录依赖安装耗时、磁盘占用、是否需要 GPU，以及 `npm run dev` 之外是否有常驻运行方式。
2. 断开 Zep Cloud 访问后逐一调用图谱构建、仿真准备、报告生成接口，确认失败形态与错误信息，验证 Local 优先缺陷的实际边界。
3. 在仿真运行中重启后端，确认 `cleanup_all_simulations` 的终态标记与前端恢复表现，核对是否存在状态文件与实际进程不一致的情况。
4. 比对 `main` 与 `v0.1.2` 的差异，确认主干是否引入对象结构或接口变化。
5. 评估以本地 OpenAI 兼容端点替换 LLM 后，本体生成与配置生成的 JSON 解析稳定性（对应 Issue #299、#339）。
