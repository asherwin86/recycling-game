"""3D views of the simulation: town, bins, truck and camera.

The simulation keeps working in flat 2D "sim" coordinates (x east, y south).
Here sim (x, y) becomes Panda3D (x, -y), so sim-north is +Y and a clockwise
turn in sim heading is a clockwise turn in 3D too.
"""
import math
import random

from panda3d.core import (Point3, Vec3, TextNode, TransparencyAttrib, NodePath)
from pygame import Vector2

from . import config
from .meshes import Mesh, rgb, beam_model, place_beam
from .world import (WORLD_W, WORLD_H, H_ROADS, V_ROADS, ROAD_W, WALK, BIN_COL, GRASS, LAWN,
                    SIDEWALK, ASPHALT, LINE)

ROAD_Z, PAINT_Z, LAWN_Z, CURB_Z = 0.4, 0.6, 1.2, 1.6
BIN_SCALE = 1.4


def R(rect):
    """pygame Rect (sim) -> (x0, y0, x1, y1) in 3D."""
    return rect.left, -rect.bottom, rect.right, -rect.top


def label(parent, text, pos, scale, color=(1, 1, 1, 1), heading=0.0, billboard=False):
    tn = TextNode("label")
    tn.setText(text)
    tn.setAlign(TextNode.ACenter)
    tn.setTextColor(*color)
    tn.setShadow(0.06, 0.06)
    tn.setShadowColor(0, 0, 0, 1)
    np = parent.attachNewNode(tn)
    np.setPos(*pos)
    np.setScale(scale)
    np.setH(heading)
    if billboard:
        np.setBillboardPointEye()
    np.setLightOff()
    return np


