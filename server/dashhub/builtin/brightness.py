import asyncio
import ctypes
import math
import os
import re
import subprocess
import sys
from pathlib import Path

from aiohttp import web

from .. import xdg
from ..api import Plugin, action, button, control, field, slider

INPUT_DISPLAY = field("display", "core.brightness_display", kind="remote", url="/p/brightness/input-displays")
INPUT_SOURCE = field("source", "core.monitor_input", kind="remote", url="/p/brightness/input-sources?display={display}", custom=True, help="core.monitor_input_help")

DISPLAY = field("display", "core.brightness_display", kind="remote", url="/p/brightness/displays", default="all")
LEVEL = field("percent", "core.brightness_percent", kind="range", default=50, min=0, max=100, step=1)


def command(*args):
    env = xdg.clean_env()
    env["LC_ALL"] = "C"
    try:
        result = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=4)
        if result.returncode == 0:
            return result.stdout.decode(errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def percentage(value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("Invalid brightness")
    return min(100, max(0, round(value)))


def linux_displays(target=None, value=0, relative=False):
    result = {}
    brightnessctl, ddcutil = xdg.which("brightnessctl"), xdg.which("ddcutil")
    backlights = sorted(Path("/sys/class/backlight").glob("*"))
    for path in backlights:
        key = f"panel_{path.name}"
        if target not in (None, "all", key):
            continue
        level, reason = None, "core.brightness_needs_brightnessctl"
        if brightnessctl:
            reason = "core.brightness_permissions"
            args = (brightnessctl, "-c", "backlight", "-d", path.name)
            try:
                highest = int((path / "max_brightness").read_text())
                current = int((path / "brightness").read_text())
                if highest > 0:
                    level = percentage(current * 100 / highest)
                    if target is not None:
                        new = percentage(level + value if relative else value)
                        if command(*args, "set", f"{new}%") is None:
                            level = None
                        else:
                            level = percentage(int((path / "brightness").read_text()) * 100 / highest)
            except (OSError, ValueError):
                level = None
        result[key] = (path.name, level, reason)

    for path in sorted(Path("/sys/class/drm").glob("card*-*")):
        try:
            if (path / "status").read_text().strip() != "connected":
                continue
        except OSError:
            continue
        if backlights and re.search(r"-(?:eDP|LVDS|DSI)-", path.name):
            continue
        key = f"ddc_{path.name}"
        if target not in (None, "all", key):
            continue
        level, reason = None, "core.brightness_needs_ddcutil"
        bus = (path / "ddc").resolve().name
        if ddcutil:
            reason = "core.brightness_ddc_unavailable"
            if re.fullmatch(r"i2c-\d+", bus):
                args = (ddcutil, "--bus", bus.removeprefix("i2c-"), "--terse")
                answer = command(*args, "getvcp", "10")
                match = re.search(r"^VCP\s+10\s+C\s+(\d+)\s+(\d+)", answer or "", re.M)
                if match and (highest := int(match[2])) > 0:
                    level = percentage(int(match[1]) * 100 / highest)
                    if target is not None:
                        new = percentage(level + value if relative else value)
                        level = new if command(*args, "setvcp", "10", str(round(new * highest / 100))) is not None else None
        result[key] = (path.name.partition("-")[2], level, reason)
    return result


DISPLAY_SERVICES = "/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices"
GAMMA_FLOOR = 0.15
_panel = None
_gamma_base = {}
_gamma_used = False


def mac_gamma_level(display):
    from Quartz import CGGetDisplayTransferByFormula

    err, rmin, rmax, rgam, gmin, gmax, ggam, bmin, bmax, bgam = CGGetDisplayTransferByFormula(
        display, None, None, None, None, None, None, None, None, None
    )
    if err:
        return None
    _gamma_base.setdefault(display, (rmin, rgam, gmin, ggam, bmin, bgam))
    avg = (rmax + gmax + bmax) / 3.0
    if avg <= GAMMA_FLOOR:
        return 0
    return percentage((avg - GAMMA_FLOOR) / (1.0 - GAMMA_FLOOR) * 100.0)


def mac_gamma_set(display, percent):
    global _gamma_used
    from Quartz import CGGetDisplayTransferByFormula, CGSetDisplayTransferByFormula

    pct = percentage(percent)
    if display not in _gamma_base:
        err, rmin, _, rgam, gmin, _, ggam, bmin, _, bgam = CGGetDisplayTransferByFormula(
            display, None, None, None, None, None, None, None, None, None
        )
        base = (0.0, 1.0, 0.0, 1.0, 0.0, 1.0) if err else (rmin, rgam, gmin, ggam, bmin, bgam)
        _gamma_base[display] = base
    rmin, rgam, gmin, ggam, bmin, bgam = _gamma_base[display]
    scale = 1.0 if pct >= 100 else GAMMA_FLOOR + (1.0 - GAMMA_FLOOR) * (pct / 100.0)
    if CGSetDisplayTransferByFormula(display, rmin, scale, rgam, gmin, scale, ggam, bmin, scale, bgam) != 0:
        return None
    _gamma_used = True
    return pct


def mac_panel():
    """Apple's own brightness control, which drives built-in screens and Apple displays without any extra tool."""
    global _panel
    if _panel is None:
        try:
            lib = ctypes.CDLL(DISPLAY_SERVICES)
            lib.DisplayServicesCanChangeBrightness.argtypes, lib.DisplayServicesCanChangeBrightness.restype = [ctypes.c_uint32], ctypes.c_bool
            lib.DisplayServicesGetBrightness.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_float)]
            lib.DisplayServicesSetBrightness.argtypes = [ctypes.c_uint32, ctypes.c_float]
            lib.DisplayServicesGetBrightness.restype = lib.DisplayServicesSetBrightness.restype = ctypes.c_int32
            _panel = lib
        except (OSError, AttributeError):
            _panel = False
    return _panel or None


