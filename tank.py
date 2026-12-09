# -*- coding: utf-8 -*-
"""
Танк: «танковое» управление, стрельба, броня, бонусы.
Скорость считается честно: скорость шасси * (1 - вес корпуса)
* множитель дула * множитель перка. Хотели имбу? Их нет.
"""
import math
import itertools
import random
import pygame
from settings import (CHASSIS, HULL, WEAPONS, PERKS, ELEMENTS, CURSES, BLESSINGS,
                      TANK_RADIUS, BULLET_DAMAGE, BULLET_BOUNCES,
                      PU_SHIELD_TIME, PU_BOOST_TIME, PU_TRIPLE_SHOTS, PU_REPAIR_HP,
                      PU_RAPID_TIME, PU_RAPID_MULT,
                      BOOST_MULT, BOOST_PERK_KEY, BOOST_PERK_MULT,
                      FIRE_TIME, FIRE_DPS,
                      EARTH_TIME, EARTH_MULT, SHOCK_TIME, SHOCK_MULT,
                      AIR_PUSH, WATER_CLEAR_DMG, WATER_SLOW_TIME,
                      ICE_TIME, ICE_IMMUNE_T, POISON_TIME, POISON_DPS,
                      PU_MINE_CARRY, BARRIER_MAX,
                      TURRET_CARRY, HE_MAX_CARRY, HE_CHARGES_PICKUP,
                      SHELL_TYPES, SHELL_AP_RELOAD_MULT,
                      SHELL_STAR_DAMAGE_MULT,
                      WALL_TIER_ORDER, WALL_CARRY, WALL_BONUS_GIVE,
                      GHOST_ALPHA, GHOST_SELF_ALPHA,
                      GHOST_VISIBLE_TIME, GHOST_CLOAK_TIME,
                      NITRO_SPEED_MULT, NITRO_ARMOR_DOWN, NITRO_CD,
                      TP_CD)
from bullet import Bullet, ELEMENT_COLORS

# уникальный номер команды для каждого танка по умолчанию (FFA — все чужие);
# в командных режимах игра перезаписывает team на общий номер стороны
_TEAM_SEQ = itertools.count(1)


