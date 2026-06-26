from __future__ import annotations

from dataclasses import dataclass, field
import json
import queue
import shlex
import subprocess
import threading
import time
from typing import Any

from .services import ServiceAction, ServiceRequest, ServiceResult, ServiceResultStatus


MCP_PROTOCOL_VERSION = "2025-11-25"
MAX_MCP_TOOL_LIST_PAGES = 10

MCP_WRITE_MARKERS = (
    "assign",
    "change",
    "comment",
    "create",
    "delete",
    "deploy",
    "insert",
    "invite",
    "merge",
    "message",
    "overwrite",
    "post",
    "publish",
    "remove",
    "send",
    "update",
    "write",
)


class McpDiscoveryError(Exception):
    """Raised when Blob cannot inspect an MCP server safely."""


@dataclass(frozen=True)
class McpToolDefinition:
    name: str
    title: str = ""
    description: str = ""
    input_schema: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class McpDiscoveryResult:
    protocol_version: str
    server_name: str
    server_version: str
    tools: tuple[McpToolDefinition, ...]


def discover_mcp_stdio(
    command_line: str,
    *,
    timeout_seconds: float = 5.0,
) -> McpDiscoveryResult:
    argv = split_mcp_command(command_line)
    try:
        process = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
    except OSError as exc:
        raise McpDiscoveryError(f"Could not start MCP server: {exc}") from exc
    stdout_queue: queue.Queue[str | None] = queue.Queue()
    stderr_lines: list[str] = []
    start_reader_thread(process.stdout, stdout_queue)
    start_stderr_thread(process.stderr, stderr_lines)

    try:
        deadline = time.monotonic() + timeout_seconds
        send_mcp_message(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {
                        "name": "blob",
                        "version": "0.1.0",
                    },
                },
            },
        )
        initialize_result = read_mcp_response(
            process,
            stdout_queue,
            expected_id=1,
            deadline=deadline,
            stderr_lines=stderr_lines,
        )
        send_mcp_message(
            process,
            {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
                "params": {},
            },
        )

        tools: list[McpToolDefinition] = []
        cursor: str | None = None
        request_id = 2
        for _ in range(MAX_MCP_TOOL_LIST_PAGES):
            params: dict[str, str] = {}
            if cursor:
                params["cursor"] = cursor
            send_mcp_message(
                process,
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "method": "tools/list",
                    "params": params,
                },
            )
            list_result = read_mcp_response(
                process,
                stdout_queue,
                expected_id=request_id,
                deadline=deadline,
                stderr_lines=stderr_lines,
            )
            tools.extend(parse_mcp_tools(list_result))
            next_cursor = list_result.get("nextCursor")
            if not isinstance(next_cursor, str) or not next_cursor:
                break
            cursor = next_cursor
            request_id += 1
        else:
            raise McpDiscoveryError("MCP tool list pagination did not finish.")

        return McpDiscoveryResult(
            protocol_version=mcp_protocol_version(initialize_result),
            server_name=mcp_server_info_value(initialize_result, "name"),
            server_version=mcp_server_info_value(initialize_result, "version"),
            tools=tuple(tools),
        )
    finally:
        stop_process(process)


@dataclass(frozen=True)
class McpToolCallResult:
    text: str
    is_error: bool
    raw_content: tuple[dict[str, Any], ...]


def call_mcp_stdio_tool(
    command_line: str,
    tool_name: str,
    arguments: dict[str, Any],
    *,
    timeout_seconds: float = 5.0,
) -> McpToolCallResult:
    argv = split_mcp_command(command_line)
    try:
        process = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
    except OSError as exc:
        raise McpDiscoveryError(f"Could not start MCP server: {exc}") from exc

    stdout_queue: queue.Queue[str | None] = queue.Queue()
    stderr_lines: list[str] = []
    start_reader_thread(process.stdout, stdout_queue)
    start_stderr_thread(process.stderr, stderr_lines)

    try:
        deadline = time.monotonic() + timeout_seconds
        send_mcp_message(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {
                        "name": "blob",
                        "version": "0.1.0",
                    },
                },
            },
        )
        read_mcp_response(
            process,
            stdout_queue,
            expected_id=1,
            deadline=deadline,
            stderr_lines=stderr_lines,
        )
        send_mcp_message(
            process,
            {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
                "params": {},
            },
        )
        send_mcp_message(
            process,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": arguments},
            },
        )
        result = read_mcp_response(
            process,
            stdout_queue,
            expected_id=2,
            deadline=deadline,
            stderr_lines=stderr_lines,
        )
        return parse_mcp_tool_call_result(result)
    finally:
        stop_process(process)