def panel_level(lib, display):
    value = ctypes.c_float(0)
    if not lib.DisplayServicesCanChangeBrightness(display) or lib.DisplayServicesGetBrightness(display, ctypes.byref(value)):
        return None
    return percentage(value.value * 100)


def mac_displays(target=None, value=0, relative=False, panel=None, external=None):
    from Quartz import CGDisplayIsBuiltin, CGGetOnlineDisplayList

    status, displays, _ = CGGetOnlineDisplayList(32, None, None)
    if status:
        return {}
    panel = panel or mac_panel()
    result, others = {}, []
    for n, display in enumerate(displays):
        key = f"mac_{display:x}"
        level = panel_level(panel, display) if panel else None
        if level is None:
            others.append((n, display, bool(CGDisplayIsBuiltin(display))))
            continue
        if target not in (None, "all", key):
            continue
        if target is not None:
            new = percentage(level + value if relative else value)
            level = panel_level(panel, display) if panel.DisplayServicesSetBrightness(display, new / 100) == 0 else None
        result[key] = ("core.brightness_internal" if CGDisplayIsBuiltin(display) else f"Display {n + 1}", level, "core.brightness_unsupported")
    if others:
        result.update(mac_external(others, target, value, relative, external))
    return result


def mac_external(others, target, value, relative, external=None, gamma=None):
    """Screens Apple's control does not drive: over DDC on Apple silicon, software gamma fallback, or Homebrew tool."""
    use_gamma = gamma if gamma is not None else (external is None)
    if external is None:
        from ..macos.ddc import screens as external
    externals = [o for o in others if not o[2]]
    external.recount(len(externals))
    levels = external.levels() if externals else []
    result = {}
    if levels:
        others = [o for o in others if o[2]]
        for i, (level, _) in enumerate(levels):
            key = f"ddc_{i}"
            if target not in (None, "all", key):
                continue
            if level is not None and target is not None:
                level = external.set(i, percentage(level + value if relative else value))
            elif level is None and use_gamma and i < len(externals):
                did = externals[i][1]
                cur = mac_gamma_level(did)
                if cur is not None:
                    level = mac_gamma_set(did, cur + value if relative else value) if target is not None else cur
            result[key] = (f"External display {i + 1}", level, "core.brightness_ddc_unavailable")
    if not others:
        return result
    if use_gamma:
        remaining = []
        for n, display, builtin in others:
            key = f"mac_{display:x}"
            if not builtin:
                cur = mac_gamma_level(display)
                if cur is not None:
                    if target in (None, "all", key):
                        level = mac_gamma_set(display, cur + value if relative else value) if target is not None else cur
                        result[key] = (f"Display {n + 1}", level, "core.brightness_unsupported")
                    continue
            remaining.append((n, display, builtin))
        others = remaining
        if not others:
            return result
    exe = xdg.which("brightness")
    answer = command(exe, "-l") if exe else ""
    indices = dict(re.findall(r"^display (\d+): .*\bID (0x[0-9a-f]+)", answer or "", re.M))
    levels = dict(re.findall(r"^display (\d+): brightness ([0-9.]+)", answer or "", re.M))
    for n, display, builtin in others:
        key = f"mac_{display:x}"
        if target not in (None, "all", key):
            continue
        index = next((i for i, identifier in indices.items() if int(identifier, 16) == display), None)
        level = percentage(float(levels[index]) * 100) if index in levels else None
        if level is not None and target is not None:
            new = percentage(level + value if relative else value)
            if command(exe, "-d", hex(display), str(new / 100)) is not None:
                # The tool can exit successfully even if the display refused the write.
                confirmed = command(exe, "-l")
                read = re.search(rf"^display {index}: brightness ([0-9.]+)", confirmed or "", re.M)
                level = percentage(float(read[1]) * 100) if read else None
            else:
                level = None
        name = "core.brightness_internal" if builtin else f"Display {n + 1}"
        result[key] = (name, level, "core.brightness_unsupported" if exe else "core.brightness_needs_mac_tool")
    return result


