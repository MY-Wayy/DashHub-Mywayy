import asyncio
import datetime as dt
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "plugins")]

from apple_reminders import helper


SAMPLE_RAW = {
    "ok": True,
    "authorized": True,
    "status": "full",
    "lists": [
        {"id": "l-study", "name": "Study", "color": "#5B626A", "source": "iCloud", "count": 2},
        {"id": "l-urgent", "name": "급함, 즉시", "color": "#FF383C", "source": "iCloud", "count": 0},
        {"id": "l-later", "name": "덜 급함, 되는대로", "color": "#FF8D28", "source": "iCloud", "count": 1},
    ],
    "items": [
        {"id": "r2", "title": "일반 과제", "list_id": "l-study", "list": "Study", "color": "#5b626a", "day": "", "time": "", "priority": 0, "has_notes": False},
        {"id": "r1", "title": "기한 지난 과제", "list_id": "l-study", "list": "Study", "color": "#5b626a", "day": "2026-12-25", "time": "10:00", "priority": 1, "has_notes": True},
        {"id": "r3", "title": "오늘 할 일", "list_id": "l-later", "list": "덜 급함, 되는대로", "color": "#ff8d28", "day": "2026-12-26", "time": "23:30", "priority": 2, "has_notes": False},
    ],
}


def test_build_state():
    now = dt.datetime(2026, 12, 26, 13, 30)
    st = helper.build_state(SAMPLE_RAW, now)
    assert st["connected"] is True
    assert st["total"] == 3
    assert st["overdue"] == 1
    assert st["due_today"] == 1
    assert [l["name"] for l in st["lists"]] == ["Study", "급함, 즉시", "덜 급함, 되는대로"]
    assert [l["count"] for l in st["lists"]] == [2, 0, 1]
    assert st["lists"][0]["color"] == "#5b626a"
    # List order preserved (Study before 덜 급함), and within Study overdue item comes first
    assert [it["id"] for it in st["items"]] == ["r1", "r2", "r3"], st["items"]
    assert st["items"][0]["late"] is True and st["items"][2]["late"] is False

    # Recently completed item remains visible with done=True for undo, without counting toward active total
    done_item = {**st["items"][0], "done": True}
    raw_after = {**SAMPLE_RAW, "items": [i for i in SAMPLE_RAW["items"] if i["id"] != "r1"]}
    st2 = helper.build_state(raw_after, now, recently_done={"r1": done_item})
    assert st2["total"] == 2
    assert any(it["id"] == "r1" and it["done"] is True for it in st2["items"])

    # Denied state
    denied = helper.build_state({"ok": False, "authorized": False, "status": "denied", "error": "denied"}, now)
    assert denied["connected"] is False and denied["status"] == "denied"


async def test_plugin():
    if sys.platform != "darwin":
        return
    from apple_reminders.plugin import AppleReminders

    calls = []
    live_items = list(SAMPLE_RAW["items"])

    def fake_runner(_binary, cmd, *args):
        calls.append((cmd, *args))
        if cmd == "list":
            return {**SAMPLE_RAW, "items": list(live_items)}
        if cmd == "complete":
            rid = args[0]
            live_items[:] = [i for i in live_items if i["id"] != rid]
            return {"ok": True, "id": rid, "completed": True}
        if cmd == "uncomplete":
            rid = args[0]
            orig = next(i for i in SAMPLE_RAW["items"] if i["id"] == rid)
            live_items.append(orig)
            return {"ok": True, "id": rid, "completed": False}
        return {"ok": False, "error": "unknown"}

    with tempfile.TemporaryDirectory() as tmp:
        state = {}
        host = SimpleNamespace(data=Path(tmp), settings={"port": 1}, set_state=state.__setitem__, kick=lambda *_: None, state=state)
        plugin = AppleReminders(host, ROOT / "plugins" / "apple_reminders")
        plugin._runner = fake_runner
        await plugin.start()
        try:
            assert state["apple_reminders"]["connected"] is True
            assert state["apple_reminders"]["total"] == 3

            # Lists route returns all + per-list options
            resp = await plugin._lists_route(None)
            choices = json.loads(resp.body)
            assert choices[0]["value"] == "all"
            assert [c["value"] for c in choices[1:]] == ["l-study", "l-urgent", "l-later"]

            # Complete puts item into undo state immediately
            await plugin.complete(id="r1")
            assert ("complete", "r1") in calls
            assert state["apple_reminders"]["total"] == 2
            assert any(i["id"] == "r1" and i["done"] for i in state["apple_reminders"]["items"])

            # Uncomplete restores it
            await plugin.uncomplete(id="r1")
            assert ("uncomplete", "r1") in calls
            assert state["apple_reminders"]["total"] == 3
            assert any(i["id"] == "r1" and not i["done"] for i in state["apple_reminders"]["items"])

            # Stream Deck respects list filter
            sd_all = plugin.stream_deck({"type": "apple_reminders.tasks", "list": "all"}, 2, 2)
            assert len(sd_all["faces"]) == 3
            sd_one = plugin.stream_deck({"type": "apple_reminders.tasks", "list": "l-later"}, 2, 2)
            assert len(sd_one["faces"]) == 1 and sd_one["faces"][0]["foot"] == "덜 급함, 되는대로"
        finally:
            await plugin.stop()


if __name__ == "__main__":
    test_build_state()
    asyncio.run(test_plugin())
    print("apple_reminders: ok")
