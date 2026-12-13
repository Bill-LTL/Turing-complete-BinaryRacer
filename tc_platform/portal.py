import atexit
import json
import os
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

import dbus
import numpy as np
from gi import require_version

require_version("Gst", "1.0")
require_version("GstApp", "1.0")
require_version("GstVideo", "1.0")
from gi.repository import GLib, Gst, GstApp, GstVideo

from .wayland import get_provider, get_window


_PORTAL_BUS = "org.freedesktop.portal.Desktop"
_PORTAL_PATH = "/org/freedesktop/portal/desktop"
_REQUEST_IFACE = "org.freedesktop.portal.Request"
_SESSION_IFACE = "org.freedesktop.portal.Session"
_SCREENCAST_IFACE = "org.freedesktop.portal.ScreenCast"
_REMOTE_IFACE = "org.freedesktop.portal.RemoteDesktop"
_EVDEV_BUTTONS = {"left": 0x110, "right": 0x111, "middle": 0x112}
_KEYSYMS = {
    "enter": 0xFF0D,
    "return": 0xFF0D,
    "escape": 0xFF1B,
    "esc": 0xFF1B,
    "space": 0x20,
    "tab": 0xFF09,
    "backspace": 0xFF08,
    "delete": 0xFFFF,
    "up": 0xFF52,
    "down": 0xFF54,
    "left": 0xFF51,
    "right": 0xFF53,
    "home": 0xFF50,
    "end": 0xFF57,
    "pageup": 0xFF55,
    "pagedown": 0xFF56,
    "shift": 0xFFE1,
    "ctrl": 0xFFE3,
    "control": 0xFFE3,
    "alt": 0xFFE9,
    "super": 0xFFEB,
}

Gst.init(None)


@dataclass(frozen=True)
class CapturedFrame:
    image: np.ndarray
    origin_x: int
    origin_y: int
    logical_width: int
    logical_height: int


