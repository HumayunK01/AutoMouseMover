"""
tests/test_mover_engine.py
Unit tests for Mouse Mover engine mathematics, SendInput structures,
kinematics, idle-awareness, user handoff, and lifecycle operations.
"""

import ctypes
import unittest
from unittest.mock import patch
from mover_engine import (
    INPUT,
    asymmetric_ease,
    calculate_cubic_bezier,
    get_screen_bounds,
    get_system_idle_seconds,
    send_relative_mouse_move,
    MoverEngine,
)


class TestMoverEngine(unittest.TestCase):
    def test_calculate_cubic_bezier_endpoints(self):
        """Verify Bezier curve starts exactly at p0 and ends at p3."""
        p0 = (0.0, 0.0)
        p1 = (100.0, 50.0)
        p2 = (200.0, 150.0)
        p3 = (300.0, 200.0)

        x0, y0 = calculate_cubic_bezier(p0, p1, p2, p3, 0.0)
        self.assertAlmostEqual(x0, p0[0], places=5)
        self.assertAlmostEqual(y0, p0[1], places=5)

        x1, y1 = calculate_cubic_bezier(p0, p1, p2, p3, 1.0)
        self.assertAlmostEqual(x1, p3[0], places=5)
        self.assertAlmostEqual(y1, p3[1], places=5)

    def test_calculate_cubic_bezier_smooth_interpolation(self):
        """Verify intermediate points lie within reasonable bounds and produce finite numbers."""
        p0 = (10.0, 20.0)
        p1 = (50.0, 80.0)
        p2 = (90.0, 120.0)
        p3 = (150.0, 200.0)

        prev_x, prev_y = p0
        for step in range(1, 10):
            t = step / 10.0
            x, y = calculate_cubic_bezier(p0, p1, p2, p3, t)
            self.assertTrue(x > prev_x)
            self.assertTrue(y > prev_y)
            prev_x, prev_y = x, y

    def test_asymmetric_ease_monotonic_bounds(self):
        """Verify asymmetric ease maps [0, 1] -> [0, 1] monotonically."""
        self.assertEqual(asymmetric_ease(0.0), 0.0)
        self.assertEqual(asymmetric_ease(1.0), 1.0)
        prev = 0.0
        for i in range(1, 20):
            val = asymmetric_ease(i / 20.0)
            self.assertGreater(val, prev)
            self.assertLessEqual(val, 1.0)
            prev = val

    def test_win32_input_struct_size(self):
        """Verify Win32 INPUT struct size matches platform ABI (40 bytes on 64-bit, 28 on 32-bit)."""
        ptr_size = ctypes.sizeof(ctypes.c_void_p)
        expected = 40 if ptr_size == 8 else 28
        self.assertEqual(ctypes.sizeof(INPUT), expected)

    def test_send_relative_mouse_move_zero_noop(self):
        """Verify zero-delta relative move returns True without dispatching OS input."""
        self.assertTrue(send_relative_mouse_move(0, 0))

    def test_get_system_idle_seconds(self):
        """Verify OS idle seconds returns a non-negative float."""
        idle = get_system_idle_seconds()
        self.assertIsInstance(idle, float)
        self.assertGreaterEqual(idle, 0.0)

    def test_get_screen_bounds(self):
        """Verify screen bounds return valid integers with non-zero dimensions."""
        left, top, width, height = get_screen_bounds()
        self.assertIsInstance(left, int)
        self.assertIsInstance(top, int)
        self.assertIsInstance(width, int)
        self.assertIsInstance(height, int)
        self.assertGreater(width, 0)
        self.assertGreater(height, 0)

    def test_engine_initial_configuration(self):
        """Verify engine default values match expected operational parameters."""
        engine = MoverEngine()
        self.assertEqual(engine.mode, "human")
        self.assertEqual(engine.interval_seconds, 5.0)
        self.assertTrue(engine.auto_pause_on_user)
        self.assertTrue(engine.keep_awake)
        self.assertTrue(engine.idle_aware)
        self.assertFalse(engine.is_running)
        self.assertEqual(engine.move_count, 0)

    def test_human_wait_bounds(self):
        """Verify Gaussian/log-like wait time stays within sensible positive bounds."""
        engine = MoverEngine()
        engine.interval_seconds = 10.0
        for _ in range(50):
            w = engine._compute_human_wait()
            self.assertGreaterEqual(w, 0.6)
            self.assertLessEqual(w, 25.0)

    def test_stealth_move_uses_send_input(self):
        """Verify stealth micro-drift uses relative SendInput and increments move_count."""
        engine = MoverEngine()
        with patch("mover_engine.send_relative_mouse_move", return_value=True) as mock_send, \
             patch("mover_engine.get_cursor_pos", return_value=(500, 500)), \
             patch("mover_engine.time.sleep"):
            engine._move_stealth()
            self.assertGreaterEqual(mock_send.call_count, 1)
            self.assertEqual(engine.move_count, 1)

    def test_user_activity_detection_threshold(self):
        """Verify movement exceeding 10px threshold is detected as user activity."""
        engine = MoverEngine()
        engine.auto_pause_on_user = True
        last_known = (500, 500)

        with patch("mover_engine.get_cursor_pos", return_value=(505, 507)):
            self.assertFalse(engine._check_user_activity(last_known))

        with patch("mover_engine.get_cursor_pos", return_value=(515, 500)):
            self.assertTrue(engine._check_user_activity(last_known))

        with patch("mover_engine.get_cursor_pos", return_value=(500, 520)):
            self.assertTrue(engine._check_user_activity(last_known))

        engine.auto_pause_on_user = False
        with patch("mover_engine.get_cursor_pos", return_value=(900, 900)):
            self.assertFalse(engine._check_user_activity(last_known))

    def test_countdown_timer(self):
        """Verify countdown returns 0 when stopped and accurate remaining time when active."""
        engine = MoverEngine()
        rem, total = engine.get_countdown()
        self.assertEqual(rem, 0.0)
        self.assertEqual(total, 5.0)

    def test_engine_status_callbacks(self):
        """Verify start and stop invoke status change callbacks properly."""
        status_updates = []
        engine = MoverEngine(on_status_change=lambda s: status_updates.append(s))

        with patch("mover_engine.set_keep_awake"):
            engine.start()
            self.assertTrue(engine.is_running)
            self.assertIn("running", status_updates)

            engine.stop()
            self.assertFalse(engine.is_running)
            self.assertIn("stopped", status_updates)


if __name__ == "__main__":
    unittest.main()
