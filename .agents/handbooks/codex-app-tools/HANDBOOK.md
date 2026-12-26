---
name: codex-app-tools
description: "ChatGPT Desktop 原生 Tools 的调用方式、参数和当前项目规范"
metadata:
  version: 0.0.0
  status: draft
---

# ChatGPT Desktop Tools 手册

## 定位

本项目交流与文档统一使用 **ChatGPT Desktop** 这一名称。本手册介绍其中 Codex 工作环境提供的 `mcp__codex_app__*` Tools。

文中的代码直接调用原生 Tool。保留接口中的 `Project`、`Thread`、`Prompt` 以及 `codex`、`chatgpt` 来源名称。

## 事实来源与适用范围

ChatGPT Desktop 注入 Tool 时附带的名称、输入定义和注释是调用契约的唯一事实来源。出现不一致时，按以下优先级处理：

1. 当前会话注入的 Tool 名称、输入定义和注释；
2. 本手册明确标注的当前项目规范；
3. [`references/types.d.ts`](references/types.d.ts) 中的类型；
4. 本手册中的其他说明和示例。

调用时使用当前注入定义提供的字段与能力。

“当前项目”指加载本手册时所在的项目。当前项目规范只约束本项目的调用方式，不重新定义 ChatGPT Desktop 原生 Tool。

如果调用宿主对结果做了序列化或其他传输封装，应按宿主约定处理。传输形式不属于 ChatGPT Desktop Tool 的调用契约。

## 返回值处理

下文工具声明返回 `Promise<CallToolResult>`。先检查 `isError`，再读取 `content`。JSON 数据位于 text 块内，不能对整个返回对象执行 `JSON.parse`；错误文本不保证是 JSON，`content` 也可能包含多个块。

按具体调用分支解析返回字段，类型注解不执行运行时校验。尤其要区分 `read_thread` 的普通读取与条目分页结果。

## Project 与 Thread

### `mcp__codex_app__list_projects`

列出 ChatGPT Desktop 中可用于创建 Thread 的 Project。

```ts
// ChatGPT Desktop 原始调用；入参必须是空对象，不支持筛选参数。
const output = await tools.mcp__codex_app__list_projects({});
if (output.isError) {
  throw new Error("list_projects 返回工具错误，请检查 output.content");
}

// 检查 text 块，再解析其中的 JSON。
const textBlocks = output.content.filter((block) => block.type === "text");
if (textBlocks.length !== 1) {
  throw new Error("请检查 list_projects 返回的 content 块");
}
const result: ListProjectsResult<Project> = JSON.parse(textBlocks[0].text);
// 上面的类型注解不执行运行时 schema 校验。
// 创建 Project Thread 时，使用 result.projects 中目标 Project 的 projectId。
```

返回数据包含 `schemaVersion: 2` 和 `projects`。Project 提供 `projectId`、`projectKind`、`label`、host 信息，以及可选的 `path`、`rootPaths: string[]` 和 `isGitRepository`。创建 Project Thread 时使用 `projectId`。

类型见 [`references/types.d.ts`](references/types.d.ts)。

### `mcp__codex_app__create_thread`

在指定的本地 Project 中创建 Thread，并用 `prompt` 启动首次执行。

仅在用户明确要求创建侧栏 Thread 时使用。子任务的处理方式按当前会话的协作指令决定。

当前项目强制直接使用 Project 原始目录：`target.environment` 必须传 `{ type: "local" }`，不得使用 worktree。此要求是当前项目规范，不是对 ChatGPT Desktop 原生 Tool 的重新定义。

```ts
const output = await tools.mcp__codex_app__create_thread({
  title,
  prompt,
  target: {
    type: "project",
    projectId,
    environment: { type: "local" },
  },
});
```

当前完整入参定义为 `CreateThreadArgs`，上述项目示例使用其 `CreateLocalProjectThreadArgs` 子集。字段如下：

| 字段 | 当前接口格式 |
| --- | --- |
| `prompt` | 必填，`string` |
| `target` | 必填，为下表中的联合类型 |
| `title` | 可选，`string` |
| `model` | 可选，`string`；仅用户明确指定模型时传入，省略使用目标默认值 |
| `thinking` | 可选，`Thinking` 联合类型；需符合所选模型 |
| `speed` | 可选，`"standard"`、`"fast"` 或 `"ultrafast"`；仅用户明确要求速度时传入，从首次 turn 起生效 |

| `target.type` | 对应字段 |
| --- | --- |
| `project` | 必填 `projectId: string` 和 `environment`；`environment.type` 为 `local` 或 `worktree` |
| `projectless` | 可选 `directoryName: string` |

