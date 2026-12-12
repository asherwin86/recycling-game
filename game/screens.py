"""Menu, pause and results screens (HUD overlays on the 3D view)."""
import math

import pygame
from panda3d.core import Point3

from . import config, ui
from .meshes import Mesh, rgb
from .scene3d import TruckView
from .truck import Truck

W, H = config.W, config.H
PANEL_X = 330           # centre of the menu column


GYRO_STEER_NAMES = ["Off", "On", "On (reversed)"]


def gyro_steer_label(inp):
    if not inp.has_tilt:
        return "Gyro steering:  unavailable" if inp.has_pad else "Gyro steering:  needs a controller"
    return "Gyro steering:  < %s >" % GYRO_STEER_NAMES[inp.gyro_steer_mode]


def gyro_status(inp):
    if inp.has_tilt:
        return "  (gyro steering ready" + (", hold LB to aim)" if inp.has_gyro else ")")
    return "  (no gyro detected)"


def tilt_meter(surf, inp, cx, y, backing=False):
    """Live steering-wheel bar so the player can see which way tilting steers."""
    if backing:
        ui.panel(surf, pygame.Rect(cx - 210, y - 18, 420, 96), (10, 16, 22), 190, 14)
    if not inp.has_tilt:
        ui.text(surf, "No gyro detected on this controller.", 16, (240, 200, 120), (cx, y + 4), "center")
        ui.text(surf, "Some pads only expose it in Switch mode.", 15, (190, 200, 210), (cx, y + 30), "center")
        return
    ui.text(surf, "Tilt the controller like a wheel. Left-stick click recentres.", 15, (190, 200, 210), (cx, y - 2), "center")
    bar = pygame.Rect(0, 0, 320, 14)
    bar.center = (cx, y + 28)
    pygame.draw.rect(surf, (30, 40, 48), bar, border_radius=7)
    steer = inp.steer_from_tilt(inp.gyro_steer_mode == 2)
    mid = bar.centerx
    x = mid + steer * (bar.w / 2 - 8)
    if abs(steer) > 0:
        r = pygame.Rect(min(mid, x), bar.top + 2, abs(x - mid), bar.h - 4)
        pygame.draw.rect(surf, (60, 170, 110), r, border_radius=5)
    pygame.draw.line(surf, (200, 210, 220), (mid, bar.top - 3), (mid, bar.bottom + 3), 2)
    pygame.draw.circle(surf, (255, 255, 255), (round(x), bar.centery), 8)
    ui.text(surf, "%+d deg" % round(math.degrees(inp.tilt)), 14, (170, 180, 190), (cx, bar.bottom + 8), "midtop")


