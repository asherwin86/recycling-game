"""Controller test using an SDL *virtual* gamepad, so the real pad code path runs without hardware.

Run:  python tests/pad_test.py
(This is the test that would have caught the 'name_forindex' crash.)
"""
import ctypes
import os
import sys
from pathlib import Path

os.environ["BINDAY_OFFSCREEN"] = "1"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from game.inputs import Input, Gyro                  # noqa: E402
from pygame._sdl2 import controller as sdlc          # noqa: E402


class VirtualJoystickDesc(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint16), ("type", ctypes.c_uint16), ("naxes", ctypes.c_uint16),
                ("nbuttons", ctypes.c_uint16), ("nhats", ctypes.c_uint16), ("vendor_id", ctypes.c_uint16),
                ("product_id", ctypes.c_uint16), ("padding", ctypes.c_uint16), ("button_mask", ctypes.c_uint32),
                ("axis_mask", ctypes.c_uint32), ("name", ctypes.c_char_p), ("userdata", ctypes.c_void_p),
                ("Update", ctypes.c_void_p), ("SetPlayerIndex", ctypes.c_void_p), ("Rumble", ctypes.c_void_p),
                ("RumbleTriggers", ctypes.c_void_p), ("SetLED", ctypes.c_void_p), ("SendEffect", ctypes.c_void_p)]


sdlc.init()
sdl = Gyro._load_sdl()
sdl.SDL_JoystickAttachVirtualEx.argtypes = [ctypes.POINTER(VirtualJoystickDesc)]
sdl.SDL_JoystickOpen.restype = ctypes.c_void_p
sdl.SDL_JoystickOpen.argtypes = [ctypes.c_int]
sdl.SDL_JoystickSetVirtualAxis.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int16]
sdl.SDL_JoystickSetVirtualButton.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint8]
sdl.SDL_JoystickDetachVirtual.argtypes = [ctypes.c_int]
sdl.SDL_JoystickNameForIndex.restype = ctypes.c_char_p
sdl.SDL_JoystickNameForIndex.argtypes = [ctypes.c_int]

# A real controller may be plugged in while this runs. Make the game see only our virtual pad.
_real_is_controller = sdlc.is_controller
sdlc.is_controller = lambda i: _real_is_controller(i) and sdl.SDL_JoystickNameForIndex(i) == b"Test Virtual Pad"

# Standard layout of SDL's virtual game controller
AX_LX, AX_LY, AX_RX, AX_RY, AX_LT, AX_RT = range(6)
BTN_A, BTN_B, BTN_X, BTN_Y = 0, 1, 2, 3
BTN_RB, BTN_DUP, BTN_DDOWN = 10, 11, 12


def attach_pad():
    d = VirtualJoystickDesc()
    d.version, d.type, d.naxes, d.nbuttons, d.nhats = 1, 1, 6, 15, 0
    d.vendor_id, d.product_id = 0x1234, 0x5678
    d.name = b"Test Virtual Pad"
    idx = sdl.SDL_JoystickAttachVirtualEx(ctypes.byref(d))
    sdl.SDL_JoystickUpdate()
    handle = sdl.SDL_JoystickOpen(idx)
    return idx, handle


def axis(handle, a, v):
    sdl.SDL_JoystickSetVirtualAxis(handle, a, int(v * 32767))
    sdl.SDL_JoystickUpdate()


def button(handle, b, down):
    sdl.SDL_JoystickSetVirtualButton(handle, b, 1 if down else 0)
    sdl.SDL_JoystickUpdate()


failed = False


def check(cond, msg):
    global failed
    print(("PASS " if cond else "FAIL ") + msg)
    failed = failed or not cond


# ---- 1. pad already connected when the game starts (this is what crashed) ----
idx, h = attach_pad()
check(idx >= 0, "virtual pad attached (index %d)" % idx)
check(sdlc.is_controller(idx), "SDL recognises it as a game controller")
inp = Input()
check(inp.has_pad, "Input() opens the pad without crashing")
check(inp.pad_name == "Test Virtual Pad", "pad name read (%r)" % inp.pad_name)
check(not inp.has_gyro, "no gyro on this pad, handled quietly")