class PortalSession:
    def __init__(self, request_timeout=120):
        self._request_timeout = request_timeout
        self._provider = get_provider()
        self._bus = dbus.SessionBus()
        self._portal = self._bus.get_object(_PORTAL_BUS, _PORTAL_PATH)
        self._screencast = dbus.Interface(self._portal, _SCREENCAST_IFACE)
        self._remote = dbus.Interface(self._portal, _REMOTE_IFACE)
        self._capture_session_handle = None
        self._input_session_handle = None
        self._pipewire_fd = None
        self._capture_streams = []
        self._pipeline = None
        self._appsink = None
        self._capture_stream_id = None
        self._restore_path = (
            Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
            / "turing-complete-wayland"
            / "portal.json"
        )
        self._pointer = self._provider.cursor
        self._keycodes = set()
        atexit.register(self.close)

    def _options(self, **values):
        return dbus.Dictionary(values, signature="sv")

    def _portal_request(self, method, interface, args, options):
        token = f"tc_{uuid.uuid4().hex}"
        options = dict(options)
        options["handle_token"] = dbus.String(token)
        expected_suffix = f"/{token}"
        response = {}
        events = []

        def on_response(code, results, **_kwargs):
            event = (response_path["value"], int(code), dict(results))
            events.append(event)
            if event[0].endswith(expected_suffix):
                response["code"] = int(code)
                response["results"] = dict(results)

        response_path = {"value": ""}
        match = self._bus.add_signal_receiver(
            on_response,
            signal_name="Response",
            dbus_interface=_REQUEST_IFACE,
            bus_name=_PORTAL_BUS,
        )
        try:
            request_path = str(
                getattr(self._portal, method)(
                    *args,
                    self._options(**options),
                    dbus_interface=interface,
                )
            )
            response_path["value"] = request_path
            for event_path, code, results in events:
                if event_path.endswith(expected_suffix):
                    response["code"] = code
                    response["results"] = results
                    break
            deadline = time.monotonic() + self._request_timeout
            context = GLib.MainContext.default()
            while "code" not in response and time.monotonic() < deadline:
                while context.pending():
                    context.iteration(False)
                time.sleep(0.01)
            if "code" not in response:
                raise TimeoutError(
                    f"Timed out waiting for the {method} desktop permission response."
                )
            if response["code"] != 0:
                raise PermissionError(
                    f"The desktop portal rejected {method} (response "
                    f"{response['code']})."
                )
            return response["results"]
        finally:
            match.remove()

    def _saved_restore_tokens(self):
        try:
            return json.loads(self._restore_path.read_text())
        except FileNotFoundError:
            return {}
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Unable to read Portal state file: {exc}") from exc

    def _write_restore_tokens(self, tokens):
        self._restore_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self._restore_path.parent, 0o700)
        fd, temporary_path = tempfile.mkstemp(
            prefix=".portal-", dir=self._restore_path.parent
        )
        try:
            with os.fdopen(fd, "w") as state_file:
                os.fchmod(state_file.fileno(), 0o600)
                json.dump(tokens, state_file)
                state_file.flush()
                os.fsync(state_file.fileno())
            os.replace(temporary_path, self._restore_path)
        finally:
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)

    def _save_restore_token(self, key, token):
        tokens = self._saved_restore_tokens()
        if token:
            tokens[key] = str(token)
        else:
            tokens.pop(key, None)
        self._write_restore_tokens(tokens)

    def _open_capture_session(self):
        get_window(timeout=10)
        create = self._portal_request(
            "CreateSession",
            _SCREENCAST_IFACE,
            (),
            {"session_handle_token": dbus.String(f"tc_{uuid.uuid4().hex}")},
        )
        self._capture_session_handle = str(create["session_handle"])
        restore_token = self._saved_restore_tokens().get("screencast")
        select_sources = {
            "types": dbus.UInt32(2),
            "multiple": dbus.Boolean(False),
            "persist_mode": dbus.UInt32(2),
        }
        if restore_token:
            select_sources["restore_token"] = dbus.String(restore_token)
        self._portal_request(
            "SelectSources",
            _SCREENCAST_IFACE,
            (dbus.ObjectPath(self._capture_session_handle),),
            select_sources,
        )
        started = self._portal_request(
            "Start",
            _SCREENCAST_IFACE,
            (dbus.ObjectPath(self._capture_session_handle), dbus.String("")),
            {},
        )
        self._capture_streams = list(started.get("streams", []))
        if not self._capture_streams:
            raise RuntimeError(
                "The portal started without a window stream. Select the Turing "
                "Complete window in the KDE sharing dialog."
            )
        self._save_restore_token("screencast", started.get("restore_token"))
        remote = self._screencast.OpenPipeWireRemote(
            dbus.ObjectPath(self._capture_session_handle), self._options()
        )
        self._pipewire_fd = int(remote.take())
        self._capture_stream_id = int(self._capture_streams[0][0])
        self._build_pipeline()

    def _open_input_session(self):
        create = self._portal_request(
            "CreateSession",
            _REMOTE_IFACE,
            (),
            {"session_handle_token": dbus.String(f"tc_{uuid.uuid4().hex}")},
        )
        self._input_session_handle = str(create["session_handle"])
        remote_version = self._interface_version(_REMOTE_IFACE)
        device_options = {"types": dbus.UInt32(3)}
        if remote_version >= 2:
            device_options["persist_mode"] = dbus.UInt32(2)
            restore_token = self._saved_restore_tokens().get("remote_desktop")
            if restore_token:
                device_options["restore_token"] = dbus.String(restore_token)
        self._portal_request(
            "SelectDevices",
            _REMOTE_IFACE,
            (dbus.ObjectPath(self._input_session_handle),),
            device_options,
        )
        started = self._portal_request(
            "Start",
            _REMOTE_IFACE,
            (dbus.ObjectPath(self._input_session_handle), dbus.String("")),
            {},
        )
        self._save_restore_token("remote_desktop", started.get("restore_token"))
        self._provider._dispatch_dbus()
        if self._provider.cursor is not None:
            self._pointer = self._provider.cursor

    def _interface_version(self, interface):
        properties = dbus.Interface(
            self._portal, "org.freedesktop.DBus.Properties"
        )
        return int(properties.Get(interface, "version"))

    def _build_pipeline(self):
        pipeline = Gst.Pipeline.new("turing-complete-capture")
        source = Gst.ElementFactory.make("pipewiresrc", "portal-source")
        convert = Gst.ElementFactory.make("videoconvert", "convert")
        caps_filter = Gst.ElementFactory.make("capsfilter", "bgr-format")
        sink = Gst.ElementFactory.make("appsink", "frame-sink")
        if not all((pipeline, source, convert, caps_filter, sink)):
            raise RuntimeError(
                "GStreamer is missing pipewiresrc, videoconvert, or appsink."
            )
        source.set_property("fd", self._pipewire_fd)
        properties = dict(self._capture_streams[0][1])
        serial = properties.get("pipewire-serial")
        if serial is not None and source.find_property("target-object") is not None:
            source.set_property("target-object", str(int(serial)))
        else:
            source.set_property("path", str(self._capture_stream_id))
        source.set_property("do-timestamp", True)
        caps_filter.set_property(
            "caps", Gst.Caps.from_string("video/x-raw,format=BGR")
        )
        sink.set_property("max-buffers", 1)
        sink.set_property("drop", True)
        sink.set_property("sync", False)
        for element in (source, convert, caps_filter, sink):
            pipeline.add(element)
        if not (
            source.link(convert)
            and convert.link(caps_filter)
            and caps_filter.link(sink)
        ):
            raise RuntimeError("Unable to link the PipeWire capture pipeline.")
        if pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            raise RuntimeError("Unable to start the PipeWire capture pipeline.")
        self._pipeline = pipeline
        self._appsink = sink

    def _geometry_for_stream(self, window):
        properties = dict(self._capture_streams[0][1])
        logical_size = properties.get("logical_size", properties.get("size"))
        if logical_size and len(logical_size) == 2:
            stream_width, stream_height = map(int, logical_size)
            frame_error = abs(stream_width - window.width) + abs(
                stream_height - window.height
            )
            client_error = abs(stream_width - window.client_width) + abs(
                stream_height - window.client_height
            )
            use_frame = frame_error < client_error
        else:
            use_frame = False
        if use_frame:
            return window.x, window.y, window.width, window.height
        return (
            window.client_x,
            window.client_y,
            window.client_width,
            window.client_height,
        )

    def _pull_frame(self):
        sample = GstApp.AppSink.try_pull_sample(self._appsink, 5 * Gst.SECOND)
        if sample is None:
            message = self._pipeline.get_bus().timed_pop_filtered(
                0, Gst.MessageType.ERROR | Gst.MessageType.EOS
            )
            if message and message.type == Gst.MessageType.ERROR:
                error, debug = message.parse_error()
                raise RuntimeError(
                    f"PipeWire capture failed: {error.message} ({debug})"
                )
            if message and message.type == Gst.MessageType.EOS:
                raise EOFError("The shared game window stream has ended.")
            raise TimeoutError("Timed out waiting for a frame from PipeWire.")

        buffer = sample.get_buffer()
        success, mapped = buffer.map(Gst.MapFlags.READ)
        if not success:
            raise RuntimeError("Unable to read the PipeWire video frame.")
        try:
            caps = sample.get_caps()
            info = GstVideo.VideoInfo.new_from_caps(caps)
            width = info.width
            height = info.height
            stride = info.stride[0]
            image = np.ndarray(
                (height, width, 3),
                dtype=np.uint8,
                buffer=mapped.data,
                strides=(stride, 3, 1),
            ).copy()
        finally:
            buffer.unmap(mapped)
        window = self._provider.get_window()
        if window is None:
            raise LookupError("Turing Complete closed while its screen was shared.")
        origin_x, origin_y, logical_width, logical_height = self._geometry_for_stream(
            window
        )
        if logical_width <= 0 or logical_height <= 0:
            raise RuntimeError("KWin returned an empty game window geometry.")
        return CapturedFrame(
            image=image,
            origin_x=origin_x,
            origin_y=origin_y,
            logical_width=logical_width,
            logical_height=logical_height,
        )

    def capture_frame(self):
        last_error = None
        for attempt in range(2):
            try:
                if self._pipeline is None:
                    self._open_capture_session()
                return self._pull_frame()
            except EOFError as exc:
                last_error = exc
                self._close_capture_session()
                if attempt:
                    break
            except LookupError:
                self._close_capture_session()
                raise
        raise RuntimeError(
            "The shared game window disappeared. Restart capture and re-select "
            "Turing Complete if the KDE portal asks."
        ) from last_error

    def _close_capture_session(self):
        if self._pipeline is not None:
            self._pipeline.set_state(Gst.State.NULL)
            self._pipeline = None
            self._appsink = None
        self._pipewire_fd = None
        self._capture_streams = []
        self._capture_stream_id = None
        if self._capture_session_handle is not None:
            try:
                obj = self._bus.get_object(_PORTAL_BUS, self._capture_session_handle)
                dbus.Interface(obj, _SESSION_IFACE).Close()
            except dbus.DBusException:
                pass
            self._capture_session_handle = None

    def _close_input_session(self):
        if self._input_session_handle is None:
            return
        for keysym in tuple(self._keycodes):
            self._remote.NotifyKeyboardKeysym(
                dbus.ObjectPath(self._input_session_handle),
                self._options(),
                dbus.Int32(keysym),
                dbus.UInt32(0),
            )
        self._keycodes.clear()
        try:
            obj = self._bus.get_object(_PORTAL_BUS, self._input_session_handle)
            dbus.Interface(obj, _SESSION_IFACE).Close()
        except dbus.DBusException:
            pass
        self._input_session_handle = None

    def _close_portal_session(self):
        self._close_capture_session()
        self._close_input_session()

    def move_to(self, x, y):
        if self._input_session_handle is None:
            self._open_input_session()
        target = (float(x), float(y))
        delta_x = target[0] - self._pointer[0]
        delta_y = target[1] - self._pointer[1]
        self._remote.NotifyPointerMotion(
            dbus.ObjectPath(self._input_session_handle),
            self._options(),
            dbus.Double(delta_x),
            dbus.Double(delta_y),
        )
        self._pointer = target

    def click(self, button="left"):
        try:
            code = _EVDEV_BUTTONS[button.lower()]
        except KeyError as exc:
            raise ValueError(f"Unsupported mouse button: {button}") from exc
        if self._input_session_handle is None:
            self._open_input_session()
        self._remote.NotifyPointerButton(
            dbus.ObjectPath(self._input_session_handle),
            self._options(),
            dbus.Int32(code),
            dbus.UInt32(1),
        )
        self._remote.NotifyPointerButton(
            dbus.ObjectPath(self._input_session_handle),
            self._options(),
            dbus.Int32(code),
            dbus.UInt32(0),
        )

    @staticmethod
    def _keysym(key):
        normalized = key.casefold()
        if normalized in _KEYSYMS:
            return _KEYSYMS[normalized]
        if len(key) == 1:
            return ord(key)
        raise ValueError(f"Unsupported keyboard key name: {key}")

    def key_down(self, key):
        if self._input_session_handle is None:
            self._open_input_session()
        keysym = self._keysym(key)
        self._remote.NotifyKeyboardKeysym(
            dbus.ObjectPath(self._input_session_handle),
            self._options(),
            dbus.Int32(keysym),
            dbus.UInt32(1),
        )
        self._keycodes.add(keysym)

    def key_up(self, key):
        if self._input_session_handle is None:
            self._open_input_session()
        keysym = self._keysym(key)
        self._remote.NotifyKeyboardKeysym(
            dbus.ObjectPath(self._input_session_handle),
            self._options(),
            dbus.Int32(keysym),
            dbus.UInt32(0),
        )
        self._keycodes.discard(keysym)

    def close(self):
        atexit.unregister(self.close)
        self._close_portal_session()


_default_session = None


def get_session():
    global _default_session
    if _default_session is None:
        _default_session = PortalSession()
    return _default_session


def capture_window():
    return get_session().capture_frame().image
