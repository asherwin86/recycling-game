"""Central tunables. Tweak these without touching game logic."""
import sys
from pathlib import Path

# When packaged as an exe, ROOT is the folder the exe sits in.
ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
# Music is read from inside the exe (bundled at build time) and also from a music-preset/ folder next to it,
# so players can add their own tracks.
_BUNDLE = Path(getattr(sys, "_MEIPASS", ROOT))
MUSIC_DIRS = [_BUNDLE / "music-preset"] + ([ROOT / "music-preset"] if _BUNDLE != ROOT else [])

W, H = 1280, 720
FPS = 60

# --- Kerbside shift ---------------------------------------------------------
SHIFT_SECONDS = 600
BODY_CAPACITY_KG = 420.0      # compacted load the truck can carry
HOPPER_CAPACITY_KG = 70.0     # loose pile at the back, must be packed (RB)
PACK_RATE_KG_S = 45.0
PAY_PER_BIN = {"yellow": 12, "red": 10, "green": 9}
PAY_PER_KG_TIPPED = 0.30
CONTAMINATION_FINE = 25

# --- Facilities -------------------------------------------------------------
TRANSFER_CAPACITY_KG = 1500.0
TRANSFER_HAUL_RATE_KG_S = 7.0   # semi-trailers empty the bunker at this rate
TRANSFER_TIP_SECONDS = 4.0      # close, quick, but the bunker can be full
LANDFILL_TIP_SECONDS = 12.0     # far away and slow, but never full

# --- Truck feel -------------------------------------------------------------
TRUCK_MAX_SPEED = 200.0
TRUCK_MAX_REVERSE = 75.0
ARM_REACH_FORWARD = 80.0
ARM_REACH_SIDE = 130.0

# --- Gyro (only used on pads that have one: DualShock/DualSense/Switch Pro) --
# Hold LB to aim the arm with the gyro. Flip a sign if an axis feels backwards.
GYRO_SENSITIVITY = 55.0          # px of arm travel per radian turned
GYRO_YAW_SIGN = -1.0
GYRO_PITCH_SIGN = -1.0
GYRO_MAX_OFFSET = 70.0
GYRO_RECENTRE_PER_S = 1.5
GYRO_STEER_FULL_DEG = 40.0       # tilt the pad this far (like a steering wheel) for full lock
GYRO_STEER_DEADZONE_DEG = 4.0
GYRO_STEER_SIGN = 1.0            # -1 flips left/right; the menu also has a "reversed" option
GYRO_STEER_SMOOTH = 18.0         # higher = snappier, lower = smoother

# --- Graphics ---------------------------------------------------------------
SHADOWS = True
SHADOW_MAP_SIZE = 2048
MSAA_SAMPLES = 4          # edge smoothing; 0 = off if it looks wrong or runs slowly on your GPU
