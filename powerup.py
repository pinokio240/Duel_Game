# -*- coding: utf-8 -*-
"""Бонусы: 15 видов + мины, которые танки ставят на арене.
Стихии на карте не выпадают — они выбираются в ангаре (часть сборки).
v2.9: добавились ТУРЕЛЬ (Т) и РАЗРЫВНЫЕ (Р).
v3.14: ЯЩИК АВИАЗБРОСА (Airdrop) — падает с неба на парашюте,
внутри случайный бонус (сюрприз — видно только при вскрытии)."""
import math
import pygame
from effects import get_font

PU_INFO = {
    "shield": {"letter": "Щ", "color": (70, 110, 255), "name": "ЩИТ",
               "hint": "урон x0.4 на 5 сек"},
    "triple": {"letter": "В", "color": (255, 208, 0), "name": "ВЕЕР",
               "hint": "3 выстрела веером; с «Лазером» — лазерный веер"},
    "boost":  {"letter": "У", "color": (60, 230, 120), "name": "ТУРБО",
               "hint": "+60% скорости (с «Гонцом» — +20%)"},
    "repair": {"letter": "+", "color": (255, 90, 90), "name": "РЕМОНТ",
               "hint": "+40 к прочности"},
    "mine":   {"letter": "М", "color": (255, 140, 0), "name": "МИНА",
               "hint": "ставится за кормой, 50 урона"},
    "laser":  {"letter": "Л", "color": (190, 120, 255), "name": "ЛАЗЕР",
               "hint": "мгновенный луч; с «Веером» — лазерный веер"},
    "smoke":  {"letter": "Д", "color": (170, 180, 200), "name": "ДЫМ",
               "hint": "завеса: бот сквозь неё не видит"},
    "rapid":  {"letter": "С", "color": (0, 255, 180), "name": "СКОРОСТРЕЛ",
               "hint": "перезарядка x2.2 на 5 сек"},
    "freeze": {"letter": "Э", "color": (160, 240, 255), "name": "ЭМИ",
               "hint": "валит всех чужих на 2.5 сек, свои целы"},
    # ----- стена-бустер -----
    "barrier": {"letter": "Б", "color": (205, 210, 225), "name": "СТЕНА",
               "hint": "ставится по Q: 120 прочности, не проехать"},
    # ----- v2.9: турель и разрывные (v3.2: турель теперь ПОСТОЯННАЯ) -----
    "turret": {"letter": "Т", "color": (120, 230, 150), "name": "ТУРЕЛЬ",
               "hint": "ставится по R: сама стреляет по чужакам, постоянная"},
    "he":      {"letter": "Р", "color": (255, 120, 50), "name": "РАЗРЫВНЫЕ",
               "hint": "6 выстрелов с осколками: задевает чужаков рядом"},
    # ----- v3.2: ПРОЧНЫЕ СТЕНЫ (просьба игрока) — по Q ставятся после обычных -----
    "wall_strong": {"letter": "П", "color": (110, 200, 255),
                    "name": "ПРОЧНАЯ СТЕНА",
                    "hint": "2 стены: переживают 8 любых выстрелов"},
    "wall_heavy":  {"letter": "О", "color": (255, 200, 80),
                    "name": "ОЧЕНЬ ПРОЧНАЯ",
                    "hint": "2 стены: переживают 12 любых выстрелов"},
    "wall_ultra":  {"letter": "Н", "color": (255, 110, 200),
                    "name": "НЕВЕРОЯТНО ПРОЧНАЯ",
                    "hint": "1 стена: переживает 16 любых выстрелов"},
    # ----- v3.14: ящик авиасброса (НЕ выпадает как обычный бонус —
    # его сбрасывает с неба игра или консоль; ВНЕШНИЙ вид — «?») -----
    "crate":   {"letter": "?", "color": (255, 208, 0), "name": "АВИАЗБРОС",
                "hint": "ящик с сюрпризом: случайный бонус при вскрытии"},
}

_FONTS = {}


def _font(size):
    if size not in _FONTS:
        _FONTS[size] = get_font(size)
    return _FONTS[size]


class PowerUp:
    def __init__(self, x, y, kind):
        self.x = x
        self.y = y
        self.kind = kind
        self.t = 0.0  # время жизни для пульсации

    def update(self, dt):
        self.t += dt

    def draw(self, surf, ox=0, oy=0):
        info = PU_INFO[self.kind]
        x, y = int(self.x + ox), int(self.y + oy)
        r = int(14 + 2 * math.sin(self.t * 5))  # пульсация
        pygame.draw.circle(surf, (26, 32, 58), (x, y), r + 8)
        pygame.draw.circle(surf, info["color"], (x, y), r, 2)
        img = _font(24).render(info["letter"], True, info["color"])
        surf.blit(img, img.get_rect(center=(x, y)))


