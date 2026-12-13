import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np

from tc_platform.compat import Box, _PyAutoGUICompat
from tc_platform.portal import CapturedFrame, PortalSession
from tc_platform.vision import (
    find_question_number_box,
    find_start_button_center,
    find_submit_button_center,
    find_switch_centers,
    find_switch_states,
)


class _FakeSession:
    def __init__(self, frame):
        self.frame = frame

    def capture_frame(self):
        return self.frame


class CompatTests(unittest.TestCase):
    def setUp(self):
        random = np.random.default_rng(42)
        self.image = random.integers(0, 256, (80, 100, 3), dtype=np.uint8)
        self.template = self.image[20:28, 30:40].copy()
        self.frame = CapturedFrame(
            image=self.image,
            origin_x=1920,
            origin_y=300,
            logical_width=200,
            logical_height=160,
        )
        self.tempdir = tempfile.TemporaryDirectory()
        self.template_path = Path(self.tempdir.name) / "template.png"
        cv2.imwrite(str(self.template_path), self.template)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_question_number_detector_groups_orange_digits(self):
        image = np.zeros((1080, 1920, 3), dtype=np.uint8)
        cv2.putText(
            image,
            "128",
            (900, 500),
            cv2.FONT_HERSHEY_SIMPLEX,
            2,
            (0, 160, 255),
            5,
        )
        left, top, right, bottom = find_question_number_box(image)
        self.assertLess(left, 930)
        self.assertGreater(right, 975)
        self.assertGreater(bottom - top, 40)
        image.fill(0)
        cv2.putText(
            image,
            "0",
            (930, 500),
            cv2.FONT_HERSHEY_SIMPLEX,
            2,
            (0, 160, 255),
            5,
        )
        self.assertGreater(find_question_number_box(image)[2], 950)

    def test_submit_button_detector_requires_unique_bottom_center_button(self):
        image = np.zeros((1080, 1920, 3), dtype=np.uint8)
        cv2.rectangle(image, (928, 1000), (992, 1052), (0, 160, 255), -1)
        self.assertEqual(find_submit_button_center(image), (960, 1026))
        image[1000:1053, 1100:1165] = (0, 160, 255)
        with self.assertRaises(LookupError):
            find_submit_button_center(image)

    def test_match_respects_region_confidence_grayscale_and_global_coordinates(self):
        with patch(
            "tc_platform.compat.get_session", return_value=_FakeSession(self.frame)
        ):
            match = _PyAutoGUICompat().locateOnScreen(
                self.template_path,
                confidence=0.99,
                region=(1970, 340, 60, 50),
                grayscale=True,
            )
        self.assertEqual(match, Box(1980, 340, 20, 16))
        self.assertEqual(_PyAutoGUICompat.center(match), (1990, 348))

    def test_match_returns_none_when_region_does_not_contain_template(self):
        with patch(
            "tc_platform.compat.get_session", return_value=_FakeSession(self.frame)
        ):
            match = _PyAutoGUICompat().locateOnScreen(
                self.template_path,
                confidence=0.8,
                region=(2500, 900, 20, 20),
            )
        self.assertIsNone(match)

    def test_confidence_threshold_is_applied(self):
        with patch(
            "tc_platform.compat.get_session", return_value=_FakeSession(self.frame)
        ):
            match = _PyAutoGUICompat().locateOnScreen(
                self.template_path,
                confidence=1.01,
            )
        self.assertIsNone(match)

    def test_missing_template_is_reported(self):
        with patch(
            "tc_platform.compat.get_session", return_value=_FakeSession(self.frame)
        ):
            with self.assertRaises(FileNotFoundError):
                _PyAutoGUICompat().locateOnScreen(
                    Path(self.tempdir.name) / "missing.png"
                )

    def test_portal_response_signal_uses_dbus_python_bus_name_argument(self):
        session = PortalSession.__new__(PortalSession)
        session._request_timeout = 0
        session._bus = Mock()
        session._portal = Mock()
        session._bus.add_signal_receiver.return_value = Mock()
        session._portal.CreateSession.return_value = (
            "/org/freedesktop/portal/desktop/request/1_1/tc_token"
        )
        with patch("tc_platform.portal.time.monotonic", return_value=0):
            with self.assertRaises(TimeoutError):
                session._portal_request(
                    "CreateSession",
                    "org.freedesktop.portal.ScreenCast",
                    (),
                    {},
                )

        receiver_options = session._bus.add_signal_receiver.call_args.kwargs
        self.assertEqual(receiver_options["bus_name"], "org.freedesktop.portal.Desktop")
        self.assertNotIn("sender", receiver_options)
        self.assertNotIn("path_namespace", receiver_options)

    def test_portal_initializes_kwin_main_loop_before_dbus_connection(self):
        events = []
        provider = SimpleNamespace(cursor=(0, 0))
        bus = Mock()
        with patch(
            "tc_platform.portal.get_provider",
            side_effect=lambda: events.append("provider") or provider,
        ):
            with patch(
                "tc_platform.portal.dbus.SessionBus",
                side_effect=lambda: events.append("bus") or bus,
            ):
                with patch("tc_platform.portal.atexit.register"):
                    PortalSession()
        self.assertEqual(events, ["provider", "bus"])

    def test_keyboard_keysym_supports_ascii_and_named_keys(self):
        self.assertEqual(PortalSession._keysym("7"), ord("7"))
        self.assertEqual(PortalSession._keysym("space"), 0x20)
        with self.assertRaises(ValueError):
            PortalSession._keysym("unsupported-key")

    def test_mouse_move_uses_portal_relative_motion_in_desktop_coordinates(self):
        session = PortalSession.__new__(PortalSession)
        session._input_session_handle = "/input/session"
        session._provider = unittest.mock.Mock()
        session._provider.cursor = (120, 70)
        session._pointer = (110, 60)
        session._remote = unittest.mock.Mock()
        session._options = lambda: {}
        session.move_to(200, 100)
        args = session._remote.NotifyPointerMotion.call_args.args
        self.assertEqual(str(args[0]), "/input/session")
        self.assertEqual(float(args[2]), 90.0)
        self.assertEqual(float(args[3]), 40.0)
        self.assertEqual(session._pointer, (200.0, 100.0))

    def test_mouse_click_sends_button_press_and_release(self):
        session = PortalSession.__new__(PortalSession)
        session._input_session_handle = "/input/session"
        session._remote = Mock()
        session._options = lambda: {}
        session.click("left")
        calls = session._remote.NotifyPointerButton.call_args_list
        self.assertEqual([int(call.args[3]) for call in calls], [1, 0])
        self.assertTrue(all(int(call.args[2]) == 0x110 for call in calls))

    def test_capture_uses_window_only_screencast_session(self):
        session = PortalSession.__new__(PortalSession)
        session._provider = Mock()
        session._capture_session_handle = None
        session._capture_streams = []
        session._options = Mock(return_value={})
        session._saved_restore_tokens = Mock(return_value={"screencast": "token"})
        session._save_restore_token = Mock()
        session._portal_request = Mock(
            side_effect=[
                {"session_handle": "/capture/session"},
                {},
                {
                    "streams": [(17, {"size": (1280, 720)})],
                    "restore_token": "new-token",
                },
            ]
        )
        remote_fd = Mock()
        remote_fd.take.return_value = 10
        session._screencast = Mock()
        session._screencast.OpenPipeWireRemote.return_value = remote_fd
        session._build_pipeline = Mock()

        with patch("tc_platform.portal.get_window"):
            session._open_capture_session()

        calls = session._portal_request.call_args_list
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0].args[1], "org.freedesktop.portal.ScreenCast")
        self.assertEqual(calls[1].args[0], "SelectSources")
        self.assertEqual(calls[1].args[3]["types"], 2)
        self.assertEqual(calls[1].args[3]["restore_token"], "token")
        self.assertEqual(calls[2].args[0], "Start")
        self.assertEqual(session._capture_stream_id, 17)
        session._save_restore_token.assert_called_once_with(
            "screencast", "new-token"
        )

    def test_input_session_restores_its_separate_portal_permission(self):
        session = PortalSession.__new__(PortalSession)
        session._input_session_handle = None
        session._pointer = (0, 0)
        session._provider = Mock()
        session._provider.cursor = (120, 70)
        session._saved_restore_tokens = Mock(
            return_value={"remote_desktop": "input-token"}
        )
        session._save_restore_token = Mock()
        session._interface_version = Mock(return_value=2)
        session._portal_request = Mock(
            side_effect=[
                {"session_handle": "/input/session"},
                {},
                {"restore_token": "new-input-token"},
            ]
        )

        session._open_input_session()

        calls = session._portal_request.call_args_list
        self.assertEqual(calls[0].args[1], "org.freedesktop.portal.RemoteDesktop")
        self.assertEqual(calls[1].args[0], "SelectDevices")
        self.assertEqual(calls[1].args[3]["restore_token"], "input-token")
        self.assertEqual(calls[2].args[0], "Start")
        session._save_restore_token.assert_called_once_with(
            "remote_desktop", "new-input-token"
        )

    def test_window_stream_uses_client_geometry_when_portal_omits_size(self):
        session = PortalSession.__new__(PortalSession)
        session._capture_streams = [(17, {"source_type": 2})]
        window = SimpleNamespace(
            x=1920,
            y=200,
            width=1280,
            height=748,
            client_x=1920,
            client_y=228,
            client_width=1280,
            client_height=720,
        )
        self.assertEqual(
            session._geometry_for_stream(window),
            (1920, 228, 1280, 720),
        )

    def test_control_detection_finds_eight_switches_and_centered_start_button(self):
        image = np.zeros((720, 1280, 3), dtype=np.uint8)
        for x in range(160, 1121, 137):
            color = (0, 255, 0) if x == 1119 else (30, 55, 235)
            cv2.circle(image, (x, 600), 30, color, -1)
        cv2.rectangle(image, (610, 300), (670, 360), (0, 160, 255), -1)
        self.assertEqual(
            find_switch_centers(image),
            tuple((x, 600) for x in range(160, 1121, 137)),
        )
        states = find_switch_states(image)
        self.assertEqual([state[2] for state in states], [False] * 7 + [True])
        self.assertEqual(find_start_button_center(image), (640, 330))

    def test_question_number_detector_does_not_treat_start_button_as_number(self):
        image = np.zeros((1080, 1920, 3), dtype=np.uint8)
        cv2.rectangle(image, (928, 429), (992, 481), (0, 160, 255), -1)
        with self.assertRaisesRegex(LookupError, "No orange question number"):
            find_question_number_box(image)

    def test_control_detection_fails_closed_when_switch_row_is_incomplete(self):
        image = np.zeros((720, 1280, 3), dtype=np.uint8)
        for x in range(160, 1000, 120):
            cv2.circle(image, (x, 600), 30, (30, 55, 235), -1)
        with self.assertRaisesRegex(LookupError, "Expected 8"):
            find_switch_centers(image)


if __name__ == "__main__":
    unittest.main()
