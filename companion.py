# -*- coding: utf-8 -*-
"""КОМПАНЬОНЫ (v3.17): верные СПУТНИКИ танка из билдов «ДРОН» и
«МИНИ-ТАНК» — по просьбе игрока: «добавь дроны. или добавь мини танки
которые помогают в бою и сделай это перком (хотя лучше чтоб можно было
выбрать танк или дрон) и да я уже сказал но повторю это будет перк».
ДВА перка на выбор: летающий ДРОН кружит вокруг хозяина и стреляет
сверху, МИНИ-ТАНК ездит следом по земле. Оба САМИ находят ближайшего
чужака с чистой линией огня и поливают его мелкими снарядами; снаряд
принадлежит хозяину — урон и очки засчитываются ему. Спутники
НЕУЯЗВИМЫ: боты и турели в них не целятся (цели — только танки),
мины не взрываются, чужие снаряды пролетают мимо. Хозяин погиб —
спутник рассыпается искрами (game._companions_step); в новом раунде
билд выдаётся заново и спутник возвращается. Дрон ЛЕТИТ — стены его
не держат; мини-танк ЕДЕТ следом и скользит вдоль стен, как все танки."""
import math
import random
import pygame
from settings import (DRONE_RANGE, DRONE_RATE, DRONE_DAMAGE, DRONE_SPEED,
                      DRONE_ORBIT, DRONE_ORBIT_T,
                      MINI_RANGE, MINI_RATE, MINI_DAMAGE, MINI_SPEED,
                      MINI_FOLLOW, BUILDS)
from bullet import Bullet


