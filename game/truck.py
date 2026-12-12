"""Truck driving physics and drawing. Local axes: +x forward, +y right."""
import math

from pygame import Vector2

from . import config
from .world import WORLD_W, WORLD_H

RADIUS = 25.0
HOPPER_LOCAL = Vector2(-38, 0)       # where the arm must bring a bin to tip it
HOPPER_RADIUS = 32.0


class Truck:
    def __init__(self, pos, heading):
        self.pos = Vector2(pos)
        self.h = heading
        self.speed = 0.0
        self.bumped = 0.0            # impact strength this frame, for sound/rumble
        self.steer = 0.0             # last steering input, for the wheels

    @property
    def fwd(self):
        return Vector2(math.cos(self.h), math.sin(self.h))

    @property
    def right(self):
        f = self.fwd
        return Vector2(-f.y, f.x)

    def to_world(self, local):
        return self.pos + self.fwd * local[0] + self.right * local[1]

    def update(self, dt, inp, world, load_frac):
        max_fwd = config.TRUCK_MAX_SPEED * (1 - 0.15 * load_frac)
        if inp.rt > 0:
            if self.speed < max_fwd:
                self.speed += 280 * inp.rt * dt
        if inp.lt > 0:
            if self.speed > 4:
                self.speed -= 520 * inp.lt * dt              # braking
            elif self.speed > -config.TRUCK_MAX_REVERSE:
                self.speed -= 200 * inp.lt * dt              # reversing
        if inp.rt == 0 and inp.lt == 0:
            self.speed -= self.speed * 0.9 * dt              # coast down
            if abs(self.speed) < 3:
                self.speed = 0.0
        self.speed = max(-config.TRUCK_MAX_REVERSE, min(max_fwd, self.speed))

        steer = max(-1.0, min(1.0, inp.lx + getattr(inp, "gyro_steer", 0.0)))
        self.steer = steer
        grip = max(-1.0, min(1.0, self.speed / 70.0))
        self.h += steer * 1.5 * grip * dt
        self.pos += self.fwd * self.speed * dt
        self._collide(world)

    def _collide(self, world):
        self.bumped = 0.0
        before = abs(self.speed)
        for lx in (-36, 0, 36):
            c = self.pos + self.fwd * lx
            for r in world.near_obstacles(c, RADIUS):
                cx = max(r.left, min(c.x, r.right))
                cy = max(r.top, min(c.y, r.bottom))
                d = Vector2(c.x - cx, c.y - cy)
                dist = d.length()
                if dist >= RADIUS:
                    continue
                if dist < 1e-6:                              # centre inside the box: exit nearest side
                    opts = [(c.x - r.left, (-1, 0)), (r.right - c.x, (1, 0)),
                            (c.y - r.top, (0, -1)), (r.bottom - c.y, (0, 1))]
                    gap, n = min(opts)
                    d, dist = Vector2(n), 1.0
                    push = d * (gap + RADIUS)
                else:
                    push = d / dist * (RADIUS - dist)
                self.pos += push
                c += push
                self.speed *= 0.6
        # world edge
        self.pos.x = max(RADIUS + 40, min(WORLD_W - RADIUS - 40, self.pos.x))
        self.pos.y = max(RADIUS + 40, min(WORLD_H - RADIUS - 40, self.pos.y))
        drop = before - abs(self.speed)
        if drop > 25:
            self.bumped = drop