def _spans(roads, length):
    """Stretches of a road that are not intersections."""
    out, start = [], 0
    for c in roads:
        if c - ROAD_W // 2 > start:
            out.append((start, c - ROAD_W // 2))
        start = c + ROAD_W // 2
    if length > start:
        out.append((start, length))
    return out


class WorldView:
    def __init__(self, world, parent):
        self.world = world
        self.root = parent.attachNewNode("world3d")
        self.rng = random.Random(7)
        self.gauge = None
        self.bin_models = {}
        self.bins = []                  # (Bin, NodePath, beam NodePath, drawn_state)
        self._ground()
        for rect, col in world.blocks:
            self._block(rect, col)
        self._bins()

    # -- ground, roads ---------------------------------------------------------
    def _ground(self):
        m = Mesh()
        m.flat(-3000, -(WORLD_H + 3000), WORLD_W + 3000, 3000, 0.0, rgb(GRASS, 0.9))
        for r in self.world.road_rects:
            m.flat(*R(r), ROAD_Z, rgb(ASPHALT))
        paint, white = rgb(LINE), rgb((220, 220, 215))
        for yc in H_ROADS:
            for x in range(0, WORLD_W, 100):
                if all(abs(x + 25 - vx) > 100 for vx in V_ROADS):
                    m.flat(x, -yc - 3, x + 50, -yc + 3, PAINT_Z, paint)
            for a, b in _spans(V_ROADS, WORLD_W):
                for off in (-ROAD_W / 2 + 7, ROAD_W / 2 - 7):
                    m.flat(a, -yc - off - 1.3, b, -yc - off + 1.3, PAINT_Z, white)
        for xc in V_ROADS:
            for y in range(0, WORLD_H, 100):
                if all(abs(y + 25 - hy) > 100 for hy in H_ROADS):
                    m.flat(xc - 3, -(y + 50), xc + 3, -y, PAINT_Z, paint)
            for a, b in _spans(H_ROADS, WORLD_H):
                for off in (-ROAD_W / 2 + 7, ROAD_W / 2 - 7):
                    m.flat(xc + off - 1.3, -b, xc + off + 1.3, -a, PAINT_Z, white)
        m.build("ground").reparentTo(self.root)

    # -- blocks (lawn + houses + trees, or a facility) ---------------------------
    def _block(self, rect, col):
        world, rng = self.world, self.rng
        m = Mesh()
        fac = next((f for f in world.facilities if f.block == rect), None)
        x0, y0, x1, y1 = R(rect)
        if fac:
            m.box(x0, y0, 0, x1, y1, LAWN_Z, rgb(col))
            self._facility(m, fac)
        else:
            inner = rect.inflate(-2 * WALK, -2 * WALK)
            m.box(*R(inner)[:2], 0, *R(inner)[2:], LAWN_Z, rgb(LAWN))
            side = rgb(SIDEWALK)
            for s in (pygame_rect(rect.left, rect.top, rect.w, WALK), pygame_rect(rect.left, rect.bottom - WALK, rect.w, WALK),
                      pygame_rect(rect.left, rect.top + WALK, WALK, rect.h - 2 * WALK),
                      pygame_rect(rect.right - WALK, rect.top + WALK, WALK, rect.h - 2 * WALK)):
                a, b, c, d = R(s)
                m.box(a, b, 0, c, d, CURB_Z, side)
            houses = [h for h in world.houses if rect.contains(h.rect)]
            for h in houses:
                self._house(m, h)
            keep = [h.rect.inflate(46, 46) for h in houses]
            for _ in range(10):
                for _try in range(8):
                    x = rng.uniform(inner.left + 24, inner.right - 24)
                    y = rng.uniform(inner.top + 24, inner.bottom - 24)
                    if not any(k.collidepoint(x, y) for k in keep):
                        self._tree(m, x, -y)
                        break
        m.build("block").reparentTo(self.root)
        if fac:
            self._facility_nodes(fac)

    def _house(self, m, h):
        r = h.rect
        heading = {"N": 0, "S": 180, "E": -90, "W": 90}[h.facing]
        w, d = 112, 84
        m.push(r.centerx, -r.centery, LAWN_Z, heading)
        wall, roof = rgb(h.wall), rgb(h.roof)
        m.box(-w / 2, -d / 2, 0, w / 2, d / 2, 34, wall)
        m.roof(-w / 2, -d / 2, w / 2, d / 2, 34, 22, roof, wall, overhang=5)
        m.box(w / 4 - 5, -6, 40, w / 4 + 5, 4, 62, rgb(h.roof, 0.7))            # chimney
        m.box(-9, d / 2, 0, 9, d / 2 + 1.2, 25, rgb((92, 60, 40)))               # door
        m.box(-12, d / 2 - 0.2, 25, 12, d / 2 + 4, 26.5, rgb(h.roof, 0.9))       # little porch lintel
        glass = rgb((96, 138, 176))
        for wx in (-34, 34):
            m.box(wx - 10, d / 2, 12, wx + 10, d / 2 + 1, 27, glass)
            m.box(wx - 11, d / 2, 11, wx + 11, d / 2 + 0.6, 12, rgb((240, 240, 235)))
        for wy in (-18, 18):
            for sx in (-1, 1):
                m.box(sx * w / 2 - (0 if sx < 0 else 1), wy - 8, 12, sx * w / 2 + (1 if sx < 0 else 0), wy + 8, 26, glass)
        m.pop()

    def _tree(self, m, x, y):
        rng = self.rng
        s = rng.uniform(0.8, 1.25)
        g = rng.choice([(54, 128, 60), (70, 146, 64), (46, 110, 70), (88, 150, 60)])
        m.cylinder(x, y, LAWN_Z, 2.6 * s, 16 * s, rgb((96, 66, 42)), seg=8, r_top=2.0 * s)
        m.sphere(x, y, LAWN_Z + 24 * s, 14 * s, rgb(g), seg=9, rings=6, squash=0.9)
        m.sphere(x + 5 * s, y - 3 * s, LAWN_Z + 32 * s, 9 * s, rgb(g, 1.12), seg=8, rings=5, squash=0.9)

    # -- facilities --------------------------------------------------------------
    def _facility(self, m, f):
        b = f.block
        if f.kind == "depot":
            g, office = f.buildings
            a, bb, c, d = R(g)
            m.box(a, bb, LAWN_Z, c, d, LAWN_Z + 46, rgb((200, 204, 212)))
            m.box(a - 3, bb - 3, LAWN_Z + 46, c + 3, d + 3, LAWN_Z + 49, rgb((90, 96, 108)))
            for i in range(3):
                dx = a + 30 + i * 90
                m.box(dx, bb - 1.2, LAWN_Z, dx + 70, bb, LAWN_Z + 38, rgb((235, 190, 50)))
                for k in range(1, 6):
                    m.box(dx, bb - 1.6, LAWN_Z + k * 6.2, dx + 70, bb - 1.2, LAWN_Z + k * 6.2 + 0.8, rgb((200, 150, 30)))
            a2, b2, c2, d2 = R(office)
            m.box(a2, b2, LAWN_Z, c2, d2, LAWN_Z + 34, rgb((150, 170, 190)))
            m.box(a2 - 2, b2 - 2, LAWN_Z + 34, c2 + 2, d2 + 2, LAWN_Z + 37, rgb((80, 88, 100)))
            for wx in range(int(a2) + 14, int(c2) - 20, 34):
                m.box(wx, b2 - 0.8, LAWN_Z + 14, wx + 20, b2, LAWN_Z + 26, rgb((96, 138, 176)))
            m.box((a + c) / 2 - 62, bb - 3, LAWN_Z + 49, (a + c) / 2 + 62, bb - 1, LAWN_Z + 63, rgb((26, 60, 110)))
        elif f.kind == "transfer":
            hall = f.buildings[0]
            a, bb, c, d = R(hall)
            m.box(a, bb, LAWN_Z, c, d, LAWN_Z + 56, rgb((176, 182, 192)))
            m.roof(a, bb, c, d, LAWN_Z + 56, 24, rgb((108, 116, 130)), rgb((176, 182, 192)), overhang=8)
            cx = (a + c) / 2
            m.box(cx - 170, bb - 1.2, LAWN_Z, cx + 170, bb, LAWN_Z + 42, rgb((30, 34, 40)))
            for px in (-170, -57, 57, 170):
                m.box(cx + px - 5, bb - 6, LAWN_Z, cx + px + 5, bb, LAWN_Z + 46, rgb((120, 124, 132)))
            m.box(cx - 90, bb - 3, LAWN_Z + 62, cx + 90, bb - 1, LAWN_Z + 78, rgb((200, 110, 30)))
            m.box(c - 46, bb - 3, LAWN_Z, c - 34, bb - 1, LAWN_Z + 50, rgb((40, 44, 52)))   # gauge frame
            self._zone(m, f, rgb((108, 112, 124)))
        else:
            for dx, dy, r, k in ((90, 70, 60, 1.0), (260, 50, 80, 1.1), (420, 470, 70, 1.0), (120, 440, 55, 0.9),
                                 (560, 300, 50, 1.05)):
                m.sphere(b.left + dx, -(b.top + dy), LAWN_Z, r, rgb((104, 82, 58), k), seg=14, rings=6, squash=0.34)
            self._zone(m, f, rgb((88, 68, 48)))
            dz = f.buildings[0]
            a, bb, c, d = R(dz)
            yel, dark = rgb((232, 190, 40)), rgb((40, 42, 48))
            m.box(a, bb, LAWN_Z, c, bb + 12, LAWN_Z + 12, dark)
            m.box(a, d - 12, LAWN_Z, c, d, LAWN_Z + 12, dark)
            m.box(a + 6, bb + 8, LAWN_Z + 6, c - 6, d - 8, LAWN_Z + 18, yel)
            m.box(a + 26, bb + 12, LAWN_Z + 18, a + 52, d - 12, LAWN_Z + 36, rgb((210, 168, 30)))
            m.box(a + 28, bb + 14, LAWN_Z + 24, a + 50, d - 14, LAWN_Z + 34, rgb((96, 138, 176)))
            m.box(a - 6, bb + 2, LAWN_Z + 4, a + 2, d - 2, LAWN_Z + 20, rgb((90, 92, 100)))
            # entrance sign
            sx, sy = b.centerx, -(b.bottom - 26)
            m.box(sx - 56, sy - 1, LAWN_Z, sx - 52, sy + 1, LAWN_Z + 36, rgb((90, 80, 70)))
            m.box(sx + 52, sy - 1, LAWN_Z, sx + 56, sy + 1, LAWN_Z + 36, rgb((90, 80, 70)))
            m.box(sx - 60, sy - 1.6, LAWN_Z + 22, sx + 60, sy + 1, LAWN_Z + 40, rgb((60, 90, 60)))

    def _zone(self, m, f, col):
        z = f.zone
        a, b, c, d = R(z)
        m.flat(a, b, c, d, LAWN_Z + 0.1, col)
        yel = rgb((240, 200, 40))
        t = 3
        for (x0, y0, x1, y1) in ((a, b, c, b + t), (a, d - t, c, d), (a, b, a + t, d), (c - t, b, c, d)):
            m.flat(x0, y0, x1, y1, LAWN_Z + 0.2, yel)

    def _facility_nodes(self, f):
        b = f.block
        if f.kind == "depot":
            g = f.buildings[0]
            a, bb, c, d = R(g)
            label(self.root, "DEPOT", ((a + c) / 2, bb - 3.6, LAWN_Z + 52), 10)
        elif f.kind == "transfer":
            a, bb, c, d = R(f.buildings[0])
            label(self.root, "TRANSFER STATION", ((a + c) / 2, bb - 3.6, LAWN_Z + 66.5), 9.5)
            m = Mesh()
            m.box(-2.5, -1.0, 0, 2.5, 1.0, 1.0, rgb((90, 190, 240)), bottom=True)
            self.gauge = m.build("gauge")
            self.gauge.reparentTo(self.root)
            self.gauge.setPos(c - 40, bb - 3.8, LAWN_Z)
            self.gauge.setLightOff()
        else:
            label(self.root, "LANDFILL", (b.centerx, -(b.bottom - 26) - 1.8, LAWN_Z + 27), 11)

    # -- bins --------------------------------------------------------------------
    def _bin_model(self, colour):
        m = Mesh()
        m.box(-3.5, -4.0, 0, 3.5, 4.0, 9.5, rgb((44, 52, 58)))
        m.box(-4.0, -4.6, 9.5, 4.0, 4.6, 11.2, rgb(BIN_COL[colour]))
        m.box(-3, -5.4, 2, 3, -4.0, 4, rgb((30, 34, 38)))
        return m.build("bin")

    def _bins(self):
        beam = Mesh()
        beam.cylinder(0, 0, 0, 3.2, 90, (1.0, 1.0, 0.85, 0.22), seg=10, r_top=2.4)
        beam_model = beam.build("beam")
        for colour in BIN_COL:
            self.bin_models[colour] = self._bin_model(colour)
        for b in self.world.bins:
            np = self.bin_models[b.colour].copyTo(self.root)
            np.setScale(BIN_SCALE)
            np.setPos(b.pos.x, -b.pos.y, CURB_Z)
            bm = beam_model.copyTo(np)
            bm.setScale(1 / BIN_SCALE)
            bm.setLightOff()
            bm.setTransparency(TransparencyAttrib.MAlpha)
            bm.setDepthWrite(False)
            bm.setShaderOff()
            bm.hide()
            self.bins.append([b, np, bm, "full"])

    def sync(self, target, cam_pos, pulse):
        """Move bins that are in motion; refresh appearance; show the target beams."""
        for item in self.bins:
            b, np, beam, drawn = item
            if b.state == "returning":
                k = min(1.0, b.t)
                np.setPos(b.pos.x, -b.pos.y, CURB_Z + 24 * math.sin(math.pi * k))
                np.setP(0)
            elif b.state != "held" and (drawn != b.state or drawn in ("returning", "held")):
                np.setPos(b.home.x, -b.home.y, CURB_Z)
                np.setHpr(0, 0, 0)
                np.setColorScale(1, 1, 1, 1) if b.state == "full" else np.setColorScale(0.5, 0.5, 0.55, 1)
            item[3] = b.state
            show = (b.state == "full" and b.colour == target and
                    abs(b.home.x - cam_pos.x) < 420 and abs(b.home.y - cam_pos.y) < 420)
            if show:
                beam.show()
                beam.setSx((1 / BIN_SCALE) * pulse)
                beam.setSy((1 / BIN_SCALE) * pulse)
            else:
                beam.hide()

    def place_held(self, b, pos2, z, tilt_deg, heading_deg):
        for item in self.bins:
            if item[0] is b:
                item[1].setPos(pos2.x, -pos2.y, z)
                item[1].setHpr(heading_deg, tilt_deg, 0)
                return

    def set_bunker(self, frac):
        if self.gauge is not None:
            self.gauge.setSz(max(0.01, frac * 50))
            self.gauge.setColor(*( (0.9, 0.35, 0.25, 1) if frac > 0.85 else (0.35, 0.75, 0.95, 1)))

    def destroy(self):
        self.root.removeNode()


def pygame_rect(x, y, w, h):
    import pygame
    return pygame.Rect(int(x), int(y), int(w), int(h))


# ======================================================================================
class TruckView:
    """The truck: body, wheels, beacon, jointed arm and hopper pile (+Y is forward)."""
    P_PIVOT = Vec3(0, 0, 51)
    HOPPER = (0.0, -38.0, 45.0)        # (x right, y forward, z) of the hopper opening

    def __init__(self, parent):
        self.root = parent.attachNewNode("truck")
        self.body = self.root.attachNewNode("body")
        m = Mesh()
        dark, white = rgb((40, 42, 48)), rgb((238, 240, 242))
        green, glass = rgb((46, 150, 92)), rgb((110, 165, 205))
        m.box(-19, -54, 5, 19, 54, 12, dark, bottom=True)                       # chassis
        m.box(-23, -56, 12, 23, 22, 44, green)                                  # packer body
        m.box(-23.5, -52, 28, 23.5, 18, 33, white)                              # side stripe
        m.flat(-17, -52, 17, -24, 44.2, rgb((22, 26, 30)))                      # hopper opening
        lip = rgb((30, 110, 70))
        m.box(-19, -54, 44, 19, -52, 47, lip)
        m.box(-19, -26, 44, 19, -24, 47, lip)
        m.box(-19, -52, 44, -17, -26, 47, lip)
        m.box(17, -52, 44, 19, -26, 47, lip)
        m.box(-22, 24, 12, 22, 56, 40, white)                                   # cab
        m.box(-20, 26, 40, 20, 54, 43, rgb((220, 224, 228)))
        m.box(-19, 55.6, 26, 19, 56.4, 38, glass)                               # windscreen
        m.box(-22.4, 34, 27, -22, 52, 37, glass)
        m.box(22, 34, 27, 22.4, 52, 37, glass)
        m.box(-22, 54, 9, 22, 58.5, 16, dark)                                   # bumper
        for x in (-16, 10):
            m.box(x, 56.4, 18, x + 6, 58.6, 22, rgb((255, 240, 170)))
        for x in (-20, 14):
            m.box(x, -57, 15, x + 6, -56, 20, rgb((220, 40, 40)))
        m.box(-3, -30, 44, 3, 30, 47, dark)                                     # arm rail
        m.cylinder(0, 0, 47, 7, 5, dark, seg=12)
        m.box(-27, 40, 30, -24, 44, 38, dark)                                   # mirrors
        m.box(24, 40, 30, 27, 44, 38, dark)
        mesh = m.build("truck_body")
        mesh.reparentTo(self.body)

        # wheels: steering hubs at the front, fixed at the back
        wm = Mesh()
        wm.cylinder(0, 0, -4, 9.5, 8, rgb((26, 26, 30)), seg=14, bottom=True)
        wm.cylinder(0, 0, -4.2, 5.5, 8.4, rgb((150, 152, 160)), seg=10)
        wheel = wm.build("wheel")
        self.hubs = []
        for x in (-22, 22):
            for y in (36, -34, -20):                      # front steer axle + dual rear axle
                hub = self.body.attachNewNode("hub")
                hub.setPos(x, y, 9.5)
                w = wheel.copyTo(hub)
                w.setR(90)
                self.hubs.append((hub, y > 0))
        self.wheel_angle = 0.0

        # beacon
        bm = Mesh()
        bm.cylinder(0, 0, 0, 3.4, 4, rgb((255, 170, 30)), seg=8)
        self.beacon = bm.build("beacon")
        self.beacon.reparentTo(self.body)
        self.beacon.setPos(0, 38, 43)
        self.beacon.setLightOff()

        # hopper pile + target ring
        pm = Mesh()
        pm.box(-16, -1, 0, 16, 1, 1, rgb((150, 120, 70)))
        self.pile = pm.build("pile")
        self.pile.reparentTo(self.body)
        self.pile.setPos(0, -38, 44.3)
        self.pile.setSy(13)
        self.pile.setSz(0.01)
        rm = Mesh()
        rm.ring(0, 0, 0, 27, 31, (1, 1, 1, 0.9))
        self.ring = rm.build("ring")
        self.ring.reparentTo(self.body)
        self.ring.setPos(0, -38, 48)
        self.ring.setLightOff()
        self.ring.setTransparency(TransparencyAttrib.MAlpha)

        # arm
        orange = rgb((240, 140, 30))
        self.upper = beam_model(orange)
        self.lower = beam_model(rgb((220, 120, 24)))
        self.upper.reparentTo(self.body)
        self.lower.reparentTo(self.body)
        cm = Mesh()
        cm.cylinder(0, 0, -2, 7, 3, rgb((50, 52, 58)), seg=10)
        cm.cylinder(0, 0, 1, 5, 3, rgb((250, 150, 30)), seg=10)
        self.claw = cm.build("claw")
        self.claw.reparentTo(self.body)
        jm = Mesh()
        jm.sphere(0, 0, 0, 4.2, rgb((60, 62, 68)), seg=8, rings=5)
        self.joint = jm.build("joint")
        self.joint.reparentTo(self.body)
        self.pitch = 0.0
        self.roll = 0.0
        self._last_speed = 0.0

    def sync(self, truck, arm, tip_z, hopper_frac, held, t, pulse, dt):
        self.root.setPos(truck.pos.x, -truck.pos.y, ROAD_Z)
        self.root.setH(-math.degrees(truck.h) - 90)
        accel = (truck.speed - self._last_speed) / max(dt, 1e-3)
        self._last_speed = truck.speed
        k = min(1.0, 6 * dt)
        self.pitch += (max(-3.0, min(3.0, accel * 0.012)) - self.pitch) * k
        self.roll += (-getattr(truck, "steer", 0.0) * min(1.0, abs(truck.speed) / 150) * 3.0 - self.roll) * k
        self.body.setHpr(0, self.pitch, self.roll)

        self.wheel_angle -= math.degrees(truck.speed * dt / 9.5)
        steer = -getattr(truck, "steer", 0.0) * 28
        for hub, front in self.hubs:
            hub.setHpr(steer if front else 0, self.wheel_angle, 0)
        self.beacon.setColorScale(*((1, 1, 1, 1) if int(t * 4) % 2 == 0 else (0.35, 0.25, 0.1, 1)))

        self.pile.setSz(max(0.01, hopper_frac * 10))
        s = 1.0 + (0.06 * math.sin(t * 9) if pulse else 0.0)
        self.ring.setScale(s)
        self.ring.setAlphaScale(1.0 if pulse else 0.35)

        P = self.P_PIVOT
        T = Vec3(arm.y, arm.x, tip_z)
        mid = (P + T) * 0.5
        E = Vec3(mid.x, mid.y, mid.z + 14 + 0.1 * (T - P).length())
        place_beam(self.upper, P, E, 5.0)
        place_beam(self.lower, E, T, 4.0)
        self.joint.setPos(E)
        self.claw.setPos(T)
        self.claw.setColorScale(*((1, 1, 1, 1) if held else (1, 1, 1, 1)))
        self.claw.setH(0)

    def tip_world(self, arm, tip_z):
        """Local tip (sim arm vector) as a 3D point in truck space."""
        return Vec3(arm.y, arm.x, tip_z)

    def destroy(self):
        self.root.removeNode()


# ======================================================================================
class CameraRig:
    """Chase camera. heading/f/r are in sim space so the stick maps to 'up the screen'."""
    MODES = ((175.0, 95.0, 55.0), (70.0, 330.0, 60.0))      # back, up, look-ahead

    def __init__(self, camera, lens):
        self.cam = camera
        self.lens = lens
        lens.setFov(62)
        lens.setNearFar(3.0, 6000.0)
        self.mode = 0
        self.pos = Vector2()
        self.heading = 0.0
        self.dist, self.height, self.look = self.MODES[0]
        self._refresh()

    def _refresh(self):
        self.f = Vector2(math.cos(self.heading), math.sin(self.heading))
        self.r = Vector2(-self.f.y, self.f.x)

    def toggle(self):
        self.mode = (self.mode + 1) % len(self.MODES)
        return ("chase", "high")[self.mode]

    def snap(self, pos, heading):
        self.pos.update(pos)
        self.heading = heading
        self.dist, self.height, self.look = self.MODES[self.mode]
        self._apply()

    def follow(self, pos, heading, dt):
        self.pos.update(pos)
        diff = (heading - self.heading + math.pi) % math.tau - math.pi
        self.heading += diff * min(1.0, 4.5 * dt)
        k = min(1.0, 4 * dt)
        d, h, l = self.MODES[self.mode]
        self.dist += (d - self.dist) * k
        self.height += (h - self.height) * k
        self.look += (l - self.look) * k
        self._apply()

    def _apply(self):
        self._refresh()
        c = self.pos - self.f * self.dist
        t = self.pos + self.f * self.look
        self.cam.setPos(c.x, -c.y, self.height)
        self.cam.lookAt(Point3(t.x, -t.y, 6))

    def world_dir(self, sx, sy):
        """Screen-space stick direction -> sim-space world direction."""
        return self.r * sx - self.f * sy

    def project(self, render, p3, W, H):
        """3D point -> (x, y, on_screen). Off-screen points are clamped to the screen edge."""
        from panda3d.core import Point2
        pc = self.cam.getRelativePoint(render, Point3(*p3))
        pt = Point2()
        if pc.y > 0 and self.lens.project(pc, pt):
            return (pt.x + 1) / 2 * W, (1 - pt.y) / 2 * H, True
        dx, dy = pc.x, pc.z
        if pc.y < 0:
            dx, dy = -dx, -dy
        n = math.hypot(dx, dy) or 1.0
        dx, dy = dx / n, dy / n
        return W / 2 + dx * (W / 2 - 40), H / 2 - dy * (H / 2 - 60), False
