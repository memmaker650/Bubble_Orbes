import pytest

from bubblequest import settings as S
from bubblequest.levels import LEVELS, parse_level
from bubblequest.world import World
from enemy_helpers import enemy_of  # noqa: E402

DT = 1 / 60


def step(world, n, actions=()):
    for _ in range(n):
        world.update(DT, set(actions))


def double_jump(world):
    """Salto completo: pulsar, soltar un instante y volver a pulsar en el aire."""
    step(world, 1, {"jump"})
    step(world, 6)
    step(world, 1, {"jump"})


@pytest.mark.parametrize("i", range(len(LEVELS)))
def test_levels_parse(i):
    data = parse_level(LEVELS[i].rows)
    assert data.player_spawn is not None
    assert len(data.enemy_spawns) >= 1


def test_player_stands_on_floor_and_jumps():
    w = World(1, seed=1)
    step(w, 30)
    assert w.player.coyote > 0
    y0 = w.player.rect.y
    step(w, 1, {"jump"})
    step(w, 8)
    assert w.player.rect.y < y0 - 40
    step(w, 120)
    assert abs(w.player.rect.y - y0) <= 1  # vuelve a aterrizar


def test_player_can_reach_first_platform():
    w = World(1, seed=1)
    p = w.player
    # En el suelo, justo bajo la plataforma lateral de la fila 13 (columnas 0-2).
    x, platform_y = S.cell_pos(1, 13)
    p.place(x, S.FLOOR_Y - p.rect.height)
    step(w, 10)
    assert p.rect.bottom == S.FLOOR_Y
    double_jump(w)                     # hace falta el salto doble para subir 3 filas
    step(w, 80)
    # Atraviesa la plataforma desde abajo y aterriza encima de ella.
    assert p.rect.bottom == platform_y


def test_bubble_traps_then_pop_scores():
    w = World(1, seed=1)
    e = w.enemies[0]
    p = w.player
    e.place(p.rect.x + 90, p.rect.y)
    e.direction = 1
    step(w, 3, {"bubble"})
    step(w, 40)
    assert e.state == "trapped"
    bubble = w.bubbles[0]
    assert bubble.captured is e

    step(w, 20)  # la burbuja ya está "armada"
    p.place(*bubble.rect.topleft)
    step(w, 1)
    assert not e.alive
    assert w.score >= S.enemy_points(e.kind)


def test_trapped_enemy_escapes_angry():
    w = World(1, seed=1)
    e = w.enemies[0]
    e.place(w.player.rect.x + 90, w.player.rect.y)
    e.direction = 1
    step(w, 3, {"bubble"})
    step(w, 40)
    w.bubbles[0].life = 0.01
    step(w, 3)
    assert e.state == "walk" and e.angry and not w.bubbles


def _until_not_dying(w, limit=600):
    for _ in range(limit):
        if w.state != "dying":
            return
        step(w, 1)
    raise AssertionError("la animación de muerte no termina")


def _touch(w, e):
    w.player.invuln = 0
    e.place(*w.player.rect.topleft)
    step(w, 1)


def test_contact_hurts_half_heart_second_contact_kills():
    w = World(1, lives=2, seed=1)
    e = w.enemies[0]
    e.direction = 1
    _touch(w, e)
    assert w.lives == 1.5 and w.state == "playing"   # herido: sigue jugando
    assert w.player.invuln > 0 and not w.player.dead
    _touch(w, e)
    assert w.lives == 1 and w.state == "dying"       # se vació el corazón: muere
    _until_not_dying(w)
    assert w.state == "playing" and w.player.invuln > 0 and not w.player.dead
    _touch(w, e)
    assert w.lives == 0.5 and w.state == "playing"
    _touch(w, e)
    assert w.lives == 0 and w.state == "dying"
    _until_not_dying(w)
    assert w.state == "lost"


def test_every_level_has_star():
    for level in LEVELS:
        assert parse_level(level.rows).star_pos is not None


def test_clearing_enemies_alone_does_not_win():
    w = World(1, seed=1)
    for e in w.enemies:
        e.alive = False
    step(w, 1)
    assert w.state == "playing"
    assert not w.star.lit


def test_star_before_enemies_dead_shows_message():
    w = World(1, seed=1)
    w.player.place(*w.star.rect.topleft)
    step(w, 1)
    assert w.state == "playing"
    assert not w.star.lit
    assert w.message_timer > 0
    assert w.message == "star.kill_all"


def test_star_after_enemies_dead_wins_level():
    w = World(1, seed=1)
    for e in w.enemies:
        e.alive = False
    step(w, 30)
    w.player.place(*w.star.rect.topleft)
    step(w, 1)
    assert w.state == "won"
    assert w.star.lit
    assert w.score == S.level_bonus(1) == 200
    assert w.level_points == S.level_bonus(1)
    assert w.elapsed > 0.4


