# Preset Codex Plugin

A minimal static whiteboard demo for checking how Codex Desktop presents an
MCP App. A successful tool call, or a host mode named `fullscreen`, does not
establish that the app fills the main workspace.

**Investigation result:** Desktop 26.1218.51550 treats the app's display mode and
main-workspace expansion as separate state. The published plugin bridge exposes
the former, not the latter. Automatic expansion within the same Project thread
is blocked by this host API gap; see [CodexPlugin.md](../../.context/CodexPlugin.md#全屏显示与主工作区展开) for evidence
and the required host fix. The demo is not a completed automatic-fullscreen
implementation.

## Design

- One stdio MCP server, one `show_ui` tool and one self-contained HTML resource.
- Static HTML/CSS whiteboard content; no business APIs, network requests or data.
- A small inline script initializes the MCP Apps bridge, requests fullscreen,
  reports the host response and provides a retry button. Without initialization,
  Desktop times out even though it can display the HTML.
- The tool requests fullscreen through
  `_meta["openai/ui"].preferredModelDisplayMode`.
- The resource advertises fullscreen in both standard `_meta.ui` metadata and
  the OpenAI `_meta["openai/ui"]` compatibility fields.
- Only a `thread` App entrypoint is registered. Open it within an existing
  Project conversation, retaining the current thread. There is no global App
  entrypoint and no global App deep link.
- No Skills, Hooks, dependencies or additional MCP tools.

## Runtime

The server uses `python3` from the host `PATH` and only the Python standard
library. Do not create or use a virtual environment. `.mcp.json` inherits `PATH`.
`python` is not present on the current host and previously caused startup failure.

## Install and verify

The local marketplace is `amuro-local` in `.agents/plugins/marketplace.json`.
After changing a version, install the updated local package:

```sh
codex plugin add preset-codex-plugin@amuro-local --json
```

Version `0.0.6` serves `ui://preset-codex/fullscreen-v6/widget.html`. Existing
conversations may retain an older server connection; verify the version in the
page before interpreting results.

1. Open an existing thread under **Amuro**. Record its thread ID and Project
   before opening the demo. From that thread, use **Whiteboard · Current Thread**
   in the thread App entries, or ask Codex to call `show_ui`. Check for `v0.0.6`.
   Do not use a global App link or create a projectless chat. If an old connection
   remains, refresh the plugin/restart Desktop and return to the same thread.
2. The page must show an initialization response, host-reported current mode,
   viewport dimensions and the actual `ui/request-display-mode` result. If it
   reports a timeout or request error, initialization/switching has not passed.
3. If necessary, click **再次请求 fullscreen** to retry from a user gesture.
4. Confirm the original thread ID and Amuro Project remain unchanged after
   opening the view. A new conversation or `projectId: null` fails this check.
5. The visual pass condition is that the whiteboard occupies the main workspace,
   the composer remains usable, and the whiteboard stays visible after sending
   a message and receiving a reply. A right sidebar fails even if the host reports
   `fullscreen`.

## Verification evidence and limits

- Installed-command startup and MCP initialize/list/read/call checks passed.
- Bridge checks cover handshake ordering, runtime display requests, host context
  changes, response/error/timeout handling, retries and standalone previews.
- In the user's `0.0.4` trial, Desktop logged `displayMode=fullscreen` with
  `fullSurface=false`, `hostedInThreadScrollLayout=true` and an MCP App
  initialization timeout. The user observed a right sidebar; this was a failure.
- Version `0.0.5` added the missing bridge handshake and runtime request. Its
  global entrypoint opened an independent projectless chat. That route failed
  the requirement to preserve the existing Amuro thread.
- Version `0.0.6` removes that route and registers only a thread entrypoint.
  The manifest prompt, tool description and HTML all use the current-thread
  path. Protocol checks can verify this configuration; they cannot establish
  actual Desktop placement or persistence. In particular, switching the
  entrypoint does not prove that the right sidebar expands to the main workspace.
- Computer Use cannot control the Desktop app in this environment. Full-workspace
  display and unchanged thread/Project ownership still need host verification.
- The subsequent user trial confirmed manual expansion works. Analysis of the
  current Desktop renderer established that the automatic display-mode request
  does not invoke workspace expansion. Further metadata-only demo revisions
  would not fix this separate host operation; see [CodexPlugin.md](../../.context/CodexPlugin.md#全屏显示与主工作区展开).

References: [OpenAI extensions](https://github.com/openai/mcp-extensions/blob/main/docs/spec.md),
[MCP Apps protocol types](https://github.com/modelcontextprotocol/ext-apps/blob/main/src/spec.types.ts).

## Structure

```text
.codex-plugin/plugin.json  Plugin manifest
.mcp.json                  Bundled MCP server configuration
scripts/server.py          Minimal stdio MCP Apps server
ui/widget.html             Static canvas and host bridge diagnostics
```
