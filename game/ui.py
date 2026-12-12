"""Small drawing helpers shared by every screen."""
import pygame

_fonts = {}


def font(size, bold=False):
    key = (size, bold)
    if key not in _fonts:
        _fonts[key] = pygame.font.SysFont("segoeui,arial,helvetica", size, bold=bold)
    return _fonts[key]


def text(surf, s, size, color=(255, 255, 255), pos=(0, 0), anchor="topleft", bold=False, shadow=True):
    f = font(size, bold)
    img = f.render(str(s), True, color)
    r = img.get_rect(**{anchor: pos})
    if shadow:
        sh = f.render(str(s), True, (0, 0, 0))
        sh.set_alpha(160)
        surf.blit(sh, r.move(2, 2))
    surf.blit(img, r)
    return r


def panel(surf, rect, color=(14, 20, 28), alpha=190, radius=10):
    rect = pygame.Rect(rect)
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(s, (*color, alpha), s.get_rect(), border_radius=radius)
    surf.blit(s, rect.topleft)


def bar(surf, rect, frac, color, label=None, bg=(30, 36, 44)):
    rect = pygame.Rect(rect)
    frac = max(0.0, min(1.0, frac))
    pygame.draw.rect(surf, bg, rect, border_radius=6)
    if frac > 0:
        pygame.draw.rect(surf, color, (rect.x, rect.y, max(6, int(rect.w * frac)), rect.h), border_radius=6)
    pygame.draw.rect(surf, (200, 210, 220), rect, 2, border_radius=6)
    if label:
        text(surf, label, max(12, rect.h - 6), (255, 255, 255), rect.center, "center", shadow=True)


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)