def parse_mcp_tool_call_result(result: dict[str, Any]) -> McpToolCallResult:
    raw_content = result.get("content", [])
    if not isinstance(raw_content, list):
        raw_content = []

    content_items = tuple(item for item in raw_content if isinstance(item, dict))
    text = "\n".join(
        item["text"]
        for item in content_items
        if isinstance(item.get("text"), str)
    ).strip()
    return McpToolCallResult(
        text=text,
        is_error=bool(result.get("isError")),
        raw_content=content_items,
    )


@dataclass(frozen=True)
class McpConnector:
    name: str
    command_line: str
    actions: tuple[ServiceAction, ...]
    server_name: str = ""

    def run(self, request: ServiceRequest) -> ServiceResult:
        provenance: dict[str, object] = {
            "mcp_connector": self.name,
            "mcp_server": self.server_name,
            "mcp_tool": request.action_name,
        }
        try:
            call_result = call_mcp_stdio_tool(
                self.command_line,
                request.action_name,
                dict(request.parameters),
            )
        except McpDiscoveryError as exc:
            return ServiceResult(
                summary=f"MCP tool call failed: {exc}",
                status=ServiceResultStatus.FAILED,
                data=provenance,
            )

        if call_result.is_error:
            return ServiceResult(
                summary=call_result.text or f"{request.action_name} returned an error.",
                status=ServiceResultStatus.FAILED,
                data=provenance,
            )

        return ServiceResult(
            summary=call_result.text or f"{request.action_name} completed.",
            status=ServiceResultStatus.SUCCESS,
            data={
                **provenance,
                "content": [dict(item) for item in call_result.raw_content],
            },
        )


def split_mcp_command(command_line: str) -> list[str]:
    try:
        argv = shlex.split(command_line)
    except ValueError as exc:
        raise McpDiscoveryError(f"Invalid MCP command: {exc}") from exc

    if not argv:
        raise McpDiscoveryError("MCP stdio discovery needs a command.")
    return argv


def start_reader_thread(
    stream: Any,
    output: queue.Queue[str | None],
) -> None:
    def read_lines() -> None:
        try:
            for line in iter(stream.readline, ""):
                output.put(line)
        finally:
            output.put(None)

    threading.Thread(target=read_lines, daemon=True).start()


def start_stderr_thread(stream: Any, stderr_lines: list[str]) -> None:
    def read_lines() -> None:
        for line in iter(stream.readline, ""):
            if len(stderr_lines) < 20:
                stderr_lines.append(line.strip())

    threading.Thread(target=read_lines, daemon=True).start()


def send_mcp_message(
    process: subprocess.Popen[str],
    message: dict[str, Any],
) -> None:
    if process.stdin is None:
        raise McpDiscoveryError("MCP server stdin is unavailable.")

    try:
        process.stdin.write(json.dumps(message, separators=(",", ":")) + "\n")
        process.stdin.flush()
    except BrokenPipeError as exc:
        raise McpDiscoveryError("MCP server closed stdin during discovery.") from exc


