#!/usr/bin/env python3
"""Six-direction MCP Apps probes; stdio JSON-RPC, Python standard library only."""
import copy
import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path

PROTOCOL_VERSION = "2025-06-18"
SERVER_VERSION = "0.0.7"
RESOURCE_URI = "ui://preset-codex/probes-v7/widget.html"
RESOURCE_MIME_TYPE = "text/html;profile=mcp-app"
STATE_PREFIX = "probe://preset-codex/state/"


def string(description):
    return {"type": "string", "minLength": 1, "maxLength": 200, "description": description}


RUN = string("Exact run_id shown in the HTML / returned by probe_begin")
NONCE = string("Unique token for this one experiment")
INSTANCE = string("Exact HTML instance_id associated with this run")


def tool(name, description, properties=None, required=(), visibility=("model", "app")):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties or {}, "required": list(required), "additionalProperties": False},
            "_meta": {"ui": {"visibility": list(visibility)}}}


TOOLS = [
    tool("show_ui", "Open the v0.0.7 six-direction communication lab in this existing Thread. Preserve its Project; do not create a conversation.", visibility=("model",)),
    tool("probe_begin", "HTML creates an isolated experiment run; creating a run does not pass a direction.", {"instance_id": INSTANCE}, ("instance_id",), ("app",)),
    tool("probe_get_state", "Inspect real probe receipts and MCP client capabilities. Without run_id, list runs on this server connection.", {"run_id": RUN}),
    tool("probe_agent_to_mcp", "Agent→MCP: Python records the nonce and returns a receiver receipt. Call from the agent, not a shell test.", {"run_id": RUN, "nonce": NONCE}, ("run_id", "nonce"), ("model",)),
    tool("probe_html_to_mcp", "HTML→MCP: Python records the nonce and returns a receipt; callable only by the App.", {"run_id": RUN, "nonce": NONCE}, ("run_id", "nonce"), ("app",)),
    tool("probe_prepare_message", "HTML records a pending HTML→Agent nonce before ui/message; preparation does not prove delivery.", {"run_id": RUN, "nonce": NONCE}, ("run_id", "nonce"), ("app",)),
    tool("probe_agent_ack", "HTML→Agent receiver confirmation: after actually receiving its ui/message in this Thread, call with that message's run_id and nonce. A host acceptance or draft is not proof.", {"run_id": RUN, "nonce": NONCE}, ("run_id", "nonce"), ("model",)),
    tool("probe_ui_receipt", "HTML records its receiver receipt, never an agent acknowledgement. A server log alone is not Desktop proof.", {
        "run_id": RUN, "instance_id": INSTANCE, "nonce": NONCE,
        "direction": {"type": "string", "enum": ["agent_to_html", "mcp_to_html"]},
        "transport": {"type": "string", "enum": ["webmcp", "host_tools_call", "resource_notification_then_read"]},
        "visible_revision": {"type": "integer", "minimum": 1},
    }, ("run_id", "instance_id", "nonce", "direction", "transport", "visible_revision"), ("app",)),
    tool("probe_mcp_to_html", "MCP→HTML: schedule an independent resource update notification, not a JS call. Requires HTML resources/subscribe and a receiver acknowledgement.", {
        "run_id": RUN, "nonce": NONCE, "delay_ms": {"type": "integer", "minimum": 20, "maximum": 5000},
    }, ("run_id", "nonce")),
    tool("probe_mcp_to_agent", "MCP→Agent candidate: sampling/createMessage only if advertised. Model sampling does NOT prove waking the current Thread agent.", {"run_id": RUN, "nonce": NONCE}, ("run_id", "nonce")),
]
TOOLS[0]["title"] = "Six Directions · Current Thread"
TOOLS[0]["_meta"]["ui"]["resourceUri"] = RESOURCE_URI
TOOLS[0]["_meta"]["openai/ui"] = {"preferredModelDisplayMode": "fullscreen", "entrypoints": [{"type": "thread"}]}
TOOL_BY_NAME = {entry["name"]: entry for entry in TOOLS}


class RpcError(Exception):
    def __init__(self, code, message):
        self.payload = {"code": code, "message": message}
        super().__init__(message)


