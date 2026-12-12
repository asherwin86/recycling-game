"""Controller-first input with a keyboard fallback.

Controllers go through SDL's GameController layer, so Xbox / PlayStation / Switch
pads all report the same standard layout. Gyro is read straight from SDL2 via
ctypes because pygame doesn't expose SDL's sensor API. The keyboard comes from
Panda3D's own events (no pygame window exists any more).
"""
import ctypes
import math
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")

import pygame
from pygame import Vector2
from pygame._sdl2 import controller as sdlc

from . import config, settings

BUTTONS = {
    "a": pygame.CONTROLLER_BUTTON_A,
    "b": pygame.CONTROLLER_BUTTON_B,
    "x": pygame.CONTROLLER_BUTTON_X,
    "y": pygame.CONTROLLER_BUTTON_Y,
    "lb": pygame.CONTROLLER_BUTTON_LEFTSHOULDER,
    "rb": pygame.CONTROLLER_BUTTON_RIGHTSHOULDER,
    "ls": pygame.CONTROLLER_BUTTON_LEFTSTICK,
    "start": pygame.CONTROLLER_BUTTON_START,
    "back": pygame.CONTROLLER_BUTTON_BACK,
    "up": pygame.CONTROLLER_BUTTON_DPAD_UP,
    "down": pygame.CONTROLLER_BUTTON_DPAD_DOWN,
    "left": pygame.CONTROLLER_BUTTON_DPAD_LEFT,
    "right": pygame.CONTROLLER_BUTTON_DPAD_RIGHT,
}

# Panda3D key names
KEYS = {
    "a": ("space", "enter"),
    "b": ("backspace", "h"),
    "x": ("e",),
    "y": ("tab",),
    "lb": ("q",),
    "rb": ("f",),
    "start": ("escape", "p"),
    "back": ("n",),
}
ALL_KEYS = sorted({k for ks in KEYS.values() for k in ks} |
                  {"w", "a", "s", "d", "arrow_up", "arrow_down", "arrow_left", "arrow_right"})


def _stick(x, y, dead=0.18):
    """Radial deadzone, rescaled so the edge of the deadzone is 0."""
    m = (x * x + y * y) ** 0.5
    if m < dead:
        return 0.0, 0.0
    scale = (min(m, 1.0) - dead) / (1.0 - dead) / m
    return x * scale, y * scale


class Gyro:
    """Reads the pad's gyroscope through SDL2.dll (already loaded by pygame)."""
    SENSOR_ACCEL = 1
    SENSOR_GYRO = 2

    def __init__(self):
        self.ok = False              # gyroscope readable (arm fine-aim)
        self.accel_ok = False        # accelerometer readable (tilt steering)
        self.ptr = None
        self._buf = (ctypes.c_float * 3)()
        try:
            self.sdl = self._load_sdl()
            self.sdl.SDL_GameControllerOpen.restype = ctypes.c_void_p
            self.sdl.SDL_GameControllerOpen.argtypes = [ctypes.c_int]
            self.sdl.SDL_GameControllerHasSensor.argtypes = [ctypes.c_void_p, ctypes.c_int]
            self.sdl.SDL_GameControllerSetSensorEnabled.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
            self.sdl.SDL_GameControllerGetSensorData.argtypes = [
                ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_float), ctypes.c_int]
            self.available = True
        except (OSError, AttributeError, StopIteration):
            self.available = False

    @staticmethod
    def _load_sdl():
        """Return pygame's own SDL2 (a second copy would be a separate, uninitialised SDL and could crash)."""
        kernel32 = ctypes.windll.kernel32
        kernel32.GetModuleHandleW.restype = ctypes.c_void_p
        kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
        handle = kernel32.GetModuleHandleW("SDL2.dll")
        if handle:
            return ctypes.CDLL("SDL2.dll", handle=handle)
        base = Path(pygame.__file__).parent
        candidates = [base / "SDL2.dll", base.parent / "SDL2.dll", Path(sys.executable).parent / "SDL2.dll"]
        return ctypes.CDLL(str(next(p for p in candidates if p.exists())))

    def poll_devices(self):
        """SDL only refreshes pad state when told to (we have no SDL event loop)."""
        if self.available:
            self.sdl.SDL_JoystickUpdate()

    def reset(self):
        self.ok = self.accel_ok = False
        self.ptr = None

    def _enable(self, ptr, sensor):
        return bool(self.sdl.SDL_GameControllerHasSensor(ptr, sensor)
                    and self.sdl.SDL_GameControllerSetSensorEnabled(ptr, sensor, 1) == 0)

    def attach(self, device_index):
        self.reset()
        if not self.available:
            return
        try:
            ptr = self.sdl.SDL_GameControllerOpen(device_index)
            if ptr:
                self.ok = self._enable(ptr, self.SENSOR_GYRO)
                self.accel_ok = self._enable(ptr, self.SENSOR_ACCEL)
                if self.ok or self.accel_ok:
                    self.ptr = ptr
        except Exception:
            self.reset()

    def read(self):
        """Angular velocity in rad/s as (pitch, yaw, roll), or zeros."""
        if not self.ok:
            return 0.0, 0.0, 0.0
        if self.sdl.SDL_GameControllerGetSensorData(self.ptr, self.SENSOR_GYRO, self._buf, 3) != 0:
            return 0.0, 0.0, 0.0
        return self._buf[0], self._buf[1], self._buf[2]

    def read_accel(self):
        """Acceleration in m/s^2 as (x, y, z), gravity included, or None."""
        if not self.accel_ok:
            return None
        if self.sdl.SDL_GameControllerGetSensorData(self.ptr, self.SENSOR_ACCEL, self._buf, 3) != 0:
            return None
        return self._buf[0], self._buf[1], self._buf[2]

    def read_tilt(self):
        """How far the pad is tilted like a steering wheel, in radians (right side down = positive), or None.

        SDL's pad axes: +X right, +Y up, +Z toward the player. At rest the accelerometer reads gravity pointing
        'up', so the angle of the X axis below the horizontal is atan2(-ax, hypot(ay, az)). That is the same
        number whether the pad is held upright like a wheel or lying flat and rolled sideways.
        """
        a = self.read_accel()
        if a is None:
            return None
        x, y, z = a
        g = math.sqrt(x * x + y * y + z * z)
        if not 4.9 < g < 15.0:               # being shaken about: not a usable gravity reading
            return None
        return math.atan2(-x, math.hypot(y, z))