def displays(target=None, value=0, relative=False):
    if sys.platform == "win32":
        from .brightness_windows import windows_displays

        return windows_displays(target, value, relative)
    if sys.platform == "darwin":
        return mac_displays(target, value, relative)
    return linux_displays(target, value, relative)


def mac_asleep():
    from Quartz import CGDisplayIsAsleep, CGGetOnlineDisplayList

    status, displays, _ = CGGetOnlineDisplayList(32, None, None)
    return not status and bool(displays) and all(CGDisplayIsAsleep(d) for d in displays)


def linux_asleep(drm=Path("/sys/class/drm")):
    # Under X11 the NVIDIA driver can leave these files on "Off" with the screen lit, so X answers there.
    if not os.environ.get("WAYLAND_DISPLAY"):
        exe = xdg.which("xset") if os.environ.get("DISPLAY") else None
        return bool(exe and re.search(r"Monitor is (?:Off|in Standby|in Suspend)", command(exe, "q") or ""))
    states = []
    for path in drm.glob("card*-*"):
        try:
            if (path / "status").read_text().strip() == "connected":
                states.append((path / "dpms").read_text().strip())
        except OSError:
            continue
    return bool(states) and "On" not in states


def asleep():
    if sys.platform == "win32":
        from .brightness_windows import display_off

        return display_off()
    return mac_asleep() if sys.platform == "darwin" else linux_asleep()