# ---- 2. sticks, triggers, buttons ----
axis(h, AX_LX, 1.0)
axis(h, AX_RT, 1.0)
axis(h, AX_RX, -1.0)
axis(h, AX_RY, -1.0)
button(h, BTN_A, True)
inp.update()
check(inp.lx > 0.95, "left stick right -> lx %.2f" % inp.lx)
check(inp.rt > 0.95, "right trigger -> rt %.2f" % inp.rt)
check(inp.rx < -0.5 and inp.ry < -0.5, "right stick up-left -> (%.2f, %.2f)" % (inp.rx, inp.ry))
check("a" in inp.pressed and "a" in inp.held, "A button pressed")
inp.update()
check("a" not in inp.pressed and "a" in inp.held, "A is held, no longer 'just pressed'")
button(h, BTN_A, False)
button(h, BTN_DDOWN, True)
inp.update()
check("down" in inp.pressed and "a" not in inp.held, "d-pad down registers, A released")
axis(h, AX_LX, 0.05)                      # inside the deadzone
button(h, BTN_DDOWN, False)
inp.update()
check(inp.lx == 0.0, "tiny stick drift is ignored by the deadzone")

# ---- 3. rumble must never throw ----
try:
    inp.rumble(0.5, 0.5, 100)
    check(True, "rumble call is safe")
except Exception as e:
    check(False, "rumble raised %r" % e)

# ---- 4. unplug ----
sdl.SDL_JoystickDetachVirtual(idx)
sdl.SDL_JoystickUpdate()
inp.update()
check(not inp.has_pad, "unplugging drops the pad cleanly")
check(inp.lx == 0.0 and not inp.held, "inputs reset after unplug")

# ---- 5. plug in later (hot-plug) ----
inp._last_scan = 0.0
idx, h = attach_pad()
inp._last_scan = 0.0
inp.update()
check(inp.has_pad, "hot-plugged pad is picked up")
sdl.SDL_JoystickDetachVirtual(idx)
sdl.SDL_JoystickUpdate()

# ---- 6. the whole game with a pad connected at launch ----
idx, h = attach_pad()
from main import App                                 # noqa: E402

app = App()
check(app.inp.has_pad, "App starts with a controller connected (the original crash)")
for _ in range(5):
    app.advance(1 / 60)
    app.graphicsEngine.renderFrame()
button(h, BTN_DDOWN, True)
app.advance(1 / 60)
app.graphicsEngine.renderFrame()
button(h, BTN_DDOWN, False)
app.advance(1 / 60)
check(app.stack[-1].sel == 1, "menu moves with the d-pad (selected item %d)" % app.stack[-1].sel)
button(h, BTN_DUP, True)
app.advance(1 / 60)
button(h, BTN_DUP, False)
app.advance(1 / 60)
button(h, BTN_A, True)
app.advance(1 / 60)
button(h, BTN_A, False)
check(type(app.stack[-1]).__name__ == "KerbsideState", "A on the pad starts a run")
from pygame.math import Vector2                      # noqa: E402

k = app.stack[-1]
k.truck.pos = Vector2(700, 1000)                     # main road, facing east (the depot start is boxed in)
k.truck.h = 0.0
axis(h, AX_RT, 1.0)
for _ in range(90):
    app.advance(1 / 60)
    app.graphicsEngine.renderFrame()
check(app.stack[-1].truck.speed > 50, "right trigger drives the truck (speed %.0f)" % app.stack[-1].truck.speed)
axis(h, AX_RT, 0.0)
sdl.SDL_JoystickDetachVirtual(idx)
for _ in range(5):
    app.advance(1 / 60)
check(True, "unplugging mid-game does not crash")

print("\nRESULT:", "FAILED" if failed else "all checks passed")
sys.exit(1 if failed else 0)