class Tank:
    def __init__(self, x, y, angle, chassis_key, hull_key, color,
                 weapon_key="standard", perk_key="none", element_key="none",
                 curses=(), blessings=(), extra_mods=None,
                 scale=1.0, display_name=None, shell_type="std"):
        self.x = float(x)
        self.y = float(y)
        self.angle = float(angle)  # градусы, 0 = вправо, по часовой
        self.ch_key, self.hull_key = chassis_key, hull_key
        self.wpn_key, self.perk_key = weapon_key, perk_key
        self.element_key = element_key      # основная стихия (часть сборки)
        # v2.2: НЕСКОЛЬКО стихий на одном танке (консоль выдаёт «Огонь» и
        # «Воду» одному танку); каждый снаряд получает случайную из них
        self.element_keys = [element_key] if element_key != "none" else []
        self.chassis = CHASSIS[chassis_key]
        self.hull = HULL[hull_key]
        self.weapon = WEAPONS[weapon_key]
        self.perk = PERKS[perk_key]
        self.elem = ELEMENTS[element_key]
        # жребий: проклятья и облегчения (только у игрока, берутся в ангаре)
        self.curses_keys = tuple(curses)
        self.blessings_keys = tuple(blessings)
        self.mods = {"hp_mult": 1.0, "speed_mult": 1.0, "reload_mult": 1.0,
                     "spread_deg": 0.0, "bullet_speed_mult": 1.0,
                     "turn_mult": 1.0, "boost_mult": 1.0, "damage_mult": 1.0}
        for _table, _keys in ((CURSES, self.curses_keys),
                              (BLESSINGS, self.blessings_keys)):
            for _key in _keys:
                for _f, _v in _table[_key]["mods"].items():
                    if _f == "spread_deg":
                        self.mods[_f] += _v
                    else:
                        self.mods[_f] *= _v
        # эффекты НА ВРАГА: готовый словарь модов (баффы/дебаффы боту)
        if extra_mods:
            for _f, _v in extra_mods.items():
                if _f == "spread_deg":
                    self.mods[_f] += _v
                else:
                    self.mods[_f] *= _v
        self.color = color
        self.light = tuple(min(c + 100, 255) for c in color)
        # v2.2: команда (уникальна по умолчанию), неуязвимость (спецфлаг),
        # масштаб (БОСС вдвое крупнее) и имя в HUD («СОЮЗНИК», «БОСС»)
        self.team = next(_TEAM_SEQ)
        self.immune = False           # флаг неуязвимости (спецрежимы/консоль)
        self._immune_cd = 0.0         # чтобы «НЕУЯЗВИМ» не спамило каждый кадр
        self.scale = float(scale)
        self.radius = TANK_RADIUS * self.scale
        self.display_name = display_name
        self.max_hp = max(20, int(round(self.hull["hp"] * self.perk["hp_mult"]
                                        * self.mods["hp_mult"])))
        self.hp = self.max_hp
        self.armor = self.chassis["armor"]  # сглаживание урона
        self.cooldown = 0.0
        self.alive = True
        self.flash = 0.0          # белая вспышка при получении урона
        self._stuck = 0.0         # бот: застрял ли у стены
        # обойма (для спарки): сколько снарядов осталось до полной перезарядки
        self.mag_size = self.weapon["mag"]
        self.mag_ammo = self.mag_size
        # активные бонусы
        self.shield_t = 0.0
        self.boost_t = 0.0
        self.triple = 0
        self.rapid_t = 0.0        # скорострел
        self.frozen_t = 0.0       # ЭМИ-заморозка / лёд
        self.ice_immune_t = 0.0   # v2.3: после оттаивания лёд не берёт (фикс пулемёт+лёд)
        self.laser_charges = 0    # заряды лазера
        # негативные эффекты от стихий врага (свою стихию мы зарядили в ангаре)
        self.burn_t = 0.0         # поджог: тикает уроном, броня не спасает
        self._burn_tick = 0.0
        self.mud_t = 0.0          # земля: вязнет
        self.shock_t = 0.0        # ток: мотор вполсилы
        self.poison_t = 0.0       # яд: травится, броня не спасает
        self._poison_tick = 0.0
        # рикошеты: базовое число + бонус перка «Рикошет»
        self.bullet_bounces = BULLET_BOUNCES + int(self.perk.get("bounces", 0))
        # ручные бустеры: мины, стены-барьеры, турели, ЭМИ-заряды и
        # разрывные снаряды носятся в боекомплекте (v2.9)
        self.mine_carried = 0
        # v3.2: стены носятся ПО ЯРУСАМ: обычные («СТЕНА»), прочные,
        # очень прочные и невероятно прочные. barrier_charges — свойство
        # над wall_charges["std"]: старый код (билды, бонусы, тесты)
        # продолжает работать без изменений.
        self.wall_charges = {tier: 0 for tier in WALL_TIER_ORDER}
        self.turret_charges = 0    # турели (R) — бонус «Т» или билд «Турельщик»
        self.emp_charges = 0       # носимые ЭМИ-заряды (X) — билд «Связист»
        self.he_shots = 0          # разрывные снаряды — бонус «Р» или билд
        self.nova_charges = 0      # v3.1: «Круговой ад» (V) — только билд,
        # одноразовый залп из NOVA_SHELLS снарядов во все стороны
        self.kamikaze_charges = 0  # v3.9: «Камикадзе» (B) — только билд,
        # одноразовый шквал: KAMI_WAVES волны по KAMI_WAVE_SHELLS снарядов,
        # после третьей волны танк гибнет
        self.kami_waves = 0        # волн осталось в текущем шквале (0 — нет)
        self.kami_wave_t = 0.0     # таймер до следующей волны шквала
        self.kami_circle = True    # v3.9.2: форма шквала — КРУГ (360°) или
        # ВЕЕР (сектор по курсу); выбирается в ангаре, игра проставит
        self.cone_charges = 0      # v3.10: «Конус» (C) — только билд,
        # одноразовый залп конусом вперёд выбранным снарядом и стихией
        self.wave_charges = 0      # v3.10: «Волна» (Z) — только билд,
        # v3.11: одноразовое КОЛЬЦО из снарядов (переделано с ударной волны)
        # v3.11: «ПРИЗРАК» (билд) — пассивная маскировка циклом: cloak_t > 0
        # — скрытен остаток; cloak_cd — сколько ещё ВИДЕН до ухода в тень
        self.ghost_on = False
        self.cloak_t = 0.0
        self.cloak_cd = 0.0
        self.is_player = False     # v3.11: призрак-игрок видит себя ярче
        # v3.12: «НИТРО» (билд) — форсаж по F1: nitro_t > 0 — горит
        # (скорость xNITRO_SPEED_MULT, броня слабее на NITRO_ARMOR_DOWN);
        # nitro_cd — перезарядка кнопки. Включение платит NITRO_HP_COST HP
        self.nitro_on = False
        self.nitro_t = 0.0
        self.nitro_cd = 0.0
        self._nitro_was_on = False  # форсаж горел на прошлом тике (для кулдауна)
        # v3.15: «ТЕЛЕПОРТ» (билд) — прыжок по F3 с ВЫБОРОМ точки в
        # квадрате 5x5 плиток вокруг танка (сам выбор живёт в Game,
        # там же замер мира); tp_cd — перезарядка навыка
        self.tp_on = False
        self.tp_cd = 0.0
        # v3.16: «МАГНИТ» (билд) — поле притяжения по F4: magnet_t > 0 —
        # поле тянет ЛЕЖАЩИЕ бонусы и ящики авиазброса (логика стягивания
        # в game._magnet_step); magnet_cd — перезарядка навыка
        self.magnet_on = False
        self.magnet_t = 0.0
        self.magnet_cd = 0.0
        # v3.17: «ДРОН» / «МИНИ-ТАНК» (билды-компаньоны) — какой СПУТНИК
        # жить при танке (None — билд без компаньона); сама сущность
        # живёт в game.companions (game._spawn_companion)
        self.comp_kind = None
        # v3.0: ТИП СНАРЯДА (std/he/ap/fire) — чем стреляет главное орудие;
        # у игрока выбирается в ангаре, ботам выдаётся случайный
        self.shell_type = shell_type if shell_type in SHELL_TYPES else "std"
        # v3.0: имя стартового билда (для HUD-статусов) — заполнит игра
        self.build_name = None
        # v3.4: ПРИКАЗ КОМАНДИРА — None (свободен) / "hold" (держать
        # позицию) / "follow" (идти за командиром). order_t > 0 — приказ
        # вражеского командира с таймером; приказы игрока постоянные (0).
        self.order = None
        self.order_xy = None       # где встал, когда получил «держать»
        self.order_t = 0.0
        self.is_commander = False  # v3.4: командир стороны (звезда ★)
        self._sprite = self._make_sprite()
        if self.scale != 1.0:
            self._sprite = pygame.transform.smoothscale(
                self._sprite, (int(64 * self.scale), int(50 * self.scale)))

    # ----- v3.2: стены по ярусам -----
    @property
    def barrier_charges(self):
        """Сколько ОБЫЧНЫХ стен в боекомплекте (совместимость с v2.9-v3.1.1:
        билды, бонусы и тесты продолжают читать/писать старое поле)."""
        return self.wall_charges.get("std", 0)

    @barrier_charges.setter
    def barrier_charges(self, v):
        self.wall_charges["std"] = max(0, int(v))

    # ----- v3.11: «ПРИЗРАК» -----
    @property
    def cloaked(self):
        """Танк СКРЫТЕН прямо сейчас (билд «Призрак»): cloak_t тикает.
        Скрытого игнорируют боты (_pick_target) и турели (aim)."""
        return self.ghost_on and self.cloak_t > 0.0

    def wall_total(self):
        """Стен всех ярусов в боекомплекте."""
        return sum(self.wall_charges.values())

    def next_wall_tier(self):
        """Какой ярус уйдёт следующим при установке по Q: сначала обычные,
        потом прочные, очень прочные и невероятно прочные (или None)."""
        for tier in WALL_TIER_ORDER:
            if self.wall_charges.get(tier, 0) > 0:
                return tier
        return None

    def consume_wall(self, tier):
        if self.wall_charges.get(tier, 0) > 0:
            self.wall_charges[tier] -= 1

    def give_walls(self, tier, n):
        """Выдать n стен яруса tier (бонус, билд, комплект ШТУРМА)."""
        if tier not in self.wall_charges:
            return
        cap = WALL_CARRY.get(tier, 4)
        self.wall_charges[tier] = min(self.wall_charges[tier] + n, cap)

    # ----- характеристики с учётом бонусов, дула и перка -----
    @property
    def speed(self):
        if self.frozen_t > 0:
            return 0.0
        s = self.chassis["speed"] * (1.0 - self.hull["weight"]
                                     * self.chassis.get("wmult", 1.0))
        s *= self.weapon["move_mult"] * self.perk["speed_mult"]
        s *= self.mods["speed_mult"]        # жребий: форсаж или ржавые гусеницы
        if self.mud_t > 0:
            s *= EARTH_MULT     # увяз в земле
        if self.shock_t > 0:
            s *= SHOCK_MULT     # ток: мотор вполсилы
        if self.boost_t > 0:
            # правило турбо: с перком «Гонец» ускорение слабее,
            # без перка — турбо работает как обычно; жребий может
            # ослабить (Текущий бак) или усилить (Гоночный бак) турбо
            s *= (BOOST_PERK_MULT if self.perk_key == BOOST_PERK_KEY
                  else BOOST_MULT) * self.mods["boost_mult"]
        if self.nitro_t > 0:
            s *= NITRO_SPEED_MULT   # v3.12: форсаж «НИТРО» (F1)
        return s

    @property
    def turn_speed(self):
        t = (self.chassis["turn"] * self.perk["turn_mult"]
             * self.mods["turn_mult"])   # градусов/сек; жребий: Юркость и др.
        if self.shock_t > 0:
            t *= SHOCK_MULT
        return t

    @property
    def reload_time(self):
        r = (self.hull["reload"] * self.weapon["reload_mult"]
             * self.perk["reload_mult"] * self.mods["reload_mult"])
        if self.shell_type == "ap":
            r *= SHELL_AP_RELOAD_MULT   # v3.0: бронебойный заряжается дольше
        if self.rapid_t > 0:
            r *= PU_RAPID_MULT
        return r

    # ----- неоновый спрайт (рисуется один раз, вращается каждый кадр) -----
    def _make_sprite(self):
        s = pygame.Surface((64, 50), pygame.SRCALPHA)
        glow = pygame.Surface((64, 50), pygame.SRCALPHA)
        pygame.draw.rect(glow, (*self.color, 55), (6, 2, 48, 46), border_radius=10)
        pygame.draw.rect(glow, (*self.color, 90), (10, 6, 40, 38), border_radius=8)
        s.blit(glow, (0, 0))
        # гусеницы
        pygame.draw.rect(s, (52, 58, 84), (10, 2, 38, 10), border_radius=3)
        pygame.draw.rect(s, (52, 58, 84), (10, 38, 38, 10), border_radius=3)
        for i in range(4):
            pygame.draw.line(s, (30, 34, 52), (14 + i * 9, 3), (14 + i * 9, 11), 2)
            pygame.draw.line(s, (30, 34, 52), (14 + i * 9, 39), (14 + i * 9, 47), 2)
        # корпус
        pygame.draw.rect(s, self.color, (14, 10, 32, 30), border_radius=6)
        pygame.draw.rect(s, self.light, (18, 14, 24, 22), 2, border_radius=5)
        # ствол(ы) — вид зависит от выбранного дула (смотрят вправо)
        if self.wpn_key == "twin":
            # спарка: два тонких ствола друг над другом
            pygame.draw.rect(s, self.light, (42, 18, 20, 5), border_radius=2)
            pygame.draw.rect(s, self.light, (42, 27, 20, 5), border_radius=2)
            pygame.draw.rect(s, self.color, (39, 16, 7, 18), border_radius=2)
        elif self.wpn_key == "long":
            # дальняя: длинный толстый ствол с раструбом
            pygame.draw.rect(s, self.light, (44, 22, 26, 7), border_radius=2)
            pygame.draw.rect(s, self.light, (66, 21, 5, 9), border_radius=1)
            pygame.draw.rect(s, self.color, (41, 19, 7, 13), border_radius=2)
        elif self.wpn_key == "shotgun":
            # дробовик: короткий широкий ствол с раструбом-чашей
            pygame.draw.rect(s, self.light, (42, 20, 18, 10), border_radius=2)
            pygame.draw.rect(s, self.light, (58, 16, 7, 18), border_radius=2)
            pygame.draw.rect(s, self.color, (39, 17, 7, 16), border_radius=2)
        elif self.wpn_key == "rapidgun":
            # пулемёт: тонкий длинный ствол с коробом-магазином
            pygame.draw.rect(s, self.light, (42, 23, 26, 4), border_radius=1)
            pygame.draw.rect(s, self.light, (48, 14, 10, 8), border_radius=2)
            pygame.draw.rect(s, self.color, (39, 20, 7, 10), border_radius=2)
        elif self.wpn_key == "howitzer":
            # гаубица: очень толстый короткий ствол с дульным тормозом
            pygame.draw.rect(s, self.light, (42, 18, 26, 14), border_radius=3)
            pygame.draw.rect(s, self.light, (64, 15, 5, 20), border_radius=1)
            pygame.draw.rect(s, self.color, (38, 15, 8, 20), border_radius=2)
        elif self.wpn_key == "rail":
            # v3.19 рельса: длинный тонкий ствол с двумя катушками-ускорителями
            pygame.draw.rect(s, self.light, (42, 23, 28, 4), border_radius=1)
            pygame.draw.rect(s, (170, 255, 255), (48, 20, 4, 10), border_radius=1)
            pygame.draw.rect(s, (170, 255, 255), (58, 20, 4, 10), border_radius=1)
            pygame.draw.rect(s, self.color, (39, 20, 7, 10), border_radius=2)
        elif self.wpn_key == "mortar":
            # v3.19 мортира: короткая жирная труба с широкой дул-чашей
            pygame.draw.rect(s, self.light, (42, 18, 20, 14), border_radius=3)
            pygame.draw.rect(s, self.light, (60, 15, 6, 20), border_radius=2)
            pygame.draw.rect(s, self.color, (38, 16, 8, 18), border_radius=2)
        elif self.wpn_key == "seeker":
            # v3.19 охотник: пусковая труба ракет — короб с прицельным ящиком
            pygame.draw.rect(s, self.light, (42, 19, 22, 12), border_radius=2)
            pygame.draw.rect(s, (255, 150, 60), (46, 15, 9, 5), border_radius=1)
            pygame.draw.rect(s, self.color, (38, 17, 8, 16), border_radius=2)
        else:
            pygame.draw.rect(s, self.light, (44, 22, 19, 7), border_radius=2)
            pygame.draw.rect(s, self.color, (41, 19, 7, 13), border_radius=2)
        # стихия: цветной ореол на срезе ствола — видно, чем стреляем
        # (несколько стихий от консоли — рисуем ореолы в ряд)
        for i, ek in enumerate(self.element_keys[:3]):
            col = ELEMENT_COLORS.get(ek)
            if col is None:
                continue
            cx0 = 62 - i * 7
            pygame.draw.circle(s, col, (cx0, 25), 3)
            pygame.draw.circle(s, col, (cx0, 25), 6, 1)
        return s

    # ----- движение -----
    def control(self, dt, arena, forward=0, turn=0, tanks=()):
        """forward: 1 вперёд / -1 назад; turn: 1 по часовой / -1 против."""
        if not self.alive or self.frozen_t > 0:
            return
        self.angle = (self.angle + turn * self.turn_speed * dt) % 360
        ox, oy = self.x, self.y
        if forward:
            step = self.speed * dt * forward
            nx = self.x + math.cos(math.radians(self.angle)) * step
            ny = self.y + math.sin(math.radians(self.angle)) * step
            # раздельная проверка осей — танк «скользит» вдоль стен
            if not arena.circle_collides(nx, self.y, self.radius):
                self.x = nx
            if not arena.circle_collides(self.x, ny, self.radius):
                self.y = ny
        # застревание (использует бот, чтобы отъезжать от стен)
        moved = math.hypot(self.x - ox, self.y - oy)
        if forward == 1 and moved < self.speed * dt * 0.35:
            self._stuck += dt
        else:
            self._stuck = 0.0
        # расталкивание танков
        for o in tanks:
            if o is self or not o.alive or not self.alive:
                continue
            dx, dy = self.x - o.x, self.y - o.y
            d = math.hypot(dx, dy)
            min_d = self.radius + o.radius
            if 0 < d < min_d:
                push = (min_d - d) / 2
                px, py = dx / d * push, dy / d * push
                if not arena.circle_collides(self.x + px, self.y + py, self.radius):
                    self.x += px
                    self.y += py
                if not arena.circle_collides(o.x - px, o.y - py, o.radius):
                    o.x -= px
                    o.y -= py

    # ----- стрельба -----
    def try_shoot(self, bullets, effects, sounds):
        if not self.alive or self.cooldown > 0 or self.frozen_t > 0:
            return
        if self.cloak_t > 0:
            # v3.11 «ПРИЗРАК»: выстрел РАСКРЫВАЕТ маскировку — цикл заново
            self.cloak_t = 0.0
            self.cloak_cd = GHOST_VISIBLE_TIME
        rad = math.radians(self.angle)
        mx = self.x + math.cos(rad) * (self.radius + 14)
        my = self.y + math.sin(rad) * (self.radius + 14)
        angles = [self.angle]
        if self.triple > 0:
            angles = [self.angle - 12, self.angle, self.angle + 12]
            self.triple -= 1
        # Дробовик: залп из нескольких дробин с разбросом;
        # Пулемёт: одиночные снаряды с лёгким джиттером ствола
        pellets = int(self.weapon.get("pellets", 1))
        jitter = self.weapon.get("pellet_spread", 0.0)
        if pellets > 1:
            angles = [a + random.uniform(-jitter, jitter)
                      for a in angles for _ in range(pellets)]
        elif jitter:
            angles = [a + random.uniform(-jitter, jitter) for a in angles]
        # стихия из ангара заряжает КАЖДЫЙ снаряд: цена — часть урона
        dmg = (BULLET_DAMAGE * self.weapon["damage_mult"]
               * self.elem["damage_mult"] * self.mods["damage_mult"])
        spd = (self.weapon["speed_mult"] * self.elem["speed_mult"]
               * self.mods["bullet_speed_mult"])
        # v3.0 ТИП СНАРЯДА: множители урона/скорости, свой элемент,
        # у бронебойного нет рикошетов (он пробивает, а не отскакивает)
        shell = self.shell_type
        sc = SHELL_TYPES.get(shell)
        if sc:
            dmg *= {"he": 0.80, "ap": 1.30, "fire": 0.85,
                    "star": SHELL_STAR_DAMAGE_MULT}.get(shell, 1.0)
            if shell == "ap":
                spd *= 1.30
        # v2.9 РАЗРЫВНЫЕ: один заряд — один ВЫСТРЕЛ. Разрывным становится
        # ЦЕНТРАЛЬНЫЙ снаряд залпа (у дробовика — первая дробина, у веера —
        # центральный): иначе дробовик с осколками превращается в артобстрел.
        # С v3.0 тип «РАЗРЫВНОЙ» делает разрывным каждый выстрел без зарядов.
        he = self.he_shots > 0 or shell == "he"
        if self.he_shots > 0:
            self.he_shots -= 1
        # несколько стихий (консоль): каждый снаряд получает случайную из них;
        # зажигательный снаряд ВСЕГДА огненный (это его суть)
        if shell == "fire":
            elem = "fire"
        else:
            elem = random.choice(self.element_keys) if self.element_keys else None
        # «Разбитый прицел» разбрасывает снаряды, «Твёрдые руки» лечат прицел
        sp = max(0.0, self.mods["spread_deg"])
        # v3.19 «ТРИ СТВОЛА»: у Рельсы/Мортиры/Охотника СВОЙ тип снаряда
        # (болт / навесной / ракета) — ведёт себя и рисуется по-своему;
        # такие снаряды не рикошетят (болт втыкается, мортирный падает,
        # ракета взрывается — отскоки им не положены)
        kind = self.weapon.get("kind")
        for i, a in enumerate(angles):
            if sp > 0:
                a = a + random.uniform(-sp, sp)
            bullets.append(Bullet(mx, my, a, self, damage=dmg, speed_mult=spd,
                                  element=elem,
                                  bounces=(0 if (shell == "ap" or kind)
                                           else self.bullet_bounces),
                                  big=self.weapon.get("bigshot", False),
                                  he=(he and i == 0), shell=shell,
                                  star=(shell == "star" and i == 0),
                                  kind=kind))
        # обойма: пока есть второй снаряд — короткая пауза, потом полная перезарядка
        if self.mag_ammo > 1:
            self.mag_ammo -= 1
            self.cooldown = self.weapon["mag_cd"] * (PU_RAPID_MULT if self.rapid_t > 0 else 1.0)
        else:
            self.mag_ammo = self.mag_size
            self.cooldown = self.reload_time
        effects.burst(mx, my, self.light, 5, 130, 0.18, 3)
        sounds.play("shoot")

    # ----- урон и бонусы -----
    def _die(self, effects, sounds):
        self.hp = 0
        self.alive = False
        effects.burst(self.x, self.y, self.color, 42, 430, 0.9, 6)
        effects.burst(self.x, self.y, (255, 255, 255), 16, 260, 0.6, 4)
        effects.ring(self.x, self.y, self.color, 100, 0.5)
        effects.shake(9, 0.4)
        sounds.play("explode")

    def take_damage(self, dmg, effects, sounds, pierce=False):
        """pierce=True (v3.0, бронебойный снаряд): броня НЕ сглаживает урон."""
        if not self.alive:
            return
        if self.immune:
            # неуязвимость (спецфлаг, v2.5 — грейса больше нет): урон не проходит
            if self._immune_cd <= 0:
                self._immune_cd = 0.7
                effects.float_text(self.x, self.y - 50, "НЕУЯЗВИМ", (190, 205, 255))
            return
        if self.shield_t > 0:
            dmg *= 0.4
        # v3.12: пока горит НИТРО, броня слабее на NITRO_ARMOR_DOWN
        # (ниже нуля не падает; бронебойный броню игнорирует как раньше)
        arm = (max(0, self.armor - NITRO_ARMOR_DOWN)
               if self.nitro_t > 0 else self.armor)
        dmg = max(5, round(dmg - (0 if pierce else arm)))
        self.hp -= dmg
        self.flash = 0.12
        effects.float_text(self.x, self.y - 36, "-%d" % dmg, (255, 130, 130))
        if self.hp <= 0:
            self._die(effects, sounds)
        else:
            effects.burst(self.x, self.y, self.color, 6, 160, 0.3, 3)
            sounds.play("hit")

    # ----- эффекты стихий (получатель — этот танк) -----
    def apply_element(self, elem, vx, vy, arena, effects, sounds):
        """В нас попал элементальный снаряд. vx/vy — направление полёта."""
        if elem == "fire":
            self.burn_t = FIRE_TIME
            self._burn_tick = 0.0
            effects.float_text(self.x, self.y - 50, "ПОЖАР!", (255, 110, 0))
        elif elem == "earth":
            self.mud_t = EARTH_TIME
            effects.float_text(self.x, self.y - 50, "УВЯЗ!", (180, 130, 60))
        elif elem == "electric":
            self.shock_t = SHOCK_TIME
            effects.float_text(self.x, self.y - 50, "ТОК!", (255, 240, 110))
        elif elem == "ice":
            if self.ice_immune_t > 0:
                # v2.3: только что оттаял — очередь ледяных снарядов
                # (пулемёт + лёд) больше не скует повторно
                effects.float_text(self.x, self.y - 50, "НЕ СКУЕТСЯ",
                                   (150, 215, 235))
            elif self.frozen_t > 0:
                # уже заморожен: новые попадания лёд НЕ продлевают —
                # иначе пулемётная очередь держала в вечном льду
                effects.float_text(self.x, self.y - 50, "УЖЕ В ЛЬДУ",
                                   (150, 215, 235))
            else:
                self.frozen_t = ICE_TIME
                effects.float_text(self.x, self.y - 50, "ЛЁД!", (120, 255, 255))
        elif elem == "poison":
            self.poison_t = POISON_TIME
            self._poison_tick = 0.0
            effects.float_text(self.x, self.y - 50, "ЯД!", (150, 255, 60))
        elif elem == "water":
            washed = []
            if self.shield_t > 0: washed.append("щит")
            if self.boost_t > 0: washed.append("турбо")
            if self.rapid_t > 0: washed.append("скорострел")
            if self.triple > 0: washed.append("веер")
            if self.laser_charges > 0: washed.append("лазер")
            if self.burn_t > 0:
                washed.append("пожар")
                self.burn_t = 0.0      # ВОДА ТУШИТ ОГОНЬ (v2.2)
            self.shield_t = self.boost_t = self.rapid_t = 0.0
            self.triple = 0
            self.laser_charges = 0
            self.take_damage(WATER_CLEAR_DMG, effects, sounds)
            self.mud_t = max(self.mud_t, WATER_SLOW_TIME)   # мокрый — буксует
            msg = "СМЫТО: " + ", ".join(washed) if washed else "СМЫТО"
            effects.float_text(self.x, self.y - 50, msg, (80, 170, 255))
        elif elem == "air":
            sp = math.hypot(vx, vy) + 1e-6
            dx, dy = vx / sp * AIR_PUSH, vy / sp * AIR_PUSH
            step = 8.0
            n = int(AIR_PUSH / step)
            for _ in range(n):
                nx, ny = self.x + dx / n, self.y + dy / n
                if arena.circle_collides(nx, ny, self.radius):
                    break
                self.x, self.y = nx, ny
            effects.float_text(self.x, self.y - 50, "ПОРЫВ!", (190, 235, 255))

    def _burn_step(self, dt, effects, sounds):
        """Поджог: тикает уроном, броня не спасает. Неуязвимых не жжёт."""
        if self.burn_t <= 0 or not self.alive or self.immune:
            return
        self.burn_t -= dt
        self._burn_tick -= dt
        if self._burn_tick <= 0:
            self._burn_tick = 0.5
            self.hp -= FIRE_DPS * 0.5
            effects.burst(self.x, self.y, (255, 110, 0), 3, 90, 0.3, 2)
            if self.hp <= 0:
                self._die(effects, sounds)

    def _poison_step(self, dt, effects, sounds):
        """Яд: тикает уроном как пожар, но зелёным; броня не спасает."""
        if self.poison_t <= 0 or not self.alive or self.immune:
            return
        self.poison_t -= dt
        self._poison_tick -= dt
        if self._poison_tick <= 0:
            self._poison_tick = 0.5
            self.hp -= POISON_DPS * 0.5
            effects.burst(self.x, self.y, (150, 255, 60), 3, 80, 0.3, 2)
            if self.hp <= 0:
                self._die(effects, sounds)

    def heal(self, amount, effects):
        """Лечение (ремонт, вампиризм): выше максимума не лечим."""
        if not self.alive or amount <= 0:
            return
        before = self.hp
        self.hp = min(self.max_hp, self.hp + amount)
        if self.hp > before:
            effects.float_text(self.x, self.y - 50, "+%d" % (self.hp - before),
                               (120, 230, 150))

    def apply_powerup(self, kind):
        if kind == "shield":
            self.shield_t = PU_SHIELD_TIME
        elif kind == "boost":
            self.boost_t = PU_BOOST_TIME
        elif kind == "triple":
            self.triple = PU_TRIPLE_SHOTS
        elif kind == "repair":
            self.hp = min(self.max_hp, self.hp + PU_REPAIR_HP)
        elif kind == "rapid":
            self.rapid_t = PU_RAPID_TIME
        elif kind == "laser":
            self.laser_charges += 2
        elif kind == "mine":
            # мина больше не ставится сама — носим в боекомплекте (клавиша E)
            self.mine_carried = min(self.mine_carried + 1, PU_MINE_CARRY)
        elif kind == "barrier":
            self.wall_charges["std"] = min(self.wall_charges["std"] + 1,
                                           WALL_CARRY["std"])
        elif kind == "wall_strong":   # v3.2: прочная стена (8 выстрелов)
            self.give_walls("strong", WALL_BONUS_GIVE["strong"])
        elif kind == "wall_heavy":    # v3.2: очень прочная (12 выстрелов)
            self.give_walls("heavy", WALL_BONUS_GIVE["heavy"])
        elif kind == "wall_ultra":    # v3.2: невероятно прочная (16 выстрелов)
            self.give_walls("ultra", WALL_BONUS_GIVE["ultra"])
        elif kind == "turret":
            # v2.9: турель в боекомплекте (клавиша R)
            self.turret_charges = min(self.turret_charges + 1, TURRET_CARRY)
        elif kind == "he":
            # v2.9: разрывные снаряды — бонус даёт 6 разрывных выстрелов
            self.he_shots = min(self.he_shots + HE_CHARGES_PICKUP, HE_MAX_CARRY)

    def update(self, dt):
        self.cooldown = max(0.0, self.cooldown - dt)
        self.flash = max(0.0, self.flash - dt)
        self._immune_cd = max(0.0, self._immune_cd - dt)
        self.shield_t = max(0.0, self.shield_t - dt)
        self.boost_t = max(0.0, self.boost_t - dt)
        self.rapid_t = max(0.0, self.rapid_t - dt)
        self.nitro_t = max(0.0, self.nitro_t - dt)   # v3.12: НИТРО
        if self.nitro_t == 0.0 and self._nitro_was_on:
            self.nitro_cd = NITRO_CD   # форсаж сгорел — пошла перезарядка
        self._nitro_was_on = self.nitro_t > 0.0
        self.nitro_cd = max(0.0, self.nitro_cd - dt)
        self.tp_cd = max(0.0, self.tp_cd - dt)   # v3.15: ТЕЛЕПОРТ
        self.magnet_t = max(0.0, self.magnet_t - dt)   # v3.16: МАГНИТ
        self.magnet_cd = max(0.0, self.magnet_cd - dt)
        was_frozen = self.frozen_t > 0
        self.frozen_t = max(0.0, self.frozen_t - dt)
        if was_frozen and self.frozen_t <= 0.0:
            # только что оттаял: окно иммунитета к льду (v2.3)
            self.ice_immune_t = ICE_IMMUNE_T
        self.ice_immune_t = max(0.0, self.ice_immune_t - dt)
        self.mud_t = max(0.0, self.mud_t - dt)
        self.shock_t = max(0.0, self.shock_t - dt)
        self.burn_t = max(0.0, self.burn_t - dt)
        self.poison_t = max(0.0, self.poison_t - dt)

    # ----- отрисовка -----
    def draw(self, surf, ox=0, oy=0):
        if self.cloaked:
            # v3.11: скрытый призрак — еле заметный контур; сам игрок видит
            # себя ярче (GHOST_SELF_ALPHA), чужие призраки — тускло
            img = pygame.transform.rotate(self._sprite, -self.angle)
            img = img.copy()
            img.set_alpha(GHOST_SELF_ALPHA if self.is_player else GHOST_ALPHA)
            rect = img.get_rect(center=(int(self.x + ox), int(self.y + oy)))
            surf.blit(img, rect.topleft)
            return                      # статусы/вспышки призрака не рисуем
        img = pygame.transform.rotate(self._sprite, -self.angle)
        rect = img.get_rect(center=(int(self.x + ox), int(self.y + oy)))
        surf.blit(img, rect.topleft)
        cx, cy = int(self.x + ox), int(self.y + oy)
        if self.flash > 0:
            pygame.draw.circle(surf, (255, 255, 255), (cx, cy), self.radius + 3, 2)
        if self.shield_t > 0:
            pygame.draw.circle(surf, (90, 140, 255), (cx, cy), self.radius + 7, 2)
        if self.frozen_t > 0:
            pygame.draw.circle(surf, (160, 240, 255), (cx, cy), self.radius + 9, 2)
            pygame.draw.circle(surf, (160, 240, 255), (cx, cy), self.radius + 13, 1)
        elif self.ice_immune_t > 0:
            # тонкая тусклая окружность: оттаял, повторный лёд не берёт
            pygame.draw.circle(surf, (110, 175, 195), (cx, cy), self.radius + 9, 1)
        if self.burn_t > 0:
            pygame.draw.circle(surf, (255, 110, 0), (cx, cy), self.radius + 9, 2)
        if self.mud_t > 0:
            pygame.draw.circle(surf, (180, 130, 60), (cx, cy), self.radius + 7, 2)
        if self.shock_t > 0:
            pygame.draw.circle(surf, (255, 240, 110), (cx, cy), self.radius + 11, 1)
        if self.poison_t > 0:
            pygame.draw.circle(surf, (150, 255, 60), (cx, cy), self.radius + 11, 2)
