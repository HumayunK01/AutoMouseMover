"""
mover_engine.py
Windows Mouse Movement Engine using Win32 SendInput & Human Kinematics.
Handles natural asymmetric Bezier movement with micro-tremor, non-repeating
stealth micro-drift, OS idle-time awareness (GetLastInputInfo), sleep prevention,
and smart user-activity handoff.
"""

import ctypes
from ctypes import wintypes
import math
import random
import threading
import time
from typing import Callable, Optional, Tuple

# Win32 Constants
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

SM_CXSCREEN = 0
SM_CYSCREEN = 1
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
DESKTOP_ALL = 0x01FF

ULONG_PTR = ctypes.c_size_t


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwTime", ctypes.c_uint),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_ulong),
        ("wParamL", ctypes.c_ushort),
        ("wParamH", ctypes.c_ushort),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("_input",)
    _fields_ = [
        ("type", ctypes.c_ulong),
        ("_input", _INPUT_UNION),
    ]


def ensure_input_desktop():
    """
    Ensures the current thread is attached to the active interactive input desktop.
    Fixes ERROR_ACCESS_DENIED (5) when running in background threads or subshells.
    """
    try:
        user32 = ctypes.windll.user32
        h_desk = user32.OpenInputDesktop(0, False, DESKTOP_ALL)
        if h_desk:
            user32.SetThreadDesktop(h_desk)
            user32.CloseDesktop(h_desk)
    except Exception:
        pass


def get_cursor_pos() -> Tuple[int, int]:
    """Get current cursor screen position."""
    ensure_input_desktop()
    pt = POINT()
    res = ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    if not res:
        ensure_input_desktop()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return int(pt.x), int(pt.y)


def send_relative_mouse_move(dx: int, dy: int) -> bool:
    """
    Dispatch a relative mouse movement via Win32 SendInput.
    Generates natural hardware-like relative deltas and updates GetLastInputInfo.
    """
    if dx == 0 and dy == 0:
        return True
    ensure_input_desktop()
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.mi = MOUSEINPUT(
        dx=int(dx),
        dy=int(dy),
        mouseData=0,
        dwFlags=MOUSEEVENTF_MOVE,
        time=0,
        dwExtraInfo=0,
    )
    sent = ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    return sent == 1


def set_cursor_pos(x: int, y: int):
    """
    Move cursor toward (x, y) using relative SendInput deltas when possible,
    falling back to SetCursorPos + zero-delta SendInput if needed.
    """
    ensure_input_desktop()
    cur_x, cur_y = get_cursor_pos()
    dx = int(x) - cur_x
    dy = int(y) - cur_y
    if dx != 0 or dy != 0:
        send_relative_mouse_move(dx, dy)
    else:
        ctypes.windll.user32.SetCursorPos(int(x), int(y))
        send_relative_mouse_move(1, 0)
        send_relative_mouse_move(-1, 0)


def get_system_idle_seconds() -> float:
    """
    Query Windows OS idle time (seconds since last physical or injected input)
    using GetLastInputInfo and GetTickCount.
    """
    try:
        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            tick = ctypes.windll.kernel32.GetTickCount()
            elapsed_ms = (tick - lii.dwTime) & 0xFFFFFFFF
            return elapsed_ms / 1000.0
    except Exception:
        pass
    return 0.0


def get_screen_bounds() -> Tuple[int, int, int, int]:
    """
    Get virtual screen bounds (supports multi-monitor setups).
    Returns (left, top, width, height).
    """
    user32 = ctypes.windll.user32
    left = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    top = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    width = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    height = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)

    if width <= 0 or height <= 0:
        left = 0
        top = 0
        width = user32.GetSystemMetrics(SM_CXSCREEN)
        height = user32.GetSystemMetrics(SM_CYSCREEN)

    return left, top, width, height


def set_keep_awake(enabled: bool):
    """
    Inform Windows to prevent display sleep and system idle sleep while enabled.
    """
    kernel32 = ctypes.windll.kernel32
    if enabled:
        flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
        kernel32.SetThreadExecutionState(flags)
    else:
        kernel32.SetThreadExecutionState(ES_CONTINUOUS)


def calculate_cubic_bezier(p0, p1, p2, p3, t):
    """Calculate point on cubic Bezier curve for parameter t in [0, 1]."""
    u = 1.0 - t
    tt = t * t
    uu = u * u
    uuu = uu * u
    ttt = tt * t

    x = uuu * p0[0] + 3 * uu * t * p1[0] + 3 * u * tt * p2[0] + ttt * p3[0]
    y = uuu * p0[1] + 3 * uu * t * p1[1] + 3 * u * tt * p2[1] + ttt * p3[1]
    return x, y


