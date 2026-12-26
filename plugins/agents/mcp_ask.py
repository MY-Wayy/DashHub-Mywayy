#!/usr/bin/env python3
"""Local stdio MCP server that forwards interactive multiple-choice questions to DashHub.

Designed for Antigravity (via ~/.gemini/config/mcp_config.json) or any MCP-capable
coding agent. When the agent calls `ask_user_dashhub`, this bridge posts an
AskUserQuestion PermissionRequest to DashHub's local approval endpoint, waits for
the user to tap their answer on the DashHub screen (PC or mobile), and returns the
selected answer(s) as the MCP tool result.

Zero third-party dependencies — stdlib only.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVER_NAME = "dashhub-ask"
SERVER_VERSION = "1.0.0"
PROTOCOL_VERSION = "2024-11-05"
WAIT_SECONDS = 610

TOOL_SCHEMA = {
    "name": "ask_user_dashhub",
    "description": (
        "Ask the user one or more multiple-choice (or free-text) questions on their DashHub "
        "dashboard / mobile screen and wait for their answer. Prefer this tool whenever you need "
        "the user to pick among options or confirm a decision."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "questions": {
                "type": "array",
                "description": "List of questions to present (up to 4).",
                "items": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "string", "description": "The question text."},
                        "header": {"type": "string", "description": "Short chip label (optional, max 40 chars)."},
                        "multiSelect": {"type": "boolean", "description": "Allow picking multiple options."},
                        "options": {
                            "type": "array",
                            "description": "Selectable choices (up to 8).",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "label": {"type": "string", "description": "Short option label."},
                                    "description": {"type": "string", "description": "Optional option explanation."},
                                },
                                "required": ["label"],
                            },
                        },
                    },
                    "required": ["question"],
                },
            },
            "question": {
                "type": "string",
                "description": "Shorthand for a single question when `questions` is omitted.",
            },
            "header": {"type": "string", "description": "Optional chip label for single-question shorthand."},
            "multiSelect": {"type": "boolean", "description": "Allow multiple selections for shorthand."},
            "options": {
                "type": "array",
                "description": "Options for single-question shorthand (strings or {label, description}).",
                "items": {},
            },
            "cwd": {"type": "string", "description": "Optional workspace path for project labelling."},
            "session_id": {"type": "string", "description": "Optional session identifier."},
        },
    },
}


def resolve_port(explicit_port=None):
    if explicit_port:
        return int(explicit_port)
    env_port = os.environ.get("DASHHUB_PORT")
    if env_port and env_port.isdigit():
        return int(env_port)
    candidates = []
    if os.environ.get("DASHHUB_DATA"):
        candidates.append(Path(os.environ["DASHHUB_DATA"]) / "settings.json")
    candidates.append(ROOT / "data" / "settings.json")
    for path in candidates:
        try:
            data = json.loads(path.read_text("utf-8"))
            port = int(data.get("port") or 0)
            if port > 0:
                return port
        except (OSError, ValueError, TypeError):
            continue
    return 47615


def normalize_questions(args):
    if not isinstance(args, dict):
        return []
    raw = args.get("questions")
    if not isinstance(raw, list) or not raw:
        if isinstance(args.get("question"), str) and args["question"].strip():
            raw = [{
                "question": args["question"],
                "header": args.get("header") or "",
                "multiSelect": bool(args.get("multiSelect") or args.get("multiple")),
                "options": args.get("options") or [],
            }]
        else:
            return []
    cleaned = []
    for item in raw[:4]:
        if not isinstance(item, dict):
            continue
        text = str(item.get("question") or "").strip()
        if not text:
            continue
        opts = []
        for opt in (item.get("options") or [])[:8]:
            if isinstance(opt, str) and opt.strip():
                opts.append({"label": opt.strip()[:200], "description": ""})
            elif isinstance(opt, dict) and isinstance(opt.get("label"), str) and opt["label"].strip():
                opts.append({
                    "label": opt["label"].strip()[:200],
                    "description": str(opt.get("description") or "")[:500],
                })
        cleaned.append({
            "question": text[:1000],
            "header": str(item.get("header") or "")[:40],
            "multiSelect": bool(item.get("multiSelect") or item.get("multiple")),
            "options": opts,
        })
    return cleaned


def ask_dashhub(questions, agent="antigravity", port=None, cwd=None, session_id=None, timeout=WAIT_SECONDS):
    port = resolve_port(port)
    cwd = str(cwd or os.getcwd())
    sid = str(session_id or f"mcp-{os.getpid()}")[:200]
    payload = {
        "hook_event_name": "PermissionRequest",
        "session_id": sid,
        "cwd": cwd,
        "tool_name": "AskUserQuestion",
        "tool_input": {"questions": questions},
    }
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/p/agents/{agent}-approval",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8") or "{}")
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        return {"status": "unavailable", "error": str(exc)}

    decision = (body.get("hookSpecificOutput") or {}).get("decision") if isinstance(body, dict) else None
    if not isinstance(decision, dict):
        return {"status": "deferred", "answers": {}}
    behavior = decision.get("behavior")
    if behavior == "allow":
        answers = (decision.get("updatedInput") or {}).get("answers") or {}
        return {"status": "answered", "answers": answers}
    if behavior == "deny":
        return {"status": "dismissed", "answers": {}}
    return {"status": "deferred", "answers": {}}


def format_tool_result(outcome):
    status = outcome.get("status")
    if status == "answered":
        answers = outcome.get("answers") or {}
        lines = [f"- {q}: {a}" for q, a in answers.items()]
        text = "User answered via DashHub:\n" + ("\n".join(lines) if lines else json.dumps(answers, ensure_ascii=False))
        return {"content": [{"type": "text", "text": text}], "isError": False}
    if status == "dismissed":
        return {"content": [{"type": "text", "text": "User dismissed the question on DashHub without answering."}], "isError": False}
    if status == "deferred":
        return {"content": [{"type": "text", "text": "Question was deferred or expired on DashHub; ask the user directly in the IDE."}], "isError": False}
    return {
        "content": [{"type": "text", "text": f"DashHub could not be reached ({outcome.get('error', 'unknown error')}); ask the user directly in the IDE."}],
        "isError": True,
    }


def handle_message(msg, agent="antigravity", port=None):
    if not isinstance(msg, dict):
        return None
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "notifications/initialized" or msg_id is None:
        return None
    if method == "initialize":
        proto = params.get("protocolVersion") or PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": [TOOL_SCHEMA]}}
    if method == "tools/call":
        name = params.get("name")
        if name != TOOL_SCHEMA["name"]:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32602, "message": f"Unknown tool: {name}"}}
        args = params.get("arguments") or {}
        questions = normalize_questions(args)
        if not questions:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"content": [{"type": "text", "text": "At least one question with text is required."}], "isError": True},
            }
        outcome = ask_dashhub(
            questions,
            agent=agent,
            port=port,
            cwd=args.get("cwd"),
            session_id=args.get("session_id"),
        )
        return {"jsonrpc": "2.0", "id": msg_id, "result": format_tool_result(outcome)}
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def serve(agent="antigravity", port=None):
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        reply = handle_message(msg, agent=agent, port=port)
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def main():
    parser = argparse.ArgumentParser(description="DashHub interactive question MCP bridge")
    parser.add_argument("--agent", default="antigravity", help="DashHub agent id (default: antigravity)")
    parser.add_argument("--port", type=int, default=None, help="DashHub port (auto-detected from settings.json if omitted)")
    args = parser.parse_args()
    serve(agent=args.agent, port=args.port)


if __name__ == "__main__":
    main()