class MenuState:
    overlay = False

    def __init__(self, game):
        self.g = game
        self.sel = 0
        self.t = 0.0
        self.items = [
            ("Recycling run (yellow lids)", "kerb_yellow", True),
            ("General waste run (red lids)", "kerb_red", True),
            ("Garden waste run (green lids)", "kerb_green", True),
            ("Sorting line at the MRF", "sorting", True),
            ("Music volume", "volume", True),
            ("Gyro steering", "gyro_steer", True),
            ("Quit", "quit", True),
            ("Coming soon: skip bin truck, front loader, e-waste, bulky pickup", None, False),
        ]
        # 3D showroom: the truck on a turntable
        self.root = game.render.attachNewNode("menu3d")
        m = Mesh()
        m.cylinder(0, 0, -2, 150, 2, rgb((88, 92, 100)), seg=48, bottom=True)
        m.ring(0, 0, 0.1, 146, 150, rgb((240, 200, 40)), seg=48)
        for i in range(12):
            a = math.tau * i / 12
            m.cylinder(110 * math.cos(a), 110 * math.sin(a), 0, 2.5, 7, rgb((240, 200, 40)), seg=6)
        m.build("turntable").reparentTo(self.root)
        self.tview = TruckView(self.root)
        self.dummy = Truck((0, 0), 0.0)
        game.set_sun_focus(0, 0, 360)
        if game.audio.ok and not game.audio.playing:
            game.audio.play_next()

    def destroy(self):
        self.root.removeNode()

    def update(self, dt, inp):
        self.t += dt
        enabled = [i for i, it in enumerate(self.items) if it[2]]
        pos = enabled.index(self.sel) if self.sel in enabled else 0
        if "up" in inp.pressed:
            pos = (pos - 1) % len(enabled)
            self.g.audio.play("blip")
        if "down" in inp.pressed:
            pos = (pos + 1) % len(enabled)
            self.g.audio.play("blip")
        self.sel = enabled[pos]
        key = self.items[self.sel][1]
        if key == "volume":
            if "left" in inp.pressed:
                self.g.audio.set_volume(self.g.audio.volume - 0.1)
            if "right" in inp.pressed:
                self.g.audio.set_volume(self.g.audio.volume + 0.1)
        if key == "gyro_steer":
            if "left" in inp.pressed:
                inp.cycle_gyro_steer(-1)
            if "right" in inp.pressed or "a" in inp.pressed:
                inp.cycle_gyro_steer(1)
        if "ls" in inp.pressed:
            inp.recentre()
        if "back" in inp.pressed:
            self.g.audio.play_next()

        # slow orbit, truck framed on the right of the screen
        ang = self.t * 0.3
        cam = self.g.camera
        cx, cy = 270 * math.cos(ang), 270 * math.sin(ang)
        cam.setPos(cx, cy, 95)
        d = (-cx, -cy)
        n = math.hypot(*d)
        left = (-d[1] / n, d[0] / n)
        cam.lookAt(Point3(left[0] * 70, left[1] * 70, 22))
        self.dummy.h = 0.0
        self.tview.sync(self.dummy, pygame.Vector2(0, 55 + 20 * math.sin(self.t)), 9.0, 0.3, False, self.t, False, dt)
        self.g.camLens.setFov(55)

        if "a" in inp.pressed:
            self.g.audio.play("good")
            from .kerbside import KerbsideState
            from .sorting import SortingState
            self.g.camLens.setFov(62)
            if key.startswith("kerb_"):
                self.g.change(KerbsideState(self.g, key[5:]))
            elif key == "sorting":
                self.g.change(SortingState(self.g))
            elif key == "quit":
                self.g.running = False

    def draw_hud(self, surf):
        ui.panel(surf, pygame.Rect(30, 24, 600, 672), (10, 16, 22), 150, 18)
        ui.text(surf, "BIN DAY", 84, (255, 255, 255), (PANEL_X, 40), "midtop", bold=True)
        ui.text(surf, "a recycling truck game", 24, (170, 220, 190), (PANEL_X, 130), "midtop")
        y = 200
        for i, (label, key, ok) in enumerate(self.items):
            sel = i == self.sel
            col = (255, 255, 255) if sel else ((170, 180, 190) if ok else (110, 120, 128))
            if sel and ok:
                ui.panel(surf, pygame.Rect(PANEL_X - 270, y - 6, 540, 46), (40, 110, 70), 235)
            text = label
            if key == "volume":
                text = "Music volume:  < %d%% >" % round(self.g.audio.volume * 100)
            elif key == "gyro_steer":
                text = gyro_steer_label(self.g.inp)
            if ok:
                ui.text(surf, text, 28, col, (PANEL_X, y + 16), "center", bold=sel)
                y += 48
            else:
                ui.text(surf, text, 15, col, (PANEL_X, y + 14), "center")
                y += 40
        inp = self.g.inp
        status = ("Controller: %s" % inp.pad_name + gyro_status(inp)) \
            if inp.has_pad else "No controller found, using keyboard"
        ui.text(surf, status, 18, (150, 230, 170) if inp.has_pad else (240, 200, 120), (PANEL_X, H - 130), "center")
        if self.items[self.sel][1] == "gyro_steer":
            tilt_meter(surf, inp, 990, 600, backing=True)
        ui.text(surf, "Left stick steer  |  RT/LT drive/brake  |  Right stick arm", 15, (190, 200, 210),
                (PANEL_X, H - 100), "center")
        ui.text(surf, "A grab  |  RB pack  |  X tip  |  Y camera  |  Start pause  |  View next track", 15,
                (190, 200, 210), (PANEL_X, H - 78), "center")
        a = self.g.audio
        if a.now_playing:
            ui.text(surf, "Now playing: " + a.now_playing, 16, (235, 240, 245), (W - 16, 14), "topright")