class ProbeServer:
    def __init__(self, output=None, sampling_timeout=12):
        self.output = output or sys.stdout
        self.write_lock = threading.Lock()
        self.lock = threading.RLock()
        self.server_id = str(uuid.uuid4())
        self.client_info = {}
        self.client_capabilities = {}
        self.runs = {}
        self.subscriptions = set()
        self.pending = {}
        self.timers = []
        self.closed = False
        self.sampling_timeout = sampling_timeout

    def emit(self, message):
        with self.write_lock:
            if not self.closed:
                self.output.write(json.dumps({"jsonrpc": "2.0", **message}, separators=(",", ":")) + "\n")
                self.output.flush()

    def event(self, run, kind, **fields):
        with self.lock:
            entry = {"event_id": str(uuid.uuid4()), "time": time.time(), "kind": kind, **fields}
            run["events"].append(entry)
            run["events"] = run["events"][-150:]
            return entry

    def snapshot(self, run):
        with self.lock:
            return copy.deepcopy({**run, "server_id": self.server_id, "server_pid": os.getpid(), "version": SERVER_VERSION,
                                  "mcp_client_info": self.client_info, "mcp_client_capabilities": self.client_capabilities,
                                  "subscribed": run["resource_uri"] in self.subscriptions})

    def get_run(self, run_id):
        with self.lock:
            if run_id not in self.runs:
                raise RpcError(-32602, "Unknown run_id; open HTML and use its exact run_id")
            return self.runs[run_id]

    @staticmethod
    def result(data):
        return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}], "structuredContent": data, "isError": False}

    @staticmethod
    def validate(name, args):
        schema = TOOL_BY_NAME[name]["inputSchema"]
        if not isinstance(args, dict) or set(args) - set(schema["properties"]):
            raise RpcError(-32602, "Unexpected tool arguments")
        if any(key not in args for key in schema["required"]):
            raise RpcError(-32602, "Missing required tool arguments")
        for key, value in args.items():
            prop = schema["properties"][key]
            if prop["type"] == "string" and (not isinstance(value, str) or not 1 <= len(value) <= 200):
                raise RpcError(-32602, f"Invalid {key}")
            if prop["type"] == "integer" and (type(value) is not int or value < prop.get("minimum", 0) or value > prop.get("maximum", 1_000_000_000)):
                raise RpcError(-32602, f"Invalid {key}")
            if "enum" in prop and value not in prop["enum"]:
                raise RpcError(-32602, f"Invalid {key}")

    def resource_run(self, uri):
        if not isinstance(uri, str) or not uri.startswith(STATE_PREFIX):
            raise RpcError(-32602, "Unknown resource URI")
        return self.get_run(uri[len(STATE_PREFIX):])

    def request_client(self, method, params):
        request_id = "server-" + str(uuid.uuid4())
        slot = {"event": threading.Event()}
        with self.lock:
            self.pending[request_id] = slot
        try:
            self.emit({"id": request_id, "method": method, "params": params})
            if not slot["event"].wait(self.sampling_timeout):
                self.emit({"method": "notifications/cancelled", "params": {"requestId": request_id, "reason": "Probe timeout"}})
                raise RpcError(-32001, f"{method}: host response timed out")
            reply = slot.get("reply", {})
            if "error" in reply:
                error = reply["error"]
                raise RpcError(error.get("code", -32000), error.get("message", "Host refused request"))
            return reply.get("result", {})
        finally:
            with self.lock:
                self.pending.pop(request_id, None)

    def push(self, run_id, nonce):
        with self.lock:
            if self.closed:
                return
            run = self.get_run(run_id)
            run["revision"] += 1
            run["last_push"] = {"nonce": nonce, "revision": run["revision"]}
            subscribed = run["resource_uri"] in self.subscriptions
            run["pushes"][nonce] = {"nonce": nonce, "revision": run["revision"], "notification_sent": subscribed}
            self.event(run, "mcp_push_fired", nonce=nonce, notification_sent=subscribed)
        if subscribed:
            self.emit({"method": "notifications/resources/updated", "params": {"uri": run["resource_uri"]}})

    def call_tool(self, name, args):
        if name not in TOOL_BY_NAME:
            raise RpcError(-32602, f"Unknown tool: {name}")
        self.validate(name, args)
        if name == "show_ui":
            return self.result({"version": SERVER_VERSION, "server_id": self.server_id, "scope": "current_thread", "notice": "Six-direction lab in the existing Thread. Nothing is proved until receiver receipts match. No business data is accessed."})
        if name == "probe_begin":
            with self.lock:
                if len(self.runs) >= 64:
                    raise RpcError(-32000, "Run limit reached; reconnect the demo")
                run_id = str(uuid.uuid4())
                run = {"run_id": run_id, "instance_id": args["instance_id"], "resource_uri": STATE_PREFIX + run_id,
                       "revision": 0, "last_push": None, "pushes": {}, "events": [], "receipts": [], "messages": {}}
                self.runs[run_id] = run
                self.event(run, "run_created")
                return self.result(self.snapshot(run))
        if name == "probe_get_state" and "run_id" not in args:
            with self.lock:
                return self.result({"version": SERVER_VERSION, "server_id": self.server_id, "mcp_client_capabilities": self.client_capabilities,
                                    "runs": [{"run_id": r["run_id"], "instance_id": r["instance_id"]} for r in self.runs.values()]})
        run = self.get_run(args["run_id"])
        if name == "probe_get_state":
            return self.result(self.snapshot(run))
        nonce = args["nonce"]
        if name in ("probe_agent_to_mcp", "probe_html_to_mcp"):
            direction = "agent_to_mcp" if name == "probe_agent_to_mcp" else "html_to_mcp"
            with self.lock:
                receipt = self.event(run, "receiver_receipt", direction=direction, nonce=nonce, receiver="python_mcp")
                run["receipts"].append(receipt)
            return self.result({"receipt": receipt, "server_id": self.server_id, "run_id": run["run_id"], "instance_id": run["instance_id"]})
        if name == "probe_prepare_message":
            with self.lock:
                if nonce in run["messages"]:
                    raise RpcError(-32602, "Message nonce already used")
                run["messages"][nonce] = {"state": "prepared"}
                self.event(run, "html_message_prepared", nonce=nonce)
            return self.result({"prepared": True, "nonce": nonce, "agent_received": False})
        if name == "probe_agent_ack":
            with self.lock:
                if nonce not in run["messages"]:
                    raise RpcError(-32602, "No matching prepared HTML message; do not invent an acknowledgement")
                receipt = self.event(run, "receiver_receipt", direction="html_to_agent", nonce=nonce, receiver="thread_agent", confirmation="model_only_ack_tool")
                run["messages"][nonce]["state"] = "agent_acknowledged"
                run["receipts"].append(receipt)
            return self.result({"receipt": receipt, "run_id": run["run_id"]})
        if name == "probe_ui_receipt":
            with self.lock:
                if args["instance_id"] != run["instance_id"]:
                    raise RpcError(-32602, "Wrong HTML instance")
                if args["direction"] == "mcp_to_html":
                    push = run["pushes"].get(nonce)
                    if args["transport"] != "resource_notification_then_read" or not push or not push["notification_sent"]:
                        raise RpcError(-32602, "No matching subscribed MCP push; polling is not a push receipt")
                elif args["transport"] not in ("webmcp", "host_tools_call"):
                    raise RpcError(-32602, "Agent→HTML requires an actual host tool callback")
                receipt = self.event(run, "receiver_receipt", receiver="html_js", **args)
                run["receipts"].append(receipt)
            return self.result({"receipt": receipt})
        if name == "probe_mcp_to_html":
            with self.lock:
                if nonce in run["pushes"]:
                    raise RpcError(-32602, "Push nonce already used")
                run["pushes"][nonce] = {"nonce": nonce, "notification_sent": False}
                self.event(run, "mcp_push_armed", nonce=nonce)
                timer = threading.Timer(args.get("delay_ms", 1000) / 1000, self.push, args=(run["run_id"], nonce))
                timer.daemon = True
                self.timers.append(timer)
                timer.start()
                return self.result({"armed": True, "nonce": nonce, "subscribed": run["resource_uri"] in self.subscriptions, "html_received": False})
        if name == "probe_mcp_to_agent":
            # Sampling invokes a model service, not an arbitrary/current Thread.
            if "sampling" not in self.client_capabilities:
                self.event(run, "sampling_unavailable", nonce=nonce)
                return self.result({"nonce": nonce, "sampling_status": "not_advertised", "active_thread_invoked": False,
                                    "reason": "Desktop's MCP client did not advertise sampling", "client_capabilities": self.client_capabilities})
            self.event(run, "sampling_requested", nonce=nonce)
            try:
                reply = self.request_client("sampling/createMessage", {
                    "messages": [{"role": "user", "content": {"type": "text", "text": "Communication experiment. Reply with this exact token and nothing else: " + nonce}}],
                    "maxTokens": 80, "includeContext": "none",
                })
                self.event(run, "sampling_response", nonce=nonce)
                return self.result({"nonce": nonce, "sampling_status": "response_received", "sampling_result": reply, "active_thread_invoked": False,
                                    "reason": "Sampling does not prove that the current Thread agent was invoked"})
            except RpcError as error:
                self.event(run, "sampling_failed", nonce=nonce, error=error.payload)
                return self.result({"nonce": nonce, "sampling_status": "failed", "error": error.payload, "active_thread_invoked": False})
        raise RpcError(-32601, "Tool handler missing")

    def dispatch(self, message):
        method = message["method"]
        params = message.get("params") or {}
        if method == "initialize":
            with self.lock:
                self.client_info = params.get("clientInfo", {})
                self.client_capabilities = params.get("capabilities", {})
            return {"protocolVersion": PROTOCOL_VERSION, "serverInfo": {"name": "preset-codex-plugin", "version": SERVER_VERSION},
                    "capabilities": {"tools": {"listChanged": False}, "resources": {"subscribe": True, "listChanged": False}}}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "tools/call":
            return self.call_tool(params.get("name"), params.get("arguments", {}))
        if method == "resources/list":
            with self.lock:
                resources = [{"uri": RESOURCE_URI, "name": "Six-direction probe UI", "mimeType": RESOURCE_MIME_TYPE}]
                resources += [{"uri": r["resource_uri"], "name": "Probe run " + r["run_id"], "mimeType": "application/json"} for r in self.runs.values()]
                return {"resources": resources}
        if method == "resources/read":
            uri = params.get("uri")
            if uri == RESOURCE_URI:
                return {"contents": [{"uri": uri, "mimeType": RESOURCE_MIME_TYPE,
                    "text": (Path(__file__).resolve().parents[1] / "ui/widget.html").read_text(encoding="utf-8"),
                    "_meta": {"ui": {"prefersBorder": False, "availableDisplayModes": ["fullscreen"], "preferredDisplayMode": "fullscreen", "csp": {"connectDomains": [], "resourceDomains": []}},
                              "openai/ui": {"availableDisplayModes": ["fullscreen"], "preferredDisplayMode": "fullscreen"}}}]}
            run = self.resource_run(uri)
            return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(self.snapshot(run), ensure_ascii=False)}]}
        if method in ("resources/subscribe", "resources/unsubscribe"):
            run = self.resource_run(params.get("uri"))
            with self.lock:
                if method == "resources/subscribe":
                    self.subscriptions.add(run["resource_uri"])
                else:
                    self.subscriptions.discard(run["resource_uri"])
                self.event(run, method)
            return {}
        raise RpcError(-32601, f"Method not found: {method}")

    def handle(self, message):
        if "method" not in message:
            with self.lock:
                slot = self.pending.get(message.get("id"))
                if slot:
                    slot["reply"] = message
                    slot["event"].set()
            return
        if message.get("id") is None:
            return
        try:
            self.emit({"id": message["id"], "result": self.dispatch(message)})
        except RpcError as error:
            self.emit({"id": message["id"], "error": error.payload})
        except Exception as error:
            self.emit({"id": message["id"], "error": {"code": -32603, "message": str(error)}})

    def close(self):
        with self.lock:
            self.closed = True
            for timer in self.timers:
                timer.cancel()
            for slot in self.pending.values():
                slot["event"].set()


def main():
    server = ProbeServer()
    try:
        for line in sys.stdin:
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(message, dict):
                continue
            # Continue reading replies while a worker awaits server→client sampling.
            if message.get("method") == "tools/call":
                threading.Thread(target=server.handle, args=(message,), daemon=True).start()
            else:
                server.handle(message)
    finally:
        server.close()


if __name__ == "__main__":
    main()