class Input:
    def __init__(self, app=None):
        sdlc.init()
        self.pad = None
        self.pad_index = None
        self.pad_name = ""
        self.gyro = Gyro()
        self.keys = set()
        self.held, self.pressed = set(), set()
        self.lx = self.ly = self.rx = self.ry = self.lt = self.rt = 0.0
        self.gyro_rate = Vector2()       # (yaw, pitch) rad/s, only while LB is held
        self.gyro_steer_mode = int(settings.load()["gyro_steer_mode"]) % 3     # 0 off, 1 on, 2 on (reversed)
        self.gyro_steer = 0.0            # -1..1 added to the left stick's steering by the truck
        self.tilt = 0.0                  # smoothed tilt in radians relative to the recentre point
        self._tilt_abs = None
        self._tilt_zero = 0.0
        self._tilt_time = time.monotonic()
        self._nav_prev = set()
        self._last_scan = 0.0
        if app is not None:
            self._hook_keyboard(app)
        self.gyro.poll_devices()
        self._open_first()

    def _hook_keyboard(self, app):
        try:                              # plain key names even while shift/ctrl are down
            from panda3d.core import ModifierButtons
            app.buttonThrowers[0].node().setModifierButtons(ModifierButtons())
        except Exception:
            pass
        for k in ALL_KEYS:
            app.accept(k, self.keys.add, [k])
            app.accept(k + "-up", self.keys.discard, [k])

    # -- device handling -----------------------------------------------------
    @property
    def has_pad(self):
        return self.pad is not None

    @property
    def has_gyro(self):
        return self.pad is not None and self.gyro.ok

    @property
    def has_tilt(self):
        """True when the pad has an accelerometer, so tilt steering can work."""
        return self.pad is not None and self.gyro.accel_ok

    def cycle_gyro_steer(self, step=1):
        self.gyro_steer_mode = (self.gyro_steer_mode + step) % 3
        settings.save({"gyro_steer_mode": self.gyro_steer_mode})
        self.recentre()

    def recentre(self):
        """Treat the way the pad is held right now as 'straight ahead'."""
        if self._tilt_abs is not None:
            self._tilt_zero = self._tilt_abs

    def steer_from_tilt(self, reversed_=False):
        """Tilt (relative to the recentre point) turned into a -1..1 steering value with a deadzone."""
        deg = math.degrees(self.tilt) * config.GYRO_STEER_SIGN * (-1.0 if reversed_ else 1.0)
        dz, full = config.GYRO_STEER_DEADZONE_DEG, config.GYRO_STEER_FULL_DEG
        if abs(deg) < dz:
            return 0.0
        return max(-1.0, min(1.0, math.copysign((abs(deg) - dz) / (full - dz), deg)))

    def _open_first(self):
        if self.pad is not None and self.pad.attached():
            return
        self.pad = None
        self.gyro.reset()
        self._tilt_abs = None
        for i in range(sdlc.get_count()):
            if sdlc.is_controller(i):
                try:
                    self.pad = sdlc.Controller(i)
                    self.pad_index = i
                    self.pad_name = str(getattr(self.pad, "name", "") or "Controller")
                except Exception:           # a misbehaving pad must never take the game down
                    self.pad = None
                    continue
                try:
                    self.gyro.attach(i)
                except Exception:
                    self.gyro.reset()
                return

    def rumble(self, low, high, ms):
        if self.pad is not None:
            try:
                self.pad.rumble(low, high, ms)
            except Exception:
                pass

    # -- per-frame poll ------------------------------------------------------
    def update(self):
        self.gyro.poll_devices()
        if self.pad is not None and not self.pad.attached():
            self.pad = None
        now_t = time.monotonic()
        if self.pad is None and now_t - self._last_scan > 1.0:     # hot-plug
            self._last_scan = now_t
            self._open_first()

        now = set()
        lx = ly = rx = ry = lt = rt = 0.0
        pad = self.pad
        if pad is not None:
            try:
                ax = lambda a: pad.get_axis(a) / 32767.0
                lx, ly = _stick(ax(pygame.CONTROLLER_AXIS_LEFTX), ax(pygame.CONTROLLER_AXIS_LEFTY))
                rx, ry = _stick(ax(pygame.CONTROLLER_AXIS_RIGHTX), ax(pygame.CONTROLLER_AXIS_RIGHTY))
                lt = max(0.0, ax(pygame.CONTROLLER_AXIS_TRIGGERLEFT))
                rt = max(0.0, ax(pygame.CONTROLLER_AXIS_TRIGGERRIGHT))
                lt = lt if lt > 0.05 else 0.0
                rt = rt if rt > 0.05 else 0.0
                for name, b in BUTTONS.items():
                    if pad.get_button(b):
                        now.add(name)
            except Exception:
                self.pad = None
                self.gyro.reset()
                lx = ly = rx = ry = lt = rt = 0.0
                now = set()

        k = self.keys
        for name, keys in KEYS.items():
            if any(c in k for c in keys):
                now.add(name)
        kx = float("d" in k) - float("a" in k)
        ky = float("s" in k) - float("w" in k)
        krx = float("arrow_right" in k) - float("arrow_left" in k)
        kry = float("arrow_down" in k) - float("arrow_up" in k)
        if abs(kx) > abs(lx):
            lx = kx
        if abs(ky) > abs(ly):
            ly = ky
        if "w" in k:
            rt = max(rt, 1.0)
        if "s" in k:
            lt = max(lt, 1.0)
        if krx or kry:
            m = (krx * krx + kry * kry) ** 0.5
            rx, ry = krx / m, kry / m

        # Menu navigation: d-pad, left stick and arrow keys all count.
        nav = set()
        if lx < -0.6 or "arrow_left" in k: nav.add("left")
        if lx > 0.6 or "arrow_right" in k: nav.add("right")
        if ly < -0.6 or "arrow_up" in k: nav.add("up")
        if ly > 0.6 or "arrow_down" in k: nav.add("down")
        now |= nav

        self.pressed = now - self.held
        self.held = now
        self.lx, self.ly, self.rx, self.ry, self.lt, self.rt = lx, ly, rx, ry, lt, rt

        # Gyro aiming is opt-in: hold LB.
        self.gyro_rate = Vector2()
        if "lb" in self.held and self.gyro.ok:
            pitch, yaw, _roll = self.gyro.read()
            self.gyro_rate = Vector2(yaw * config.GYRO_YAW_SIGN, pitch * config.GYRO_PITCH_SIGN)

        # Tilt steering: the pad's accelerometer, smoothed. Off while LB is held (that's arm gyro-aim).
        self._update_tilt(now_t)
        self.gyro_steer = 0.0
        if self.gyro_steer_mode and self.has_tilt and "lb" not in self.held:
            self.gyro_steer = self.steer_from_tilt(self.gyro_steer_mode == 2)

    def _update_tilt(self, now_t):
        dt = min(0.1, max(0.0, now_t - self._tilt_time))
        self._tilt_time = now_t
        raw = self.gyro.read_tilt() if self.pad is not None else None
        if raw is None:
            if self.pad is None or not self.gyro.accel_ok:
                self._tilt_abs = None
                self.tilt = 0.0
            return                                   # keep the last value through a shaky moment
        if self._tilt_abs is None:                   # first reading ('straight ahead' stays level until recentred)
            self._tilt_abs = raw
        else:
            self._tilt_abs += (raw - self._tilt_abs) * (1.0 - math.exp(-dt * config.GYRO_STEER_SMOOTH))
        self.tilt = self._tilt_abs - self._tilt_zero