class PauseState:
    overlay = True

    def __init__(self, game, under):
        self.g, self.under = game, under
        self.sel = 0
        self.items = ["Resume", "Music volume", "Gyro steering", "End shift now", "Quit to menu"]

    def destroy(self):
        pass

    def update(self, dt, inp):
        n = len(self.items)
        if "up" in inp.pressed:
            self.sel = (self.sel - 1) % n
        if "down" in inp.pressed:
            self.sel = (self.sel + 1) % n
        if self.sel == 1:
            if "left" in inp.pressed:
                self.g.audio.set_volume(self.g.audio.volume - 0.1)
            if "right" in inp.pressed:
                self.g.audio.set_volume(self.g.audio.volume + 0.1)
        if self.sel == 2:
            if "left" in inp.pressed:
                inp.cycle_gyro_steer(-1)
            if "right" in inp.pressed or "a" in inp.pressed:
                inp.cycle_gyro_steer(1)
        if "ls" in inp.pressed:
            inp.recentre()
        if "back" in inp.pressed:
            self.g.audio.play_next()
        if "start" in inp.pressed or "b" in inp.pressed:
            self.g.pop()
            return
        if "a" in inp.pressed:
            if self.sel == 0:
                self.g.pop()
            elif self.sel == 3:
                self.g.pop()
                self.under.finish()
            elif self.sel == 4:
                self.g.pop()
                self.under.leave()
                self.g.change(MenuState(self.g))

    def draw_hud(self, surf):
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 150))
        surf.blit(veil, (0, 0))
        ui.text(surf, "PAUSED", 60, (255, 255, 255), (W / 2, 190), "center", bold=True)
        for i, label in enumerate(self.items):
            if i == 1:
                label = "Music volume:  < %d%% >" % round(self.g.audio.volume * 100)
            elif i == 2:
                label = gyro_steer_label(self.g.inp)
            sel = i == self.sel
            if sel:
                ui.panel(surf, pygame.Rect(W / 2 - 220, 280 + i * 56 - 6, 440, 46), (40, 110, 70), 235)
            ui.text(surf, label, 28, (255, 255, 255) if sel else (180, 190, 200), (W / 2, 296 + i * 56), "center", bold=sel)
        if self.sel == 2:
            tilt_meter(surf, self.g.inp, W / 2, 296 + len(self.items) * 56 + 8)


class ResultsState:
    overlay = False

    def __init__(self, game, title, rows):
        self.g, self.title, self.rows = game, title, rows
        self.t = 0.0
        game.audio.play("good")

    def destroy(self):
        pass

    def update(self, dt, inp):
        self.t += dt
        if "back" in inp.pressed:
            self.g.audio.play_next()
        if self.t > 0.6 and ("a" in inp.pressed or "start" in inp.pressed):
            self.g.change(MenuState(self.g))

    def draw_hud(self, surf):
        surf.fill((20, 30, 28, 255))
        ui.text(surf, self.title, 52, (255, 255, 255), (W / 2, 100), "center", bold=True)
        ui.panel(surf, pygame.Rect(W / 2 - 320, 190, 640, 60 + 52 * len(self.rows)), (30, 44, 40), 255)
        y = 220
        for i, (k, v) in enumerate(self.rows):
            if self.t < 0.12 * i:
                break
            ui.text(surf, k, 28, (190, 205, 200), (W / 2 - 280, y))
            ui.text(surf, v, 28, (150, 255, 170) if i == 0 else (255, 255, 255), (W / 2 + 280, y), "topright", bold=True)
            y += 52
        if self.t > 0.6:
            ui.text(surf, "Press A to continue", 24, (200, 210, 220), (W / 2, H - 80), "center")