def read_mcp_response(
    process: subprocess.Popen[str],
    output: queue.Queue[str | None],
    *,
    expected_id: int,
    deadline: float,
    stderr_lines: list[str],
) -> dict[str, Any]:
    while time.monotonic() < deadline:
        if process.poll() is not None and output.empty():
            detail = format_stderr_detail(stderr_lines)
            raise McpDiscoveryError(f"MCP server exited before response.{detail}")

        try:
            line = output.get(timeout=0.05)
        except queue.Empty:
            continue

        if line is None:
            detail = format_stderr_detail(stderr_lines)
            raise McpDiscoveryError(f"MCP server stdout closed before response.{detail}")

        stripped = line.strip()
        if not stripped:
            continue

        try:
            message = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise McpDiscoveryError("MCP server wrote invalid JSON to stdout.") from exc

        if message.get("id") != expected_id:
            continue

        error = message.get("error")
        if error is not None:
            raise McpDiscoveryError(f"MCP server returned error: {error}")

        result = message.get("result")
        if not isinstance(result, dict):
            raise McpDiscoveryError("MCP server response did not include an object result.")
        return result

    raise McpDiscoveryError("Timed out while discovering MCP server.")


def parse_mcp_tools(result: dict[str, Any]) -> list[McpToolDefinition]:
    raw_tools = result.get("tools", [])
    if not isinstance(raw_tools, list):
        raise McpDiscoveryError("MCP tools/list result did not include a tools list.")

    tools: list[McpToolDefinition] = []
    for raw_tool in raw_tools:
        if not isinstance(raw_tool, dict):
            continue
        name = raw_tool.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        title = raw_tool.get("title")
        description = raw_tool.get("description")
        input_schema = raw_tool.get("inputSchema")
        tools.append(
            McpToolDefinition(
                name=name.strip(),
                title=title if isinstance(title, str) else "",
                description=description if isinstance(description, str) else "",
                input_schema=input_schema if isinstance(input_schema, dict) else {},
            )
        )
    return tools


def service_actions_from_mcp_tools(
    tools: tuple[McpToolDefinition, ...],
) -> tuple[ServiceAction, ...]:
    return tuple(
        ServiceAction(
            name=tool.name,
            description=mcp_tool_description(tool),
            requires_approval=mcp_tool_requires_approval(tool),
            input_schema_json=json.dumps(
                tool.input_schema,
                sort_keys=True,
                separators=(",", ":"),
            ),
            risk_level=mcp_tool_risk_level(tool),
            policy_status=mcp_tool_policy_status(tool),
            approval_mode=mcp_tool_approval_mode(tool),
        )
        for tool in tools
    )


def mcp_tool_description(tool: McpToolDefinition) -> str:
    return tool.description or tool.title or f"MCP tool: {tool.name}."


def mcp_tool_requires_approval(tool: McpToolDefinition) -> bool:
    return mcp_tool_risk_level(tool) != "read"


def mcp_tool_risk_level(tool: McpToolDefinition) -> str:
    text = f"{tool.name} {tool.title} {tool.description}".lower().replace("_", " ")
    if any(marker in text for marker in MCP_WRITE_MARKERS):
        return "write"
    return "read"


def mcp_tool_policy_status(tool: McpToolDefinition) -> str:
    if not tool.input_schema:
        return "review_required"

    return "allowed"


def mcp_tool_approval_mode(tool: McpToolDefinition) -> str:
    if mcp_tool_risk_level(tool) == "read":
        return "none"

    return "per_call"


def mcp_protocol_version(result: dict[str, Any]) -> str:
    protocol_version = result.get("protocolVersion")
    if isinstance(protocol_version, str) and protocol_version:
        return protocol_version
    return MCP_PROTOCOL_VERSION


def mcp_server_info_value(result: dict[str, Any], key: str) -> str:
    server_info = result.get("serverInfo")
    if not isinstance(server_info, dict):
        return ""
    value = server_info.get(key)
    return value if isinstance(value, str) else ""


def format_stderr_detail(stderr_lines: list[str]) -> str:
    if not stderr_lines:
        return ""
    return f" stderr: {' '.join(stderr_lines[-3:])}"


def stop_process(process: subprocess.Popen[str]) -> None:
    close_process_stream(process.stdin)
    if process.poll() is not None:
        close_process_stream(process.stdout)
        close_process_stream(process.stderr)
        return

    process.terminate()
    try:
        process.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=0.5)
    close_process_stream(process.stdout)
    close_process_stream(process.stderr)


def close_process_stream(stream: Any) -> None:
    if stream is None:
        return
    try:
        stream.close()
    except OSError:
        return