def test_star_is_reachable_from_top_platform():
    w = World(1, seed=1)
    p = w.player
    for e in w.enemies:
        e.alive = False
    # De pie sobre la plataforma de la fila 4, bajo la estrella.
    p.place(w.star.rect.centerx - p.rect.width // 2, S.cell_pos(0, 4)[1] - p.rect.height)
    step(w, 5)
    step(w, 1, {"jump"})
    step(w, 40)
    assert w.state == "won"


# --- tipos de enemigo ---
from bubblequest.entities import LaserEnemy, TongueEnemy  # noqa: E402

FLOOR_Y = S.FLOOR_Y - 32


def _duel(cls, gap):
    """Mundo con un único enemigo en el suelo, a `gap` píxeles del jugador y mirándolo."""
    w = World(1, seed=1)
    w.enemies = [enemy_of(w, cls)]
    e, p = w.enemies[0], w.player
    p.place(60, FLOOR_Y)
    e.place(60 + 28 + gap, FLOOR_Y)
    e.direction = -1
    e.cooldown = 0.0
    e.jump_cd = 99
    e.coyote = S.COYOTE_TIME
    p.invuln = 0
    return w, e, p


def test_enemy_types_by_level():
    for i in range(len(LEVELS)):
        kinds = {e.kind for e in World(i, seed=1).enemies}
        number = LEVELS[i].number
        if number == 0:                         # tutorial: los tres tipos (inofensivos)
            assert kinds == {"tongue", "laser", "knife"}
        elif number < 5:                        # sin azules antes del nivel 5
            assert kinds == {"tongue", "knife"}, number
        else:
            assert "laser" in kinds and len(kinds) >= 2, number


def test_tongue_hits_player_at_range_without_touching():
    w, e, p = _duel(TongueEnemy, gap=80)
    lives = w.lives
    assert e.rect.left - p.rect.right == 80    # separados: solo llega la lengua
    step(w, 2)
    assert e.attack == "tongue"
    step(w, 15)
    assert w.lives == lives - 1


def test_tongue_does_not_attack_behind_or_far():
    w, e, p = _duel(TongueEnemy, gap=80)
    e.direction = 1          # mirando hacia el otro lado
    step(w, 1)
    assert e.attack is None
    w, e, p = _duel(TongueEnemy, gap=200)
    step(w, 1)
    assert e.attack is None


def test_laser_lasts_one_second_then_recharges_four():
    w, e, p = _duel(LaserEnemy, gap=120)
    p.invuln = 99            # observamos el ciclo sin perder vidas
    step(w, 1)
    assert e.attack == "windup"
    step(w, int(S.LASER_WINDUP * 60) + 1)
    assert e.attack == "fire"
    beam = e.attack_rect()
    assert beam.colliderect(p.rect) and beam.width <= S.LASER_REACH_NORMAL  # normal: mitad
    step(w, 50)              # ~0.85 s disparando: sigue activo
    assert e.attack == "fire"
    step(w, 12)              # pasado 1 s: se apaga
    assert e.attack is None and e.attack_rect() is None
    assert abs(e.cooldown - S.LASER_RECHARGE) < 0.1
    step(w, int(3.8 * 60))
    # Mientras recarga sigue andando: lo devolvemos frente al jugador para comprobar
    # que, aun viéndolo, no dispara hasta completar los 4 s.
    e.place(p.rect.right + 120, FLOOR_Y)
    e.direction = -1
    step(w, 1)
    assert e.attack is None and e.cooldown > 0
    step(w, 20)
    assert e.attack is not None


def test_laser_hits_player_across_room():
    w, e, p = _duel(LaserEnemy, gap=200)      # lejos: súper láser, hasta el muro
    lives = w.lives
    step(w, int((S.LASER_WINDUP + 0.1) * 60))
    assert w.lives == lives - 1


def test_trapping_cancels_attack():
    w, e, p = _duel(LaserEnemy, gap=200)
    step(w, int((S.LASER_WINDUP + 0.1) * 60))
    e.trap()
    assert e.attack is None and e.attack_rect() is None


# --- dificultad ---

@pytest.mark.parametrize("name", S.DIFFICULTY_ORDER)
def test_difficulty_rules_are_applied(name):
    rules = S.DIFFICULTIES[name]
    w = World(1, seed=1, difficulty=name)
    base = World(1, seed=1)
    assert w.lives == rules["lives"]
    assert w.enemies[0].speed == pytest.approx(base.enemies[0].speed * rules["enemy_speed"])
    assert all(e.cooldown_factor == rules["cooldown"] for e in w.enemies)


def test_normal_difficulty_keeps_laser_one_second_four_recharge():
    w, e, p = _duel(LaserEnemy, gap=120)      # cerca: ataque normal
    assert w.difficulty == "normal"
    p.invuln = 99
    step(w, int((S.LASER_WINDUP + S.LASER_DURATION) * 60) + 5)
    assert e.attack is None
    assert abs(e.cooldown - 4.0) < 0.1


def test_hard_recharges_faster_easy_slower():
    for name, expected in (("hard", 3.0), ("easy", 5.0)):
        w = World(1, seed=1, difficulty=name)
        e = enemy_of(w, LaserEnemy)
        e._end_attack(S.LASER_RECHARGE)
        assert e.cooldown == pytest.approx(expected)


def test_unknown_difficulty_falls_back_to_normal():
    assert World(1, seed=1, difficulty="imposible").difficulty == "normal"


# --- regresión: enemigo que desaparecía al escaparse de una burbuja pegada al techo ---
from bubblequest.entities import Bubble  # noqa: E402
from bubblequest.world import INTERIOR  # noqa: E402


def _release_at(w, e, x, y, direction):
    """Atrapa a `e` en una burbuja en (x, y) y deja que caduque."""
    e.direction = direction
    b = Bubble(0, 0, 1)
    b._to_float()
    b.age = 1.0
    b.fx, b.fy = float(x), float(y)
    b.rect.topleft = (x, y)
    e.trap()
    b.captured = e
    b.life = 0.05
    w.bubbles = [b]
    while w.bubbles:
        w.update(DT, set())


@pytest.mark.parametrize("direction", (1, -1))
def test_enemy_released_at_ceiling_stays_in_field(direction):
    w = World(1, seed=1)
    w.player.invuln = 999
    e = enemy_of(w, LaserEnemy)
    _release_at(w, e, 180, S.BORDER, direction)
    step(w, 1)
    assert INTERIOR.contains(e.rect), e.rect
    step(w, 600)
    assert INTERIOR.contains(e.rect), e.rect


def test_release_anywhere_along_borders_never_escapes():
    top, left, right = S.BORDER, S.BORDER, S.FIELD_W - S.BORDER - S.BUBBLE_SIZE
    spots = [(x, top) for x in range(left, right + 1, 16)]
    spots += [(left, y) for y in range(top, S.FLOOR_Y - 40, 40)]
    spots += [(right, y) for y in range(top, S.FLOOR_Y - 40, 40)]
    for x, y in spots:
        for direction in (1, -1):
            w = World(1, seed=1)
            w.player.invuln = 999
            e = w.enemies[0]
            _release_at(w, e, x, y, direction)
            step(w, 2)
            assert INTERIOR.contains(e.rect), (x, y, direction, e.rect)


def test_push_out_uses_nearest_side_not_velocity():
    from pygame import Rect
    from bubblequest.entities import Enemy
    import random
    e = Enemy(0, 0, 50, random.Random(1))
    block = Rect(100, 100, 40, 40)
    e.place(130, 120)          # metido por la derecha del bloque
    e.vx = 200                 # aunque vaya hacia la derecha... (antes lo mandaba al otro lado)
    e.physics(DT, [block], [])
    assert not e.rect.colliderect(block)
    assert e.rect.left >= block.right - 1


def test_safety_net_brings_back_enemy_outside_field():
    w = World(1, seed=1)
    w.player.invuln = 999
    e = w.enemies[0]
    e.place(-500, -500)
    step(w, 1)
    assert INTERIOR.colliderect(e.rect)
    assert e.alive


def test_level_can_always_be_finished_after_escape():
    """El caso del bloqueo: tras escaparse del techo, el enemigo se puede atrapar y la
    estrella termina el nivel."""
    w = World(1, seed=1)
    w.player.invuln = 999
    e = enemy_of(w, LaserEnemy)
    _release_at(w, e, 180, S.BORDER, 1)
    step(w, 5)
    assert INTERIOR.contains(e.rect)
    for other in w.enemies:
        other.alive = False
    w.player.place(*w.star.rect.topleft)
    step(w, 1)
    assert w.state == "won"


# --- celebración de fin de nivel ---

def _win_in_mid_air(level=1):
    """Toca la estrella en pleno salto (como al saltar desde la plataforma de arriba)."""
    w = World(level, seed=1)
    for e in w.enemies:
        e.alive = False
    p = w.player
    p.place(w.star.rect.x, w.star.rect.y)
    p.vy = -100.0
    step(w, 1, {"right"})                       # avanzando hacia la derecha al tocarla
    assert w.state == "won"
    return w, p


def test_player_keeps_falling_after_touching_star_and_lands():
    w, p = _win_in_mid_air()
    y0 = p.rect.y
    assert not w.landed and not w.celebrating
    step(w, 5)
    assert p.rect.x > w.star.rect.x            # conserva el impulso horizontal
    for _ in range(240):
        step(w, 1)
        if w.landed:
            break
    assert w.landed and w.celebrating
    assert p.rect.y > y0                        # ha bajado hasta hacer pie
    assert p.on_ground and p.vx == 0
    x = p.rect.x
    step(w, 30)
    assert p.rect.x == x                        # ya en el suelo, quieto


def test_window_waits_for_landing_and_celebration():
    w, p = _win_in_mid_air()
    while not w.landed:
        step(w, 1)
    assert not w.celebration_done
    step(w, int(S.CELEBRATE_TIME * 60) + 2)
    assert w.celebration_done


def test_win_while_standing_celebrates_at_once():
    w = World(1, seed=1)
    for e in w.enemies:
        e.alive = False
    p = w.player
    # De pie sobre la plataforma de la fila 4, justo bajo la estrella: salta y la toca
    p.place(w.star.rect.centerx - p.rect.width // 2, S.cell_pos(0, 4)[1] - p.rect.height)
    step(w, 5)
    step(w, 1, {"jump"})
    while w.state != "won":
        step(w, 1)
    while not w.landed:
        step(w, 1)
    assert p.rect.bottom == S.cell_pos(0, 4)[1]  # vuelve a la plataforma de la que saltó


def test_celebration_has_time_limit():
    w, p = _win_in_mid_air()
    w.landed = False
    p.physics = lambda *a: False                # "nunca" llega al suelo
    step(w, int(S.CELEBRATE_MAX * 60) + 2)
    assert w.celebration_done



# --- animaciones de muerte ---
from bubblequest.entities import Ghost  # noqa: E402


def test_popped_enemy_becomes_ghost_that_rises_off_screen():
    w = World(1, seed=1)
    e = w.enemies[0]
    b = Bubble(*w.player.rect.center, 1)
    e.trap()
    b.captured = e
    b._to_float()
    b.age = 1.0
    w.bubbles = [b]
    w._pop(b)
    assert not e.alive and len(w.ghosts) == 1
    g = w.ghosts[0]
    assert g.kind == e.kind and g.rect.topleft == e.rect.topleft
    y0 = g.rect.y
    step(w, 30)
    assert g.rect.y < y0                            # sube
    assert w.enemies_left == len(w.enemies) - 1     # no cuenta como enemigo vivo
    for _ in range(60 * 10):
        step(w, 1)
        if not w.ghosts:
            break
    assert not w.ghosts                             # salió por arriba y se eliminó
    assert g.rect.bottom < -S.HUD_H                 # ...por encima del marcador


def test_ghost_accelerates_up_to_max_speed():
    import random
    from bubblequest.entities import TongueEnemy
    g = Ghost(TongueEnemy(100, 400, 50, random.Random(1)))
    g.update(0.1)
    v1 = g.vy
    for _ in range(200):
        g.update(0.05)
    assert S.GHOST_RISE_START < v1 < g.vy == S.GHOST_RISE_MAX


def test_ghosts_do_not_block_finishing_level():
    w = World(1, seed=1)
    for e in w.enemies:
        w.ghosts.append(Ghost(e))
        e.alive = False
    w.player.place(*w.star.rect.topleft)
    step(w, 1)
    assert w.state == "won"
    step(w, 10)
    assert w.ghosts                                 # siguen subiendo durante la celebración


def test_player_killed_in_air_falls_and_lies_on_floor():
    w = World(1, lives=3, seed=1)
    p = w.player
    p.place(S.cell_pos(4, 11)[0], S.cell_pos(0, 11)[1])   # en el aire, en mitad del nivel
    p.vy = -300.0
    w.hit_player(S.DAMAGE_ATTACK)                          # alcanzado por un ataque
    step(w, 1)
    assert w.state == "dying" and p.dead and not p.landed_dead
    others = [(e.rect.topleft) for e in w.enemies]
    for _ in range(300):
        step(w, 1)
        if p.landed_dead:
            break
    assert p.landed_dead and w.player_down
    assert p.rect.bottom in (S.FLOOR_Y, S.cell_pos(0, 13)[1])   # en el suelo o plataforma
    assert [e.rect.topleft for e in w.enemies] == others        # la acción está detenida
    x, y = p.rect.topleft
    step(w, int(S.DEATH_TIME * 60) - 5)
    assert w.state == "dying" and p.rect.topleft == (x, y)       # sigue tumbado
    step(w, 10)
    assert w.state == "playing" and not p.dead and p.invuln > 0


def test_closing_during_death_saves_respawned_or_nothing():
    from bubblequest import savegame
    w = World(1, lives=2, seed=1)
    w.hit_player(S.DAMAGE_ATTACK)
    step(w, 1)
    assert w.state == "dying"
    data = savegame.snapshot(w)
    r = savegame.restore(data)
    assert r.state == "playing" and r.lives == 1 and not r.player.dead
    assert r.player.rect.topleft == (w.spawn[0] + 6, w.spawn[1] + 8)

    w.lives = 0
    assert savegame.snapshot(w) is None


# --- muerte final: tumba ---

def _kill(w):
    w.player.invuln = 0
    w.hit_player(S.DAMAGE_ATTACK)        # un ataque (lengua o láser) siempre mata
    step(w, 1)
    assert w.state == "dying"


def test_final_death_sinks_then_grave_then_game_over():
    w = World(1, lives=1, seed=1)
    _kill(w)
    assert w.final_death
    while not w.player.landed_dead:
        step(w, 1)
    assert w.grave_progress == (0.0, 0.0)              # primero, tumbado como siempre
    step(w, int((S.DEATH_TIP_TIME + S.GRAVE_LIE) * 60) + 3)
    sink, rise = w.grave_progress
    assert 0 < sink < 1 and rise == 0                  # se está hundiendo
    step(w, int(S.GRAVE_SINK * 60))
    sink, rise = w.grave_progress
    assert sink == 1 and 0 < rise                      # hundido; sale la lápida
    step(w, int(S.GRAVE_RISE * 60))
    assert w.grave_progress == (1.0, 1.0) and w.state == "dying"
    step(w, int(S.GRAVE_HOLD * 60) + 2)
    assert w.state == "lost"                           # tumba a la vista y fin de partida
    assert w.grave_progress == (1.0, 1.0)


def test_non_final_death_has_no_grave():
    w = World(1, lives=2, seed=1)
    _kill(w)
    assert not w.final_death
    assert w.death_duration == S.DEATH_TIME
    for _ in range(int(S.DEATH_TIME * 60) + 120):
        assert w.grave_progress == (0.0, 0.0)
        step(w, 1)
        if w.state == "playing":
            break
    assert w.state == "playing" and w.lives == 1


# --- definición de las dificultades ---

def _duel_d(cls, gap, difficulty):
    w = World(1, seed=1, difficulty=difficulty)
    w.enemies = [enemy_of(w, cls)]
    e, p = w.enemies[0], w.player
    p.place(60, FLOOR_Y)
    e.place(60 + 28 + gap, FLOOR_Y)
    e.direction = -1
    e.cooldown = 0.0
    e.jump_cd = 99
    e.coyote = S.COYOTE_TIME
    p.invuln = 99
    return w, e, p


def test_enemy_speed_by_difficulty():
    base = World(1, seed=1).enemies[0].speed
    assert World(1, seed=1, difficulty="easy").enemies[0].speed == pytest.approx(base * 0.7)
    assert World(1, seed=1, difficulty="hard").enemies[0].speed == pytest.approx(base * 1.3)


@pytest.mark.parametrize("cls,gap", ((TongueEnemy, 80), (LaserEnemy, 200)))
def test_easy_attacks_start_0_3_s_later(cls, gap):
    w, e, p = _duel_d(cls, gap, "normal")
    step(w, 1)
    assert e.attack is not None                    # medio: en cuanto lo ve

    w, e, p = _duel_d(cls, gap, "easy")
    step(w, int(0.3 * 60) - 2)
    assert e.attack is None                        # fácil: aún no
    step(w, 4)
    assert e.attack is not None                    # ...a los 0,3 s


def test_easy_delay_resets_if_player_leaves_sight():
    w, e, p = _duel_d(TongueEnemy, 80, "easy")
    step(w, 12)                                    # 0,2 s viéndolo
    p.place(60, FLOOR_Y - 200)                     # se aparta (fuera de su altura)
    step(w, 1)
    assert e.sight_t == 0
    p.place(60, FLOOR_Y)
    step(w, 12)
    assert e.attack is None                        # vuelve a contar desde cero


def _approaching(difficulty):
    """El jugador camina hacia un enemigo rojo, todavía fuera del alcance de la lengua."""
    w, e, p = _duel_d(TongueEnemy, 0, difficulty)
    p.place(e.rect.left - TongueEnemy.SIGHT - 28 - 40, FLOOR_Y)   # 40 px más allá del alcance
    step(w, 3)
    return w, e, p


def test_hard_preemptive_attack_when_player_is_about_to_enter_range():
    w, e, p = _approaching("hard")
    step(w, 1, {"right"})
    assert not e.sees(p.rect)                      # aún no está a su alcance...
    assert e.attack == "tongue"                    # ...pero ya ataca, anticipándose


def test_normal_waits_until_player_is_in_range():
    w, e, p = _approaching("normal")
    step(w, 1, {"right"})
    assert e.attack is None


def test_hard_preemptive_laser_on_player_dropping_into_line():
    """El jugador cae hacia la fila del láser: en difícil dispara antes de que llegue."""
    for difficulty, expected in (("hard", True), ("normal", False)):
        w, e, p = _duel_d(LaserEnemy, 200, difficulty)
        p.place(60, FLOOR_Y - 90)                  # por encima de la línea de los ojos
        p.vy = 200.0
        p.on_ground, p.coyote = False, 0.0
        w.player.physics = lambda *a: False        # congelado en el aire para comprobarlo
        step(w, 1)
        assert not e.sees(p.rect)
        assert (e.attack is not None) == expected, difficulty


# --- estado de recarga visible ---

def test_laser_pupils_black_while_recharging_red_when_charged():
    from bubblequest.scenes import GameScene
    w, e, p = _duel(LaserEnemy, gap=120)
    p.invuln = 99
    assert e.charged and GameScene.laser_pupil_color(e) == S.LASER
    step(w, int((S.LASER_WINDUP + S.LASER_DURATION) * 60) + 3)   # dispara y empieza a recargar
    assert e.attack is None and not e.charged
    assert GameScene.laser_pupil_color(e) == S.BLACK
    e.place(e.rect.x, FLOOR_Y - 200)          # lejos de su vista para que no vuelva a disparar
    step(w, int(S.LASER_RECHARGE * 60) + 3)
    assert e.charged and GameScene.laser_pupil_color(e) == S.LASER


def test_tongue_enemy_is_tired_and_slower_while_recharging():
    w, e, p = _duel(TongueEnemy, gap=40)
    p.invuln = 99
    assert not e.tired
    step(w, int((S.TONGUE_OUT + S.TONGUE_HOLD + S.TONGUE_IN) * 60) + 3)
    assert e.attack is None and e.tired
    p.place(60, FLOOR_Y - 300)                # que no le vea mientras medimos
    step(w, 2)
    assert abs(e.vx) == pytest.approx(e.speed * S.TIRED_SPEED)
    step(w, int(S.TONGUE_COOLDOWN * 60) + 3)
    assert not e.tired
    step(w, 1)
    assert abs(e.vx) == pytest.approx(e.speed)


def test_enemies_are_not_tired_at_level_start():
    w = World(1, seed=1)
    assert not any(e.tired for e in w.enemies)
    step(w, 120)
    assert not any(e.tired for e in w.enemies if e.attack is None and e.cooldown == 0)


def test_tired_state_survives_save():
    from bubblequest import savegame
    w = World(1, seed=1)
    e = enemy_of(w, TongueEnemy)
    e.tired, e.cooldown = True, 1.0
    r = savegame.restore(savegame.snapshot(w))
    restored = r.enemies[w.enemies.index(e)]
    assert restored.tired and restored.cooldown == pytest.approx(1.0)


# --- bajar de las plataformas con la flecha abajo ---

def _standing_on_platform(row=10, col=4):
    """Jugador de pie sobre la plataforma fina de esa fila (enemigos fuera de juego)."""
    w = World(1, seed=1)
    for e in w.enemies:
        e.alive = False
    p = w.player
    x, top = S.cell_pos(col, row)
    p.place(x, top - p.rect.height)
    step(w, 10)
    assert p.rect.bottom == top
    return w, p, top


def test_down_drops_through_platform_to_the_one_below():
    w, p, top = _standing_on_platform(10, 4)        # plataforma central de la fila 10
    step(w, 1, {"down"})
    for _ in range(120):
        step(w, 1, {"down"})                          # aunque la mantenga pulsada...
        if p.on_ground and p.rect.bottom != top:
            break
    step(w, 30, {"down"})
    assert p.rect.bottom > top                        # ha bajado
    assert p.rect.bottom == S.FLOOR_Y                 # ...hasta el suelo (debajo no hay otra)


def test_holding_down_drops_only_one_platform():
    w, p, top = _standing_on_platform(7, 1)          # plataforma lateral de la fila 7
    step(w, 1, {"down"})
    step(w, 120, {"down"})                           # mantenida: no encadena caídas
    assert p.rect.bottom == S.cell_pos(0, 10)[1] or p.rect.bottom == S.cell_pos(0, 13)[1]
    landed = p.rect.bottom
    step(w, 60, {"down"})
    assert p.rect.bottom == landed
    step(w, 1)
    step(w, 1, {"down"})                             # nueva pulsación: baja otra
    step(w, 120)
    assert p.rect.bottom > landed


def test_down_does_nothing_on_floor_or_solid_block():
    w = World(1, seed=1)
    for e in w.enemies:
        e.alive = False
    p = w.player
    step(w, 10)
    y = p.rect.y
    step(w, 1, {"down"})
    step(w, 30)
    assert p.rect.y == y and p.rect.bottom == S.FLOOR_Y   # el suelo no se atraviesa

    from pygame import Rect
    block = Rect(*S.cell_pos(4, 14), S.TILE, S.TILE)
    w.solids.append(block)
    p.place(block.x + 6, block.top - p.rect.height)
    step(w, 10)
    step(w, 1, {"down"})
    step(w, 30)
    assert p.rect.bottom == block.top                      # ni los bloques sólidos


def test_down_in_the_air_does_nothing_special():
    w, p, top = _standing_on_platform(10, 4)
    step(w, 1, {"jump"})
    step(w, 5)
    assert not p.on_ground
    step(w, 1, {"down"})
    assert p.drop_t == 0
    for _ in range(120):
        step(w, 1)
        if p.on_ground:
            break
    assert p.rect.bottom == top                            # vuelve a aterrizar en ella


def test_down_key_and_button_exist():
    import pygame
    from bubblequest.controls import BUTTONS, KEYS
    assert pygame.K_DOWN in KEYS["down"]
    assert list(BUTTONS) == ["left", "right", "down", "jump", "bubble"]
    rects = list(BUTTONS.values())
    assert all(a.right < b.left for a, b in zip(rects, rects[1:]))   # sin solaparse
    assert rects[-1].right <= S.LOGICAL_W - 5



# --- salto corto y doble pulsación ---

def _jump_height(presses):
    w = World(1, seed=1)
    for e in w.enemies:
        e.alive = False
    p = w.player
    step(w, 10)
    y0 = top = p.rect.bottom
    for f in range(90):
        step(w, 1, {"jump"} if f in presses else ())
        top = min(top, p.rect.bottom)
    return y0 - top


def test_single_press_jumps_half_height():
    full = _jump_height({0, 8})
    single = _jump_height({0})
    assert single == pytest.approx(full / 2, abs=4)
    assert single < 3 * S.TILE                   # no llega a la plataforma de 3 filas


@pytest.mark.parametrize("second", [3, 8, 14, 18, 24])
def test_double_press_reaches_current_full_height_whenever_pressed(second):
    h = _jump_height({0, second})
    assert h == pytest.approx(S.JUMP_FULL_H, abs=6)   # misma altura que el salto de antes
    assert h > 3 * S.TILE                             # llega a la plataforma de 3 filas


def test_no_triple_jump_and_no_double_without_first():
    assert _jump_height({0, 8, 16, 24}) == _jump_height({0, 8})
    # Cayendo de una plataforma (sin haber saltado) la pulsación no da impulso extra
    w, p, top = _standing_on_platform(10, 4)
    step(w, 1, {"down"})
    step(w, 8)
    vy = p.vy
    step(w, 1, {"jump"})
    assert p.vy >= vy                            # sigue cayendo


def test_jumps_reset_after_landing():
    w = World(1, seed=1)
    for e in w.enemies:
        e.alive = False
    p = w.player
    step(w, 10)
    double_jump(w)
    for _ in range(120):
        step(w, 1)
        if p.on_ground:
            break
    assert p.jumps == 0
    double_jump(w)
    assert p.jumps == 2


def test_can_shoot_while_in_the_air():
    w = World(1, seed=1)
    for e in w.enemies:
        e.alive = False
    step(w, 10)
    step(w, 1, {"jump"})
    step(w, 4)
    assert not w.player.on_ground
    step(w, 1, {"bubble"})
    assert w.bubbles



# --- ataque normal (mitad de alcance) y súper ataque (alcance de antes, doble recarga) ---

def _attack_and_finish(w, e, p):
    p.invuln = 99
    for _ in range(300):
        step(w, 1)
        if e.attack is not None:
            break
    kind = "super" if e.super_attack else "normal"
    longest = 0
    while e.attack is not None:
        r = e.attack_rect()
        if r is not None:
            longest = max(longest, r.width)
        step(w, 1)
    return kind, longest, e.cooldown


def test_tongue_normal_attack_reaches_half_and_same_recharge():
    w, e, p = _duel(TongueEnemy, gap=40)
    kind, longest, cooldown = _attack_and_finish(w, e, p)
    assert kind == "normal"
    assert longest <= S.TONGUE_REACH_NORMAL == S.TONGUE_RANGE / 2
    assert cooldown == pytest.approx(S.TONGUE_COOLDOWN, abs=0.05)


def test_tongue_super_attack_reaches_full_range_with_double_recharge():
    w, e, p = _duel(TongueEnemy, gap=80)
    kind, longest, cooldown = _attack_and_finish(w, e, p)
    assert kind == "super"
    assert longest > S.TONGUE_REACH_NORMAL and longest <= S.TONGUE_RANGE
    assert cooldown == pytest.approx(S.TONGUE_COOLDOWN * 2, abs=0.05)


def test_laser_normal_reaches_half_and_same_recharge():
    w, e, p = _duel(LaserEnemy, gap=120)
    kind, longest, cooldown = _attack_and_finish(w, e, p)
    assert kind == "normal"
    assert longest <= S.LASER_REACH_NORMAL
    assert cooldown == pytest.approx(S.LASER_RECHARGE, abs=0.05)


def test_laser_super_reaches_wall_with_double_recharge():
    w, e, p = _duel(LaserEnemy, gap=220)
    kind, longest, cooldown = _attack_and_finish(w, e, p)
    assert kind == "super"
    assert longest > S.LASER_REACH_NORMAL
    assert cooldown == pytest.approx(S.LASER_RECHARGE * 2, abs=0.05)


def test_player_just_beyond_normal_reach_is_safe_from_normal_tongue():
    """Si el enemigo usara siempre el ataque normal, a 70 px la lengua no llegaría."""
    w, e, p = _duel(TongueEnemy, gap=70)
    e.attack, e.attack_t, e.super_attack = "tongue", S.TONGUE_OUT, False
    e._measure_reach(w.solids)
    assert not e.attack_rect().colliderect(p.rect)
    e.super_attack = True
    assert e.attack_rect().colliderect(p.rect)


def test_super_attack_survives_save():
    from bubblequest import savegame
    from bubblequest.levels import index_of
    w = World(index_of(8), seed=1)            # nivel con enemigos azules propios
    e = enemy_of(w, LaserEnemy)
    e.attack, e.super_attack = "fire", True
    r = savegame.restore(savegame.snapshot(w))
    assert r.enemies[w.enemies.index(e)].super_attack


# --- daño: contacto medio corazón, ataque uno entero ---

def test_attack_takes_a_full_heart_and_always_kills():
    w = World(1, lives=3, seed=1)
    w.hit_player(S.DAMAGE_ATTACK)
    assert w.lives == 2 and w.state == "dying"


def test_attack_after_contact_takes_half_of_two_hearts():
    """Con un corazón a medias, un ataque quita esa mitad y la mitad del siguiente."""
    w = World(1, lives=3, seed=1)
    w.hit_player(S.DAMAGE_TOUCH, source=w.enemies[0])
    assert w.lives == 2.5 and w.state == "playing"
    w.player.invuln = 0
    w.hit_player(S.DAMAGE_ATTACK)
    assert w.lives == 1.5 and w.state == "dying"
    _until_not_dying(w)
    assert w.state == "playing" and w.lives == 1.5        # reaparece con 1 y medio


def test_contact_pushes_player_away_from_enemy():
    w = World(1, lives=3, seed=1)
    e = w.enemies[0]
    p = w.player
    step(w, 5)
    e.direction = 1
    e.place(p.rect.x + 20, p.rect.y)                     # enemigo a la derecha
    e.jump_cd = 99
    x0 = p.rect.x
    step(w, 1)
    assert w.lives == 2.5
    step(w, 8)
    assert p.rect.x < x0                                 # empujado hacia la izquierda
    assert p.invuln > 0


def test_tongue_hit_is_an_attack_not_a_touch():
    w, e, p = _duel(TongueEnemy, gap=40)
    lives = w.lives
    for _ in range(30):
        step(w, 1)
        if w.lives != lives:
            break
    assert w.lives == lives - S.DAMAGE_ATTACK and w.state == "dying"


def test_half_hearts_survive_save():
    from bubblequest import savegame
    w = World(2, lives=1.5, seed=1)
    r = savegame.restore(savegame.snapshot(w))
    assert r.lives == 1.5


# --- +1 corazón al superar un nivel ---

def _win_now(w):
    for e in w.enemies:
        e.alive = False
    w.player.place(*w.star.rect.topleft)
    step(w, 1)
    assert w.state == "won"


def test_completing_a_level_gives_a_heart():
    w = World(1, lives=1.5, seed=1)
    _win_now(w)
    assert w.lives == 2.5 and w.hearts_gained == 1


def test_level_heart_capped_at_max_in_normal_and_easy():
    w = World(1, lives=3, seed=1)
    _win_now(w)
    assert w.lives == 3 and w.hearts_gained == 0
    w = World(1, lives=5, seed=1, difficulty="easy")
    _win_now(w)
    assert w.lives == 5


def test_hard_starts_with_two_and_can_reach_three():
    w = World(1, seed=1, difficulty="hard")
    assert w.lives == 2 and w.max_lives == 3
    _win_now(w)
    assert w.lives == 3
    w2 = World(2, lives=w.lives, seed=1, difficulty="hard")
    _win_now(w2)
    assert w2.lives == 3                       # nunca más de 3


def test_medkit_can_also_reach_three_in_hard():
    from bubblequest.levels import index_of
    w = World(index_of(5), lives=2, seed=1, difficulty="hard")
    for e in w.enemies:
        e.alive = False
    m = w.medkits[0]
    w.player.place(m.rect.x, m.rect.y)
    step(w, 1)
    assert w.lives == 3


def test_tutorial_gives_no_heart():
    w = World(0, lives=2, seed=1)
    _win_now(w)
    assert w.lives == 2 and w.hearts_gained == 0


def test_heart_carries_over_to_next_level_and_save(tmp_path):
    from bubblequest import savegame
    w = World(1, lives=2, seed=1)
    _win_now(w)
    data = savegame.snapshot(w)                # al cerrar tras ganar: inicio del siguiente
    assert data["lives"] == 3
    assert savegame.restore(data).lives == 3


def test_points_popup_has_thousands_separator():
    w = World(1, seed=1)
    w.popup(10, 10, 5000, S.GOLD)
    assert w.popups[-1][3] == "+5.000"
