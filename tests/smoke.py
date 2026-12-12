"""Headless smoke test: scripts a play-through of the 3D game with a fake controller.

Run:  python tests/smoke.py        (saves screenshots to tests/out/)
"""
import math
import os
import sys
from pathlib import Path

os.environ["BINDAY_OFFSCREEN"] = "1"          # 3D window is an offscreen buffer on the real GPU
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)

import pygame
from panda3d.core import Filename
from pygame import Vector2

from game import config
from main import App
from game.kerbside import KerbsideState
from game.sorting import SortingState
from game.screens import MenuState, ResultsState


class FakeInput:
    class _G:
        ok = False
    gyro = _G()
    pad_name, has_pad, has_gyro = "Fake pad", True, False

    def __init__(self):
        self.reset()

    def reset(self):
        self.lx = self.ly = self.rx = self.ry = self.lt = self.rt = 0.0
        self.held, self.pressed = set(), set()
        self.gyro_rate = Vector2()

    def rumble(self, *a):
        pass


def frame(g, inp, n=1, dt=1 / 60):
    for _ in range(n):
        g.advance(dt, inp)
        g.graphicsEngine.renderFrame()
        inp.pressed = set()


def shot(g, name):
    g.graphicsEngine.renderFrame()
    g.win.saveScreenshot(Filename.fromOsSpecific(str(OUT / (name + ".png"))))


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        check.failed = True


check.failed = False

g = App()
inp = FakeInput()
print("audio ok:", g.audio.ok, "| tracks:", len(g.audio.tracks), "| real pad:", g.inp.has_pad)
check(len(g.audio.tracks) == 5, "found all 5 music files")

# ---- menu ----
frame(g, inp, 5)
shot(g, "01_menu")
check(isinstance(g.stack[-1], MenuState), "starts on the menu")
inp.pressed = {"a"}
frame(g, inp)
k = g.stack[-1]
check(isinstance(k, KerbsideState) and k.colour == "yellow", "A starts the recycling run")

# ---- drive (start on the main road, facing east) ----
k.truck.pos = Vector2(700, 1000)
k.truck.h = 0.0
k.cam.snap(k.truck.pos, k.truck.h)
inp.rt = 1.0
frame(g, inp, 120)
check(k.truck.speed > 100, "truck accelerates (speed %.0f)" % k.truck.speed)
inp.lx = 1.0
frame(g, inp, 30)
inp.lx = 0
inp.rt = 0
inp.lt = 1.0
frames = 0
while k.truck.speed > 4 and frames < 200:
    frame(g, inp, 1)
    frames += 1
check(frames < 60, "truck brakes to a stop in %d frames" % frames)
frame(g, inp, 90)
check(k.truck.speed < -20, "holding brake then reverses (speed %.0f)" % k.truck.speed)
inp.reset()

# ---- crash into a house keeps truck outside it ----
h = k.world.houses[0]
k.truck.pos = Vector2(h.rect.centerx, h.rect.centery - 300)
k.truck.h = math.pi / 2
k.truck.speed = 150
inp.rt = 1
frame(g, inp, 200)
inp.reset()
c = k.truck.pos
check(not any(r.collidepoint(c.x, c.y) for r in k.world.obstacles), "truck never ends up inside a building")

# ---- arm: grab + tip a bin ----
yb = next(b for b in k.world.bins if b.colour == "yellow" and b.state == "full")
# park on the road beside the bin
fac_block = None
if yb.home.y < 400 or True:
    # find closest road centre line
    from game.world import H_ROADS, V_ROADS
    best = min([(abs(yb.home.y - y), "h", y) for y in H_ROADS] + [(abs(yb.home.x - x), "v", x) for x in V_ROADS])
    _, axis, c = best
    if axis == "h":
        k.truck.pos = Vector2(yb.home.x, c)
        k.truck.h = 0.0
    else:
        k.truck.pos = Vector2(c, yb.home.y)
        k.truck.h = math.pi / 2
k.truck.speed = 0
k.cam.snap(k.truck.pos, k.truck.h)
money0, hop0 = k.money, k.hopper

rel = yb.home - k.truck.pos
loc = Vector2(rel.dot(k.truck.fwd), rel.dot(k.truck.right))
inp.rx, inp.ry = loc.y / config.ARM_REACH_SIDE, -loc.x / config.ARM_REACH_FORWARD
frame(g, inp, 40)
shot(g, "02_arm_over_bin")
inp.pressed = {"a"}
frame(g, inp)
check(k.held is yb, "A grabs the bin under the arm")
# swing to hopper
inp.rx, inp.ry = 0.0, 38 / config.ARM_REACH_FORWARD     # stick back = arm toward the hopper at the rear
frame(g, inp, 60)
check(k.held is None and k.money > money0 and k.hopper > hop0, "bin tipped: $%.0f, hopper %.1f kg" % (k.money, k.hopper))
frame(g, inp, 40)
check(yb.state in ("empty", "full"), "bin returned to kerb (state %s)" % yb.state)
inp.reset()
shot(g, "03_after_tip")

