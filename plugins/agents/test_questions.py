import asyncio
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "plugins")]

from agents import approvals, install, mcp_ask, plugin as agents


class FakeTransport:
    def is_closing(self):
        return False


class FakeRequest:
    def __init__(self, body):
        self._body = body
        self.remote = "127.0.0.1"
        self.headers = {}
        self.content_type = "application/json"
        self.host = "127.0.0.1:42176"
        self.transport = FakeTransport()

    async def json(self):
        return self._body


def test_mcp_protocol():
    init = mcp_ask.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
    assert init["result"]["serverInfo"]["name"] == "dashhub-ask"
    tools = mcp_ask.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert [t["name"] for t in tools["result"]["tools"]] == ["ask_user_dashhub"]

    qs = mcp_ask.normalize_questions({
        "question": "Which DB?",
        "header": "DB",
        "options": ["SQLite", {"label": "Postgres", "description": "Managed"}],
    })
    assert len(qs) == 1 and qs[0]["question"] == "Which DB?"
    assert [o["label"] for o in qs[0]["options"]] == ["SQLite", "Postgres"]

    formatted = mcp_ask.format_tool_result({"status": "answered", "answers": {"Which DB?": "Postgres"}})
    assert formatted["isError"] is False and "Postgres" in formatted["content"][0]["text"]


def test_kilo_approvals_and_install():
    assert "kilo" in install.AGENTS and "kilo" in approvals.ASKING
    assert "antigravity" in approvals.ASKING
    opts, results = approvals.choices("kilo", {"tool_name": "edit"})
    assert "always" in {o["id"] for o in opts} and results["always"]["remember"] == "session"

    asked = [{"question": "Mode?", "header": "Mode", "options": [{"label": "Fast"}, {"label": "Full"}], "multiSelect": False}]
    dec = approvals.answer("kilo", {"tool_input": {"questions": asked}}, asked, {"Mode?": {"labels": ["Fast"], "other": ""}})
    assert dec["lists"] == [["Fast"]] and dec["updatedInput"]["answers"] == {"Mode?": "Fast"}

    with tempfile.TemporaryDirectory() as tmp:
        mcp_file = Path(tmp) / "mcp_config.json"
        mcp_file.write_text(json.dumps({"mcpServers": {"existing": {"command": "foo", "args": []}}}), "utf-8")
        install.change_antigravity_mcp(port=42176, path=mcp_file)
        saved = json.loads(mcp_file.read_text("utf-8"))
        assert "existing" in saved["mcpServers"] and "dashhub-ask" in saved["mcpServers"]
        assert "--agent" in saved["mcpServers"]["dashhub-ask"]["args"]
        install.change_antigravity_mcp(remove=True, path=mcp_file)
        saved2 = json.loads(mcp_file.read_text("utf-8"))
        assert "existing" in saved2["mcpServers"] and "dashhub-ask" not in saved2["mcpServers"]


async def test_antigravity_and_kilo_question_roundtrip():
    with tempfile.TemporaryDirectory() as tmp:
        state = {}
        host = SimpleNamespace(data=Path(tmp), settings={"port": 1}, set_state=state.__setitem__, kick=lambda *_: None,
                               notify=lambda *a, **k: None, state=state, clients=[object()])
        p = agents.Agents(host, ROOT / "plugins" / "agents")
        p._refresh_hooks = lambda: None
        await p.start()
        try:
            # Antigravity AskUserQuestion works even with antigravity_approvals=False
            p.config["antigravity_approvals"] = False
            q_event = {
                "hook_event_name": "PermissionRequest",
                "session_id": "agy-mcp-1",
                "cwd": tmp,
                "tool_name": "AskUserQuestion",
                "tool_input": {"questions": [{"question": "Deploy now?", "header": "Deploy", "multiSelect": False,
                                              "options": [{"label": "Yes", "description": "Ship it"}, {"label": "Later", "description": ""}]}]},
            }
            task = asyncio.create_task(p._approval(FakeRequest(q_event), "antigravity", q_event))
            await asyncio.sleep(0.05)
            assert len(p.pending) == 1
            rid = next(iter(p.pending))
            assert state["agents_approvals"][rid]["app"] == "Antigravity"
            assert state["agents_approvals"][rid]["kind"] == "question"
            await p.decide(FakeRequest({"id": rid, "choice": "answer", "answers": {"Deploy now?": {"labels": ["Yes"], "other": ""}}}))
            resp = await task
            body = json.loads(resp.body)
            assert body["hookSpecificOutput"]["decision"]["updatedInput"]["answers"] == {"Deploy now?": "Yes"}

            # Kilo Code AskUserQuestion returns `lists` for opencode/kilo bridge
            k_event = {**q_event, "session_id": "kilo-1"}
            task2 = asyncio.create_task(p._approval(FakeRequest(k_event), "kilo", k_event))
            await asyncio.sleep(0.05)
            rid2 = next(iter(p.pending))
            assert state["agents_approvals"][rid2]["app"] == "Kilo Code"
            await p.decide(FakeRequest({"id": rid2, "choice": "answer", "answers": {"Deploy now?": {"labels": ["Later"], "other": ""}}}))
            resp2 = await task2
            body2 = json.loads(resp2.body)
            assert body2["hookSpecificOutput"]["decision"]["lists"] == [["Later"]]
        finally:
            await p.stop()


if __name__ == "__main__":
    test_mcp_protocol()
    test_kilo_approvals_and_install()
    asyncio.run(test_antigravity_and_kilo_question_roundtrip())
    print("agents questions (antigravity MCP + kilo): ok")
