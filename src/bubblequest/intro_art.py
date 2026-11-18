"""Dibujo de la animación de presentación (antes del nivel 1): cielo con un sol radiante,
un árbol al fondo, suelo de tierra y el gusano amigo del personaje.

Todo se dibuja con primitivas, como el resto del juego. El fondo fijo (cielo, árbol y
tierra) se dibuja una vez con ``intro_background``; el sol y el gusano se animan con ``t``.
"""

import math

import pygame

from . import settings as S
from .display import opaque_surface
from .ui import transparent_layer

GROUND_Y = 600                       # superficie de la tierra en la pantalla
SUN_POS = (300, 112)
SUN_R = 36
TREE_X = 112                         # tronco del árbol (al fondo, a la izquierda)

# Piedrecitas de la tierra: (x, y, radio)
_PEBBLES = ((22, 640, 4), (70, 700, 3), (128, 662, 5), (176, 740, 4), (232, 690, 3),
            (290, 650, 4), (340, 724, 5), (52, 774, 5), (204, 792, 3), (318, 784, 4),
            (110, 742, 2), (262, 760, 2), (360, 668, 2), (150, 620, 2))


def _lerp(a, b, k):
    return tuple(round(x + (y - x) * k) for x, y in zip(a, b))


def intro_background() -> pygame.Surface:
    """Cielo degradado, árbol y suelo de tierra (sin el sol, que se anima)."""
    surf = opaque_surface((S.LOGICAL_W, S.LOGICAL_H))      # opaca: ver display.opaque_surface
    for y in range(GROUND_Y):
        pygame.draw.line(surf, _lerp(S.SKY_TOP, S.SKY_BOTTOM, y / GROUND_Y),
                         (0, y), (S.LOGICAL_W, y))
    _draw_tree(surf, TREE_X, GROUND_Y)
    _draw_ground(surf)
    return surf


def _draw_tree(surf, x, ground):
    """Árbol frondoso: tronco con raíces, dos ramas y una copa de círculos."""
    trunk = [(x - 16, ground), (x - 10, ground - 70), (x - 9, ground - 150),
             (x + 9, ground - 150), (x + 10, ground - 70), (x + 16, ground)]
    pygame.draw.polygon(surf, S.TREE_TRUNK, trunk)
    for dx in (-24, 24):                                     # raíces
        pygame.draw.polygon(surf, S.TREE_TRUNK, [(x + dx * 0.3, ground - 18),
                                                 (x + dx, ground + 2), (x, ground + 2)])
    pygame.draw.line(surf, S.TREE_TRUNK, (x, ground - 120), (x - 40, ground - 170), 7)
    pygame.draw.line(surf, S.TREE_TRUNK, (x, ground - 135), (x + 36, ground - 180), 6)
    pygame.draw.line(surf, S.DIRT_DARK, (x + 4, ground - 140), (x + 6, ground - 10), 2)
    cy = ground - 205
    leaves = ((0, -30, 52), (-48, 0, 42), (48, 0, 42), (-26, 30, 40), (26, 30, 40),
              (0, 10, 46), (-62, 32, 28), (62, 32, 28))
    for dx, dy, r in leaves:                                 # sombra de la copa
        pygame.draw.circle(surf, S.TREE_LEAF_DARK, (x + dx, cy + dy + 6), r)
    for dx, dy, r in leaves:
        pygame.draw.circle(surf, S.TREE_LEAF, (x + dx, cy + dy), r - 4)
    for dx, dy, r in ((-16, -46, 18), (-56, -14, 13), (30, -18, 14)):   # brillos
        pygame.draw.circle(surf, S.TREE_LEAF_LIGHT, (x + dx, cy + dy), r)
    for dx, dy in ((-30, 10), (34, -6), (8, 38), (-4, -20)):            # manzanas
        pygame.draw.circle(surf, S.ENEMY, (x + dx, cy + dy), 5)


def _draw_ground(surf):
    pygame.draw.rect(surf, S.DIRT, (0, GROUND_Y, S.LOGICAL_W, S.LOGICAL_H - GROUND_Y))
    pygame.draw.rect(surf, S.DIRT_LIGHT, (0, GROUND_Y, S.LOGICAL_W, 8))
    for x in range(0, S.LOGICAL_W, 14):                       # borde irregular
        pygame.draw.circle(surf, S.DIRT_LIGHT, (x + 7, GROUND_Y + 6), 6)
    for i, y in enumerate(range(GROUND_Y + 40, S.LOGICAL_H, 46)):   # vetas
        off = 30 if i % 2 else 0
        for x in range(off, S.LOGICAL_W, 90):
            pygame.draw.line(surf, S.DIRT_DARK, (x, y), (x + 34, y + 3), 2)
    for x, y, r in _PEBBLES:
        pygame.draw.ellipse(surf, S.DIRT_DARK, (x - r, y - r * 0.7, 2 * r, 1.4 * r))
        pygame.draw.ellipse(surf, S.STONE, (x - r + 1, y - r * 0.7, 2 * r - 2, 1.4 * r - 2))


