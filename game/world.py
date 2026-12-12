"""The town: roads, houses with kerbside bins, depot, transfer station, landfill."""
import math
import random

import pygame
from pygame import Rect, Vector2

from . import config, ui
from .ui import shade

ROAD_W = 140
WALK = 26
WORLD_W, WORLD_H = 4200, 3000
H_ROADS = [300, 1000, 1700, 2400]
V_ROADS = [300, 1100, 1900, 2700, 3500]

GRASS = (74, 140, 72)
LAWN = (92, 160, 84)
SIDEWALK = (170, 170, 164)
ASPHALT = (62, 64, 70)
LINE = (232, 214, 110)

BIN_COL = {"yellow": (242, 201, 48), "red": (205, 52, 48), "green": (56, 160, 76)}
BIN_NAME = {"yellow": "Recycling", "red": "General waste", "green": "Garden waste"}


class Bin:
    def __init__(self, colour, kg, home):
        self.colour = colour
        self.kg = kg
        self.home = Vector2(home)
        self.pos = Vector2(home)
        self.start = Vector2(home)
        self.state = "full"      # full | held | returning | empty
        self.t = 0.0


class House:
    def __init__(self, rect, facing, rng):
        self.rect = rect
        self.facing = facing
        self.wall = rng.choice([(226, 214, 190), (210, 190, 160), (200, 214, 226), (222, 200, 200), (205, 222, 205)])
        self.roof = rng.choice([(156, 70, 58), (96, 92, 110), (120, 84, 60), (70, 98, 128)])
        w, h = rect.size
        cx, cy = rect.center
        door = {"N": (cx, rect.top + 3), "S": (cx, rect.bottom - 3),
                "W": (rect.left + 3, cy), "E": (rect.right - 3, cy)}[facing]
        self.door = Rect(0, 0, 18, 8) if facing in "NS" else Rect(0, 0, 8, 18)
        self.door.center = door


class Facility:
    def __init__(self, kind, name, block, ground, zone=None, buildings=()):
        self.kind, self.name, self.block, self.ground = kind, name, block, ground
        self.zone = zone
        self.buildings = list(buildings)
        self.centre = Vector2(zone.center if zone else block.center)


