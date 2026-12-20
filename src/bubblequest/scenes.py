"""Escenas: menú, juego y puntuaciones."""

import logging
import math
import sqlite3
import sys

import pygame

from . import effects
from . import ending_art
from . import intro_art
from .boss_art import draw_boss, draw_boss_bar
from . import settings as S
from . import translations
from . import savegame
from .controls import Controls, is_confirm, tap_position
from .display import opaque_surface
from . import levels
from .translations import format_points, t
from .ui import (Button, FlagButton, draw_gem, draw_gem_slot, draw_hearts, draw_message_box, draw_text, fade, fit_font,
                 transparent_layer)
from .world import World

IS_IOS = sys.platform == "ios"
_BTN_X = (S.LOGICAL_W - 260) // 2      # botones de menú centrados
_SCORES_X = (S.LOGICAL_W - 300) // 2
_TOWER_BASE = S.LOGICAL_H // 2 + 200  # y de la base de la torre (sobre la cima de la colina)
_TOWER_FLAG_H = 46                    # alto del banderín sobre las almenas
_TOWER_TOP = _TOWER_FLAG_H + 8        # y de las almenas: deja sitio arriba para el banderín
_HILL_FLAT_W = 100                    # cima plana de la colina (bajo la torre)
_HILL_FOOT_X = 300                    # donde la ladera llega al borde inferior
_HUD_LEVEL_SHIFT = 14                 # "Nivel N" desplazado a la derecha del centro
_HUD_GEMS_GAP = 4                     # aire entre "Nivel N" y las gemas
_HUD_GEMS_MIN_W = 58                  # ancho mínimo de las 5 gemas del marcador
_MENU_PLAYER_SCALE = 1.5              # personaje del menú: 50 % más grande que en el juego
log = logging.getLogger(__name__)


class Scene:
    def __init__(self, app):
        self.app = app

    def handle_event(self, event):
        pass

    def update(self, dt):
        pass

    def draw(self, surf):
        pass

    def on_close(self):
        """La app se cierra o pasa a segundo plano."""
        pass


class MenuScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.title_font = pygame.font.Font(None, 96)
        self.font = pygame.font.Font(None, 38)
        self.small = pygame.font.Font(None, 22)
        self.t = 0.0
        # Torre de fondo: base en la colina (_TOWER_BASE) y almenas en _TOWER_TOP, 74 px de ancho
        self.tower = castle_tower(height=_TOWER_BASE - _TOWER_TOP, width=74)
        self.hill = menu_hill()
        self._build_buttons()

    def _build_buttons(self):
        """(Re)crea los botones con los textos del idioma activo."""
        entries = []
        saved = self.app.db.load_game()
        if saved is not None:
            label = (t("menu.continue_tutorial") if saved.get("tutorial")
                     else t("menu.continue", level=saved.get("level_number", "?")))
            entries.append(("continue", label))
        entries += [("play", t("menu.play")), ("scores", t("menu.scores"))]
        if not IS_IOS:  # en iOS no se "sale" de una app
            entries.append(("quit", t("menu.quit")))
        self.buttons = [(name, Button((_BTN_X, 340 + i * 72, 260, 54), label))
                        for i, (name, label) in enumerate(entries)]
        self.lang_button = FlagButton((S.LOGICAL_W - 66, S.LOGICAL_H - 52, 54, 38),
                                      translations.current().flag)

    def _next_language(self):
        lang = translations.next_language()
        translations.set_language(lang.code)
        try:
            self.app.db.set_setting("language", lang.code)
        except sqlite3.Error:
            log.error("No se pudo guardar el idioma %s; solo se aplica a esta sesión", lang.code)
        self._build_buttons()

    def _activate(self, name):
        if name == "continue":
            self._continue()
        elif name == "play":
            self.app.change_scene(PlayScene(self.app))
        elif name == "scores":
            self.app.change_scene(ScoresScene(self.app))
        elif name == "quit":
            self.app.quit()

    def _continue(self):
        data = self.app.db.load_game()
        try:
            world = savegame.restore(data) if data else None
        except levels.LevelError as exc:
            # El nivel guardado está dañado: se avisa y se conserva la partida para cuando
            # se arregle el fichero
            self.app.change_scene(LevelErrorScene(self.app, exc, data.get("level_number")))
            return
        except ValueError:
            log.exception("No se pudo retomar la partida guardada; se descarta")
            world = None
        if world is None:
            self.app.db.clear_game()
            self._build_buttons()
            return
        self.app.change_scene(GameScene(self.app, world=world))

    def handle_event(self, event):
        pos = tap_position(event, self.app.display)
        if pos is not None:
            if self.lang_button.hit(pos):
                self._next_language()
                return
            for name, button in self.buttons:
                if button.hit(pos):
                    self._activate(name)
                    return
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_RETURN:
                names = [name for name, _ in self.buttons]
                self._activate("continue" if "continue" in names else "play")
            elif event.key == pygame.K_ESCAPE and not IS_IOS:
                self.app.quit()

    def update(self, dt):
        self.t += dt

    def draw(self, surf):
        surf.fill(S.BG)
        surf.blit(self.hill, (0, 0))
        surf.blit(self.tower, self.tower.get_rect(bottomleft=(S.BORDER, _TOWER_BASE)))
        for i in range(6):  # orbes decorativos flotando
            x = (S.LOGICAL_W - 280) // 2 + i * 56
            y = 240 - ((self.t * 30 + i * 70) % 260) + 120
            r = 12 + (i % 3) * 5
            pygame.draw.circle(surf, S.BUBBLE, (x + math.sin(self.t + i) * 12, y), r, 2)

        # Personaje (50 % más grande que en el juego), flotando un poco sobre el título
        w, h = round(28 * _MENU_PLAYER_SCALE), round(32 * _MENU_PLAYER_SCALE)
        bob = round(math.sin(self.t * 2.5) * 4)
        player = pygame.Rect(0, 0, w, h)
        player.midbottom = (S.LOGICAL_W // 2, 128 + bob)
        draw_player_sprite(surf, player, 1)

        # Título en dos líneas: "BUBBLE" y, debajo y desplazado a la derecha, "QUEST"
        max_w = S.LOGICAL_W - 2 * S.BORDER - 16
        font = fit_font(self.title_font, "BUBBLE", max_w)
        # Con sombra oscura para que se lean bien delante de la torre
        cx = S.LOGICAL_W // 2
        for text, fnt, color, (x, y), d in (("BUBBLE", font, S.BUBBLE, (cx - 20, 172), 3),
                                            ("QUEST", font, S.BUBBLE, (cx + 50, 238), 3),
                                            (t("menu.subtitle"), self.small, S.WHITE,
                                             (cx, 296), 1)):
            draw_text(surf, fnt, text, S.BG, center=(x + d, y + d))
            draw_text(surf, fnt, text, color, center=(x, y))
        for _, button in self.buttons:
            button.draw(surf, self.font)
        self.lang_button.draw(surf)


def draw_player_sprite(surf, rect, facing):
    """Cuerpo del personaje mirando a ``facing`` (1 derecha, -1 izquierda). Las medidas se
    escalan con el tamaño del rectángulo (28x32 en el juego)."""
    k = rect.width / 28
    pygame.draw.rect(surf, S.PLAYER, rect, border_radius=round(10 * k))
    ex = rect.centerx + facing * 5 * k
    ey = rect.y + 12 * k
    pygame.draw.circle(surf, S.WHITE, (ex, ey), 5 * k)
    pygame.draw.circle(surf, S.BLACK, (ex + facing * 2 * k, ey), 2 * k)


def castle_tower(height=256, width=74):
    """Torre de castillo de piedra: almenas arriba, sillares, saeteras, una ventana con
    arco, la puerta abajo y un banderín en lo alto. Devuelve una superficie transparente."""
    flag_h = _TOWER_FLAG_H
    merlon = 12                                       # alto de las almenas
    img = pygame.Surface((width + 26, height + flag_h), pygame.SRCALPHA)
    img.fill((0, 0, 0, 0))
    top = flag_h + merlon                             # arriba del muro (bajo las almenas)
    wall = pygame.Rect(0, top, width, height - merlon)
    pygame.draw.rect(img, S.STONE, wall)

    # Sillares: hileras de bloques alternos
    row_h, block_w = 16, 20
    for i, y in enumerate(range(wall.y, wall.bottom, row_h)):
        pygame.draw.line(img, S.STONE_DARK, (0, y), (width - 1, y), 1)
        offset = 0 if i % 2 else block_w // 2
        for x in range(offset, width, block_w):
            pygame.draw.line(img, S.STONE_DARK, (x, y), (x, min(y + row_h, wall.bottom)), 1)

    # Almenas (merlones con huecos)
    gap = width // 5
    for i in range(0, 5, 2):
        pygame.draw.rect(img, S.STONE, (i * gap, flag_h, gap, merlon + 1))
        pygame.draw.rect(img, S.STONE_DARK, (i * gap, flag_h, gap, merlon + 1), 1)
    # Cornisa bajo las almenas
    pygame.draw.rect(img, S.STONE_DARK, (0, top, width, 4))

    # Banderín
    pole_x = width // 2
    pygame.draw.line(img, S.STONE_DARK, (pole_x, 2), (pole_x, flag_h + merlon), 3)
    pygame.draw.polygon(img, S.ENEMY, [(pole_x + 1, 4), (pole_x + 24, 13), (pole_x + 1, 22)])

    # Ventana con arco (iluminada) y saeteras
    win = pygame.Rect(0, 0, 16, 26)
    win.midtop = (width // 2, top + 28)
    pygame.draw.rect(img, S.GOLD_DARK, win, border_top_left_radius=9, border_top_right_radius=9)
    pygame.draw.rect(img, S.STONE_DARK, win, 2, border_top_left_radius=9,
                     border_top_right_radius=9)
    pygame.draw.line(img, S.STONE_DARK, (win.centerx, win.y + 4), (win.centerx, win.bottom), 2)
    for y in range(top + 110, wall.bottom - 90, 95):
        pygame.draw.rect(img, S.BG, (width // 2 - 3, y, 6, 22), border_radius=2)

    # Puerta de madera con arco
    door = pygame.Rect(0, 0, 26, 42)
    door.midbottom = (width // 2, wall.bottom)
    pygame.draw.rect(img, S.KNIFE_HANDLE, door, border_top_left_radius=15,
                     border_top_right_radius=15)
    pygame.draw.rect(img, S.STONE_DARK, door, 3, border_top_left_radius=15,
                     border_top_right_radius=15)
    pygame.draw.line(img, S.DIRT_DARK, (door.centerx, door.y + 4), (door.centerx, door.bottom), 2)

    # Sombra en el lado derecho para dar volumen
    pygame.draw.rect(img, S.STONE_DARK, (width - 6, top, 6, wall.height))
    return img


def hill_y(x):
    """Altura del perfil de la colina del menú en ``x``: cima plana bajo la torre y ladera
    suave (smoothstep) hasta el borde inferior de la pantalla."""
    if x <= _HILL_FLAT_W:
        return _TOWER_BASE
    k = min(1.0, (x - _HILL_FLAT_W) / (_HILL_FOOT_X - _HILL_FLAT_W))
    return _TOWER_BASE + (S.LOGICAL_H - _TOWER_BASE) * k * k * (3 - 2 * k)


# Rocas de la colina: (x, y, radio, semilla de la forma)
_HILL_ROCKS = ((34, 668, 15, 0), (96, 650, 9, 1), (128, 712, 13, 2), (58, 752, 19, 3),
               (186, 778, 11, 4), (150, 668, 7, 5), (20, 792, 10, 6))


def _rock_points(x, y, r, seed):
    """Contorno irregular de una roca: algo más ancha que alta y con la base más plana."""
    pts = []
    n = 9
    for i in range(n):
        a = 2 * math.pi * (i + 0.3 * math.sin(seed + i)) / n
        rr = r * (0.8 + 0.2 * math.sin(seed * 2.3 + i * 1.7))
        dy = math.sin(a) * rr * 0.85
        pts.append((x + math.cos(a) * rr * 1.1, y + (min(dy, r * 0.45) if dy > 0 else dy)))
    return pts


def menu_hill():
    """Colina bajo la torre del menú y unas rocas, solo con contorno (sin relleno).
    Devuelve una capa transparente del tamaño de la pantalla."""
    layer = transparent_layer((S.LOGICAL_W, S.LOGICAL_H))
    profile = [(x, hill_y(x)) for x in range(0, _HILL_FOOT_X + 1, 4)]
    pygame.draw.lines(layer, S.STONE, False, profile, 2)
    for x, y, r, seed in _HILL_ROCKS:
        pts = _rock_points(x, y, r, seed)
        pygame.draw.polygon(layer, S.STONE, pts, 2)
        if r >= 12:                                          # grieta en las rocas grandes
            pygame.draw.lines(layer, S.STONE, False,
                              [(x - r * 0.3, y - r * 0.5), (x, y - r * 0.1),
                               (x - r * 0.15, y + r * 0.25)], 1)
    return layer


_HEIGHT_MARKER_R = 6                  # radio de la bola roja de altura (el borde mide 12 px)


def height_marker_range() -> tuple[int, int]:
    """(y de arriba, y de abajo) en pantalla del recorrido de la bola de altura: todo el
    alto del borde derecho del campo."""
    margin = _HEIGHT_MARKER_R + 3
    return S.HUD_H + margin, S.HUD_H + S.FIELD_H - margin


def height_progress(w) -> float:
    """Altura del jugador en el nivel: 0 con los pies en el suelo, 1 en lo más alto."""
    lowest = w.floor_y                                   # pies en el suelo
    highest = w.interior.top + w.player.rect.height      # cabeza tocando el techo
    if lowest <= highest:
        return 0.0
    k = (lowest - w.player.rect.bottom) / (lowest - highest)
    return min(1.0, max(0.0, k))


def height_marker_y(w) -> float:
    """Posición en pantalla de la bola de altura."""
    top, bottom = height_marker_range()
    return bottom - (bottom - top) * height_progress(w)


def get_difficulty(db) -> str:
    value = db.get_setting("difficulty", S.DEFAULT_DIFFICULTY)
    return value if value in S.DIFFICULTIES else S.DEFAULT_DIFFICULTY


class PlayScene(Scene):
    """Pantalla previa a la partida: Empezar, Dificultad (Fácil/Medio/Difícil), Tutorial y,
    para probar niveles, un selector de nivel (S.LEVEL_SELECT)."""

    def __init__(self, app):
        super().__init__(app)
        self.title_font = pygame.font.Font(None, 56)
        self.font = pygame.font.Font(None, 38)
        self.small = pygame.font.Font(None, 24)
        # Niveles que se pueden elegir (sin el tutorial, que tiene su botón)
        self.choices = [lv.number for lv in levels.LEVELS if not lv.tutorial]
        self.selected = 1 if 1 in self.choices else self.choices[0]   # siempre empieza en 1
        self._build_buttons()

    def _next_level_index(self) -> int:
        """Nivel con el que empieza la partida nueva: el 1, salvo que se elija otro en el
        selector (para seguir donde se dejó está "Continuar", en el menú principal)."""
        return levels.index_of(self.selected)

    def _change_level(self, delta):
        i = (self.choices.index(self.selected) + delta) % len(self.choices)
        self.selected = self.choices[i]
        self._build_buttons()

    def _build_buttons(self):
        difficulty = get_difficulty(self.app.db)
        self.buttons = [
            ("start", Button((_BTN_X, 250, 260, 60), t("play.start"))),
            ("difficulty", Button((_BTN_X, 330, 260, 60), t(
                "play.difficulty", value=t(f"difficulty.{difficulty}")))),
            ("tutorial", Button((_BTN_X, 410, 260, 60), t("menu.tutorial"))),
            ("back", Button(((S.LOGICAL_W - 140) // 2, S.LOGICAL_H - 110, 140, 46), t("common.back"))),
        ]
        if S.LEVEL_SELECT:
            y = 490
            self.buttons += [
                ("level_prev", Button((_BTN_X, y, 52, 60), "")),
                ("level", Button((_BTN_X + 60, y, 140, 60), t("play.level", level=self.selected))),
                ("level_next", Button((_BTN_X + 208, y, 52, 60), "")),
            ]

    def _cycle_difficulty(self):
        order = S.DIFFICULTY_ORDER
        nxt = order[(order.index(get_difficulty(self.app.db)) + 1) % len(order)]
        try:
            self.app.db.set_setting("difficulty", nxt)
        except sqlite3.Error:
            log.error("No se pudo guardar la dificultad %s", nxt)
        self._build_buttons()

    def _start(self, level_index):
        self.app.db.clear_game()  # empezar de nuevo descarta la partida guardada
        self.app.change_scene(game_scene(self.app, level_index=level_index,
                                         difficulty=get_difficulty(self.app.db)))

    def _activate(self, name):
        if name == "start":
            self._start(self._next_level_index())
        elif name == "difficulty":
            self._cycle_difficulty()
        elif name == "tutorial":
            self._start(0)
        elif name in ("level_prev", "level_next"):
            self._change_level(-1 if name == "level_prev" else 1)
        elif name == "level":
            self._change_level(1)
        elif name == "back":
            self.app.change_scene(MenuScene(self.app))

    def handle_event(self, event):
        pos = tap_position(event, self.app.display)
        if pos is not None:
            for name, button in self.buttons:
                if button.hit(pos):
                    self._activate(name)
                    return
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_RETURN:
                self._activate("start")
            elif event.key == pygame.K_ESCAPE:
                self._activate("back")
            elif S.LEVEL_SELECT and event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                self._change_level(-1 if event.key == pygame.K_LEFT else 1)

    def draw(self, surf):
        surf.fill(S.BG)
        draw_text(surf, self.title_font, t("play.title"), S.BUBBLE, center=(S.LOGICAL_W // 2, 150))
        for name, button in self.buttons:
            button.draw(surf, self.small if name == "back" else self.font)
            if name in ("level_prev", "level_next"):      # flechas del selector de nivel
                cx, cy = button.rect.center
                d = -1 if name == "level_prev" else 1
                pygame.draw.polygon(surf, S.WHITE, [(cx - d * 7, cy - 11), (cx + d * 9, cy),
                                                    (cx - d * 7, cy + 11)])
        # Indicador de dificultad: 1, 2 o 3 estrellas bajo el botón
        stars = S.DIFFICULTY_ORDER.index(get_difficulty(self.app.db)) + 1
        box = dict(self.buttons)["difficulty"].rect
        for i in range(3):
            cx = S.LOGICAL_W // 2 + (i - 1) * 22
            color = S.STAR_YELLOW if i < stars else S.BUTTON
            pygame.draw.circle(surf, color, (cx, box.bottom + 10), 5)


class ScoresScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.title = pygame.font.Font(None, 56)
        self.font = pygame.font.Font(None, 30)
        self.rows = app.db.top_scores(10)

    def handle_event(self, event):
        if is_confirm(event, self.app.display) or (
                event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
            self.app.change_scene(MenuScene(self.app))

    def draw(self, surf):
        surf.fill(S.BG)
        draw_text(surf, self.title, t("scores.title"), S.BUBBLE, center=(S.LOGICAL_W // 2, 70))
        if not self.rows:
            draw_text(surf, self.font, t("scores.empty"), S.WHITE,
                      center=(S.LOGICAL_W // 2, 200))
        for i, row in enumerate(self.rows):
            y = 130 + i * 40
            draw_text(surf, self.font, f"{i + 1:>2}.  {row['player']}", S.WHITE, topleft=(_SCORES_X, y))
            # Puntos, letra de la dificultad (F/M/D) y nivel alcanzado
            r = draw_text(surf, self.font, format_points(row["score"]), S.PLATFORM, topleft=(_SCORES_X + 165, y))
            difficulty = row.get("difficulty")
            if difficulty in S.DIFFICULTIES:
                r = draw_text(surf, self.font, t(f"difficulty_short.{difficulty}"),
                              S.DIFFICULTY_COLORS[difficulty], topleft=(r.right + 6, y))
            draw_text(surf, self.font, f"({t('scores.level', level=row['level'])})", S.PLATFORM,
                      topleft=(r.right + 8, y))
        draw_text(surf, self.font, t("scores.back"), S.WHITE,
                  center=(S.LOGICAL_W // 2, S.LOGICAL_H - 60))


def game_scene(app, level_index=0, *args, **kwargs):
    """GameScene del nivel o, si su fichero está dañado, la pantalla que lo explica (así un
    error al editar un JSON no cierra el juego). Antes del nivel 1 va la presentación."""
    def make():
        try:
            return GameScene(app, level_index, *args, **kwargs)
        except levels.LevelError as exc:
            return LevelErrorScene(app, exc, levels.LEVELS[level_index].number)
    if S.INTRO_ENABLED and levels.LEVELS[level_index].number == 1:
        return IntroScene(app, make)
    return make()


class IntroScene(Scene):
    """Animación antes del nivel 1: sale de la tierra, a la derecha, el gusano amigo del
    personaje; al segundo llega el personaje caminando y se saludan, con el árbol al fondo y
    un sol radiante. Pasa sola al nivel a los S.INTRO_DURATION s; un toque o Intro la salta.

    ``next_scene``: función que crea la escena siguiente (el nivel 1). Se llama al terminar,
    así el nivel no se carga si la app se cierra durante la animación."""

    PLAYER_SIZE = (round(28 * _MENU_PLAYER_SCALE), round(32 * _MENU_PLAYER_SCALE))
    PLAYER_START_X = -40                 # centro del personaje al aparecer (fuera, a la izq.)
    PLAYER_END_X = 196                   # donde se para, delante del árbol
    WORM_X = 290                         # cuello del gusano (la cola va a la derecha)
    PLAYER_HELLO_AT = 0.1                # s tras llegar en que el personaje dice "¡Hola!"
    WORM_HELLO_AT = 0.8                  # ...y en que le contesta el gusano

    def __init__(self, app, next_scene):
        super().__init__(app)
        self.next_scene = next_scene
        self.t = 0.0
        self.done = False
        self.small = pygame.font.Font(None, 24)
        self.bubble_font = pygame.font.Font(None, 30)
        self.background = intro_art.intro_background()
        self._fade = opaque_surface((S.LOGICAL_W, S.LOGICAL_H))
        self._fade.fill(S.BLACK)

    # --- línea de tiempo ---
    def worm_rise(self) -> float:
        """Cuánto ha salido el gusano de la tierra (0..1), con un pequeño rebote al final."""
        k = min(1.0, self.t / S.INTRO_WORM_RISE)
        return 1 - (1 - k) ** 3 + 0.12 * math.sin(math.pi * k)

    def player_visible(self) -> bool:
        return self.t >= S.INTRO_PLAYER_AT

    def player_walk(self) -> float:
        """Progreso de la llegada del personaje (0..1, con frenada suave)."""
        k = (self.t - S.INTRO_PLAYER_AT) / S.INTRO_PLAYER_WALK
        k = min(1.0, max(0.0, k))
        return 1 - (1 - k) ** 2

    def arrived_t(self) -> float:
        """Tiempo desde que el personaje llegó junto al gusano (< 0: aún no)."""
        return self.t - S.INTRO_PLAYER_AT - S.INTRO_PLAYER_WALK

    def player_rect(self) -> pygame.Rect:
        k = self.player_walk()
        x = self.PLAYER_START_X + (self.PLAYER_END_X - self.PLAYER_START_X) * k
        walking = 0 < k < 1
        hop = abs(math.sin(self.t * 12)) * 6 if walking else 0       # pasitos
        a = self.arrived_t()
        if 0.5 <= a < 1.3:                                            # salto de alegría
            hop = math.sin((a - 0.5) / 0.8 * math.pi) * 34
        rect = pygame.Rect((0, 0), self.PLAYER_SIZE)
        rect.midbottom = (round(x), intro_art.GROUND_Y - round(hop))
        return rect

    # --- ciclo ---
    def finish(self):
        if not self.done:
            self.done = True
            self.app.change_scene(self.next_scene())

    def handle_event(self, event):
        if is_confirm(event, self.app.display) or (
                event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
            self.finish()

    def update(self, dt):
        self.t += dt
        if self.t >= S.INTRO_DURATION:
            self.finish()

    def draw(self, surf):
        ground = intro_art.GROUND_Y
        surf.blit(self.background, (0, 0))
        intro_art.draw_sun(surf, self.t)

        # Gusano, saliendo de su agujero a la derecha
        a = self.arrived_t()
        intro_art.draw_hole(surf, self.WORM_X, ground, min(1.0, self.t / 0.25))
        if self.t > 0.1:
            intro_art.draw_worm_shadow(surf, self.WORM_X, ground)
            blink = (self.t % 2.6) > 2.45
            intro_art.draw_worm(surf, self.WORM_X, ground, self.t, self.worm_rise(),
                                blink=blink, happy=a >= 0)

        # Personaje: entra caminando por la izquierda y se para delante del gusano
        if self.player_visible():
            p = self.player_rect()
            intro_art.draw_shadow(surf, p.centerx, ground, 40 - (ground - p.bottom) // 3)
            draw_player_sprite(surf, p, 1)

        # Se saludan: primero el personaje y luego el gusano, cada uno con su bocadillo
        player_top = ground - self.PLAYER_SIZE[1]
        worm_top = ground - 104                       # encima de la cabeza del gusano
        for start, tip, side in ((self.PLAYER_HELLO_AT, (self.PLAYER_END_X - 2, player_top - 8), -1),
                                 (self.WORM_HELLO_AT, (self.WORM_X - 12, worm_top), 1)):
            if a >= start:
                intro_art.draw_speech_bubble(surf, self.bubble_font, t("intro.hello"), tip,
                                             side, pop=min(1.0, (a - start) / 0.15))

        if self.t > 0.6 and int(self.t * 2) % 2 == 0:
            draw_text(surf, self.small, t("common.continue"), S.WHITE,
                      center=(S.LOGICAL_W // 2, S.LOGICAL_H - 40))

        # Fundido a negro al final
        left = S.INTRO_DURATION - self.t
        if left < S.INTRO_FADE:
            self._fade.set_alpha(round(255 * (1 - max(0.0, left) / S.INTRO_FADE)))
            surf.blit(self._fade, (0, 0))


def _visible_spaces(text) -> str:
    """Fila del mapa con los espacios a la vista y sus límites marcados."""
    return "|" + text.replace(" ", "·") + "|"


class LevelErrorScene(Scene):
    """Aviso de nivel dañado: qué fichero, qué fila y qué le pasa. Al tocar se vuelve al menú."""

    def __init__(self, app, error, number=None):
        super().__init__(app)
        self.error = error
        self.number = number
        self.file = next((lv.file for lv in levels.LEVELS
                          if lv.number == number and lv.file), "")
        self.title = pygame.font.Font(None, 42)
        self.font = pygame.font.Font(None, 28)
        self.small = pygame.font.Font(None, 22)
        self.t = 0.0

    def handle_event(self, event):
        if is_confirm(event, self.app.display) or (
                event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
            self.app.change_scene(MenuScene(self.app))

    def update(self, dt):
        self.t += dt

    def lines(self) -> list:
        """Textos del aviso (también para los tests)."""
        e = self.error
        key = getattr(e, "key", "level_error.generic")
        params = dict(getattr(e, "params", {}) or {"detail": str(e)})
        rows = [(self.title, t("level_error.title", level=self.number if self.number is not None
                                else "?"), S.STAR_YELLOW)]
        if self.file:
            rows.append((self.small, t("level_error.file_name", file=self.file), S.PLATFORM))
        rows.append((self.font, t(key, **params), S.WHITE))
        if "text" in params:
            rows.append((self.font, _visible_spaces(params["text"]), S.BUBBLE))
        rows.append((self.small, t("level_error.hint"), S.PLATFORM))
        return rows

    def draw(self, surf):
        surf.fill(S.BG)
        draw_message_box(surf, self.lines(), (S.LOGICAL_W // 2, S.LOGICAL_H // 2 - 40),
                         width=340, accent=(230, 30, 45))
        if int(self.t * 2) % 2 == 0:
            draw_text(surf, self.small, t("scores.back"), S.WHITE,
                      center=(S.LOGICAL_W // 2, S.LOGICAL_H - 60))


class EndingScene(Scene):
    """Animación final, al terminar el nivel 30: en una mazmorra iluminada por antorchas y por
    la luna que se ve por la ventana, el gusano amigo está encerrado en una cárcel. Entra el
    personaje y coloca las cinco gemas, una a una, en sus huecos del púlpito; con la última,
    el púlpito se ilumina, se abre la cárcel y los dos amigos se reencuentran. Un toque salta
    al final; otro vuelve al menú."""

    PLAYER_SIZE = IntroScene.PLAYER_SIZE
    PLAYER_START_X = -40
    PLAYER_END_X = 40                    # se para a la izquierda del púlpito

    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self.small = pygame.font.Font(None, 24)
        self.background = ending_art.ending_background()

    # --- línea de tiempo ---
    @staticmethod
    def gems_start() -> float:
        """Momento en que lanza la primera gema (poco después de llegar al púlpito)."""
        return S.ENDING_PLAYER_AT + S.ENDING_PLAYER_WALK + 0.4

    def gem_launch(self, i) -> float:
        return self.gems_start() + i * S.ENDING_GEM_EVERY

    def gem_progress(self, i) -> float:
        """Vuelo de la gema ``i`` (0 en la mano, 1 en su hueco; < 0 aún no la ha lanzado)."""
        return min(1.0, (self.t - self.gem_launch(i)) / S.ENDING_GEM_FLIGHT)

    def gems_placed(self) -> int:
        return sum(1 for i in range(len(ending_art.GEM_ORDER)) if self.gem_progress(i) >= 1)

    def all_placed_t(self) -> float:
        return self.gem_launch(len(ending_art.GEM_ORDER) - 1) + S.ENDING_GEM_FLIGHT

    # Tras colocar las gemas (segundos desde la última): se abre el candado, sube la reja,
    # el gusano sale y el personaje va a su encuentro; se saludan con un salto de alegría.
    LOCK_AT, LOCK_DUR = 0.5, 0.5
    OPEN_AT, OPEN_DUR = 1.0, 1.0
    EXIT_AT, EXIT_DUR = 2.0, 1.2
    MEET_AT = 3.2
    WORM_FREE_X = 252                    # el gusano se para en la puerta de la cárcel
    PLAYER_MEET_X = 190                  # el personaje se acerca hasta aquí

    def _phase(self, start, duration) -> float:
        """Progreso (0..1) de una fase que empieza ``start`` s después de colocar la última
        gema y dura ``duration`` s."""
        k = (self.t - self.all_placed_t() - start) / duration
        return min(1.0, max(0.0, k))

    def lock_open(self) -> float:
        return self._phase(self.LOCK_AT, self.LOCK_DUR)

    def cage_open(self) -> float:
        k = self._phase(self.OPEN_AT, self.OPEN_DUR)
        return k * k * (3 - 2 * k)

    def exit_progress(self) -> float:
        k = self._phase(self.EXIT_AT, self.EXIT_DUR)
        return 1 - (1 - k) ** 2

    def meet_t(self) -> float:
        """Tiempo desde que se encuentran los dos amigos (< 0: aún no)."""
        return self.t - self.all_placed_t() - self.MEET_AT

    def worm_x(self) -> float:
        return ending_art.WORM_X + (self.WORM_FREE_X - ending_art.WORM_X) * self.exit_progress()

    def done_t(self) -> float:
        """Fin de la animación: aparece el aviso para volver al menú."""
        return self.all_placed_t() + self.MEET_AT + 1.2

    @property
    def done(self) -> bool:
        return self.t >= self.done_t()

    def _greeting_hop(self, height) -> float:
        """Salto de alegría al encontrarse."""
        m = self.meet_t()
        return math.sin((m - 0.2) / 0.6 * math.pi) * height if 0.2 <= m < 0.8 else 0.0

    def player_rect(self) -> pygame.Rect:
        k = (self.t - S.ENDING_PLAYER_AT) / S.ENDING_PLAYER_WALK
        k = min(1.0, max(0.0, k))
        k_ease = 1 - (1 - k) ** 2
        x = self.PLAYER_START_X + (self.PLAYER_END_X - self.PLAYER_START_X) * k_ease
        e = self.exit_progress()
        x += (self.PLAYER_MEET_X - self.PLAYER_END_X) * e                  # va hacia el gusano
        walking = 0 < k < 1 or 0 < e < 1
        hop = abs(math.sin(self.t * 12)) * 6 if walking else 0             # pasitos
        for i in range(len(ending_art.GEM_ORDER)):                         # saltito al lanzar
            d = self.t - self.gem_launch(i)
            if 0 <= d < 0.25:
                hop = math.sin(d / 0.25 * math.pi) * 10
        hop = max(hop, self._greeting_hop(30))
        rect = pygame.Rect((0, 0), self.PLAYER_SIZE)
        rect.midbottom = (round(x), ending_art.FLOOR_Y - round(hop))
        return rect

    # --- ciclo ---
    def handle_event(self, event):
        if is_confirm(event, self.app.display) or (
                event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
            if self.done:
                self.app.change_scene(MenuScene(self.app))
            else:
                self.t = self.done_t()          # salta al final de la animación

    def update(self, dt):
        self.t += dt

    def draw(self, surf):
        surf.blit(self.background, (0, 0))
        ending_art.draw_torches(surf, self.t)
        light = min(1.0, max(0.0, (self.t - self.all_placed_t()) / 0.6))
        ending_art.draw_pulpit_light(surf, self.t, light)

        # Gusano encerrado: triste hasta que se colocan las cinco gemas; luego se abre la
        # cárcel y sale (cimbreándose más deprisa al reptar)
        blink = (self.t % 3.1) > 2.95
        wx = self.worm_x()
        crawling = 0 < self.exit_progress() < 1
        if self.lock_open() >= 1:                       # candado ya en el suelo, detrás
            ending_art.draw_lock(surf, 1.0)
        out = self.exit_progress() > 0         # ya salió: por delante de la cárcel

        def worm():
            intro_art.draw_worm_shadow(surf, wx, ending_art.FLOOR_Y)
            intro_art.draw_worm(surf, wx, ending_art.FLOOR_Y,
                                self.t * (1.6 if crawling or self.meet_t() >= 0 else 0.6),
                                blink=blink, happy=light > 0, sad=light <= 0)
        if not out:
            worm()
        ending_art.draw_cage_bars(surf, self.cage_open(), self.lock_open())
        if out:
            worm()

        # Personaje
        p = None
        if self.t >= S.ENDING_PLAYER_AT:
            p = self.player_rect()
            intro_art.draw_shadow(surf, p.centerx, ending_art.FLOOR_Y,
                                  40 - (ending_art.FLOOR_Y - p.bottom) // 3)
            draw_player_sprite(surf, p, 1)

        # Gemas: en vuelo desde encima del personaje o ya en su hueco, con un destello
        slots = ending_art.slot_centers()
        for i, kind in enumerate(ending_art.GEM_ORDER):
            k = self.gem_progress(i)
            if k < 0 or p is None:
                continue
            if k < 1:
                start = (p.centerx + 6, p.top - 12)
                ending_art.draw_flying_gem(surf, start, slots[i], k, kind)
            else:
                since = self.t - self.gem_launch(i) - S.ENDING_GEM_FLIGHT
                ending_art.draw_slot_glow(surf, slots[i], 1 - since / 0.6)
                sparkle = 0.5 + 0.5 * math.sin(self.t * 5 + i) if light > 0 else 0.0
                draw_gem(surf, slots[i], ending_art.SLOT_SIZE, kind, sparkle=sparkle)

        if self.done and int(self.t * 2) % 2 == 0:
            draw_text(surf, self.small, t("common.continue"), S.WHITE,
                      center=(S.LOGICAL_W // 2, S.LOGICAL_H - 40))


class GameScene(Scene):
    def __init__(self, app, level_index=0, lives=None, score=0, world=None,
                 difficulty=S.DEFAULT_DIFFICULTY):
        super().__init__(app)
        if world is None:
            world = World(level_index, lives, score, difficulty=difficulty)
        self.world = world
        self._world_surf = None      # superficie con el nivel entero (alto variable)
        self._brick_tile = None
        self._bomb_images = {}        # {encendida: imagen} (ver _bomb_image)
        self.controls = Controls()
        self.hud = pygame.font.Font(None, 26)
        self.hud_small = pygame.font.Font(None, 20)
        self.big = pygame.font.Font(None, 54)
        self.font = pygame.font.Font(None, 30)
        self.title = pygame.font.Font(None, 42)
        self.small = pygame.font.Font(None, 22)
        self.saved = False
        self.t = 0.0

    # --- ciclo ---
    def handle_event(self, event):
        self.controls.handle_event(event, self.app.display)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.save_progress()  # salir al menú también guarda, para poder continuar
            self.app.change_scene(MenuScene(self.app))
        elif self._overlay_visible() and is_confirm(event, self.app.display):
            self._advance()

    def on_close(self):
        self.save_progress()

    def save_progress(self):
        """Guarda la partida en la base de datos (o la borra si ya no hay nada que retomar)."""
        try:
            data = savegame.snapshot(self.world)
            if data is None:
                self.app.db.clear_game()
            else:
                self.app.db.save_game(data)
        except sqlite3.Error:
            log.exception("No se pudo guardar la partida")

    def _overlay_visible(self) -> bool:
        w = self.world
        if w.state == "won":  # primero hace pie y celebra; luego la ventana
            return w.celebration_done
        return w.state == "lost"

    def update(self, dt):
        self.t += dt
        w = self.world
        w.update(dt, self.controls.actions())
        if w.state == "won" and not self.saved:
            self.saved = True
            if w.tutorial:
                self.app.db.set_setting("tutorial_done", 1)
            if w.is_last_level and not w.tutorial:
                self._save_score()
            self.save_progress()  # queda guardado el inicio del siguiente nivel
        elif w.state == "lost" and not self.saved:
            self.saved = True
            self.app.db.clear_game()  # partida perdida: no hay nada que continuar
            if not w.tutorial:
                self._save_score()

    def _save_score(self):
        name = self.app.db.get_setting("player_name", t("player.default"))
        self.app.db.add_score(name, self.world.score, self.world.number, self.world.difficulty)

    def _advance(self):
        w = self.world
        if w.state == "won" and not w.is_last_level:
            if w.tutorial:  # el tutorial es práctica: se empieza de cero
                scene = game_scene(self.app, w.level_index + 1, difficulty=w.difficulty)
            else:
                scene = game_scene(self.app, w.level_index + 1, w.lives, w.score,
                                   difficulty=w.difficulty)
            self.app.change_scene(scene)
        elif w.state == "won" and not w.tutorial:   # juego terminado: animación final
            self.app.change_scene(EndingScene(self.app))
        else:
            self.app.change_scene(MenuScene(self.app))

    # --- dibujo ---
    def draw(self, surf):
        w = self.world
        surf.fill(S.BG)
        # El nivel entero se dibuja en su propia superficie (puede ser más alto que la
        # pantalla) y luego se copia la parte que ve la cámara bajo la franja del marcador.
        size = (S.FIELD_W, w.height)
        if self._world_surf is None or self._world_surf.get_size() != size:
            self._world_surf = opaque_surface(size)   # opaca: ver display.opaque_surface
        field = self._world_surf
        field.fill(S.BG)
        bricks = {tuple(b) for b in w.bricks}
        for s in w.solids:
            if tuple(s) in bricks:
                field.blit(self._brick(), s)
            else:
                pygame.draw.rect(field, S.SOLID, s)
        for p in w.oneway:
            pygame.draw.rect(field, S.PLATFORM, p, border_radius=5)

        if w.star is not None:
            self._draw_star(field, w)
        for m in w.medkits:
            self._draw_medkit(field, m)
        for c in w.coins:
            self._draw_coin(field, c)
        for g in w.gems:
            self._draw_gem(field, g)
        for m in w.bombs:
            self._draw_bomb(field, m)
        for e in w.enemies:
            if e.alive:
                self._draw_enemy(field, e)
        if w.boss is not None and w.boss.alive:
            draw_boss(field, w.boss, self.t)
        for c in w.loot:                                # monedas que suelta el jefe
            self._draw_coin(field, c)
        for b in w.bubbles:
            self._draw_bubble(field, b)
        for x, y, age in w.explosions:
            self._draw_smoke(field, x, y, age)          # el humo, detrás del fuego
        for x, y, age in w.explosions:
            if age < S.EXPLOSION_TIME:
                self._draw_explosion(field, x, y, age)
        if w.celebrating:
            self._draw_player_celebrating(field, w.player, w.celebrate_t)
        elif w.player.dead:
            sink, rise = w.grave_progress
            self._draw_player_dead(field, w.player, w.death_t if w.player.landed_dead else 0.0,
                                   w.player.landed_dead, sink, rise)
        else:
            self._draw_player(field, w.player)

        for x, y, age, text, color in w.popups:       # "+100" de monedas y enemigos
            self._draw_popup(field, x, y, text, color, 1 - age / S.POPUP_TIME)

        camera = round(w.camera_y)
        surf.blit(field, (0, S.HUD_H), pygame.Rect(0, camera, S.FIELD_W, S.FIELD_H))
        if w.scrolls:
            self._draw_scroll_hints(surf, w)
            self._draw_height_marker(surf, w)

        pygame.draw.rect(surf, (10, 12, 26), (0, 0, S.LOGICAL_W, S.HUD_H))
        hud_y = S.HUD_H // 2
        draw_text(surf, self.hud, t("hud.score", score=format_points(w.score)), S.WHITE,
                  midleft=(S.BORDER, hud_y))
        level = t("hud.tutorial") if w.tutorial else t("hud.level", level=w.number)
        # Vidas: un corazón por cada vida de la dificultad; vacíos los ya gastados
        draw_hearts(surf, w.lives, w.max_lives, S.LOGICAL_W - S.BORDER, hud_y)
        hearts = max(w.max_lives, math.ceil(w.lives))
        gems_right = S.LOGICAL_W - S.BORDER - hearts * 18 - 6
        # El nivel, algo a la derecha del centro (deja aire tras los puntos), pero sin
        # quitarles a las gemas el sitio que necesitan antes de los corazones
        level_x = S.LOGICAL_W // 2 + _HUD_LEVEL_SHIFT
        if not w.tutorial:
            level_x = min(level_x, gems_right - _HUD_GEMS_MIN_W - _HUD_GEMS_GAP
                          - self.hud.size(level)[0] / 2)
        level_rect = draw_text(surf, self.hud, level, S.WHITE, center=(level_x, hud_y))
        if not w.tutorial:
            self._draw_hud_gems(surf, w, level_rect.right + _HUD_GEMS_GAP, gems_right, hud_y)

        boss = w.boss
        if (boss is not None and boss.alive and boss.rect.bottom > w.camera_y
                and boss.rect.top < w.camera_y + S.FIELD_H):     # jefe en pantalla: su vida
            draw_boss_bar(surf, boss, self.hud_small, t("boss.name"), S.HUD_H + 10)

        for g in w.ghosts:  # suben por encima del marcador hasta salir de la pantalla
            self._draw_ghost(surf, g)

        controls_y = S.HUD_H + S.FIELD_H
        pygame.draw.rect(surf, (10, 12, 26), (0, controls_y, S.LOGICAL_W, S.LOGICAL_H - controls_y))
        self.controls.draw(surf, self.controls.actions())

        if w.tutorial_step is not None:
            self._draw_tutorial_hint(surf, w.tutorial_step)
        if w.message_timer > 0 and w.state == "playing":
            self._draw_message(surf, w)
        if self._overlay_visible():
            self._draw_overlay(surf)

    def _brick(self):
        """Casilla de ladrillos con llagas de cemento (se dibuja una vez y se reutiliza)."""
        if self._brick_tile is None:
            t = S.TILE
            tile = pygame.Surface((t, t))
            tile.fill(S.MORTAR)
            rows, bw = 4, 20
            bh = t // rows
            for r in range(rows):
                offset = 0 if r % 2 == 0 else -bw // 2
                for c in range(-1, t // bw + 1):
                    x = offset + c * bw
                    brick = pygame.Rect(x + 1, r * bh + 1, bw - 2, bh - 2)
                    shade = S.BRICK if (r + c) % 3 else S.BRICK_DARK
                    pygame.draw.rect(tile, shade, brick)
                    pygame.draw.line(tile, (200, 110, 85), brick.topleft,
                                     (brick.right - 1, brick.top))   # brillo superior
            pygame.draw.rect(tile, S.BRICK_DARK, tile.get_rect(), 1)
            self._brick_tile = tile
        return self._brick_tile

    @staticmethod
    def _draw_height_marker(surf, w):
        """Bola roja sobre el borde derecho que indica a qué altura del nivel está el
        jugador: abajo del todo al empezar en el suelo, arriba del todo en la cima."""
        x = S.LOGICAL_W - S.BORDER // 2
        top, bottom = height_marker_range()
        pygame.draw.line(surf, (32, 36, 72), (x, top), (x, bottom), 4)    # ranura del recorrido
        y = round(height_marker_y(w))
        r = _HEIGHT_MARKER_R
        pygame.draw.circle(surf, (120, 10, 25), (x, y), r + 1)              # contorno
        pygame.draw.circle(surf, (230, 30, 45), (x, y), r)
        pygame.draw.circle(surf, (255, 150, 160), (x - 2, y - 2), 2)        # brillo

    def _draw_scroll_hints(self, surf, w):
        """Flechitas que indican que el nivel sigue por arriba o por abajo."""
        cx = S.LOGICAL_W - S.BORDER - 10
        if w.camera_y > 4:
            y = S.HUD_H + 10
            pygame.draw.polygon(surf, S.WHITE, [(cx - 6, y + 5), (cx, y - 3), (cx + 6, y + 5)])
        if w.camera_y < w.height - S.FIELD_H - 4:
            y = S.HUD_H + S.FIELD_H - 10
            pygame.draw.polygon(surf, S.WHITE, [(cx - 6, y - 5), (cx, y + 3), (cx + 6, y - 5)])

    def _draw_top_hint(self, surf, text, bottom=False):
        """Aviso informativo en una franja fina arriba (sobre la fila 0 del nivel), para no
        tapar la zona de juego: la guía del tutorial y los avisos de los niveles normales.
        Con ``bottom`` la franja va abajo del todo de la zona de juego."""
        y = (S.HUD_H + S.FIELD_H - S.BORDER - S.TILE // 2) if bottom else \
            (S.HUD_H + S.BORDER + S.TILE // 2)
        return draw_message_box(surf, [(self.small, text, S.STAR_YELLOW)],
                                center=(S.LOGICAL_W // 2, y),
                                width=S.FIELD_W - 2 * S.BORDER, padding=6, gap=4,
                                accent=S.STAR_YELLOW)

    def _draw_tutorial_hint(self, surf, step):
        keys = "" if IS_IOS else " (Z)"
        return self._draw_top_hint(surf, t(f"tutorial.{step}", keys=keys))

    def _draw_message(self, surf, w):
        """Aviso temporal (p. ej. "Mata a todos los enemigos..." al tocar la estrella antes de
        tiempo). En los niveles normales, arriba como la ayuda del tutorial para no tapar la
        zona de juego; en el tutorial, centrado, porque arriba ya está la guía de pasos."""
        if w.tutorial:
            return draw_message_box(surf, [(self.font, t(w.message), S.WHITE)],
                                    center=(S.LOGICAL_W // 2, S.HUD_H + S.FIELD_H // 2),
                                    accent=S.STAR_YELLOW)
        # Arriba, salvo que el jugador esté en esa parte de la pantalla (p. ej. tocando una
        # estrella en lo alto del nivel): entonces abajo, para no taparle a él ni a la estrella
        player_y = S.HUD_H + w.player.rect.top - round(w.camera_y)
        return self._draw_top_hint(surf, t(w.message),
                                   bottom=player_y < S.HUD_H + 3 * S.TILE)

    def _draw_popup(self, surf, x, y, text, color, alpha):
        """Texto de puntos flotante, con un contorno oscuro para que se lea sobre el fondo."""
        img = self.hud.render(text, True, color)
        edge = self.hud.render(text, True, (10, 10, 20))
        layer = transparent_layer((img.get_width() + 2, img.get_height() + 2))
        for dx, dy in ((0, 1), (2, 1), (1, 0), (1, 2)):
            layer.blit(edge, (dx, dy))
        layer.blit(img, (1, 1))
        fade(layer, round(255 * alpha))
        surf.blit(layer, layer.get_rect(midbottom=(x, y)))

    # --- bombas ---
    # Imagen de la bomba (40 x 48): bola negra abajo, saliente rectangular encima y la mecha
    # saliendo del saliente. La mecha encendida se dibuja aparte (se va consumiendo).
    BOMB_IMG = (40, 48)
    BOMB_BALL = ((20, 34), 13)              # centro y radio de la bola
    BOMB_FUSE_PTS = ((20, 17), (21, 11), (26, 7), (31, 4))   # mecha, del saliente a la punta

    def _bomb_image(self, lit):
        """Imagen de la bomba apagada (mecha entera) o encendida (saliente al rojo y sin la
        mecha, que se dibuja consumiéndose). Se prepara una vez."""
        img = self._bomb_images.get(lit)
        if img is not None:
            return img
        img = transparent_layer(self.BOMB_IMG)
        (cx, cy), r = self.BOMB_BALL
        pygame.draw.circle(img, S.BOMB_RIM, (cx, cy), r + 1)                 # contorno claro
        pygame.draw.circle(img, S.BOMB_BLACK, (cx, cy), r)
        pygame.draw.circle(img, S.BOMB_SHADE, (cx - 4, cy - 4), r - 5)       # volumen
        pygame.draw.circle(img, S.BOMB_BLACK, (cx - 1, cy - 1), r - 4)
        pygame.draw.ellipse(img, (210, 214, 230), (cx - 9, cy - 9, 7, 5))    # brillo
        cap = pygame.Rect(cx - 6, cy - r - 5, 12, 7)                         # saliente
        pygame.draw.rect(img, S.BOMB_RIM, cap.inflate(2, 2), border_radius=2)
        pygame.draw.rect(img, S.BOMB_CAP, cap, border_radius=2)
        pygame.draw.line(img, (150, 154, 170), cap.topleft, (cap.right - 1, cap.top))
        if lit:                                       # boca del saliente al rojo
            pygame.draw.rect(img, S.FIRE_ORANGE, (cap.x + 3, cap.y, 6, 2))
        else:                                         # mecha entera, apagada
            pygame.draw.lines(img, S.FUSE, False, self.BOMB_FUSE_PTS, 3)
        self._bomb_images[lit] = img
        return img

    def _draw_bomb(self, surf, m):
        img = self._bomb_image(m.lit)
        box = img.get_rect(midbottom=m.rect.midbottom)
        if m.lit and m.timer < 1.0 and int(self.t * 12) % 2 == 0:
            flash = transparent_layer(img.get_size())          # último segundo: parpadea
            (cx, cy), r = self.BOMB_BALL
            pygame.draw.circle(flash, (255, 60, 40, 150), (cx, cy), r)
            surf.blit(img, box)
            surf.blit(flash, box)
        else:
            surf.blit(img, box)
        if not m.lit:
            return
        # Mecha que se consume desde la punta hacia el saliente, con la chispa en el extremo
        pts = [(box.x + x, box.y + y) for x, y in self.BOMB_FUSE_PTS]
        k = m.fuse_left
        seg = (len(pts) - 1) * k
        i = min(int(seg), len(pts) - 2)
        f = seg - i
        tip = (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f,
               pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f)
        burning = pts[:i + 1] + [tip]
        if len(burning) >= 2:
            pygame.draw.lines(surf, S.FUSE_BURNT, False, burning, 3)
        flick = abs(math.sin(self.t * 25))
        for rad, color in ((6 + 2 * flick, S.FIRE_ORANGE), (3 + flick, S.FIRE_YELLOW),
                           (1.5, S.WHITE)):
            pygame.draw.circle(surf, color, tip, rad)
        for a in range(4):                              # rayitos de la chispa
            ang = self.t * 9 + a * math.pi / 2
            end = (tip[0] + math.cos(ang) * (8 + 3 * flick), tip[1] + math.sin(ang) * (8 + 3 * flick))
            pygame.draw.line(surf, S.FIRE_YELLOW, tip, end, 1)
        # Cuenta atrás encima
        secs = max(1, math.ceil(m.timer))
        self._draw_popup(surf, box.centerx, box.top - 2, str(secs), S.FIRE_YELLOW, 1.0)

    def _draw_smoke(self, surf, x, y, age):
        """Humo gris difuminado que queda flotando tras la explosión (ver effects.py)."""
        effects.draw_smoke(surf, x, y, age, effects.seed_for(x, y))

    def _draw_explosion(self, surf, x, y, age):
        """Fogonazo, bola de fuego, onda expansiva, chispas y cascotes (ver effects.py)."""
        effects.draw_explosion(surf, x, y, age, effects.seed_for(x, y))

    def _draw_gem(self, surf, g):
        """Gema flotando con un halo de su color que late y un destello de vez en cuando."""
        phase = self.t * 2.2 + g.rect.x * 0.05
        cx, cy = g.rect.centerx, g.rect.centery + round(math.sin(phase) * 3)
        color = S.GEM_COLORS[g.kind][0]
        effects.glow(surf, color, 0.45 + 0.2 * math.sin(phase * 1.3), (cx, cy), g.rect.width)
        twinkle = max(0.0, math.sin(self.t * 3.1 + g.rect.y * 0.02)) ** 6
        draw_gem(surf, (cx, cy), g.rect.height, g.kind, sparkle=twinkle)

    @staticmethod
    def _draw_hud_gems(surf, w, left, right, center_y):
        """Las cinco gemas del juego en el marcador: rellenas las conseguidas y solo la
        silueta de las que faltan. Se encogen si no caben entre el nivel y las vidas."""
        kinds = list(S.GEM_LEVELS.values())
        owned = set(w.gems_owned)
        size, gap = 13, 3
        while size > 8 and len(kinds) * (size + gap) - gap > right - left:
            size -= 1
            gap = 2
        step = size * 0.95 + gap
        x = left + size * 0.475
        for kind in kinds:
            if kind in owned:
                draw_gem(surf, (x, center_y), size, kind)
            else:
                draw_gem_slot(surf, (x, center_y), size)
            x += step

    def _draw_coin(self, surf, c):
        """Moneda de oro girando (se estrecha y ensancha) con un brillo."""
        spin = abs(math.cos(self.t * 4 + c.rect.x * 0.07))
        w = max(3, round(c.rect.width * spin))
        coin = pygame.Rect(0, 0, w, c.rect.height)
        coin.center = c.rect.center
        pygame.draw.ellipse(surf, S.GOLD, coin)
        pygame.draw.ellipse(surf, S.GOLD_DARK, coin, 2)
        if w > 8:                                         # canto y brillo, de frente
            inner = coin.inflate(-8 * spin, -8)
            pygame.draw.ellipse(surf, S.GOLD_DARK, inner, 1)
            pygame.draw.circle(surf, S.GOLD_SHINE, (coin.centerx - w // 5, coin.y + 5), 2)

    def _draw_medkit(self, surf, m):
        """Botiquín: círculo blanco con una cruz roja en el centro, flotando un poco."""
        bob = round(math.sin(self.t * 3 + m.rect.x * 0.05) * 2)
        cx, cy = m.rect.centerx, m.rect.centery + bob
        r = m.rect.width // 2
        pygame.draw.circle(surf, S.MEDKIT_WHITE, (cx, cy), r)
        pygame.draw.circle(surf, S.MEDKIT_EDGE, (cx, cy), r, 2)
        arm, thick = r - 4, 6
        pygame.draw.rect(surf, S.MEDKIT_CROSS, (cx - thick // 2, cy - arm, thick, arm * 2))
        pygame.draw.rect(surf, S.MEDKIT_CROSS, (cx - arm, cy - thick // 2, arm * 2, thick))

    def _draw_star(self, surf, w):
        star = w.star
        if star.lit:
            color, scale = S.STAR_BLUE, 1.0 + 0.15 * math.sin(self.t * 8)
        else:
            color = S.STAR_YELLOW
            # Late cuando ya se puede recoger (no quedan enemigos)
            scale = 1.0 + 0.12 * math.sin(self.t * 6) if w.enemies_left == 0 else 1.0
        pygame.draw.polygon(surf, color, star.points(scale))
        pygame.draw.polygon(surf, S.WHITE, star.points(scale), 2)

    def _draw_player_celebrating(self, surf, p, t):
        """De frente y sonriendo: levanta su brazo derecho (a la izquierda en pantalla, porque
        nos mira) y, después, saca una pequeña lengua roja."""
        r = p.rect
        # Pequeño "rebote" al aterrizar (se aplasta y recupera en 0,15 s)
        squash = max(0.0, 1.0 - t / 0.15) * 4
        body = pygame.Rect(r.x - squash / 2, r.y + squash, r.width + squash, r.height - squash)

        # Brazo derecho del personaje = lado izquierdo de la pantalla. Sube desde el costado
        # y, ya arriba, la mano se balancea saludando.
        raise_k = min(1.0, t / S.CELEBRATE_ARM_TIME)
        raise_k = 1 - (1 - raise_k) ** 2                       # sube rápido y frena al final
        shoulder = (body.left + 3, body.y + 16)
        down = (body.left - 4, body.y + 26)                     # mano junto al costado
        up = (body.left - 9, body.y - 6)                        # mano levantada
        wave = math.sin((t - S.CELEBRATE_ARM_TIME) * 9) * 3 if raise_k >= 1 else 0.0
        hand = (down[0] + (up[0] - down[0]) * raise_k + wave,
                down[1] + (up[1] - down[1]) * raise_k)
        # Pegado al borde izquierdo, el brazo se endereza para no meterse en el muro
        hand = (max(hand[0], S.BORDER + 6), hand[1])

        # Brazo y mano por detrás del cuerpo: si se cruzan con él (junto al muro), asoman
        pygame.draw.line(surf, S.PLAYER_DARK, shoulder, hand, 4)       # brazo
        pygame.draw.circle(surf, S.PLAYER, hand, 5)                    # mano
        pygame.draw.circle(surf, S.PLAYER_DARK, hand, 5, 1)
        pygame.draw.rect(surf, S.PLAYER, body, border_radius=10)

        cx, ey = body.centerx, body.y + 11
        for dx in (-6, 6):                                             # ojos de frente
            pygame.draw.circle(surf, S.WHITE, (cx + dx, ey), 5)
            pygame.draw.circle(surf, S.BLACK, (cx + dx, ey + 1), 2)
        smile = pygame.Rect(cx - 7, body.y + 13, 14, 10)               # sonrisa
        pygame.draw.arc(surf, S.BLACK, smile, math.pi, 2 * math.pi, 2)

        # Lengua: asoma por el centro de la sonrisa cuando el brazo ya está arriba
        if t >= S.CELEBRATE_TONGUE_AT:
            grow = min(1.0, (t - S.CELEBRATE_TONGUE_AT) / S.CELEBRATE_TONGUE_GROW)
            length = 2 + round(5 * grow)
            tongue = pygame.Rect(cx - 3, smile.bottom - 2, 6, length)
            pygame.draw.rect(surf, S.PLAYER_TONGUE, tongue, border_radius=3)
            pygame.draw.line(surf, (150, 20, 35), (cx, tongue.y + 1),
                             (cx, tongue.bottom - 2), 1)               # surco central

    @staticmethod
    def _draw_x_eye(surf, center, r=4):
        """Ojo de muerto: en blanco con una X."""
        x, y = center
        pygame.draw.circle(surf, S.WHITE, (x, y), r + 1)
        d = r - 1
        pygame.draw.line(surf, S.BLACK, (x - d, y - d), (x + d, y + d), 2)
        pygame.draw.line(surf, S.BLACK, (x - d, y + d), (x + d, y - d), 2)

    def _draw_player_dead(self, surf, p, t, landed, sink=0.0, rise=0.0):
        """Ojo en X; al hacer pie se vuelca de espaldas y se queda tumbado en el suelo.
        En la muerte final, además, se hunde en el terreno y aparece una tumba con lápida."""
        r = p.rect
        k = min(1.0, t / S.DEATH_TIP_TIME) if landed else 0.0
        if k < 1.0:
            img = pygame.Surface(r.size, pygame.SRCALPHA)
            pygame.draw.rect(img, S.PLAYER, img.get_rect(), border_radius=10)
            self._draw_x_eye(img, (r.width // 2 + p.facing * 5, 12), 4)
            if k > 0:
                img = pygame.transform.rotate(img, 90 * p.facing * k)  # volcándose
            surf.blit(img, img.get_rect(midbottom=r.midbottom))
            return

        ground = r.bottom                 # superficie sobre la que está (suelo o plataforma)
        head = -p.facing                  # cae de espaldas: la cabeza, al lado contrario
        cx = r.centerx
        if rise > 0:
            self._draw_tombstone(surf, cx + head * 13, ground, rise)

        # Todo lo que baje de la superficie queda "dentro de la tierra" y no se ve
        old_clip = surf.get_clip()
        surf.set_clip(pygame.Rect(0, 0, surf.get_width(), ground).clip(old_clip))
        if sink < 1.0:
            body = pygame.Rect(0, 0, 38, 20)
            body.midbottom = (cx, ground + round(sink * (body.height + 2)))
            pygame.draw.rect(surf, S.PLAYER, body, border_radius=9)
            self._draw_x_eye(surf, (body.centerx + head * 11, body.y + 8), 4)
            foot = body.centerx - head * 15                       # pies asomando al otro lado
            pygame.draw.circle(surf, S.PLAYER_DARK, (foot, body.y + 3), 3)
        if sink > 0:
            # Montículo de tierra que crece mientras se hunde
            mound = pygame.Rect(0, 0, 46, round(4 + 14 * sink))
            mound.center = (cx - head * 2, ground)
            pygame.draw.ellipse(surf, S.DIRT, mound)
            pygame.draw.ellipse(surf, S.DIRT_DARK, mound, 1)
            if sink < 1.0:
                self._draw_dirt(surf, cx, ground, sink)
        surf.set_clip(old_clip)

    @staticmethod
    def _draw_dirt(surf, cx, ground, k):
        """Terrones que saltan mientras el cuerpo se hunde."""
        for i, (vx, vy) in enumerate(((-55, 70), (-25, 95), (10, 85), (35, 100), (60, 65))):
            tt = (k * 0.9 + i * 0.07) % 0.6     # cada terrón salta en su momento
            x = cx + vx * tt
            y = ground - (vy * tt - 260 * tt * tt)
            if y <= ground:
                pygame.draw.circle(surf, S.DIRT if i % 2 else S.DIRT_DARK, (x, y), 2)

    @staticmethod
    def _draw_tombstone(surf, x, ground, k):
        """Lápida de piedra con una cruz, saliendo del suelo (k de 0 a 1)."""
        w, h = 22, 30
        old_clip = surf.get_clip()
        surf.set_clip(pygame.Rect(0, 0, surf.get_width(), ground).clip(old_clip))
        stone = pygame.Rect(0, 0, w, h)
        stone.midbottom = (x, ground + round((1 - k) * h) + 2)  # +2: algo enterrada
        radius = w // 2
        pygame.draw.rect(surf, S.STONE, stone, border_top_left_radius=radius,
                         border_top_right_radius=radius)
        pygame.draw.rect(surf, S.STONE_DARK, stone, width=2, border_top_left_radius=radius,
                         border_top_right_radius=radius)
        cross_x, cross_y = stone.centerx, stone.y + 8
        pygame.draw.line(surf, S.STONE_DARK, (cross_x, cross_y), (cross_x, cross_y + 13), 3)
        pygame.draw.line(surf, S.STONE_DARK, (cross_x - 5, cross_y + 4),
                         (cross_x + 5, cross_y + 4), 3)
        surf.set_clip(old_clip)

    def _draw_ghost(self, surf, g):
        """Enemigo eliminado: ojos en cruz, alas que aletean y 60 % de opacidad."""
        wing_w = round(18 * S.GHOST_WING_SCALE)
        pad_x, pad_y = wing_w + 2, round(14 * S.GHOST_WING_SCALE)  # sitio para que no se recorten
        w, h = g.rect.size
        layer = transparent_layer((w + 2 * pad_x, h + 2 * pad_y))
        body = pygame.Rect(pad_x, pad_y, w, h)
        flap = abs(math.sin(g.t * 10))                       # aleteo
        for side in (-1, 1):
            wing_h = (8 + 8 * flap) * S.GHOST_WING_SCALE
            wing = pygame.Rect(0, 0, wing_w, wing_h)
            if side < 0:
                wing.midright = (body.left + 4, body.y + 12 - flap * 4)
            else:
                wing.midleft = (body.right - 4, body.y + 12 - flap * 4)
            pygame.draw.ellipse(layer, S.WING, wing)
            pygame.draw.ellipse(layer, S.WING_EDGE, wing, 1)
        color = S.enemy_color(g.kind, g.angry)
        pygame.draw.rect(layer, color, body, border_radius=8)
        for dx in (-6, 6):
            self._draw_x_eye(layer, (body.centerx + dx, body.y + 12), 4)
        fade(layer, S.GHOST_ALPHA)            # 60 %, sin set_alpha (ver ui.fade)
        camera = round(self.world.camera_y)
        surf.blit(layer, (g.rect.x - pad_x, S.HUD_H + g.rect.y - camera - pad_y))

    def _draw_player(self, surf, p):
        if p.invuln > 0 and int(self.t * 10) % 2 == 0:
            return  # parpadeo
        draw_player_sprite(surf, p.rect, p.facing)

    def _draw_enemy(self, surf, e):
        if e.kind == "tongue" and e.tired and not e.attacking:
            self._draw_enemy_leaning(surf, e)
            return
        self._draw_enemy_body(surf, e)

    def _draw_enemy_leaning(self, surf, e):
        """Cansado: se dibuja en una capa aparte y se inclina hacia delante (hacia donde
        camina), girando sobre los pies para que siga apoyado en el suelo."""
        pad = 16
        layer = pygame.Surface((e.rect.width + 2 * pad, e.rect.height + 2 * pad), pygame.SRCALPHA)
        real = e.rect.topleft
        e.rect.topleft = (pad, pad)          # dibujar en coordenadas de la capa
        try:
            self._draw_enemy_body(layer, e)
            feet = e.rect.midbottom
        finally:
            e.rect.topleft = real
        # Recortar un poco por debajo de los pies (sitio para la punta de la lengua) para que
        # el giro sea, aproximadamente, sobre ellos
        below = 4
        layer = layer.subsurface((0, 0, layer.get_width(), feet[1] + below)).copy()
        leaned = pygame.transform.rotozoom(layer, -e.direction * S.TIRED_LEAN, 1.0)  # suavizado
        x, y = e.rect.midbottom
        surf.blit(leaned, leaned.get_rect(midbottom=(x, y + below)))

    def _draw_enemy_body(self, surf, e):
        if e.kind == "knife":
            self._draw_knife_enemy(surf, e)
            return
        color = S.enemy_color(e.kind, e.angry)
        pygame.draw.rect(surf, color, e.rect, border_radius=8)
        if e.kind == "tongue":
            self._draw_tongue(surf, e)
        look = e.direction * 2  # las pupilas miran hacia donde camina
        for dx in (-6, 6):
            eye = (e.rect.centerx + dx, e.rect.y + e.EYE_Y)
            pygame.draw.circle(surf, S.WHITE, eye, 4)
            pupil = (eye[0] + look, eye[1])
            if e.kind == "laser":
                self._draw_laser_eye(surf, e, pupil)
            else:
                pygame.draw.circle(surf, S.BLACK, pupil, 2)
        if e.kind == "laser" and e.attack == "fire":
            self._draw_laser(surf, e)

    # --- enemigo naranja (cuchillo) ---
    def _draw_knife_enemy(self, surf, e):
        """Naranja con cejas de enfadado y un cuchillo. Agachado: se aplasta (bajar y subir
        rápido). Cuchillada: el brazo sale con el cuchillo, se mantiene y se retrae."""
        d = e.direction
        k = 0.0
        if e.crouching:                                 # 0 de pie .. 1 agachado del todo
            down = S.CROUCH_TIME - e.crouch_t
            k = min(1.0, down / 0.08, e.crouch_t / 0.08)
        h = round(32 - 14 * k)
        body = pygame.Rect(0, 0, round(28 + 6 * k), h)
        body.midbottom = e.rect.midbottom
        color = S.enemy_color(e.kind, e.angry)
        dark = tuple(round(c * 0.7) for c in color)
        pygame.draw.rect(surf, color, body, border_radius=8)
        pygame.draw.rect(surf, dark, body, 1, border_radius=8)
        # Ojos y cejas (más juntos y bajos al agacharse)
        ey = body.y + round(10 * h / 32) + 1
        for dx in (-6, 6):
            eye = (body.centerx + dx, ey)
            pygame.draw.circle(surf, S.WHITE, eye, 4)
            pygame.draw.circle(surf, S.BLACK, (eye[0] + d * 2, eye[1]), 2)
            inner = eye[0] - (1 if dx > 0 else -1) * 1          # cejas en V: enfadado
            outer = eye[0] + (1 if dx > 0 else -1) * 5
            pygame.draw.line(surf, dark, (outer, ey - 7), (inner, ey - 4), 2)
        # Cuchillo
        front = body.right if d > 0 else body.left
        hy = body.y + round(19 * h / 32)
        ext = e.stab_extension if e.kind == "knife" else 0.0
        if e.crouching:                                 # agachado: cuchillo pegado al cuerpo
            tip = (front + d * 14, hy + 3)
        else:                                           # misma punta que la zona de daño
            tip = (front + d * (S.KNIFE_REST + S.KNIFE_REACH * ext), hy)
        base = (tip[0] - d * 14, tip[1])                # inicio de la hoja (fin del mango)
        grip = (base[0] - d * 6, base[1])               # mano
        if ext > 0:                                     # brazo estirado hasta la mano
            pygame.draw.line(surf, dark, (front - d * 3, hy), grip, 5)
        pygame.draw.circle(surf, color, grip, 4)
        pygame.draw.circle(surf, dark, grip, 4, 1)
        pygame.draw.line(surf, S.KNIFE_HANDLE, grip, base, 4)              # mango
        blade = [(base[0], base[1] - 3), tip, (base[0], base[1] + 2)]
        pygame.draw.polygon(surf, S.KNIFE_BLADE, blade)                   # hoja
        pygame.draw.line(surf, S.KNIFE_EDGE, (base[0], base[1] - 2), tip, 1)
        if e.stab_phase == "out":                       # estela al lanzar la cuchillada
            for i, off in enumerate((-5, 0, 5)):
                x0 = tip[0] - d * (10 + 6 * i)
                pygame.draw.line(surf, (255, 240, 200), (x0, tip[1] + off),
                                 (x0 - d * 8, tip[1] + off), 1)

    def _draw_tongue(self, surf, e):
        rect = e.attack_rect()
        mx, my = e.mouth()
        if rect is None:
            if e.tired:
                self._draw_open_mouth(surf, e, mx, my)
                self._draw_tired_tongue(surf, e, mx, my)
                pts = self._open_mouth_points(e, mx, my)
                pygame.draw.line(surf, S.BLACK, pts[0], pts[1], 2)  # labio de arriba, sobre la lengua
            else:
                pygame.draw.line(surf, S.BLACK, (mx - e.direction * 8, my),
                                 (mx - e.direction * 2, my), 2)
            return
        tip = (mx + e.direction * int(e.tongue_length), my)
        pygame.draw.line(surf, S.TONGUE, (mx - e.direction * 4, my), tip, 6)
        pygame.draw.circle(surf, S.TONGUE, tip, 7)
        pygame.draw.circle(surf, (200, 60, 110), tip, 7, 2)

    @staticmethod
    def _open_mouth_points(e, mx, my):
        """Cuña de la boca abierta: vértice dentro del cuerpo y abertura de
        TIRED_MOUTH_ANGLE grados en el borde, hacia donde mira."""
        depth = S.TIRED_MOUTH_DEPTH
        half = depth * math.tan(math.radians(S.TIRED_MOUTH_ANGLE / 2))
        vertex = (mx - e.direction * depth, my)
        return [vertex, (mx, my - half), (mx, my + half)]

    def _draw_open_mouth(self, surf, e, mx, my):
        pts = self._open_mouth_points(e, mx, my)
        pygame.draw.polygon(surf, S.MOUTH_INSIDE, pts)
        pygame.draw.lines(surf, S.BLACK, False, [pts[1], pts[0], pts[2]], 2)  # labios

    def _draw_tired_tongue(self, surf, e, mx, my):
        """Cansado: la lengua nace dentro de la boca abierta, sale por la abertura y se curva
        cayendo hacia abajo; se estira y encoge al jadear."""
        pant = abs(math.sin(self.t * 12 + e.rect.x * 0.1))     # cada enemigo a su ritmo
        length = S.TIRED_TONGUE_LEN + S.TIRED_TONGUE_PANT * pant
        d = e.direction
        # Curva de Bézier: base en la boca -> sale hacia fuera -> cae hacia abajo
        p0 = (mx - d * S.TIRED_MOUTH_DEPTH * 0.45, my + 1.5)   # dentro de la boca, mitad baja
        p1 = (p0[0] + d * length * 0.95, p0[1] - length * 0.05)
        p2 = (p0[0] + d * length * 0.85, p0[1] + length * 0.95)
        points = []
        for i in range(13):
            u = i / 12
            points.append(((1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * p1[0] + u * u * p2[0],
                           (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * p1[1] + u * u * p2[1]))
        for i, pt in enumerate(points):                        # se ensancha hacia la punta
            pygame.draw.circle(surf, S.TONGUE, pt, 2.5 + 1.5 * i / 12)
        pygame.draw.lines(surf, (200, 60, 110), False, points[1:10], 1)  # surco central

    @staticmethod
    def laser_pupil_color(e):
        """Pupilas del enemigo azul: negras mientras recarga, rojas cuando está cargado."""
        return S.LASER if e.charged else S.BLACK

    def _draw_laser_eye(self, surf, e, pupil):
        if e.attack is not None:  # a punto de disparar o disparando: ojos al rojo vivo
            glow = 3 + int(2 * abs(math.sin(self.t * 20)))
            pygame.draw.circle(surf, S.LASER, pupil, glow)
        else:
            pygame.draw.circle(surf, self.laser_pupil_color(e), pupil, 2)

    def _draw_laser(self, surf, e):
        rect = e.attack_rect()
        if rect is None:
            return
        strong = e.super_attack     # súper láser: más grueso y con más brillo
        halo = rect.inflate(0, 14 if strong else 8)
        layer = pygame.Surface(halo.size, pygame.SRCALPHA)
        flicker = int(40 * abs(math.sin(self.t * 30)))
        alpha = (110 if strong else 70) + flicker
        pygame.draw.rect(layer, (*S.LASER, alpha), layer.get_rect(), border_radius=6)
        surf.blit(layer, halo.topleft)
        ey = rect.centery
        for dy in (-3, 3):  # un rayo por cada ojo
            pygame.draw.line(surf, S.LASER, (rect.left, ey + dy), (rect.right, ey + dy),
                             5 if strong else 3)
        pygame.draw.line(surf, (255, 200, 200), (rect.left, ey), (rect.right, ey),
                         3 if strong else 1)

    def _draw_bubble(self, surf, b):
        if b.captured is not None:
            self._draw_enemy(surf, b.captured)
        layer = pygame.Surface((S.BUBBLE_SIZE + 8, S.BUBBLE_SIZE + 8), pygame.SRCALPHA)
        c = layer.get_width() // 2
        pygame.draw.circle(layer, (*S.BUBBLE, 70), (c, c), c - 2)
        pygame.draw.circle(layer, (*S.BUBBLE, 220), (c, c), c - 2, 2)
        surf.blit(layer, layer.get_rect(center=b.rect.center))

    def _draw_overlay(self, surf):
        w = self.world
        dim = pygame.Surface((S.LOGICAL_W, S.HUD_H + S.FIELD_H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 160))
        surf.blit(dim, (0, 0))
        center = (S.LOGICAL_W // 2, S.HUD_H + S.FIELD_H // 2)
        if w.state == "won":
            minutes, seconds = divmod(int(w.elapsed), 60)
            if w.tutorial:
                rows = [(self.title, t("win.tutorial"), S.STAR_BLUE),
                        (self.font, t("win.next"), S.STAR_YELLOW)]
            else:
                rows = [(self.title, t("win.title", level=w.number), S.STAR_BLUE)]
                if w.is_last_level:
                    rows.append((self.font, t("win.game"), S.STAR_YELLOW))
                if w.hearts_gained > 0:
                    rows.append((self.font, t("win.heart"), S.HEART))
            rows += [
                (self.font, t("win.time", time=f"{minutes:02d}:{seconds:02d}"), S.WHITE),
                (self.font, t("win.points", points=format_points(w.level_points)), S.WHITE),
                (self.hud, t("win.total", score=format_points(w.score)), S.PLATFORM),
                (self.hud, t("common.continue"), S.WHITE),
            ]
            draw_message_box(surf, rows, center, width=320, accent=S.STAR_BLUE)
        else:
            draw_message_box(surf, [
                (self.big, t("lost.title"), S.BUBBLE),
                (self.font, t("lost.points", score=format_points(w.score)), S.WHITE),
                (self.hud, t("common.continue"), S.WHITE),
            ], center, width=320)
