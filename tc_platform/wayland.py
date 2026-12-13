import atexit
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib


_BUS_NAME = "org.turingcomplete.Automation"
_OBJECT_PATH = "/org/turingcomplete/Automation"
_INTERFACE = _BUS_NAME
_KWIN_SERVICE = "org.kde.KWin"
_KWIN_SCRIPT_PATH = "/Scripting"
_KWIN_SCRIPT_INTERFACE = "org.kde.kwin.Scripting"
_SCRIPT_PLUGIN = "tc-automation-window-provider"
_SCRIPT_PATH = Path(__file__).with_name("kwin.js")
_TARGET_TITLE = os.environ.get("TURING_COMPLETE_TITLE", "Turing Complete").casefold()
_TARGET_EXECUTABLE = os.environ.get("TURING_COMPLETE_EXECUTABLE", "")
_TARGET_BASENAME = Path(_TARGET_EXECUTABLE).name or "Turing Complete.x86_64"
_MAIN_CONTEXT = GLib.MainContext.default()
_DBUS_LOOP_INITIALIZED = False


@dataclass(frozen=True)
class WindowInfo:
    pid: int
    title: str
    x: int
    y: int
    width: int
    height: int
    fullscreen: bool
    client_x: int
    client_y: int
    client_width: int
    client_height: int
    buffer_x: int
    buffer_y: int
    buffer_width: int
    buffer_height: int
    resource_name: str
    resource_class: str

    @classmethod
    def from_record(cls, record):
        return cls(
            pid=int(record["pid"]),
            title=str(record["title"]),
            x=round(record["x"]),
            y=round(record["y"]),
            width=round(record["width"]),
            height=round(record["height"]),
            fullscreen=bool(record["fullscreen"]),
            client_x=round(record["clientX"]),
            client_y=round(record["clientY"]),
            client_width=round(record["clientWidth"]),
            client_height=round(record["clientHeight"]),
            buffer_x=round(record["bufferX"]),
            buffer_y=round(record["bufferY"]),
            buffer_width=round(record["bufferWidth"]),
            buffer_height=round(record["bufferHeight"]),
            resource_name=str(record["resourceName"]),
            resource_class=str(record["resourceClass"]),
        )

    @property
    def size(self):
        return self.width, self.height


@dataclass(frozen=True)
class ScreenInfo:
    x: int
    y: int
    width: int
    height: int


class _SnapshotReceiver(dbus.service.Object):
    def __init__(self, bus_name, owner):
        super().__init__(bus_name, _OBJECT_PATH)
        self._owner = owner

    @dbus.service.method(_INTERFACE, in_signature="s", out_signature="")
    def UpdateWindows(self, payload):
        self._owner._accept_snapshot(json.loads(str(payload)))

    @dbus.service.method(_INTERFACE, in_signature="dd", out_signature="")
    def UpdateCursor(self, x, y):
        self._owner._accept_cursor(float(x), float(y))


