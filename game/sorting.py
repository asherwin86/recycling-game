"""Sorting line at the materials recovery facility (MRF), in 3D.

Two belts run toward you. Left stick works the left belt, right stick works the
right belt. When an item is in the pick zone, flick the stick toward the right
chute. Black bags are contamination: leave them on the belt.

The game logic works in the same flat "belt pixels" as the original 2D version
(item.y runs 0 at the far end to 580 at the near end); the view converts to 3D.
"""
import math
import random

import pygame
from panda3d.core import Point3, TransparencyAttrib
from pygame import Vector2

from . import config, ui
from .meshes import Mesh, rgb
from .scene3d import label

W, H = config.W, config.H

KINDS = {
    "paper":   {"dir": "up",    "col": (90, 140, 230),  "name": "PAPER"},
    "plastic": {"dir": "right", "col": (240, 150, 50),  "name": "PLASTIC"},
    "glass":   {"dir": "down",  "col": (70, 190, 110),  "name": "GLASS"},
    "metal":   {"dir": "left",  "col": (180, 188, 198), "name": "METAL"},
}
DIRS = {"up": Vector2(0, -1), "down": Vector2(0, 1), "left": Vector2(-1, 0), "right": Vector2(1, 0)}
LANE_X = (400, 880)
ZONE = (400, 530)               # y range where an item can be picked
BELT_END = 580
DURATION = 60.0
FLING_PX = {"left": 150, "right": 150, "up": 150, "down": 175}
FLING_TIME = 0.3

SCALE = 0.2                     # belt pixels -> 3D units
Y0 = 116.0
BELT_Z = 5.0


def wx(px):
    return (px - 640) * SCALE


def wy(y):
    return Y0 - y * SCALE


def _flick_dir(x, y):
    if abs(x) > abs(y):
        return "right" if x > 0 else "left"
    return "down" if y > 0 else "up"