class Companion:
    """Спутник танка: «drone» — летающий, «mini» — наземный мини-танк."""

    KIND = {
        "drone": {"range": DRONE_RANGE, "rate": DRONE_RATE,
                  "damage": DRONE_DAMAGE, "speed": DRONE_SPEED,
                  "radius": 13},
        "mini": {"range": MINI_RANGE, "rate": MINI_RATE,
                 "damage": MINI_DAMAGE, "speed": 0.95, "radius": 15},
    }

    def __init__(self, kind, owner):
        self.kind = kind if kind in self.KIND else "drone"
        self.owner = owner
        cfg = BUILDS["drone" if self.kind == "drone" else "mini"]
        self.color = cfg["color"]
        self.light = tuple(min(255, c + 70) for c in self.color)
        self.x = float(owner.x)
        self.y = float(owner.y)
        self.ang = owner.angle     # корпус (для МИНИ-ТАНКА)
        self.turret = owner.angle  # куда смотрит ствол
        # фаза орбиты/анимаций — у каждого своя, чтобы стая не синхронилась
        self.t = random.uniform(0.0, 6.0)
        self.cd = random.uniform(0.5, 1.0)   # «прогрев» перед первым выстрелом
        self.target = None
        self.radius = self.KIND[self.kind]["radius"]

    @property
    def name(self):
        return "ДРОН" if self.kind == "drone" else "МИНИ-ТАНК"

    def _pick(self, game):
        """Ближайший живой ЧУЖАК в радиусе с чистой линией огня (или None).
        Чужак — у кого team другой; скрытого «Призрака» спутник не видит
        (как боты и турели, v3.11); дым обзор не режет (стреляет по радару),
        но стены — заслон: сквозь них спутник не бьёт."""
        rng = self.KIND[self.kind]["range"]
        team = self.owner.team
        best, best_d = None, rng
        for t in game.tanks:
            if not t.alive or t.team == team or t.cloaked:
                continue
            d = math.hypot(t.x - self.x, t.y - self.y)
            if d >= best_d:
                continue
            if game.arena.line_blocked(self.x, self.y, t.x, t.y):
                continue
            best, best_d = t, d
        return best

    def step(self, dt, game):
        """Полёт/езда и огонь. Урона по спутнику не бывает — он неуязвим;
        гибель хозяина обрабатывает game._companions_step."""
        cfg = self.KIND[self.kind]
        self.t += dt
        own = self.owner
        if not own.alive:
            return
        # ----- движение -----
        if self.kind == "drone":
            # орбита: точка = хозяин + DRONE_ORBIT, угол ползёт со временем;
            # к точке плавно подтягиваемся (лень и инерция «на глаз»)
            oa = math.radians(self.t * 360.0 / DRONE_ORBIT_T)
            tx = own.x + math.cos(oa) * DRONE_ORBIT
            ty = own.y + math.sin(oa) * DRONE_ORBIT
            k = min(1.0, dt * 3.2)
            self.x += (tx - self.x) * k
            self.y += (ty - self.y) * k
        else:
            # МИНИ-ТАНК едет к точке ПОЗАДИ хозяина; корпус доворачивается
            # с ограниченной скоростью, вдоль стен скользит (проверка осей
            # раздельно — как у больших танков в tank.control)
            rad = math.radians(own.angle)
            tx = own.x - math.cos(rad) * (own.radius + MINI_FOLLOW)
            ty = own.y - math.sin(rad) * (own.radius + MINI_FOLLOW)
            dx, dy = tx - self.x, ty - self.y
            if math.hypot(dx, dy) > 8.0:
                want = math.degrees(math.atan2(dy, dx))
                diff = (want - self.ang + 180.0) % 360.0 - 180.0
                turn = max(-260.0 * dt, min(260.0 * dt, diff))
                self.ang = (self.ang + turn) % 360.0
                step = MINI_SPEED * dt
                rad2 = math.radians(self.ang)
                nx = self.x + math.cos(rad2) * step
                ny = self.y + math.sin(rad2) * step
                if not game.arena.circle_collides(nx, self.y, self.radius):
                    self.x = nx
                if not game.arena.circle_collides(self.x, ny, self.radius):
                    self.y = ny
        # ----- цель и огонь -----
        self.cd = max(0.0, self.cd - dt)
        self.target = self._pick(game)
        if self.target is not None and self.cd <= 0:
            a = math.degrees(math.atan2(self.target.y - self.y,
                                        self.target.x - self.x))
            self.turret = a
            sp = cfg["speed"]
            mx = self.x + math.cos(math.radians(a)) * (self.radius + 6)
            my = self.y + math.sin(math.radians(a)) * (self.radius + 6)
            # снаряд принадлежит ХОЗЯИНУ: урон и очки за него — его,
            # «свои не бьём» и само-рикошет работают как у обычных снарядов
            game.bullets.append(Bullet(mx, my, a, self.owner,
                                       damage=cfg["damage"],
                                       speed_mult=sp, bounces=0))
            game.effects.burst(mx, my, self.color, 4, 120, 0.16, 2)
            game.sounds.play("shoot")
            # лёгкий разброс темпа, чтобы стая спутников не строчила в такт
            self.cd = cfg["rate"] * random.uniform(0.92, 1.08)

    def draw(self, surf, ox=0, oy=0):
        x, y = int(self.x + ox), int(self.y + oy)
        if self.kind == "drone":
            # тень на земле — дрон ЛЕТИТ, это видно
            sh = pygame.Surface((28, 12), pygame.SRCALPHA)
            pygame.draw.ellipse(sh, (0, 0, 0, 80), sh.get_rect())
            surf.blit(sh, (x - 14, y + 14))
            pulse = 0.85 + 0.15 * math.sin(self.t * 5.0)
            r = max(6, int(self.radius * pulse))
            pygame.draw.circle(surf, (26, 34, 58), (x, y), r)
            pygame.draw.circle(surf, self.color, (x, y), r, 2)
            # ротор: две лопасти, крутятся
            ra = self.t * 9.0
            for i in range(2):
                a = ra + i * math.pi
                bx = x + math.cos(a) * (r + 5)
                by = y + math.sin(a) * (r + 5)
                pygame.draw.line(surf, self.light, (x, y), (bx, by), 2)
            # короткий ствол к цели + «глаз»-камера в центре
            rad = math.radians(self.turret)
            pygame.draw.line(surf, self.color, (x, y),
                             (x + math.cos(rad) * (r + 8),
                              y + math.sin(rad) * (r + 8)), 2)
            pygame.draw.circle(surf, self.light, (x, y), 3)
        else:
            # МИНИ-ТАНК: корпус повёрнут по курсу, гусеницы, башня, ствол
            rad = math.radians(self.ang)
            ca, sa = math.cos(rad), math.sin(rad)
            L, W = 15, 10

            def _rot(px, py):
                return (x + px * ca - py * sa, y + px * sa + py * ca)

            hull = [_rot(-L, -W), _rot(L, -W), _rot(L, W), _rot(-L, W)]
            pygame.draw.polygon(surf, (30, 36, 58), hull)
            pygame.draw.polygon(surf, self.color, hull, 2)
            # гусеницы — две тёмные полосы вдоль корпуса
            for ty2 in (-W + 2, W - 2):
                p1, p2 = _rot(-L + 2, ty2), _rot(L - 2, ty2)
                pygame.draw.line(surf, (52, 62, 92), p1, p2, 3)
            # башня + ствол к цели
            tr = math.radians(self.turret)
            pygame.draw.circle(surf, (40, 50, 80), (x, y), 6)
            pygame.draw.circle(surf, self.light, (x, y), 6, 2)
            pygame.draw.line(surf, self.color, (x, y),
                             (x + math.cos(tr) * (self.radius + 6),
                              y + math.sin(tr) * (self.radius + 6)), 3)