class Airdrop:
    """v3.14: ЯЩИК АВИАЗБРОСА. Падает с неба AIR_FALL_T секунд: тень на земле
    растёт, ящик с парашютом опускается, ПОКА ПАДАЕТ — ВЗЯТЬ НЕЛЬЗЯ. Затем
    лежит на арене неоновым ящиком со знаком «?» и маячит на миникарте.
    Внутри случайный бонус из AIR_LOOT — выпадет при вскрытии (игра сама
    заменит ящик обычным бонусом в _apply_pickup)."""

    is_airdrop = True
    kind = "crate"          # для миникарты и оценки ботами (PU_INFO["crate"])

    def __init__(self, x, y, fall_t=2.2):
        self.x = x
        self.y = y
        self.fall_t = float(fall_t)
        self.fall0 = float(fall_t)   # начальная высота (для анимации)
        self.t = 0.0

    def update(self, dt):
        self.t += dt
        if self.fall_t > 0:
            self.fall_t = max(0.0, self.fall_t - dt)

    def landed(self):
        return self.fall_t <= 0

    def draw(self, surf, ox=0, oy=0):
        info = PU_INFO["crate"]
        x, y = int(self.x + ox), int(self.y + oy)
        if not self.landed():
            k = self.fall_t / self.fall0      # 1 — высоко, 0 — у земли
            h = int(14 + 150 * k)             # высота ящика над точкой
            # тень на земле: чем ниже ящик, тем она больше
            sh = int(6 + 10 * (1.0 - k))
            pygame.draw.circle(surf, (16, 20, 40), (x, y), sh)
            pygame.draw.circle(surf, info["color"], (x, y), sh, 1)
            self._crate(surf, info, x, y - h)
            # парашют: купол и стропы
            pygame.draw.arc(surf, info["color"],
                            (x - 22, y - h - 36, 44, 32),
                            math.pi, 2 * math.pi, 2)
            for sx in (-20, 0, 20):
                pygame.draw.line(surf, (125, 135, 175),
                                 (x + sx, y - h - 20), (x, y - h - 12), 1)
        else:
            r = int(17 + 2 * math.sin(self.t * 5))
            pygame.draw.circle(surf, (26, 32, 58), (x, y), r + 8)
            pygame.draw.circle(surf, info["color"], (x, y), r, 2)
            self._crate(surf, info, x, y)

    def _crate(self, surf, info, x, y):
        """Сам ящик: неоновый квадрат с крестом и знаком «?»."""
        s = 11
        pts = [(x - s, y - s), (x + s, y - s), (x + s, y + s), (x - s, y + s)]
        pygame.draw.polygon(surf, (40, 46, 78), pts)
        pygame.draw.polygon(surf, info["color"], pts, 2)
        pygame.draw.line(surf, info["color"], (x - s, y), (x + s, y), 1)
        img = _font(15).render(info["letter"], True, info["color"])
        surf.blit(img, img.get_rect(center=(x, y)))


class Mine:
    """Мина: ставится за кормой, взводится через 0.6 с, бьёт только врага."""

    def __init__(self, x, y, owner):
        self.x = x
        self.y = y
        self.owner = owner
        self.t = 0.0
        self.armed = False

    def update(self, dt):
        self.t += dt
        if not self.armed and self.t > 0.6:
            self.armed = True

    def draw(self, surf, ox=0, oy=0):
        x, y = int(self.x + ox), int(self.y + oy)
        blink = (math.sin(self.t * (10 if self.armed else 4)) + 1) / 2
        color = (255, 140, 0) if self.armed else (150, 150, 160)
        pygame.draw.circle(surf, (40, 30, 20), (x, y), 8)
        pygame.draw.circle(surf, color, (x, y), 8, 2)
        # шипы по сторонам
        for a in range(4):
            ang = a * math.pi / 2 + self.t * 0.8
            pygame.draw.line(surf, color, (x, y),
                             (x + int(12 * math.cos(ang)), y + int(12 * math.sin(ang))), 2)
        # огонёк в центре, мигает
        if blink > 0.5:
            pygame.draw.circle(surf, color, (x, y), 3)