class KWinWindowProvider:
    def __init__(self, timeout=10.0):
        global _DBUS_LOOP_INITIALIZED
        if os.environ.get("XDG_SESSION_TYPE", "").lower() != "wayland":
            raise RuntimeError("The KWin window provider requires a Wayland session.")
        if not _DBUS_LOOP_INITIALIZED:
            DBusGMainLoop(set_as_default=True)
            _DBUS_LOOP_INITIALIZED = True

        self._timeout = timeout
        self._snapshot = None
        self._cursor = None
        self._bus = dbus.SessionBus()
        try:
            self._bus_name = dbus.service.BusName(
                _BUS_NAME, bus=self._bus, do_not_queue=True
            )
        except dbus.exceptions.NameExistsException as exc:
            raise RuntimeError(
                "Another Turing Complete automation process already owns the "
                "KWin D-Bus bridge."
            ) from exc
        self._receiver = _SnapshotReceiver(self._bus_name, self)
        self._closed = False
        atexit.register(self.close)
        self._start_kwin_script()
        self._wait_for_snapshot()

    def _accept_snapshot(self, snapshot):
        self._snapshot = snapshot
        cursor = snapshot.get("cursor")
        if cursor:
            self._cursor = (float(cursor["x"]), float(cursor["y"]))

    def _accept_cursor(self, x, y):
        self._cursor = (x, y)

    def _start_kwin_script(self):
        if not _SCRIPT_PATH.is_file():
            raise RuntimeError(f"KWin script not found: {_SCRIPT_PATH}")
        try:
            obj = self._bus.get_object(_KWIN_SERVICE, _KWIN_SCRIPT_PATH)
            scripting = dbus.Interface(obj, _KWIN_SCRIPT_INTERFACE)
            if scripting.isScriptLoaded(_SCRIPT_PLUGIN):
                scripting.unloadScript(_SCRIPT_PLUGIN)
            result = scripting.loadScript(
                str(_SCRIPT_PATH), _SCRIPT_PLUGIN, signature="ss"
            )
            if int(result) < 0:
                raise RuntimeError(f"KWin rejected the window script (code {result}).")
            scripting.start()
        except dbus.DBusException as exc:
            raise RuntimeError(f"Unable to start the KWin window script: {exc}") from exc

    def _dispatch_dbus(self):
        while _MAIN_CONTEXT.pending():
            _MAIN_CONTEXT.iteration(False)

    def _wait_for_snapshot(self):
        deadline = time.monotonic() + self._timeout
        while self._snapshot is None and time.monotonic() < deadline:
            self._dispatch_dbus()
            time.sleep(0.01)
        if self._snapshot is None:
            raise TimeoutError(
                "KWin did not return a window snapshot. Check that the KWin "
                "scripting D-Bus interface is available."
            )

    @property
    def screen(self):
        self._dispatch_dbus()
        self._wait_for_snapshot()
        item = self._snapshot["screen"]
        return ScreenInfo(
            x=round(item["x"]),
            y=round(item["y"]),
            width=round(item["width"]),
            height=round(item["height"]),
        )

    @property
    def cursor(self):
        self._dispatch_dbus()
        self._wait_for_snapshot()
        return self._cursor

    def windows(self):
        self._dispatch_dbus()
        self._wait_for_snapshot()
        return [
            WindowInfo.from_record(item)
            for item in self._snapshot.get("windows", [])
            if item.get("pid")
        ]

    def _process_matches(self, pid):
        proc_exe = Path(f"/proc/{pid}/exe")
        try:
            executable = os.path.realpath(os.readlink(proc_exe))
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            executable = ""
        if executable:
            if _TARGET_EXECUTABLE and os.path.realpath(_TARGET_EXECUTABLE) == executable:
                return True
            if Path(executable).name.casefold() == _TARGET_BASENAME.casefold():
                return True
        try:
            command = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(
                errors="replace"
            )
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            command = ""
        return _TARGET_BASENAME.casefold() in command.casefold()

    def get_window(self, title=None):
        title_match = (title or _TARGET_TITLE).casefold()
        candidates = self.windows()
        for window in reversed(candidates):
            if self._process_matches(window.pid):
                return window
        for window in reversed(candidates):
            if title_match and title_match in window.title.casefold():
                return window
        return None

    def close(self):
        if self._closed:
            return
        self._closed = True
        atexit.unregister(self.close)
        try:
            obj = self._bus.get_object(_KWIN_SERVICE, _KWIN_SCRIPT_PATH)
            dbus.Interface(obj, _KWIN_SCRIPT_INTERFACE).unloadScript(_SCRIPT_PLUGIN)
        except dbus.DBusException:
            pass
        self._receiver.remove_from_connection()


_default_provider: Optional[KWinWindowProvider] = None


def get_provider():
    global _default_provider
    if _default_provider is None:
        _default_provider = KWinWindowProvider()
    return _default_provider


def get_window(title=None, timeout=10.0):
    deadline = time.monotonic() + timeout
    provider = get_provider()
    while True:
        window = provider.get_window(title)
        if window is not None:
            return window
        if time.monotonic() >= deadline:
            raise LookupError(
                "Turing Complete window was not found. Start the native Linux game "
                "and check TURING_COMPLETE_EXECUTABLE / TURING_COMPLETE_TITLE."
            )
        provider._dispatch_dbus()
        time.sleep(0.1)
