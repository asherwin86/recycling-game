"""Music playlist from music-preset/ plus a few synthesised sound effects."""
import array
import math
import random

import pygame

from .config import MUSIC_DIRS


def _make(rate, dur, fn, volume=1.0, channels=2):
    n = int(rate * dur)
    buf = array.array("h")
    for i in range(n):
        v = max(-1.0, min(1.0, fn(i / rate, i / n))) * volume
        s = int(v * 32767)
        for _ in range(channels):
            buf.append(s)
    return pygame.mixer.Sound(buffer=buf.tobytes())


class Audio:
    def __init__(self):
        self.ok = False
        self.sfx = {}
        self.tracks = []
        self.index = -1
        self.volume = 0.6
        self.now_playing = ""
        self.np_timer = 0.0
        self.playing = False
        self.engine = None
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(44100, -16, 2, 512)
            self.ok = True
        except pygame.error:
            return
        self.tracks = sorted({p.name: p for d in MUSIC_DIRS for p in d.glob("*.mp3")}.values())
        random.shuffle(self.tracks)
        self._build_sfx()
        self.set_volume(self.volume)

    # -- music ---------------------------------------------------------------
    def set_volume(self, v):
        self.volume = max(0.0, min(1.0, v))
        if self.ok:
            pygame.mixer.music.set_volume(self.volume)

    def play_next(self, step=1):
        if not (self.ok and self.tracks):
            return
        for _ in range(len(self.tracks)):
            self.index = (self.index + step) % len(self.tracks)
            path = self.tracks[self.index]
            try:
                pygame.mixer.music.load(str(path))
                pygame.mixer.music.play()
                self.now_playing = path.stem
                self.playing = True
                self.np_timer = 5.0
                return
            except pygame.error:
                continue          # skip files SDL_mixer can't decode

    def update(self, dt):
        self.np_timer = max(0.0, self.np_timer - dt)
        # No pygame event loop any more, so poll for the end of a track.
        if self.ok and self.tracks and self.playing and not pygame.mixer.music.get_busy():
            self.play_next()

    # -- sound effects -------------------------------------------------------
    def play(self, name, volume=1.0):
        s = self.sfx.get(name)
        if s:
            s.set_volume(volume)
            s.play()

    def set_engine(self, level):
        if self.engine is not None:
            self.engine_ch.set_volume(0.04 + 0.16 * max(0.0, min(1.0, level)))

    def start_engine(self):
        if self.engine is not None and not self.engine_ch.get_busy():
            self.engine_ch.play(self.engine, loops=-1)

    def stop_engine(self):
        if self.engine is not None:
            self.engine_ch.stop()

    def _build_sfx(self):
        rate, _, ch = pygame.mixer.get_init()
        tau = math.tau
        rnd = random.random

        def horn(t, p):
            env = min(1, t * 40) * (1 - p) ** 0.3
            sq = lambda f: 1.0 if math.sin(tau * f * t) > 0 else -1.0
            return 0.25 * env * (sq(233) + sq(293))

        def thunk(t, p):
            return math.sin(tau * (110 - 60 * p) * t) * (1 - p) ** 2 + (rnd() - 0.5) * 0.3 * (1 - p) ** 4

        def crunch(t, p):
            return (rnd() - 0.5) * 1.4 * (1 - p) ** 1.5 * (0.6 + 0.4 * math.sin(tau * 30 * t))

        def cash(t, p):
            f = 880 if p < 0.45 else 1320
            return 0.5 * math.sin(tau * f * t) * (1 - p) ** 1.5

        def buzz(t, p):
            return 0.35 * (2 * ((110 * t) % 1.0) - 1) * (1 - p)

        def pack(t, p):
            return 0.5 * math.sin(tau * (70 + 40 * math.sin(tau * 8 * t)) * t) * (1 - p) ** 0.5 + (rnd() - 0.5) * 0.15

        def blip(t, p):
            return 0.4 * math.sin(tau * 660 * t) * (1 - p) ** 2

        def good(t, p):
            return 0.4 * math.sin(tau * (660 + 440 * p) * t) * (1 - p) ** 1.5

        self.sfx = {
            "horn": _make(rate, 0.55, horn, 0.8, ch),
            "grab": _make(rate, 0.18, thunk, 0.9, ch),
            "tip": _make(rate, 0.45, crunch, 0.8, ch),
            "cash": _make(rate, 0.3, cash, 0.7, ch),
            "buzz": _make(rate, 0.3, buzz, 0.8, ch),
            "pack": _make(rate, 0.25, pack, 0.7, ch),
            "blip": _make(rate, 0.08, blip, 0.7, ch),
            "good": _make(rate, 0.14, good, 0.8, ch),
            "bump": _make(rate, 0.2, thunk, 1.0, ch),
        }
        # Idle diesel rumble: 11 whole cycles of 55 Hz in 0.2 s so it loops cleanly.
        self.engine = _make(rate, 0.2,
                            lambda t, p: 0.5 * (2 * ((55 * t) % 1.0) - 1) * 0.6
                            + 0.3 * math.sin(tau * 110 * t), 0.5, ch)
        self.engine_ch = pygame.mixer.Channel(0)
        pygame.mixer.set_reserved(1)
