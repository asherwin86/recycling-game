"""Kerbside collection shift: drive the route, work the arm, dump at a facility.

This file is the gameplay and the HUD. The 3D drawing lives in scene3d.py.
"""
import math

import pygame
from pygame import Rect, Vector2

from . import config, ui
from .scene3d import WorldView, TruckView, CameraRig, ROAD_Z
from .truck import Truck, HOPPER_LOCAL, HOPPER_RADIUS
from .world import World, BIN_COL, BIN_NAME

W, H = config.W, config.H
JOB_TITLES = {"yellow": "Recycling run", "red": "General waste run", "green": "Garden waste run"}
FAC_COL = {"depot": (80, 140, 255), "transfer": (255, 150, 60), "landfill": (230, 90, 90)}



def _dollars(v):
    """'$12' or '-$25' (never '$-25')."""
    v = round(v)
    return "-$%d" % -v if v < 0 else "$%d" % v


class KerbsideState:
    overlay = False

    def __init__(self, game, colour, seed=None):
        self.g = game
        self.colour = colour
        self.world = World(seed)
        self.root = game.render.attachNewNode("kerbside")
        self.wview = WorldView(self.world, self.root)
        self.truck = Truck(self.world.start_pos, self.world.start_heading)
        self.tview = TruckView(self.root)
        self.cam = CameraRig(game.camera, game.camLens)
        self.cam.snap(self.truck.pos, self.truck.h)

        self.t = 0.0
        self.time_left = float(config.SHIFT_SECONDS)
        self.money = 0.0
        self.body = 0.0
        self.hopper = 0.0
        self.arm = Vector2(0, 40)        # arm tip in truck-local sim coords (x forward, y right)
        self.tip_z = 9.0
        self.gyro_off = Vector2()
        self.held = None
        self.toasts = []
        self.in_zone = None
        self.tipping = False
        self.tip_total = 0.0
        self.tip_start_load = 0.0
        self.pack_cd = 0.0
        self.warn_cd = 0.0
        self.stats = {"bins": 0, "fines": 0, "kg": 0.0, "dumps": 0, "kg_tipped": 0.0}
        self.finished = False
        self.say("Shift started. %s: look for the %s lids." % (JOB_TITLES[colour], colour), (255, 255, 255))
        self.g.audio.start_engine()
        self._sync(1 / 60)

    # -- helpers -------------------------------------------------------------
    @property
    def load(self):
        return self.body + self.hopper

    def say(self, msg, colour=(255, 255, 255), ttl=3.0):
        self.toasts.append([msg, colour, ttl])
        del self.toasts[:-4]

    def leave(self):
        self.g.audio.stop_engine()

    def destroy(self):
        self.leave()
        self.root.removeNode()

    def finish(self):
        if self.finished:
            return
        self.finished = True
        self.leave()
        from .screens import ResultsState
        s = self.stats
        rows = [("Money earned", _dollars(self.money)),
                ("Bins emptied", s["bins"]),
                ("Contamination fines", s["fines"]),
                ("Waste collected", "%d kg" % round(s["kg"])),
                ("Loads dumped", s["dumps"]),
                ("Waste tipped", "%d kg" % round(s["kg_tipped"]))]
        self.g.change(ResultsState(self.g, JOB_TITLES[self.colour] + " complete", rows))

    # -- update --------------------------------------------------------------
    def update(self, dt, inp):
        a = self.g.audio
        self.t += dt
        if "start" in inp.pressed:
            from .screens import PauseState
            self.g.push(PauseState(self.g, self))
            return
        if "y" in inp.pressed:
            self.say("Camera: %s view" % self.cam.toggle(), (200, 220, 255), 1.5)
        if "back" in inp.pressed:
            a.play_next()
        if "b" in inp.pressed:
            a.play("horn")
        if "ls" in inp.pressed and getattr(inp, "gyro_steer_mode", 0) and inp.has_tilt:
            inp.recentre()
            self.say("Steering recentred", (200, 220, 255), 1.2)

        self.time_left -= dt
        self.warn_cd = max(0.0, self.warn_cd - dt)
        self.pack_cd = max(0.0, self.pack_cd - dt)
        self.world.bunker_kg = max(0.0, self.world.bunker_kg - config.TRANSFER_HAUL_RATE_KG_S * dt)

        truck = self.truck
        truck.update(dt, inp, self.world, self.load / (config.BODY_CAPACITY_KG + config.HOPPER_CAPACITY_KG))
        if truck.bumped:
            a.play("bump", min(1.0, truck.bumped / 120))
            inp.rumble(min(1.0, truck.bumped / 100), 0.2, 150)
        self.cam.follow(truck.pos, truck.h, dt)
        a.set_engine(abs(truck.speed) / config.TRUCK_MAX_SPEED)

        self._arm(dt, inp)
        self._pack(dt, inp)
        self._facility(dt, inp)
        self._bins(dt)
        self._sync(dt)

        for tst in self.toasts:
            tst[2] -= dt
        self.toasts = [t for t in self.toasts if t[2] > 0]
        if self.time_left <= 0:
            self.finish()

    def _arm(self, dt, inp):
        truck, cam = self.truck, self.cam
        # Stick (screen space) -> world direction -> truck-local reach.
        d = cam.world_dir(inp.rx, inp.ry)
        target = Vector2(d.dot(truck.fwd) * config.ARM_REACH_FORWARD, d.dot(truck.right) * config.ARM_REACH_SIDE)

        # Optional gyro fine-aim (hold LB on a pad with a gyro).
        if inp.gyro_rate.length_squared() > 0:
            # gyro_rate = (yaw, pitch): yaw sweeps the arm sideways, pitch pushes it fore/aft.
            self.gyro_off.y += inp.gyro_rate.x * config.GYRO_SENSITIVITY * dt
            self.gyro_off.x += inp.gyro_rate.y * config.GYRO_SENSITIVITY * dt
            if self.gyro_off.length() > config.GYRO_MAX_OFFSET:
                self.gyro_off.scale_to_length(config.GYRO_MAX_OFFSET)
        else:
            self.gyro_off *= max(0.0, 1 - config.GYRO_RECENTRE_PER_S * dt)
        target += self.gyro_off
        target.x = max(-config.ARM_REACH_FORWARD - 20, min(config.ARM_REACH_FORWARD + 20, target.x))
        target.y = max(-config.ARM_REACH_SIDE - 20, min(config.ARM_REACH_SIDE + 20, target.y))
        self.arm += (target - self.arm) * min(1.0, 14 * dt)

        tip_world = truck.to_world(self.arm)
        if self.held:
            self.held.pos.update(tip_world)
            hopper_world = truck.to_world(HOPPER_LOCAL)
            if tip_world.distance_to(truck.pos) > 260:
                self._release(self.held)
            elif "a" in inp.pressed:
                self._release(self.held)
            elif tip_world.distance_to(hopper_world) < HOPPER_RADIUS:
                self._tip(self.held, inp)
        elif "a" in inp.pressed:
            near = [b for b in self.world.bins if b.state == "full" and b.pos.distance_to(tip_world) < 30]
            if not near:
                return
            b = min(near, key=lambda b: b.pos.distance_to(tip_world))
            if b.colour != self.colour:
                self.g.audio.play("buzz")
                if getattr(b, "fined", False):               # one fine per bin, however many times you try it
                    self.say("That's a %s bin: not on this run." % BIN_NAME[b.colour].lower(), (255, 150, 120), 2.0)
                else:
                    b.fined = True
                    self.money -= config.CONTAMINATION_FINE
                    self.stats["fines"] += 1
                    inp.rumble(0.5, 0.0, 200)
                    self.say("Wrong bin! %s is not on this run: -$%d fine." % (BIN_NAME[b.colour], config.CONTAMINATION_FINE),
                             (255, 120, 100), 2.5)
                return
            b.state = "held"
            self.held = b
            self.g.audio.play("grab")
            inp.rumble(0.3, 0.0, 120)

    def _release(self, b):
        b.state = "returning"
        b.start = Vector2(b.pos)
        b.t = 0.0
        b.kg_pending = True          # a released bin that wasn't tipped goes back still full
        self.held = None

    def _tip(self, b, inp):
        a = self.g.audio
        if self.hopper + b.kg > config.HOPPER_CAPACITY_KG:
            if self.warn_cd == 0:
                a.play("buzz")
                self.say("Hopper full: hold RB to pack it.", (255, 200, 120), 2.0)
                self.warn_cd = 1.5
            return
        self.hopper += b.kg
        self.stats["bins"] += 1
        self.stats["kg"] += b.kg
        self.money += config.PAY_PER_BIN[b.colour]
        a.play("tip")
        a.play("cash", 0.6)
        inp.rumble(0.6, 0.4, 220)
        b.state = "returning"
        b.start = Vector2(b.pos)
        b.t = 0.0
        b.kg_pending = False
        self.held = None

    def _pack(self, dt, inp):
        if "rb" in inp.held and self.hopper > 0:
            room = config.BODY_CAPACITY_KG - self.body
            if room <= 0.01:
                if self.warn_cd == 0:
                    self.g.audio.play("buzz")
                    self.say("Truck is full. Head to a dump site!", (255, 160, 120), 2.5)
                    self.warn_cd = 2.0
                return
            moved = min(self.hopper, config.PACK_RATE_KG_S * dt, room)
            self.hopper -= moved
            self.body += moved
            if self.pack_cd == 0:
                self.g.audio.play("pack", 0.7)
                inp.rumble(0.15, 0.05, 120)
                self.pack_cd = 0.22

    def _facility(self, dt, inp):
        truck, w = self.truck, self.world
        f = w.facility_zone_at(truck.pos)
        if f is not self.in_zone:
            self.in_zone = f
            if f:
                self.say("%s: stop and hold X to tip." % f.name.title(), (255, 230, 150))
        self.tipping = False
        if not f or abs(truck.speed) > 35 or "x" not in inp.held or self.load <= 0:
            return
        if self.tip_total == 0:
            self.tip_start_load = self.load
        tip_time = config.TRANSFER_TIP_SECONDS if f.kind == "transfer" else config.LANDFILL_TIP_SECONDS
        amount = min(self.load, self.tip_start_load / tip_time * dt)
        if f.kind == "transfer":
            space = config.TRANSFER_CAPACITY_KG - w.bunker_kg
            if space < amount:
                amount = max(0.0, space)
                if self.warn_cd == 0:
                    self.say("Bunker full: wait for the haul trucks or use the landfill.", (255, 160, 120), 2.5)
                    self.g.audio.play("buzz")
                    self.warn_cd = 2.5
        if amount <= 0:
            return
        self.tipping = True
        take_h = min(self.hopper, amount)
        self.hopper -= take_h
        self.body -= amount - take_h
        self.body = max(0.0, self.body)
        if f.kind == "transfer":
            w.bunker_kg += amount
        self.money += amount * config.PAY_PER_KG_TIPPED
        self.stats["kg_tipped"] += amount
        self.tip_total += amount
        if int(self.t * 6) % 3 == 0:
            inp.rumble(0.25, 0.1, 100)
        if self.load <= 0.05:
            self.hopper = self.body = 0.0
            self.stats["dumps"] += 1
            self.tip_total = 0.0
            self.g.audio.play("cash")
            self.say("Load tipped at %s." % f.name.title(), (150, 255, 170))

    def _bins(self, dt):
        for b in self.world.bins:
            if b.state == "returning":
                b.t += dt / 0.45
                k = min(1.0, b.t)
                b.pos = b.start.lerp(b.home, k * k * (3 - 2 * k))
                if k >= 1.0:
                    b.state = "full" if getattr(b, "kg_pending", False) else "empty"

    # -- 3D sync -------------------------------------------------------------
    def _sync(self, dt):
        truck = self.truck
        held = self.held
        hopper_world = truck.to_world(HOPPER_LOCAL)
        k = 0.0
        if held:
            k = max(0.0, min(1.0, 1 - truck.to_world(self.arm).distance_to(hopper_world) / 80))
        target_z = 9.0 + (22.0 + 16.0 * k if held else 0.0)
        self.tip_z += (target_z - self.tip_z) * min(1.0, 10 * dt)

        self.tview.sync(truck, self.arm, self.tip_z, self.hopper / config.HOPPER_CAPACITY_KG,
                        held is not None, self.t, held is not None, dt)
        self.wview.sync(self.colour, self.cam.pos, 1.0 + 0.15 * math.sin(self.t * 5))
        if held:
            self.wview.place_held(held, truck.to_world(self.arm), ROAD_Z + self.tip_z - 9,
                                  -105 * k, -math.degrees(truck.h) - 90)
        self.wview.set_bunker(self.world.bunker_kg / config.TRANSFER_CAPACITY_KG)
        self.g.set_sun_focus(truck.pos.x, -truck.pos.y)

    # -- HUD -----------------------------------------------------------------
    def draw_hud(self, surf):
        self._draw_markers(surf)
        self._draw_panels(surf)

    def _draw_markers(self, surf):
        for f in self.world.facilities:
            dist = (f.centre - self.truck.pos).length()
            if dist < 230:
                continue
            x, y, on = self.cam.project(self.g.render, (f.centre.x, -f.centre.y, 70), W, H)
            col = FAC_COL[f.kind]
            r = 17
            pygame.draw.circle(surf, (0, 0, 0, 150), (x + 2, y + 2), r + 2)
            pygame.draw.circle(surf, (*col, 255), (x, y), r)
            pygame.draw.circle(surf, (255, 255, 255, 255), (x, y), r, 2)
            ui.text(surf, f.kind[0].upper(), 20, (255, 255, 255), (x, y), "center", bold=True)
            ui.text(surf, "%d m" % (dist * 0.1), 15, (255, 255, 255), (x, y + r + 10), "center")

    def _hint(self):
        f = self.in_zone
        if f and self.load > 0:
            return "Hold X to tip the load" if abs(self.truck.speed) <= 35 else "Stop the truck to tip"
        if self.held:
            return "Swing the bin over the hopper ring at the back  |  A = put back"
        tip_world = self.truck.to_world(self.arm)
        for b in self.world.bins:
            if b.state == "full" and b.colour == self.colour and b.pos.distance_to(tip_world) < 30:
                return "A = grab bin"
        if self.hopper > 0:
            return "Hold RB to pack the hopper"
        return ""

    def _draw_panels(self, surf):
        s = self.stats
        ui.panel(surf, Rect(14, 14, 250, 118))
        ui.text(surf, JOB_TITLES[self.colour], 18, BIN_COL[self.colour], (28, 22), bold=True)
        ui.text(surf, _dollars(self.money), 34, (140, 255, 160) if self.money >= 0 else (255, 120, 100), (28, 46), bold=True)
        m, sec = divmod(max(0, int(self.time_left)), 60)
        ui.text(surf, "%d:%02d" % (m, sec), 24, (255, 255, 255), (250, 52), "topright")
        left = self.world.remaining(self.colour)
        ui.text(surf, "%d bins left   |   %d emptied" % (left, s["bins"]), 16, (210, 220, 230), (28, 98))

        ui.panel(surf, Rect(14, 600, 330, 106))
        ui.bar(surf, Rect(28, 612, 300, 26), self.body / config.BODY_CAPACITY_KG,
               (80, 200, 120) if self.body < config.BODY_CAPACITY_KG * 0.9 else (230, 100, 70),
               "Truck %d / %d kg" % (self.body, config.BODY_CAPACITY_KG))
        ui.bar(surf, Rect(28, 646, 300, 20), self.hopper / config.HOPPER_CAPACITY_KG, (200, 170, 90),
               "Hopper %d kg" % self.hopper)
        ui.text(surf, "%d km/h" % int(abs(self.truck.speed) * 0.25), 16, (200, 210, 220), (28, 674))

        mm = (W - World.MM_W - 14, 14)
        self.world.draw_minimap(surf, mm, self.truck.pos, self.truck.h, self.colour)

        hint = self._hint()
        if hint:
            r = ui.text(surf, hint, 24, (255, 255, 255), (W / 2, 664), "center", bold=True)
            pygame.draw.line(surf, (255, 255, 255), (r.left, r.bottom + 4), (r.right, r.bottom + 4), 1)
        if self.tipping:
            frac = 1 - self.load / max(1.0, self.tip_start_load)
            ui.bar(surf, Rect(W / 2 - 160, 600, 320, 26), frac, (250, 190, 60), "Tipping...")

        y = 150
        for msg, col, ttl in self.toasts:
            ui.text(surf, msg, 22, col, (W / 2, y), "center")
            y += 30

        a = self.g.audio
        if a.np_timer > 0 and a.now_playing:
            ui.text(surf, "Now playing: " + a.now_playing, 16, (220, 230, 240), (W - 16, H - 28), "topright")
        if self.g.inp.gyro.ok and "lb" in self.g.inp.held:
            ui.text(surf, "GYRO AIM", 16, (120, 255, 200), (W - 16, 200), "topright", bold=True)