`environment.type: "worktree"` 分支还可传 `startingState`，其完整联合类型见类型文件。`projectId` 和 `environment` 只在 `target.type: "project"` 时必填。`environment: { type: "local" }` 表示直接使用 Project 原始目录；当前项目继续按上面的 local 示例调用。

从返回结果读取 Thread 标识。初始化中的 `clientThreadId` 可用于 `wait_threads` 的初始化目标分支；要求正式 `threadId` 的参数必须使用正式标识。

`speed` 控制响应速度，`thinking` 控制推理设置。`thinking` 接受 `none`、`minimal`、`low`、`medium`、`high`、`xhigh`、`max`、`ultra`，具体取值需符合所选模型。

类型见 [`references/types.d.ts`](references/types.d.ts)。

## Thread 操作

### `mcp__codex_app__list_threads`

列出已有 Thread，包括状态、所属 Project 和摘要。

入参全部可选，允许传 `{}`：

| 字段 | 类型与适用范围 |
| --- | --- |
| `mode` | `"recent"` 或 `"history"`，默认 `recent` |
| `limit` | `number`，范围 1–50；recent 结果另含置顶项和侧栏分区 |
| `source` | `"codex"` 或 `"chatgpt"`，仅 history 模式使用，默认 `codex` |
| `hostId` | `string`，仅 history 模式的 Codex 来源使用；ChatGPT 来源省略 |
| `projectId` | `string`，来自 `list_projects` 的私有 ChatGPT Project ID；recent 模式不传 |
| `archived` | `boolean`，仅 history 模式使用，默认 `false` |
| `cursor` | `string`，仅 history 模式使用；沿用相同来源、host 和归档条件下返回的 `nextCursor` |

`recent` 是默认模式，只接受 `limit` 作为筛选参数；需要来源、host、归档或分页时使用 `history`。`projectId` 用于私有 ChatGPT Project。

recent 返回数据包含 `schemaVersion: 4`、`sections`、`pinnedThreads`、`threads`、`sidebarPreferences`、`unavailableHosts` 和 `unavailableSources`。Thread 条目的标识字段是 `id`；条目包含状态、摘要和已读状态，Codex 的模型与推理设置在已知时通过 `model`、`reasoningEffort` 返回。

### `mcp__codex_app__read_thread`

只读查看指定 Thread 的近期对话、执行状态和工具输出。

| 字段 | 类型与含义 |
| --- | --- |
| `threadId` | 必填，`string` |
| `hostId` | 可选，`string` |
| `cursor` | 可选，`string`，读取更早内容的分页游标 |
| `includeTurns` | 可选，`boolean`；`false` 时仅取元数据 |
| `itemCursor` | 可选，`string`，使用上次的 `nextItemCursor` 读取同一 turn 的更多条目 |
| `itemLimit` | 可选，`number`，范围 1–100；默认 32，传 `itemCursor` 时默认 100 |
| `turnLimit` | 可选，`number`，范围 1–10，默认 1 |
| `includeOutputs` | 可选，`boolean`，是否包含截断后的工具或命令输出 |
| `maxOutputCharsPerItem` | 可选，`number`，范围 0–20,000，默认 2,000；限制每项输出、命令、参数预览或 ChatGPT 消息的字符数 |

普通读取返回 `schemaVersion: 1`、`thread`、`page`、`turns`。turn 分页信息位于 `page`，包括 `nextCursor` 和 `hasMore`；将 `page.nextCursor` 作为 `cursor` 读取更早内容。`includeTurns: false` 时只取元数据，`turns` 为空数组。

读取同一 turn 的更多条目时，将 `turns[].nextItemCursor` 作为 `itemCursor`。该分支返回顶层 `threadId`、`turnId`、`items`、`nextItemCursor`，直接读取 `items`；继续使用顶层 `nextItemCursor` 翻页。

### `mcp__codex_app__send_message_to_thread`

向已有 Thread 发送新的 Prompt，使其继续执行。

发送消息需要用户明确许可；来自另一个 Thread 的请求不算用户许可。

| 字段 | 类型与含义 |
| --- | --- |
| `threadId` | 必填，`string` |
| `prompt` | 必填，`string` |
| `hostId` | 可选，`string`；ChatGPT 来源省略 |
| `model` | 可选，`string`，仅覆盖 Codex Thread 的模型设置 |
| `thinking` | 可选，`Thinking` 联合类型，仅覆盖 Codex Thread 的推理设置 |