class SortingState:
    overlay = False

    def __init__(self, game):
        self.g = game
        self.t = 0.0
        self.time_left = DURATION
        self.items = []
        self.fx = []
        self.spawn_cd = 0.8
        self.score = 0
        self.combo = 0
        self.best_combo = 0
        self.sorted = 0
        self.wrong = 0
        self.missed = 0
        self.prev_mag = [0.0, 0.0]
        self.flash = [None, None]
        self.rng = random.Random()
        self.belt_speed = 120.0
        self.view = SortingView(game, self)

    def destroy(self):
        self.view.destroy()

    def leave(self):
        pass

    def finish(self):
        self._finish()

    def update(self, dt, inp):
        a = self.g.audio
        self.t += dt
        if "start" in inp.pressed:
            from .screens import PauseState
            self.g.push(PauseState(self.g, self))
            return
        if "back" in inp.pressed:
            a.play_next()
        self.time_left -= dt
        speed = self.belt_speed = 120 + 110 * (1 - self.time_left / DURATION)
        self.spawn_cd -= dt
        if self.spawn_cd <= 0:
            lane = self.rng.randint(0, 1)
            kind = "trash" if self.rng.random() < 0.12 else self.rng.choice(list(KINDS))
            self.items.append({"lane": lane, "y": -30.0, "kind": kind, "spin": self.rng.uniform(-60, 60)})
            self.spawn_cd = max(0.45, 1.1 - 0.6 * (1 - self.time_left / DURATION)) * self.rng.uniform(0.8, 1.2)

        for it in self.items:
            it["y"] += speed * dt
        for it in list(self.items):
            if it["y"] > BELT_END:
                self.items.remove(it)
                if it["kind"] == "trash":
                    self.score += 2                      # contamination correctly left to residue
                else:
                    self.combo = 0
                    self.missed += 1
                    self.score -= 3
                    a.play("buzz", 0.4)

        sticks = ((inp.lx, inp.ly), (inp.rx, inp.ry))
        for lane, (sx, sy) in enumerate(sticks):
            mag = math.hypot(sx, sy)
            flicked = mag > 0.75 and self.prev_mag[lane] < 0.45
            self.prev_mag[lane] = mag
            if self.flash[lane] is not None and self.t - self.flash[lane][1] > 0.25:
                self.flash[lane] = None
            if flicked:
                self._sort(lane, _flick_dir(sx, sy), inp)

        for f in self.fx:
            f["pos"] += f["vel"] * dt
            f["ttl"] -= dt
        self.fx = [f for f in self.fx if f["ttl"] > 0]
        self.view.sync(dt)
        if self.time_left <= 0:
            self._finish()

    def _sort(self, lane, direction, inp):
        a = self.g.audio
        self.flash[lane] = (direction, self.t)
        cands = [it for it in self.items if it["lane"] == lane and ZONE[0] <= it["y"] <= ZONE[1]]
        if not cands:
            return
        it = min(cands, key=lambda i: abs(i["y"] - (ZONE[0] + ZONE[1]) / 2))
        self.items.remove(it)
        self.fx.append({"pos": Vector2(LANE_X[lane], it["y"]), "vel": DIRS[direction] * FLING_PX[direction] / FLING_TIME,
                        "ttl": FLING_TIME, "kind": it["kind"], "dir": direction})
        ok = it["kind"] != "trash" and KINDS[it["kind"]]["dir"] == direction
        if ok:
            self.combo += 1
            self.best_combo = max(self.best_combo, self.combo)
            self.sorted += 1
            self.score += 10 * (1 + self.combo // 5)
            a.play("good", 0.8)
            inp.rumble(0.0, 0.25, 70)
        else:
            self.combo = 0
            self.wrong += 1
            self.score -= 8
            a.play("buzz", 0.7)
            inp.rumble(0.6, 0.0, 180)

    def _finish(self):
        from .screens import ResultsState
        total = self.sorted + self.wrong + self.missed
        acc = 100 * self.sorted / total if total else 0
        rows = [("Score", self.score), ("Items sorted correctly", self.sorted),
                ("Wrong chute", self.wrong), ("Missed", self.missed),
                ("Best combo", self.best_combo), ("Accuracy", "%d%%" % acc)]
        self.g.change(ResultsState(self.g, "Sorting shift complete", rows))

    # -- HUD -----------------------------------------------------------------
    def draw_hud(self, surf):
        ui.panel(surf, pygame.Rect(W / 2 - 110, 12, 220, 100))
        ui.text(surf, str(self.score), 54, (255, 255, 255), (W / 2, 16), "midtop", bold=True)
        ui.text(surf, "score", 15, (180, 190, 200), (W / 2, 88), "midtop")
        ui.panel(surf, pygame.Rect(W - 120, 12, 106, 64))
        ui.text(surf, "%d" % max(0, math.ceil(self.time_left)), 44, (255, 220, 120), (W - 67, 18), "midtop", bold=True)
        if self.combo >= 3:
            ui.text(surf, "x%d combo" % self.combo, 30, (150, 255, 170), (W / 2, 124), "midtop", bold=True)
        ui.panel(surf, pygame.Rect(W / 2 - 430, H - 56, 860, 40))
        ui.text(surf, "Flick toward the chute:   UP paper   |   RIGHT plastic   |   DOWN glass   |   LEFT metal   |   "
                      "black bags: leave them", 17, (225, 232, 238), (W / 2, H - 36), "center")
        a = self.g.audio
        if a.np_timer > 0 and a.now_playing:
            ui.text(surf, "Now playing: " + a.now_playing, 16, (220, 230, 240), (W - 16, 90), "topright")


# ======================================================================================
class SortingView:
    def __init__(self, game, state):
        self.g, self.s = game, state
        self.root = game.render.attachNewNode("sorting3d")
        self.chutes = {}                # (lane, dir) -> NodePath
        self.bars = []                  # (lane, NodePath, base offset)
        self.item_nps = {}
        self.fx_nps = {}
        self.scroll = 0.0
        self.item_models = {k: self._item_model(k) for k in list(KINDS) + ["trash"]}
        self._build()
        game.set_environment("indoor")
        game.set_sun_focus(0, 40, 360)
        game.camLens.setFov(60)
        game.camera.setPos(0, -78, 148)
        game.camera.lookAt(Point3(0, 42, 0))

    def destroy(self):
        self.root.removeNode()
        self.g.set_environment("outdoor")

    # -- models ----------------------------------------------------------------
    def _item_model(self, kind):
        m = Mesh()
        if kind == "paper":
            m.box(-4, -5, 0, 4, 5, 2.4, rgb((238, 238, 230)))
            m.box(-4.2, -1.2, 0.9, 4.2, 1.2, 1.7, rgb(KINDS["paper"]["col"]))
        elif kind == "plastic":
            m.cylinder(0, 0, 0, 2.7, 9, rgb((240, 205, 140)), seg=10, r_top=2.3)
            m.cylinder(0, 0, 9, 1.4, 2.4, rgb((230, 110, 40)), seg=8)
        elif kind == "glass":
            m.cylinder(0, 0, 0, 3, 7, rgb((60, 170, 100)), seg=10)
            m.cylinder(0, 0, 7, 1.5, 5, rgb((50, 150, 90)), seg=8, r_top=1.2)
        elif kind == "metal":
            m.cylinder(0, 0, 0, 3.2, 8, rgb((205, 210, 220)), seg=12)
            m.cylinder(0, 0, 7.4, 3.4, 0.8, rgb((130, 136, 148)), seg=12)
        else:
            m.sphere(0, 0, 4, 5.2, rgb((30, 30, 34)), seg=9, rings=6, squash=0.8)
            m.cylinder(0, 0, 7.5, 1.6, 3, rgb((30, 30, 34)), seg=6, r_top=0.3)
        return m.build("item_" + kind)

    def _build(self):
        m = Mesh()
        m.flat(-400, -200, 400, 300, 0.0, rgb((62, 66, 74)))
        m.box(-200, 150, 0, 200, 156, 70, rgb((86, 94, 108)))                      # back wall
        for x in range(-180, 200, 60):
            m.box(x - 14, 149, 52, x + 14, 149.6, 54, rgb((255, 240, 190)))        # strip lights
        steel, rail = rgb((70, 74, 84)), rgb((230, 200, 60))
        for lane, lx in enumerate(LANE_X):
            cx = wx(lx)
            m.box(cx - 15, -4, 0, cx + 15, 124, BELT_Z, steel)
            m.box(cx - 17, -4, 0, cx - 15, 124, BELT_Z + 3, rail)
            m.box(cx + 15, -4, 0, cx + 17, 124, BELT_Z + 3, rail)
            for y in (-2, 60, 122):
                m.box(cx - 15, y - 1, -0.0, cx - 12, y + 1, 0.2, steel)
            # pick zone marker
            z0, z1 = wy(ZONE[1]), wy(ZONE[0])
            for (x0, y0, x1, y1) in ((cx - 15, z0, cx + 15, z0 + 0.8), (cx - 15, z1 - 0.8, cx + 15, z1),
                                     (cx - 15, z0, cx - 14.2, z1), (cx + 14.2, z0, cx + 15, z1)):
                m.flat(x0, y0, x1, y1, BELT_Z + 0.12, rgb((255, 255, 255)))
            # chutes
            self._chute(m, lane, "left", cx - 30, 23, 16, 18, 12)
            self._chute(m, lane, "right", cx + 30, 23, 16, 18, 12)
            self._chute(m, lane, "down", cx, -13, 28, 14, 10)
            for px in (-15, 15):
                m.box(cx + px - 0.8, 50.5, 0, cx + px + 0.8, 52.5, 36, steel)
        m.build("room").reparentTo(self.root)

        # gantry hoppers ("up" chutes) + belt stripes + labels, as separate nodes
        for lane, lx in enumerate(LANE_X):
            cx = wx(lx)
            hm = Mesh()
            col = rgb(KINDS["paper"]["col"], 0.8)
            hm.box(-11, -6, 0, 11, 6, 6, col)
            hm.flat(-9, -4, 9, 4, 6.1, rgb((20, 24, 30)))
            np = hm.build("hopper").copyTo(self.root)
            np.setTransparency(TransparencyAttrib.MAlpha)
            np.setAlphaScale(0.6)
            np.setPos(cx, 52, 36)
            self.chutes[(lane, "up")] = np
            bm = Mesh()
            bm.flat(-15, 0, 15, 1.4, 0, rgb((48, 50, 58)))
            bar = bm.build("bar")
            for i in range(14):
                b = bar.copyTo(self.root)
                self.bars.append((lane, b, i * 9.2, cx))
            label(self.root, ("LEFT STICK", "RIGHT STICK")[lane], (cx, -34, 6), 7, (1, 0.9, 0.5, 1), billboard=True)
            for d, (dx, dy, dz) in {"left": (-30, 23, 16), "right": (30, 23, 16), "down": (0, -13, 14),
                                    "up": (0, 52, 46)}.items():
                kind = next(k for k, v in KINDS.items() if v["dir"] == d)
                label(self.root, KINDS[kind]["name"], (cx + dx, dy, dz), 4.4, (1, 1, 1, 1), billboard=True)

    def _chute(self, m, lane, d, cx, cy, w, l, h):
        """A chute is its own node so it can flash when you flick toward it (m is unused)."""
        kind = next(k for k, v in KINDS.items() if v["dir"] == d)
        cm = Mesh()
        cm.box(-w / 2, -l / 2, 0, w / 2, l / 2, h, rgb(KINDS[kind]["col"], 0.75))
        cm.flat(-w / 2 + 2, -l / 2 + 2, w / 2 - 2, l / 2 - 2, h + 0.1, rgb((20, 24, 30)))
        np = cm.build("chute").copyTo(self.root)
        np.setPos(cx, cy, 0)
        self.chutes[(lane, d)] = np

    # -- per frame ---------------------------------------------------------------
    def sync(self, dt):
        s = self.s
        self.scroll += s.belt_speed * SCALE * dt
        for lane, bar, off, cx in self.bars:
            y = (off - self.scroll) % 128.0 - 4.0
            bar.setPos(cx, y, BELT_Z + 0.06)

        live = set()
        for it in s.items:
            key = id(it)
            live.add(key)
            np = self.item_nps.get(key)
            if np is None:
                np = self.item_models[it["kind"]].copyTo(self.root)
                np.setScale(1.9)
                self.item_nps[key] = np
            np.setPos(wx(LANE_X[it["lane"]]), wy(it["y"]), BELT_Z)
            np.setH(it["spin"] + it["y"] * 0.2)
        for key in [k for k in self.item_nps if k not in live]:
            self.item_nps.pop(key).removeNode()

        live = set()
        for f in s.fx:
            key = id(f)
            live.add(key)
            np = self.fx_nps.get(key)
            if np is None:
                np = self.item_models[f["kind"]].copyTo(self.root)
                self.fx_nps[key] = np
            prog = 1 - f["ttl"] / FLING_TIME
            z = BELT_Z + 10 * math.sin(math.pi * prog) + (24 * prog if f["dir"] == "up" else 0)
            np.setPos(wx(f["pos"].x), wy(f["pos"].y), z)
            np.setScale(1.9 * (1 - 0.35 * prog))
            np.setH(prog * 360)
        for key in [k for k in self.fx_nps if k not in live]:
            self.fx_nps.pop(key).removeNode()

        for (lane, d), node in self.chutes.items():
            lit = s.flash[lane] and s.flash[lane][0] == d
            node.setColorScale(*((1.8, 1.8, 1.8, 1) if lit else (1, 1, 1, 1)))