def draw_sun(surf, t):
    """Sol radiante: halo que late y rayos largos y cortos girando despacio."""
    cx, cy = SUN_POS
    pulse = 1 + 0.06 * math.sin(t * 3)
    glow = transparent_layer((SUN_R * 6, SUN_R * 6))
    c = SUN_R * 3
    for r, a in ((SUN_R * 2.6, 40), (SUN_R * 2.0, 60), (SUN_R * 1.5, 90)):
        pygame.draw.circle(glow, (*S.SUN, a), (c, c), r * pulse)
    surf.blit(glow, (cx - c, cy - c))
    for i in range(12):
        a = t * 0.5 + i * math.pi / 6
        long = i % 2 == 0
        r0 = SUN_R + 6
        r1 = SUN_R + (34 if long else 20) * pulse
        w = 0.11 if long else 0.08
        pts = [(cx + math.cos(a - w) * r0, cy + math.sin(a - w) * r0),
               (cx + math.cos(a) * r1, cy + math.sin(a) * r1),
               (cx + math.cos(a + w) * r0, cy + math.sin(a + w) * r0)]
        pygame.draw.polygon(surf, S.SUN, pts)
    pygame.draw.circle(surf, S.SUN, (cx, cy), SUN_R)
    pygame.draw.circle(surf, S.SUN_CORE, (cx - 6, cy - 6), SUN_R * 0.62)


def draw_hole(surf, x, ground, k=1.0):
    """Agujero en la tierra por el que sale el gusano (``k``: lo abierto, 0..1)."""
    if k <= 0:
        return
    w, h = 64 * k, 16 * k
    pygame.draw.ellipse(surf, S.DIRT_DARK, (x - w / 2, ground - h / 2 + 2, w, h))
    pygame.draw.ellipse(surf, S.BLACK, (x - w * 0.38, ground - h * 0.3 + 2, w * 0.76, h * 0.6))


WORM_TAIL = 62                       # largo de la cola tumbada en el suelo
WORM_BEND = 20                       # radio de la curva entre la cola y el cuello


def worm_points(x, ground, t, rise=1.0, height=80):
    """Centros y radios de los segmentos del gusano, de la punta de la cola a la cabeza.

    La cola va tumbada en el suelo, hacia la derecha de ``x``; en ``x`` el cuerpo se curva
    hacia arriba y el cuello sube hasta la cabeza, a ``height`` px del suelo. ``rise``
    (0..1): cuánto ha salido (de la tierra en la presentación): sube la cabeza y estira la
    cola. El cuello se cimbrea con ``t`` y la cola se ondula un poco, como reptando."""
    pts = []
    base_y = ground - 12                             # centro del cuerpo pegado al suelo
    tail = WORM_TAIL * min(1.0, max(0.0, rise)) ** 2
    n_tail = 6
    for i in range(n_tail):                          # cola: de la punta hacia la curva
        s = i / (n_tail - 1)
        r = 8 + 4 * s
        wave = math.sin(t * 4 - i * 1.1) * 1.5 * (1 - s)
        pts.append((x + WORM_BEND + tail * (1 - s), ground - r - 1 + wave, r))
    for a in (30, 60):                               # curva hacia arriba
        rad = math.radians(a)
        pts.append((x + WORM_BEND * math.cos(rad), base_y - WORM_BEND * math.sin(rad), 13))
    neck_y = base_y - WORM_BEND
    n_neck = 6
    for i in range(n_neck):                          # cuello, hasta la cabeza
        s = i / (n_neck - 1)
        y = neck_y - s * (height - (ground - neck_y)) * rise
        sway = math.sin(t * 3.2 - s * 2.4) * 8 * s
        lean = -12 * s * s                         # la cabeza se inclina hacia el personaje
        pts.append((x + sway + lean, y, 13 + 2 * s))
    return pts