def asymmetric_ease(t: float, accel: float = 1.8, decel: float = 2.4) -> float:
    """
    Asymmetric S-curve easing mimicking human Fitts's Law kinematics
    (faster initial acceleration, longer precision deceleration tail).
    """
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    ta = t ** accel
    tb = (1.0 - t) ** decel
    return ta / (ta + tb)


class MoverEngine:
    def __init__(
        self,
        on_move: Optional[Callable[[int, int], None]] = None,
        on_status_change: Optional[Callable[[str], None]] = None,
    ):
        self.on_move = on_move
        self.on_status_change = on_status_change

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

        # Configurable Settings
        self.mode = "human"  # 'human', 'stealth', 'phantom', 'circle', 'random_jump'
        self.interval_seconds = 5.0
        self.interval_random_range = 1.5
        self.keep_awake = True
        self.auto_pause_on_user = True
        self.idle_aware = True
        self.user_pause_duration = 3.5

        # Tracking
        self.move_count = 0
        self.last_engine_pos: Optional[Tuple[int, int]] = None
        self.next_move_timestamp = 0.0
        self.current_wait_seconds = 5.0

    @property
    def is_running(self) -> bool:
        return self._running

    def get_countdown(self) -> Tuple[float, float]:
        """Returns (seconds_remaining, total_wait_duration)."""
        if not self._running or self.next_move_timestamp == 0.0:
            return 0.0, max(1.0, self.interval_seconds)
        rem = max(0.0, self.next_move_timestamp - time.time())
        return rem, max(1.0, self.current_wait_seconds)

    def start(self):
        """Start the mouse mover engine in background thread."""
        if self._running:
            return

        self._running = True
        self._stop_event.clear()

        if self.keep_awake:
            set_keep_awake(True)

        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

        if self.on_status_change:
            self.on_status_change("running")

    def stop(self):
        """Stop the mouse mover engine."""
        if not self._running:
            return

        self._running = False
        self._stop_event.set()
        self.next_move_timestamp = 0.0

        if self.keep_awake:
            set_keep_awake(False)

        if self.on_status_change:
            self.on_status_change("stopped")

    def _notify_move(self, x: int, y: int):
        self.move_count += 1
        self.last_engine_pos = (x, y)
        if self.on_move:
            try:
                self.on_move(x, y)
            except Exception:
                pass

    def _check_user_activity(self, last_known_pos: Optional[Tuple[int, int]]) -> bool:
        """
        Check if user has moved the mouse physically by comparing
        current position with expected position.
        """
        if not self.auto_pause_on_user or last_known_pos is None:
            return False

        cur_x, cur_y = get_cursor_pos()
        dx = abs(cur_x - last_known_pos[0])
        dy = abs(cur_y - last_known_pos[1])
        return (dx > 10) or (dy > 10)

    def _compute_human_wait(self) -> float:
        """
        Compute randomized inter-move interval using clamped Gaussian jitter
        plus occasional longer natural pauses to avoid uniform-distribution signatures.
        """
        sigma = max(0.3, min(self.interval_random_range, self.interval_seconds * 0.35))
        jitter = random.gauss(0.0, sigma * 0.65)
        jitter = max(-sigma, min(sigma * 1.4, jitter))
        wait = self.interval_seconds + jitter
        # Occasional natural longer break (12% chance)
        if random.random() < 0.12:
            wait *= random.uniform(1.25, 1.65)
        return max(0.6, wait)

    def _wait_slice(self, wait_seconds: float):
        """Sleep in small slices while checking stop event and user activity."""
        self.current_wait_seconds = wait_seconds
        self.next_move_timestamp = time.time() + wait_seconds

        elapsed = 0.0
        slice_sec = 0.1
        while elapsed < wait_seconds and not self._stop_event.is_set():
            if self._check_user_activity(self.last_engine_pos):
                break
            time.sleep(slice_sec)
            elapsed += slice_sec

    def _run_loop(self):
        """Main background loop."""
        ensure_input_desktop()
        self.last_engine_pos = get_cursor_pos()

        while not self._stop_event.is_set():
            cur_pos = get_cursor_pos()
            if self._check_user_activity(self.last_engine_pos):
                if self.on_status_change:
                    self.on_status_change("user_paused")
                pause_time = self.user_pause_duration
                while pause_time > 0 and not self._stop_event.is_set():
                    time.sleep(0.2)
                    pause_time -= 0.2
                    new_pos = get_cursor_pos()
                    if abs(new_pos[0] - cur_pos[0]) > 5 or abs(new_pos[1] - cur_pos[1]) > 5:
                        cur_pos = new_pos
                        pause_time = self.user_pause_duration

                if self.on_status_change and not self._stop_event.is_set():
                    self.on_status_change("running")

                self.last_engine_pos = get_cursor_pos()

            if self._stop_event.is_set():
                break

            # Idle-aware check: if user recently typed or clicked, stay silent
            if self.idle_aware and self.mode == "phantom":
                idle_sec = get_system_idle_seconds()
                required_idle = max(2.0, self.interval_seconds * 0.85)
                if idle_sec < required_idle:
                    if self.on_status_change:
                        self.on_status_change("standby")
                    self._wait_slice(min(1.5, max(0.5, required_idle - idle_sec)))
                    continue
                elif self.on_status_change:
                    self.on_status_change("running")

            # Execute movement according to chosen mode
            try:
                if self.mode == "human":
                    self._move_human()
                elif self.mode == "stealth":
                    self._move_stealth()
                elif self.mode == "phantom":
                    self._move_phantom()
                elif self.mode == "random_jump":
                    self._move_jump()
                elif self.mode == "circle":
                    self._move_circle()
                else:
                    self._move_human()
            except Exception:
                pass

            wait_seconds = self._compute_human_wait()
            self._wait_slice(wait_seconds)

    def _move_bezier_relative(self, target_x: int, target_y: int, duration: float):
        """
        Traverse from current cursor position to (target_x, target_y) using
        cubic Bezier path, asymmetric velocity, micro-tremor, and SendInput deltas.
        """
        start_x, start_y = get_cursor_pos()
        dx = target_x - start_x
        dy = target_y - start_y
        dist = math.hypot(dx, dy)
        if dist < 2:
            return

        perp_x = -dy / dist
        perp_y = dx / dist
        arc_strength = random.uniform(-0.32, 0.32) * dist

        ctrl1_x = start_x + dx * random.uniform(0.25, 0.38) + perp_x * arc_strength
        ctrl1_y = start_y + dy * random.uniform(0.25, 0.38) + perp_y * arc_strength
        ctrl2_x = start_x + dx * random.uniform(0.60, 0.75) + perp_x * (arc_strength * random.uniform(0.4, 1.15))
        ctrl2_y = start_y + dy * random.uniform(0.60, 0.75) + perp_y * (arc_strength * random.uniform(0.4, 1.15))

        steps = max(22, min(85, int(dist / 10)))
        accel = random.uniform(1.5, 2.1)
        decel = random.uniform(2.0, 2.8)
        base_dt = duration / steps

        p0 = (start_x, start_y)
        p1 = (ctrl1_x, ctrl1_y)
        p2 = (ctrl2_x, ctrl2_y)
        p3 = (target_x, target_y)

        for i in range(1, steps + 1):
            if self._stop_event.is_set():
                break

            t = i / steps
            eased_t = asymmetric_ease(t, accel=accel, decel=decel)
            bx, by = calculate_cubic_bezier(p0, p1, p2, p3, eased_t)

            # Subtle human hand micro-tremor mid-flight (tapers to 0 at endpoints)
            tremor_amp = math.sin(math.pi * t) * 0.65
            bx += random.gauss(0.0, tremor_amp)
            by += random.gauss(0.0, tremor_amp)

            cur_x, cur_y = get_cursor_pos()
            step_dx = int(round(bx - cur_x))
            step_dy = int(round(by - cur_y))

            # Clamp single-step delta to prevent pointer-acceleration spikes
            step_dx = max(-25, min(25, step_dx))
            step_dy = max(-25, min(25, step_dy))

            if step_dx != 0 or step_dy != 0:
                send_relative_mouse_move(step_dx, step_dy)
                self.last_engine_pos = get_cursor_pos()

            # Variable polling interval (~8ms-16ms jittered)
            time.sleep(max(0.004, base_dt * random.uniform(0.75, 1.30)))

    def _move_human(self, max_range: Optional[int] = None):
        """
        Smooth, natural curved movement within safe workspace bounds.
        Includes asymmetric velocity, micro-tremor, and occasional natural overshoot.
        """
        start_x, start_y = get_cursor_pos()
        left, top, width, height = get_screen_bounds()

        # Keep away from screen edges, titlebars/close buttons, and taskbar
        min_x = left + int(width * 0.12)
        max_x = left + int(width * 0.88)
        min_y = top + int(height * 0.12)
        max_y = top + int(height * 0.84)

        if max_range is not None:
            angle = random.uniform(0, 2 * math.pi)
            r = random.uniform(max_range * 0.35, max_range)
            target_x = int(max(min_x, min(max_x, start_x + r * math.cos(angle))))
            target_y = int(max(min_y, min(max_y, start_y + r * math.sin(angle))))
        else:
            target_x = random.randint(min_x, max_x)
            target_y = random.randint(min_y, max_y)

        if math.hypot(target_x - start_x, target_y - start_y) < 15:
            target_x = (target_x + 90) if target_x < max_x - 90 else (target_x - 90)

        duration = random.uniform(0.35, 0.85)

        # 25% chance of slight human overshoot & settle-back
        if random.random() < 0.25:
            over_x = int(max(min_x, min(max_x, target_x + random.randint(-10, 10))))
            over_y = int(max(min_y, min(max_y, target_y + random.randint(-10, 10))))
            self._move_bezier_relative(over_x, over_y, duration * 0.82)
            if not self._stop_event.is_set():
                time.sleep(random.uniform(0.03, 0.08))
                self._move_bezier_relative(target_x, target_y, random.uniform(0.10, 0.18))
        else:
            self._move_bezier_relative(target_x, target_y, duration)

        final_x, final_y = get_cursor_pos()
        self._notify_move(final_x, final_y)

    def _move_stealth(self):
        """
        Non-repeating organic 1-3px micro-drift via SendInput.
        Avoids mechanical (+d, +d) -> (-d, -d) bounce signatures.
        """
        angle = random.uniform(0, 2 * math.pi)
        mag = random.uniform(1.4, 3.2)
        dx = int(round(mag * math.cos(angle)))
        dy = int(round(mag * math.sin(angle)))
        if dx == 0 and dy == 0:
            dx = random.choice([-1, 1])

        send_relative_mouse_move(dx, dy)
        self.last_engine_pos = get_cursor_pos()

        # Variable pause before optional partial drift-back
        time.sleep(random.uniform(0.05, 0.18))

        if not self._stop_event.is_set() and random.random() < 0.65:
            # Slightly imperfect return so there's no exact zero-sum pattern
            ret_dx = -dx + random.choice([0, 0, -1, 1])
            ret_dy = -dy + random.choice([0, 0, -1, 1])
            if ret_dx != 0 or ret_dy != 0:
                send_relative_mouse_move(ret_dx, ret_dy)
                self.last_engine_pos = get_cursor_pos()

        cur_x, cur_y = get_cursor_pos()
        self._notify_move(cur_x, cur_y)

    def _move_phantom(self):
        """
        Idle-aware ghost mode: mostly subtle micro-drifts with occasional
        short-range natural human wander.
        """
        if random.random() < 0.70:
            self._move_stealth()
        else:
            self._move_human(max_range=140)

    def _move_jump(self):
        """Direct random jump to a random location."""
        left, top, width, height = get_screen_bounds()
        target_x = random.randint(left + 80, left + width - 80)
        target_y = random.randint(top + 80, top + height - 80)

        set_cursor_pos(target_x, target_y)
        cur_x, cur_y = get_cursor_pos()
        self._notify_move(cur_x, cur_y)

    def _move_circle(self):
        """Moves cursor in a gentle organic orbit around its current location."""
        center_x, center_y = get_cursor_pos()
        rx = random.randint(32, 65)
        ry = random.randint(28, 60)
        steps = random.randint(36, 48)
        duration = random.uniform(0.65, 1.05)
        sleep_step = duration / steps
        phase = random.uniform(0, 2 * math.pi)
        direction = random.choice([-1, 1])

        for i in range(1, steps + 1):
            if self._stop_event.is_set():
                break
            angle = phase + direction * (i / steps) * 2 * math.pi
            tx = center_x + rx * math.cos(angle)
            ty = center_y + ry * math.sin(angle)
            cur_x, cur_y = get_cursor_pos()
            dx = max(-20, min(20, int(round(tx - cur_x))))
            dy = max(-20, min(20, int(round(ty - cur_y))))
            if dx != 0 or dy != 0:
                send_relative_mouse_move(dx, dy)
                self.last_engine_pos = get_cursor_pos()
            time.sleep(sleep_step * random.uniform(0.85, 1.15))

        cur_x, cur_y = get_cursor_pos()
        self._notify_move(cur_x, cur_y)
