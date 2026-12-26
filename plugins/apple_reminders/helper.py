"""macOS EventKit bridge for Apple Reminders.

Compiles native/DashHubReminders.m with an embedded Info.plist (containing
NSRemindersFullAccessUsageDescription) into a small standalone helper binary
in DashHub's data directory. No AppKit or WindowServer connection is opened.
Import-safe and testable on every OS.
"""

import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from dashhub.xdg import clean_env

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "native" / "DashHubReminders.m"
PLIST = HERE / "native" / "Info.plist"
TIMEOUT = 20
MAX_ITEMS = 200
MAX_TEXT = 200
MAX_NAME = 80
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def fold(text, limit=MAX_TEXT):
    text = " ".join(str(text or "")[:2000].split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def clean_color(value):
    s = str(value or "").strip()
    return s.lower() if COLOR_RE.fullmatch(s) else ""


def is_late(day, hm, now_dt):
    if not day:
        return False
    today = now_dt.date().isoformat()
    if day < today:
        return True
    if day == today and hm:
        return hm < now_dt.strftime("%H:%M")
    return False


def build_state(raw, now_dt=None, recently_done=None):
    """Normalize raw EventKit helper payload into the published DashHub state dict."""
    now_dt = now_dt or dt.datetime.now()
    today = now_dt.date().isoformat()
    recently_done = recently_done or {}

    if not isinstance(raw, dict) or not raw.get("authorized", False):
        status = (raw or {}).get("status") if isinstance(raw, dict) else "error"
        err = (raw or {}).get("error") if isinstance(raw, dict) else "failed"
        return {
            "connected": False,
            "status": status or "denied",
            "problem": err or "denied",
            "day": today,
            "total": 0,
            "overdue": 0,
            "due_today": 0,
            "lists": [],
            "items": [],
        }

    lists = []
    list_order = {}
    list_meta = {}
    for idx, entry in enumerate(raw.get("lists") or []):
        if not isinstance(entry, dict):
            continue
        lid = str(entry.get("id") or "").strip()
        if not lid:
            continue
        info = {
            "id": lid,
            "name": fold(entry.get("name"), MAX_NAME) or "Reminders",
            "color": clean_color(entry.get("color")),
            "source": fold(entry.get("source"), 40),
            "count": 0,
        }
        list_order[lid] = idx
        list_meta[lid] = info
        lists.append(info)

    items = []
    seen = set()
    overdue = 0
    due_today = 0

    for entry in raw.get("items") or []:
        if not isinstance(entry, dict):
            continue
        rid = str(entry.get("id") or "").strip()
        if not rid or rid in seen:
            continue
        seen.add(rid)
        lid = str(entry.get("list_id") or "").strip()
        meta = list_meta.get(lid)
        if not meta and lid:
            meta = {
                "id": lid,
                "name": fold(entry.get("list"), MAX_NAME) or "Reminders",
                "color": clean_color(entry.get("color")),
                "source": "",
                "count": 0,
            }
            list_order[lid] = len(lists)
            list_meta[lid] = meta
            lists.append(meta)
        day = str(entry.get("day") or "").strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            day = ""
        hm = str(entry.get("time") or "").strip() if day else ""
        if not re.fullmatch(r"\d{2}:\d{2}", hm):
            hm = ""
        late = is_late(day, hm, now_dt)
        prio = entry.get("priority")
        prio = prio if isinstance(prio, int) and prio in (0, 1, 2, 3) else 0
        done = rid in recently_done
        if not done:
            if meta:
                meta["count"] += 1
            if late:
                overdue += 1
            elif day == today:
                due_today += 1
        items.append({
            "id": rid,
            "text": fold(entry.get("title"), MAX_TEXT) or "…",
            "list_id": lid,
            "list": meta["name"] if meta else fold(entry.get("list"), MAX_NAME),
            "color": meta["color"] if meta else clean_color(entry.get("color")),
            "day": day,
            "time": hm,
            "late": late,
            "priority": prio,
            "has_notes": bool(entry.get("has_notes")),
            "done": done,
        })

    # Keep recently completed items visible briefly for one-tap Undo even after EventKit removes them from incomplete query.
    for rid, saved in recently_done.items():
        if rid in seen or not isinstance(saved, dict):
            continue
        seen.add(rid)
        lid = saved.get("list_id") or ""
        meta = list_meta.get(lid)
        items.append({
            **saved,
            "id": rid,
            "list": meta["name"] if meta else saved.get("list", ""),
            "color": meta["color"] if meta else saved.get("color", ""),
            "done": True,
        })

    def sort_key(it):
        # Preserve Apple Reminders list order, then overdue -> due date/time -> priority -> title.
        lo = list_order.get(it["list_id"], 9999)
        day_rank = (0 if it["late"] else (1 if it["day"] == today else (2 if it["day"] else 3)))
        prio_rank = it["priority"] if it["priority"] in (1, 2, 3) else 9
        return (lo, day_rank, it["day"] or "9999-99-99", it["time"] or "99:99", prio_rank, it["text"].casefold())

    items.sort(key=sort_key)
    total = sum(l["count"] for l in lists)
    return {
        "connected": True,
        "status": "full",
        "problem": None,
        "day": today,
        "total": total,
        "overdue": overdue,
        "due_today": due_today,
        "lists": lists,
        "items": items[:MAX_ITEMS],
    }


def needs_build(binary: Path) -> bool:
    if not binary.is_file() or not os.access(binary, os.X_OK):
        return True
    try:
        bin_mtime = binary.stat().st_mtime
        return max(SOURCE.stat().st_mtime, PLIST.stat().st_mtime) > bin_mtime
    except OSError:
        return True


def build(binary: Path) -> Path:
    binary = Path(binary)
    binary.parent.mkdir(parents=True, exist_ok=True)
    tmp = binary.with_suffix(".tmp")
    cmd = [
        "clang", "-fobjc-arc", "-O2", "-Wall",
        "-framework", "Foundation", "-framework", "EventKit", "-framework", "CoreGraphics",
        "-Xlinker", "-sectcreate", "-Xlinker", "__TEXT", "-Xlinker", "__info_plist", "-Xlinker", str(PLIST),
        "-o", str(tmp), str(SOURCE),
    ]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=clean_env())
    if done.returncode != 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError((done.stderr or done.stdout or "clang failed").strip()[:300])
    os.replace(tmp, binary)
    return binary


def run_helper(binary: Path, *args: str) -> dict:
    if sys.platform != "darwin":
        raise RuntimeError("Apple Reminders only runs on macOS")
    if needs_build(binary):
        build(binary)
    done = subprocess.run(
        [str(binary), *args],
        capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL, env=clean_env(),
    )
    out = (done.stdout or "").strip()
    if not out:
        err = (done.stderr or f"exit {done.returncode}").strip()
        raise RuntimeError(err[:300])
    try:
        return json.loads(out.splitlines()[-1])
    except ValueError as e:
        raise RuntimeError(f"invalid helper response: {e}") from e
