/**
 * ChatGPT Desktop 原生工具的入参及 Project 数据类型。
 * 工具均声明返回 Promise<CallToolResult>；本文件不另造该宿主类型。
 * 类型注解不执行运行时校验；调用时以当前注入定义为准。
 */

/** `mcp__codex_app__list_projects` 的入参；传空对象。 */
export type ListProjectsArgs = Record<string, never>;

/** list_projects 的 JSON 数据，位于 CallToolResult.content 的 text 块中。 */
export interface ListProjectsResult<TProject extends Project = Project> {
  schemaVersion: 2;
  projects: TProject[];
}

export interface Project {
  /** 供 `create_thread` 使用的 Project ID。 */
  projectId: string;
  projectKind: "local" | "remote" | "chatgpt";
  label: string;
  path?: string;
  /** Project 根目录列表。 */
  rootPaths?: string[];
  hostId: string | null;
  hostDisplayName: string | null;
  isGitRepository?: boolean;
}

/** 参数枚举以注入定义为准；具体可用值还受所选模型约束。 */
export type Thinking =
  | "none"
  | "minimal"
  | "low"
  | "medium"
  | "high"
  | "xhigh"
  | "max"
  | "ultra";

/** 与 thinking 独立；实际可用速度取决于目标模型、套餐和权限。 */
export type ThreadSpeed = "standard" | "fast" | "ultrafast";

export type WorktreeStartingState =
  | { type: "working-tree" }
  | {
      type: "branch";
      branchName: string;
      onMissing?: "error" | "create-branch";
    };

export type ProjectEnvironment =
  | { type: "local" }
  | { type: "worktree"; startingState?: WorktreeStartingState };

export type CreateThreadTarget =
  | {
      type: "project";
      projectId: string;
      environment: ProjectEnvironment;
    }
  | { type: "projectless"; directoryName?: string };

/** `mcp__codex_app__create_thread` 的完整入参。 */
export interface CreateThreadArgs {
  title?: string;
  prompt: string;
  target: CreateThreadTarget;
  /** 仅用户明确指定模型时传入；省略时使用目标默认值。 */
  model?: string;
  /** 需使用 Thinking 枚举中且所选模型支持的值。 */
  thinking?: Thinking;
  /** 仅用户明确要求速度时传入；从首次 turn 起生效。 */
  speed?: ThreadSpeed;
}

/** 当前项目使用的 local Project 子集；不代表原生接口只有这一种 target。 */
export interface CreateLocalProjectThreadArgs
  extends Omit<CreateThreadArgs, "target"> {
  target: {
    type: "project";
    projectId: string;
    environment: {
      type: "local";
    };
  };
}

/** `mcp__codex_app__list_threads` 的完整入参。 */
export interface ListThreadsArgs {
  /** recent 为默认模式，除 mode 外只传 limit；其余筛选参数用于 history。 */
  mode?: "recent" | "history";
  /** 1–50。 */
  limit?: number;
  /** 仅 history 模式。 */
  source?: "codex" | "chatgpt";
  /** 仅 history 模式的 Codex 来源；ChatGPT 来源省略。 */
  hostId?: string;
  /** 来自 list_projects 的私有 ChatGPT Project ID；recent 模式不传。 */
  projectId?: string;
  /** 仅 history 模式，默认 false。 */
  archived?: boolean;
  /** 仅 history 模式，沿用相同分页条件下返回的 nextCursor。 */
  cursor?: string;
}

/** `mcp__codex_app__read_thread` 的完整入参。 */
export interface ReadThreadArgs {
  threadId: string;
  hostId?: string;
  cursor?: string;
  /** false 时仅取元数据。 */
  includeTurns?: boolean;
  /** 使用上次结果的 nextItemCursor 读取同一 turn 的更多条目。 */
  itemCursor?: string;
  /** 1–100；默认 32，传 itemCursor 时默认 100。 */
  itemLimit?: number;
  /** 1–10，默认 1。 */
  turnLimit?: number;
  includeOutputs?: boolean;
  /** 0–20,000，默认 2,000。 */
  maxOutputCharsPerItem?: number;
}

/** `mcp__codex_app__send_message_to_thread` 的完整入参。 */
export interface SendMessageToThreadArgs {
  threadId: string;
  prompt: string;
  /** ChatGPT 来源省略。 */
  hostId?: string;
  /** 以下两个覆盖字段仅适用于 Codex Thread；省略时沿用目标设置。 */
  model?: string;
  thinking?: Thinking;
}

export interface WaitThreadTarget {
  threadId: string;
  hostId?: string;
  afterCursor?: string;
}

/** 初始化中的 Thread；不能把 clientThreadId 当成正式 threadId。 */
export interface WaitInitializingThreadTarget {
  clientThreadId: string;
}

/** `mcp__codex_app__wait_threads` 的完整入参。 */
export interface WaitThreadsArgs {
  /** 两种数组分支不可混用；不能等待调用方当前 Thread。 */
  targets: WaitThreadTarget[] | WaitInitializingThreadTarget[];
  /** 0–120000；0 用于即时快照。 */
  timeoutMs?: number;
}

/** `mcp__codex_app__set_thread_speed` 的入参。 */
export interface SetThreadSpeedArgs {
  threadId: string;
  hostId?: string;
  speed: ThreadSpeed;
}