class World:
    def __init__(self, seed=None):
        rng = random.Random(seed)
        self.rng = rng
        self.size = (WORLD_W, WORLD_H)
        self.road_rects = [Rect(0, y - ROAD_W // 2, WORLD_W, ROAD_W) for y in H_ROADS] + \
                          [Rect(x - ROAD_W // 2, 0, ROAD_W, WORLD_H) for x in V_ROADS]
        self.blocks = []            # (rect, colour)
        self.houses = []
        self.bins = []
        self.facilities = []
        self.obstacles = []
        self.bunker_kg = rng.uniform(200, 800)    # transfer station stockpile

        reserved = {(0, 0): "depot", (1, 1): "transfer", (3, 2): "landfill"}
        for ci in range(len(V_ROADS) - 1):
            for ri in range(len(H_ROADS) - 1):
                b = Rect(V_ROADS[ci] + ROAD_W // 2, H_ROADS[ri] + ROAD_W // 2,
                         V_ROADS[ci + 1] - V_ROADS[ci] - ROAD_W, H_ROADS[ri + 1] - H_ROADS[ri] - ROAD_W)
                kind = reserved.get((ci, ri))
                if kind:
                    self._facility(kind, b)
                else:
                    self.blocks.append((b, LAWN))
                    self._houses(b, rng)

        self.obstacles = [h.rect for h in self.houses] + [r for f in self.facilities for r in f.buildings]
        depot = self.by_kind("depot")
        self.start_pos = Vector2(depot.block.centerx, depot.block.bottom - 90)
        self.start_heading = math.pi / 2
        self.static_minimap = None

    # -- construction --------------------------------------------------------
    def by_kind(self, kind):
        return next(f for f in self.facilities if f.kind == kind)

    def _facility(self, kind, b):
        if kind == "depot":
            f = Facility("depot", "DEPOT", b, (150, 150, 156), None,
                         [Rect(b.left + 30, b.top + 30, 300, 130), Rect(b.right - 170, b.top + 30, 140, 100)])
        elif kind == "transfer":
            f = Facility("transfer", "TRANSFER STATION", b, (136, 140, 150),
                         Rect(b.left + 120, b.top + 250, 420, 230),
                         [Rect(b.left + 40, b.top + 40, 580, 150)])
        else:
            f = Facility("landfill", "LANDFILL", b, (128, 104, 76),
                         Rect(b.left + 100, b.top + 170, 460, 260),
                         [Rect(b.left + 520, b.top + 60, 70, 44)])
        self.facilities.append(f)
        self.blocks.append((b, f.ground))

    def _houses(self, b, rng):
        HW, HD = 112, 84
        cand = []
        x = b.left + 40
        while x + HW <= b.right - 40:
            cand.append(("N", Rect(x, b.top + WALK + 12, HW, HD)))
            cand.append(("S", Rect(x, b.bottom - WALK - 12 - HD, HW, HD)))
            x += HW + 38
        y = b.top + 40
        while y + HW <= b.bottom - 40:
            cand.append(("W", Rect(b.left + WALK + 12, y, HD, HW)))
            cand.append(("E", Rect(b.right - WALK - 12 - HD, y, HD, HW)))
            y += HW + 38
        placed = []
        for facing, r in cand:
            if any(r.colliderect(p.rect.inflate(14, 14)) for p in placed):
                continue
            if rng.random() < 0.08:          # the odd empty lot
                continue
            h = House(r, facing, rng)
            placed.append(h)
            self._bins_for(h, b, rng)
        self.houses.extend(placed)

    def _bins_for(self, h, b, rng):
        colours = [c for c, p in (("yellow", 0.6), ("red", 0.5), ("green", 0.3)) if rng.random() < p]
        n = len(colours)
        for i, c in enumerate(colours):
            off = (i - (n - 1) / 2) * 22
            if h.facing == "N":
                home = (h.rect.centerx + off, b.top + 13)
            elif h.facing == "S":
                home = (h.rect.centerx + off, b.bottom - 13)
            elif h.facing == "W":
                home = (b.left + 13, h.rect.centery + off)
            else:
                home = (b.right - 13, h.rect.centery + off)
            kg = {"yellow": rng.uniform(6, 18), "red": rng.uniform(10, 30), "green": rng.uniform(10, 34)}[c]
            self.bins.append(Bin(c, kg, home))

    # -- queries -------------------------------------------------------------
    def facility_zone_at(self, pos):
        for f in self.facilities:
            if f.zone and f.zone.collidepoint(pos.x, pos.y):
                return f
        return None

    def near_obstacles(self, c, rad):
        for r in self.obstacles:
            if r.left - rad < c.x < r.right + rad and r.top - rad < c.y < r.bottom + rad:
                yield r

    def remaining(self, colour):
        return sum(1 for b in self.bins if b.colour == colour and b.state == "full")

    # -- minimap -------------------------------------------------------------
    MM_W = 240
    MM_H = int(MM_W * WORLD_H / WORLD_W)

    def minimap_base(self):
        if self.static_minimap is None:
            s = pygame.Surface((self.MM_W, self.MM_H))
            s.fill((50, 100, 54))
            k = self.MM_W / WORLD_W
            sc = lambda r: Rect(r.x * k, r.y * k, max(1, r.w * k), max(1, r.h * k))
            for rect, col in self.blocks:
                pygame.draw.rect(s, shade(col, 0.8), sc(rect))
            for r in self.road_rects:
                pygame.draw.rect(s, (110, 112, 118), sc(r))
            for f in self.facilities:
                p = (int(f.centre.x * k), int(f.centre.y * k))
                pygame.draw.circle(s, {"depot": (80, 140, 255), "transfer": (255, 150, 60),
                                       "landfill": (230, 90, 90)}[f.kind], p, 6)
                ui.text(s, f.kind[0].upper(), 12, (255, 255, 255), p, "center", bold=True, shadow=False)
            self.static_minimap = s
        return self.static_minimap

    def draw_minimap(self, surf, pos, truck_pos, truck_heading, target):
        surf.blit(self.minimap_base(), pos)
        k = self.MM_W / WORLD_W
        for b in self.bins:
            if b.colour == target and b.state == "full":
                surf.set_at((int(pos[0] + b.home.x * k), int(pos[1] + b.home.y * k)), BIN_COL[b.colour])
        tx, ty = pos[0] + truck_pos.x * k, pos[1] + truck_pos.y * k
        fx, fy = math.cos(truck_heading), math.sin(truck_heading)
        pts = [(tx + fx * 7, ty + fy * 7), (tx - fx * 4 - fy * 4, ty - fy * 4 + fx * 4),
               (tx - fx * 4 + fy * 4, ty - fy * 4 - fx * 4)]
        pygame.draw.polygon(surf, (255, 255, 255), pts)
        pygame.draw.rect(surf, (230, 235, 240), (*pos, self.MM_W, self.MM_H), 2)
