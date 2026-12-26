"""Apple Reminders integration on macOS via EventKit.

Reads all reminder lists (preserving list order and colors) and incomplete reminders
via a small native EventKit helper, and supports completing/uncompleting items
with a short undo window.
"""

import asyncio
import datetime as dt
import sys
import time
from pathlib import Path

from aiohttp import web

from dashhub import xdg
from dashhub.api import Plugin, action, button, field, preset

if sys.platform != "darwin":
    raise ImportError("Apple Reminders only runs on macOS")

from . import helper

INTERVAL = 30
UNDO = 5


class AppleReminders(Plugin):
    id = "apple_reminders"
    scope = "local"
    name = "apple_reminders.name"
    description = "apple_reminders.description"
    icon = "list"
    interval = INTERVAL
    private_storage = True
    keywords = ["apple", "reminders", "todo", "tasks", "icloud", "미리 알림", "할 일"]

    widgets = [
        dict(
            type="apple_reminders.tasks",
            label="apple_reminders.widget_tasks",
            icon="list",
            w=6,
            h=5,
            may=[
                "apple_reminders.complete",
                "apple_reminders.uncomplete",
                "apple_reminders.refresh",
                "apple_reminders.open",
            ],
            fields=[
                field(
                    "list",
                    "apple_reminders.list",
                    kind="remote",
                    url="/p/apple_reminders/lists",
                    default="all",
                    help="apple_reminders.list_help",
                ),
                field("show_empty", "apple_reminders.show_empty_lists", kind="bool", default=False),
                field("show_due", "apple_reminders.show_due", kind="bool", default=True),
            ],
        ),
    ]
    stream_deck_support = {"apple_reminders.tasks": "keys"}

    presets = [
        preset(
            "apple_reminders.preset_overdue",
            "alert",
            "value",
            label="apple_reminders.overdue",
            icon="alert",
            text="{apple_reminders.overdue}",
        ),
        preset(
            "apple_reminders.preset_total",
            "list",
            "value",
            label="apple_reminders.widget_tasks",
            icon="list",
            text="{apple_reminders.total}",
        ),
        button("apple_reminders.open_app", "monitor", "apple_reminders.open"),
    ]

    def __init__(self, host, folder):
        super().__init__(host, folder)
        self._raw = None
        self._state = None
        self._recently_done = {}  # id -> (item_dict, expires_monotonic)
        self._cleanup_handle = None
        self._lock = asyncio.Lock()
        self._runner = helper.run_helper

    @property
    def binary(self) -> Path:
        return self.data_dir / "apple_reminders_helper"

    async def start(self):
        self._recently_done.clear()
        await self._fetch_and_publish()

    async def stop(self):
        if self._cleanup_handle:
            self._cleanup_handle.cancel()
            self._cleanup_handle = None

    async def poll(self):
        await self._fetch_and_publish()
        return None

    def status(self):
        st = self._state
        if not st:
            return None
        if not st.get("connected"):
            if st.get("status") in ("denied", "restricted", "write_only"):
                return ("error", self.t("apple_reminders.permission_denied"))
            return ("error", st.get("problem") or self.error or self.t("apple_reminders.not_connected"))
        return ("ok", self.t("apple_reminders.status_ok", lists=len(st.get("lists") or []), n=st.get("total", 0)))

    def routes(self):
        return [("GET", "lists", self._lists_route)]

    async def _lists_route(self, _):
        out = [{"value": "all", "label": self.t("apple_reminders.all_lists")}]
        for entry in (self._state or {}).get("lists") or []:
            out.append({"value": entry["id"], "label": f"{entry['name']} ({entry['count']})"})
        return web.json_response(out)

    def _prune_done(self):
        now = time.monotonic()
        expired = [rid for rid, (_, exp) in self._recently_done.items() if exp <= now]
        for rid in expired:
            self._recently_done.pop(rid, None)
        if self._recently_done:
            delay = max(0.2, min(exp for _, exp in self._recently_done.values()) - now)
            if self._cleanup_handle:
                self._cleanup_handle.cancel()
            try:
                loop = asyncio.get_running_loop()
                self._cleanup_handle = loop.call_later(delay, self._on_undo_expired)
            except RuntimeError:
                pass
        elif self._cleanup_handle:
            self._cleanup_handle.cancel()
            self._cleanup_handle = None

    def _on_undo_expired(self):
        self._cleanup_handle = None
        self._prune_done()
        self._rebuild_and_publish()

    def _rebuild_and_publish(self):
        done_map = {rid: item for rid, (item, _) in self._recently_done.items()}
        self._state = helper.build_state(self._raw, dt.datetime.now(), done_map)
        self.publish(self._state)

    async def _fetch_and_publish(self):
        async with self._lock:
            self._prune_done()
            try:
                raw = await asyncio.to_thread(self._runner, self.binary, "list")
            except Exception as e:
                self._raw = {"ok": False, "authorized": False, "status": "error", "error": str(e)}
                self._rebuild_and_publish()
                return
            self._raw = raw
            self._rebuild_and_publish()

    @action("complete", "apple_reminders.complete", icon="check", fields=[field("id", "apple_reminders.item_id")])
    async def complete(self, id=""):
        rid = str(id or "").strip()
        if not rid:
            raise ValueError("missing id")
        async with self._lock:
            existing = next((it for it in (self._state or {}).get("items") or [] if it["id"] == rid), None)
            res = await asyncio.to_thread(self._runner, self.binary, "complete", rid)
            if not res.get("ok"):
                raise RuntimeError(res.get("error") or "complete failed")
            if existing:
                self._recently_done[rid] = ({**existing, "done": True}, time.monotonic() + UNDO)
                self._prune_done()
                self._rebuild_and_publish()
        self.refresh()

    @action("uncomplete", "apple_reminders.uncomplete", icon="refresh", fields=[field("id", "apple_reminders.item_id")])
    async def uncomplete(self, id=""):
        rid = str(id or "").strip()
        if not rid:
            raise ValueError("missing id")
        async with self._lock:
            res = await asyncio.to_thread(self._runner, self.binary, "uncomplete", rid)
            if not res.get("ok"):
                raise RuntimeError(res.get("error") or "uncomplete failed")
            self._recently_done.pop(rid, None)
            self._prune_done()
            try:
                self._raw = await asyncio.to_thread(self._runner, self.binary, "list")
            except Exception:
                pass
            self._rebuild_and_publish()

    @action("refresh", "apple_reminders.refresh", icon="refresh")
    async def refresh_now(self):
        await self._fetch_and_publish()

    @action("open", "apple_reminders.open_app", icon="monitor")
    async def open_app(self):
        xdg.spawn(["open", "-a", "Reminders"])

    def stream_deck(self, w, cols, rows):
        st = self._state or {}
        if not st.get("connected"):
            return None
        chosen = w.get("list") or "all"
        items = [it for it in st.get("items") or [] if not it.get("done") and (chosen == "all" or it["list_id"] == chosen)]
        if cols * rows == 1:
            n = len(items)
            label = self.t("apple_reminders.name")
            if chosen != "all":
                found = next((l["name"] for l in st.get("lists") or [] if l["id"] == chosen), None)
                if found:
                    label = found
            return {"faces": [{"value": str(n), "foot": label, "tone": "warn" if any(i["late"] for i in items) else None}]}
        faces = []
        for it in items[: cols * rows]:
            faces.append({
                "icon": "check",
                "title": helper.fold(it["text"], 28),
                "foot": it["list"],
                "tone": "warn" if it["late"] else None,
                "action": "apple_reminders.complete",
                "params": {"id": it["id"]},
            })
        return {"faces": faces} if faces else {"faces": [{"icon": "check", "title": self.t("apple_reminders.all_done")}]}