# wrong colour refused
rb = next(b for b in k.world.bins if b.colour == "red")
k.truck.pos = Vector2(rb.home.x, rb.home.y + 5)
frame(g, inp, 2)
k.arm = Vector2(0, 0)
k.truck.pos = rb.home - Vector2(0, 0)
frame(g, inp, 1)
money_before, fines_before = k.money, k.stats["fines"]
inp.pressed = {"a"}
frame(g, inp)
check(k.held is None, "red bin can't be grabbed on a recycling run")
check(abs(k.money - (money_before - config.CONTAMINATION_FINE)) < 0.01 and k.stats["fines"] == fines_before + 1,
      "wrong bin costs the $%d fine (money %.0f -> %.0f, fines %d)" % (config.CONTAMINATION_FINE, money_before, k.money, k.stats["fines"]))
inp.pressed = {"a"}
frame(g, inp)
check(abs(k.money - (money_before - config.CONTAMINATION_FINE)) < 0.01 and k.stats["fines"] == fines_before + 1,
      "same wrong bin is only fined once")

# ---- packing ----
inp.held = {"rb"}
frame(g, inp, 60)
check(k.hopper < 1 and k.body > 0, "RB packs hopper into body (body %.1f kg)" % k.body)
inp.reset()

# ---- dump at transfer ----
k.body = 300.0
tr = k.world.by_kind("transfer")
k.world.bunker_kg = 100
k.truck.pos = Vector2(tr.zone.center)
k.truck.speed = 0
k.cam.snap(k.truck.pos, k.truck.h)
frame(g, inp, 3)
shot(g, "04_transfer")
inp.held = {"x"}
frame(g, inp, 60 * 6)
check(k.load < 1, "load tipped at transfer station (load %.1f)" % k.load)
check(k.world.bunker_kg > 300, "transfer bunker received it (%.0f kg)" % k.world.bunker_kg)
check(k.stats["dumps"] == 1, "dump counted")
inp.reset()

# full bunker blocks tipping
k.body = 200.0
k.world.bunker_kg = config.TRANSFER_CAPACITY_KG
inp.held = {"x"}
frame(g, inp, 120)
# the bunker drains 7 kg/s, so only ~2s worth of space opens up
check(k.load > 170 and k.world.bunker_kg <= config.TRANSFER_CAPACITY_KG + 0.01,
      "full bunker refuses the load (load %.0f, bunker %.0f)" % (k.load, k.world.bunker_kg))
inp.reset()

# ---- landfill is slower but never full ----
lf = k.world.by_kind("landfill")
k.truck.pos = Vector2(lf.zone.center)
k.cam.snap(k.truck.pos, k.truck.h)
k.tip_total = 0
frame(g, inp, 2)
shot(g, "05_landfill")
inp.held = {"x"}
frame(g, inp, 60 * 5)
check(0 < k.load < 200, "landfill is mid-tip after 5s (load %.0f)" % k.load)
frame(g, inp, 60 * 10)
check(k.load < 1, "landfill tipped the lot")
inp.reset()

# ---- pause + results ----
inp.pressed = {"start"}
frame(g, inp)
check(g.stack[-1].__class__.__name__ == "PauseState", "Start pauses")
shot(g, "06_pause")
inp.pressed = {"start"}
frame(g, inp)
check(g.stack[-1] is k, "Start resumes")
k.time_left = 0.01
frame(g, inp, 3)
check(isinstance(g.stack[-1], ResultsState), "shift ends on the results screen")
shot(g, "07_results")

# ---- sorting line ----
g.change(MenuState(g))
frame(g, inp, 2)
g.change(SortingState(g))
s = g.stack[-1]
s.spawn_cd = 0
frame(g, inp, 2)
it = s.items[0]
s.items[0]["y"] = 450
from game.sorting import KINDS
d = KINDS[it["kind"]]["dir"] if it["kind"] != "trash" else "up"
vec = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[d]
if it["lane"] == 0:
    inp.lx, inp.ly = vec
else:
    inp.rx, inp.ry = vec
frame(g, inp, 1)
check(s.sorted + s.wrong == 1, "flick sorts an item (sorted=%d wrong=%d)" % (s.sorted, s.wrong))
inp.reset()
for i in range(240):
    frame(g, inp, 1)
shot(g, "08_sorting")
s.time_left = 0.01
frame(g, inp, 3)
check(isinstance(g.stack[-1], ResultsState), "sorting ends on the results screen")

# ---- long soak: random-ish input for a while, no exceptions ----
g.change(KerbsideState(g, "red"))
k = g.stack[-1]
import random
rng = random.Random(1)
for i in range(60 * 10):
    if i % 45 == 0:
        inp.lx = rng.uniform(-1, 1)
        inp.rx, inp.ry = rng.uniform(-1, 1), rng.uniform(-1, 1)
        inp.rt = rng.choice([0, 1])
        inp.lt = rng.choice([0, 0, 1])
    if i % 20 == 0:
        inp.pressed = {rng.choice(["a", "b", "y", "back"])}
    inp.held = rng.choice([set(), {"rb"}, {"x"}])
    frame(g, inp, 1)
check(True, "10s random-input soak ran without exceptions")

print("\nRESULT:", "FAILED" if check.failed else "all checks passed")
sys.exit(1 if check.failed else 0)