class Brightness(Plugin):
    id = "brightness"
    name = "core.brightness"
    description = "core.brightness_description"
    category = "windows"
    keywords = ["DDC/CI"]
    icon = "sun"
    interval = 45
    on_demand = shown_only = True
    presets = [slider("core.brightness", "sun", "brightness.level", display="all", w=3, h=4, design="rail"),
               button("core.monitor_input_switch", "monitor", "brightness.input", keywords=["DDC/CI", "HDMI", "DisplayPort"])]

    async def start(self):
        self.lock = asyncio.Lock()
        self.displays = {}
        await asyncio.to_thread(asleep)

    async def stop(self):
        if sys.platform == "darwin" and _gamma_used:
            from Quartz import CGDisplayRestoreColorSyncSettings
            await asyncio.to_thread(CGDisplayRestoreColorSyncSettings)

    def _state(self):
        levels = {key: level / 100 for key, (_, level, _) in self.displays.items() if level is not None}
        levels["all"] = sum(levels.values()) / len(levels) if levels else None
        return {"levels": levels, "unavailable": self.t("core.brightness_unsupported"), "displays": [
            {"id": key, "name": self.t(name) if name.startswith("core.") else name,
             "reason": self.t(reason) if level is None else None}
            for key, (name, level, reason) in self.displays.items()
        ]}

    async def poll(self):
        async with self.lock:
            # Some monitors wake up, disconnect and sleep again each time DDC/CI asks them something.
            if await asyncio.to_thread(asleep):
                return self._state()
            self.displays = await asyncio.to_thread(displays)
            return self._state()

    def routes(self):
        return [("GET", "displays", self._choices), ("GET", "input-displays", self._input_displays),
                ("GET", "input-sources", self._input_sources)]

    async def _choices(self, req):
        data = await self.poll() if not self.displays else self._state()
        self.publish(data)
        return web.json_response([{"value": "all", "label": self.t("core.brightness_all")}, *(
            {"value": d["id"], "label": f"{d['name']} · {d['reason']}" if d["reason"] else d["name"]}
            for d in data["displays"]
        )])

    async def _input_displays(self, req):
        from .monitor_inputs import input_displays
        async with self.lock:
            found = await asyncio.to_thread(input_displays)
        return web.json_response([{"value": key, "label": name} for key, (name, _, _) in found.items()])

    async def _input_sources(self, req):
        from .monitor_inputs import input_choices, input_displays
        display = req.query.get("display", "")
        if not display or display == "all":
            return web.json_response([])
        async with self.lock:
            found = (await asyncio.to_thread(input_displays, display)).get(display)
        return web.json_response(input_choices(found[2], found[1]) if found else [])

    @action("input", "core.monitor_input_switch", icon="monitor", fields=[INPUT_DISPLAY, INPUT_SOURCE],
            keywords=["DDC/CI", "HDMI", "DisplayPort"])
    async def set_input(self, display="", source=""):
        from .monitor_inputs import switch_input
        async with self.lock:
            if not await asyncio.to_thread(switch_input, display, source):
                raise ValueError(self.t("core.monitor_input_unavailable"))

    async def _set(self, display, value, relative=False):
        async with self.lock:
            target = str(display or "all")
            changed = await asyncio.to_thread(displays, target, value, relative)
            self.displays = changed if target == "all" else {**self.displays, **changed}
            self.publish(self._state())
        if not any(level is not None for _, level, _ in changed.values()):
            reason = next((reason for _, _, reason in changed.values()), "core.brightness_unsupported")
            raise ValueError(self.t(reason))

    @control("level", "core.brightness", icon="sun", value="brightness.levels.{display}", fields=[DISPLAY])
    async def level(self, value=0, display="all"):
        await self._set(display, percentage(float(value) * 100))

    @action("set", "core.brightness_set", icon="sun", fields=[DISPLAY, LEVEL])
    async def set_level(self, display="all", percent=50):
        await self._set(display, percentage(percent))

    @action("up", "core.brightness_up", icon="sun", short="core.brightness_up", fields=[DISPLAY])
    async def up(self, display="all"):
        await self._set(display, 10, True)

    @action("down", "core.brightness_down", icon="sun", short="core.brightness_down", fields=[DISPLAY])
    async def down(self, display="all"):
        await self._set(display, -10, True)