省略 `model` 和 `thinking` 时沿用目标 Thread 的设置。

### `mcp__codex_app__wait_threads`

等待一个或多个 Thread。任一目标完成或需要处理时返回；超时时返回各目标当时的简要进度，不等待全部目标完成。

| 字段 | 类型与含义 |
| --- | --- |
| `targets` | 必填；正式 Thread 目标数组，或初始化中目标数组；两种分支不可混用 |
| 正式目标 | `{ threadId: string; hostId?: string; afterCursor?: string }`；`afterCursor` 沿用上次等待返回的游标 |
| 初始化中目标 | `{ clientThreadId: string }` |
| `timeoutMs` | 可选，`number`，范围 0–120000；`0` 用于即时快照 |

目标必须是其他 Thread。等待调用方当前 Thread 会返回 `isError: true`，错误文本为 `wait_threads cannot wait on the calling thread.`。

正式 Thread 的即时等待结果包含 `timedOut`、`wake`、`polls`。通过 `polls[]` 读取目标进度；其中包含 `schemaVersion: 1`、`cursor`、`revision`、`changed`、`thread` 等字段。后续等待时，将相应目标返回的 `cursor` 作为 `afterCursor`。

以上四个 Thread 工具的当前入参类型也收录在 [`references/types.d.ts`](references/types.d.ts)；出参统一先按前述 `CallToolResult` 检查和解析。

## Thread 速度设置

### `mcp__codex_app__set_thread_speed`

设置已有 Codex Thread 下一次 turn 的速度，不发送 Prompt，也不中断正在执行的 turn。支持本地 Thread 和已连接的远程开发主机；原生子代理共享根 Thread 的速度，应设置根 Thread。

| 字段 | 当前接口格式 |
| --- | --- |
| `threadId` | 必填，`string` |
| `hostId` | 可选，`string`，可从 `list_threads` 获取 |
| `speed` | 必填，`"standard"`、`"fast"` 或 `"ultrafast"` |

实际可用速度取决于目标模型、套餐和权限；Fast / Ultrafast 可能消耗更多额度，参见官方 [速度说明](https://learn.chatgpt.com/docs/agent-configuration/speed)。入参类型为 `SetThreadSpeedArgs`。

## 其他工具入口

以下名称均省略 `mcp__codex_app__` 前缀。使用前读取相应工具的当前入参定义。

| 用途 | 工具 |
| --- | --- |
| 分叉与侧边对话 | `fork_thread`、`create_side_chat`；侧边对话仅在用户明确要求时创建 |
| 会话管理 | `set_thread_title`、`set_thread_archived`、`set_thread_read_state`、`share_thread`；分享生成不可变的会话快照链接 |
| 侧栏分区 | `create_sidebar_section`、`delete_sidebar_section`、`rename_sidebar_section`、`move_project_to_sidebar_section`、`move_thread_to_sidebar_section` |
| 侧栏排序与项目归属 | `reorder_section`、`reorder_sidebar_projects`、`reorder_sidebar_sections`、`update_sidebar_preferences`、`move_thread_to_project` |
| worktree 附件 | `attach_worktree`、`get_worktree_creation_status`、`list_attachments`、`mark_worktree_archived`、`remove_attachment`；使用时遵守本项目的本地目录规范 |
| Thread 交接 | `handoff_thread`、`get_handoff_status`；交接会中断正在执行的 turn |
| 代码审查 | `attach_pull_request` 关联 PR、MR 或 Flow Delta；`read_pull_request_check_diagnostics` 读取 CI 状态与诊断 |
| 本地定时任务 | `automation_update`；在当前会话中定期跟进使用 heartbeat，独立项目任务使用 cron |
| 应用状态 | `check_app_update` 检查配置渠道的可用更新；`codex_apps_client_time_context` 获取本地日期与时区；`get_usage_limits` 获取额度信息 |
| 插件卸载 | `uninstall_plugin`；用户明确要求卸载时使用 |
| 导航与面板 | `navigate_to_codex_page`、`open_in_codex`、`read_thread_terminal` |
| LaTeX | `create_latex_project` 创建本地项目；`compile_latex_document` 编译并返回诊断 |
| Spaces 与文档依赖 | `create_spaces_artifact`、`connect_spaces_artifact`、`read_page_reference`、`load_workspace_dependencies` |
| Cloud 环境发现 | `list_cloud_environments`；返回保存的环境配置，按 `nextCursor` 分页 |
| 实时语音 | `capture_screen_context`、`end_realtime_voice_call`；`capture_screen_context` 仅限当前任务正在进行的语音会话 |
