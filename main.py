"""Bin Day: a 3D recycling truck game. Run with:  python main.py"""
import os
import sys

import pygame
from panda3d.core import (loadPrcFileData, AmbientLight, DirectionalLight, Vec4, Fog, Point3, Texture,
                          CardMaker, TransparencyAttrib, AntialiasAttrib)

from game import config

OFFSCREEN = os.environ.get("BINDAY_OFFSCREEN") == "1"       # used by the headless tests
MSAA = 0 if OFFSCREEN else config.MSAA_SAMPLES                # MSAA draws stray lines on offscreen buffers

loadPrcFileData("", "\n".join([
    "window-title Bin Day",
    "win-size %d %d" % (config.W, config.H),
    "audio-library-name null",            # sound goes through pygame.mixer, not Panda's OpenAL
    "sync-video 1",
    "notify-level-display error",
    "notify-level-glgsg error",
    "framebuffer-multisample %d" % (1 if MSAA else 0),
    "multisamples %d" % MSAA,
    "window-type offscreen" if OFFSCREEN else "",
]))

from direct.showbase.ShowBase import ShowBase

from game.audio import Audio
from game.inputs import Input
from game.screens import MenuState

W, H = config.W, config.H


class App(ShowBase):
    def __init__(self):
        super().__init__()
        self.disableMouse()
        pygame.font.init()
        self.running = True
        self.stack = []

        # HUD: drawn with pygame onto a transparent surface, shown as a full-screen card.
        self.hud = pygame.Surface((W, H), pygame.SRCALPHA)
        self.hud_tex = Texture("hud")
        self.hud_tex.setup2dTexture(W, H, Texture.TUnsignedByte, Texture.FRgba8)
        self.hud_tex.setMinfilter(Texture.FTLinear)
        self.hud_tex.setMagfilter(Texture.FTLinear)
        cm = CardMaker("hud")
        cm.setFrame(-1, 1, -1, 1)
        self.hud_card = self.render2d.attachNewNode(cm.generate())
        self.hud_card.setTexture(self.hud_tex)
        self.hud_card.setTransparency(TransparencyAttrib.MAlpha)

        self._setup_lighting()
        self.set_environment("outdoor")
        self.inp = Input(self)
        self.audio = Audio()
        self.change(MenuState(self))
        self.taskMgr.add(self._tick, "tick")

    # -- scene look ------------------------------------------------------------
    def _setup_lighting(self):
        amb = AmbientLight("ambient")
        amb.setColor(Vec4(0.46, 0.48, 0.55, 1))
        self.render.setLight(self.render.attachNewNode(amb))
        sun = DirectionalLight("sun")
        sun.setColor(Vec4(0.95, 0.9, 0.8, 1))
        if config.SHADOWS:
            sun.setShadowCaster(True, config.SHADOW_MAP_SIZE, config.SHADOW_MAP_SIZE)
        lens = sun.getLens()
        lens.setFilmSize(520, 520)
        lens.setNearFar(50, 1400)
        self.sun_lens = lens
        self.sun_np = self.render.attachNewNode(sun)
        self.render.setLight(self.sun_np)
        self.render.setShaderAuto()
        if MSAA:
            self.render.setAntialias(AntialiasAttrib.MAuto)
        self.fog = Fog("fog")
        self.set_sun_focus(0, 0)

    def set_environment(self, kind):
        if kind == "outdoor":
            self.setBackgroundColor(0.55, 0.75, 0.95, 1)
            self.fog.setColor(0.6, 0.78, 0.93)
            self.fog.setExpDensity(0.00045)
            self.render.setFog(self.fog)
        else:
            self.setBackgroundColor(0.10, 0.11, 0.14, 1)
            self.render.clearFog()

    def set_sun_focus(self, x, y, size=520):
        """Keep the shadow-casting sun centred on the action."""
        self.sun_lens.setFilmSize(size, size)
        self.sun_np.setPos(x - 0.45 * 500, y - 0.3 * 500, 480)
        self.sun_np.lookAt(Point3(x, y, 0))

    # -- state stack -------------------------------------------------------------
    def change(self, state):
        for s in self.stack:
            s.destroy()
        self.stack = [state]

    def push(self, state):
        self.stack.append(state)

    def pop(self):
        if len(self.stack) > 1:
            self.stack.pop().destroy()

    # -- frame -------------------------------------------------------------------
    def advance(self, dt, inp=None):
        """One frame of logic + HUD. `inp` lets the tests inject fake input."""
        if inp is None:
            inp = self.inp
            inp.update()
        self.audio.update(dt)
        self.stack[-1].update(dt, inp)
        self._draw_hud()

    def _draw_hud(self):
        self.hud.fill((0, 0, 0, 0))
        start = len(self.stack) - 1
        while start > 0 and self.stack[start].overlay:
            start -= 1
        for s in self.stack[start:]:
            s.draw_hud(self.hud)
        self.hud_tex.setRamImageAs(pygame.image.tobytes(self.hud, "BGRA", True), "BGRA")

    def _tick(self, task):
        if not self.running:
            self.userExit()
            return task.done
        self.advance(min(self.clock.getDt(), 0.05))
        return task.cont


def _write_crash_log():
    import traceback
    from pathlib import Path
    try:
        (config.ROOT / "crash.log").write_text(traceback.format_exc(), encoding="utf-8")
    except OSError:
        pass


if __name__ == "__main__":
    try:
        App().run()
    except SystemExit:
        raise
    except Exception:
        _write_crash_log()          # a windowed exe has no console, so keep the error somewhere visible
        raise
    sys.exit(0)