def draw_worm(surf, x, ground, t, rise=1.0, blink=False, happy=False, sad=False):
    """Gusano amigo saliendo de la tierra en ``x``, mirando a la izquierda. ``sad``: triste
    (mirada baja y boca hacia abajo), p. ej. encerrado en la cárcel."""
    pts = worm_points(x, ground, t, rise)
    clip = surf.get_clip()
    surf.set_clip(pygame.Rect(0, 0, S.LOGICAL_W, ground + 3))     # lo de bajo tierra no se ve
    for cx, cy, r in pts:                                         # contorno
        pygame.draw.circle(surf, S.WORM_DARK, (cx, cy), r + 2)
    for i, (cx, cy, r) in enumerate(pts):
        pygame.draw.circle(surf, S.WORM, (cx, cy), r)
        if 0 < i < len(pts) - 1:                                  # anillos del cuerpo
            pygame.draw.arc(surf, S.WORM_DARK, (cx - r, cy - r * 0.4, 2 * r, r * 1.2),
                            math.pi * 1.1, math.pi * 1.9, 2)
    for cx, cy, r in pts[1:-1]:                                   # brillo del lomo
        pygame.draw.circle(surf, S.SUN_CORE, (cx + r * 0.4, cy - r * 0.2), 2)
    surf.set_clip(clip)

    hx, hy, hr = pts[-1]
    hr += 3
    pygame.draw.circle(surf, S.WORM_DARK, (hx, hy), hr + 2)
    pygame.draw.circle(surf, S.WORM, (hx, hy), hr)
    pygame.draw.circle(surf, S.SUN_CORE, (hx + 5, hy - 8), 4)
    # Ojos mirando a la izquierda
    for ex in (hx - 9, hx + 3):
        ey = hy - 4
        if blink:
            pygame.draw.line(surf, S.BLACK, (ex - 4, ey), (ex + 4, ey), 2)
        else:
            pygame.draw.circle(surf, S.WHITE, (ex, ey), 5)
            pygame.draw.circle(surf, S.BLACK, (ex - 2, ey + (3 if sad else 1)), 2.5)
            if sad:                                               # cejas caídas
                pygame.draw.line(surf, S.WORM_DARK, (ex - 4, ey - 9), (ex + 3, ey - 6), 2)
    # Mejillas y boca: sonrisa (más grande cuando está contento) o boca triste
    pygame.draw.circle(surf, S.WORM_CHEEK, (hx - 14, hy + 6), 3)
    pygame.draw.circle(surf, S.WORM_CHEEK, (hx + 8, hy + 6), 3)
    if sad:
        mouth = pygame.Rect(0, 0, 10, 6)
        mouth.center = (hx - 4, hy + 11)
        pygame.draw.arc(surf, S.BLACK, mouth, math.pi * 0.1, math.pi * 0.9, 2)
    else:
        mouth = pygame.Rect(0, 0, 14 if happy else 10, 10 if happy else 6)
        mouth.center = (hx - 4, hy + 6)
        pygame.draw.arc(surf, S.BLACK, mouth, math.pi * 1.05, math.pi * 1.95, 2)
    # Hoja en la cabeza, para darle gracia
    leaf = [(hx + 2, hy - hr + 1), (hx + 14, hy - hr - 12), (hx + 6, hy - hr - 2)]
    pygame.draw.polygon(surf, S.TREE_LEAF, leaf)
    pygame.draw.line(surf, S.TREE_LEAF_DARK, leaf[0], leaf[1], 1)


def draw_speech_bubble(surf, font, text, tip, side=1, pop=1.0):
    """Bocadillo de diálogo cuyo pico apunta a ``tip`` (encima del que habla). El globo
    queda por encima y desplazado hacia ``side`` (1 derecha, -1 izquierda). ``pop`` (0..1):
    aparece creciendo un poco desde el pico."""
    if pop <= 0:
        return
    img = font.render(text, True, S.BLACK)
    w = img.get_width() + 24
    h = img.get_height() + 14
    scale = 0.6 + 0.4 * pop
    w, h = round(w * scale), round(h * scale)
    tx, ty = tip
    box = pygame.Rect(0, 0, w, h)
    box.bottom = ty - 10
    box.centerx = tx + side * w * 0.25
    box.clamp_ip(pygame.Rect(4, 0, S.LOGICAL_W - 8, S.LOGICAL_H))      # dentro de la pantalla
    pick = [(tx, ty), (tx + side * 4 - 6 * side, box.bottom - 2),
            (tx + side * 4 + 8 * side, box.bottom - 2)]
    pygame.draw.polygon(surf, S.BLACK, [(tx, ty + 2), (pick[1][0] - side * 2, box.bottom),
                                        (pick[2][0] + side * 2, box.bottom)])
    pygame.draw.rect(surf, S.BLACK, box.inflate(4, 4), border_radius=12)
    pygame.draw.rect(surf, S.WHITE, box, border_radius=10)
    pygame.draw.polygon(surf, S.WHITE, pick)
    if scale < 1:
        img = pygame.transform.smoothscale_by(img, scale)
    surf.blit(img, img.get_rect(center=box.center))


def draw_worm_shadow(surf, x, ground):
    """Sombra alargada del gusano: bajo el cuello y toda la cola."""
    draw_shadow(surf, x + (WORM_BEND + WORM_TAIL) / 2, ground, WORM_BEND + WORM_TAIL + 40)


def draw_shadow(surf, x, ground, w):
    layer = transparent_layer((w, 12))
    pygame.draw.ellipse(layer, (0, 0, 0, 70), (0, 0, w, 12))
    surf.blit(layer, (x - w / 2, ground - 5))
