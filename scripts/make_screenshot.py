# -*- coding: utf-8 -*-
"""Обновляет screenshot.png боя, ffa.png (режим на 5), boss.png (БОСС),
team44.png (4 на 4), console.png (консоль разработчика) и garage.png."""
import os
import sys
import math

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame
from game import Game
from arena import Arena
from powerup import Airdrop

g = Game()
# сборка из 8 частей: шасси, корпус, дуло, перк, стихия, проклятья,
# облегчения, эффекты на врага
g.build = ("medium", "medium", "standard", "none", "fire", (), (), ())   # стихия — в сборке
g.state = "fight"
g._reset_round()
g.arena = Arena(0)   # фиксированная «Классика» для стабильного кадра
g._fake_keys = type("K", (), {"__getitem__": staticmethod(lambda k: 0)})()

# прогрев боя, чтобы были снаряды/эффекты
for _ in range(240):
    g.update(1 / 60.0)

# немного постановки: стена у игрока, бонус на арене
g.player.apply_powerup("barrier")
g._place_barrier(g.player)
g.player.x, g.player.y = 480, 630
g._cam_snap()
g.arena.set_dynamic(g.barriers)
g.update(1 / 60.0)
g.draw()
pygame.image.save(g.screen, os.path.join(ROOT, "screenshot.png"))
print("screenshot.png обновлён")

# ----- кадр режима «все против всех» — БОЛЬШОЙ FFA на 8 танков (v2.7) -----
g.mode = 13
g.score = [0] * 8
g.build = ("heavy", "armored", "seeker", "turtle", "fire", (), (), ())  # v3.19: у игрока ОХОТНИК
g.bot_builds = [("light", "light", "shotgun", "sprinter", "electric"),
                ("heavy", "armored", "mortar", "turtle", "fire"),
                ("medium", "medium", "rail", "gunner", "poison"),
                ("sport", "compact", "long", "none", "vamp"),
                ("light", "compact", "twin", "sprinter", "water"),
                ("heavy", "heavy", "standard", "gunner", "earth"),
                ("sport", "light", "shotgun", "none", "ice")]
g._reset_round()
g.arena = Arena(5, team=True)   # «Соты» на КРУПНОЙ карте — красиво для толпы
g._fake_keys = type("K", (), {"__getitem__": staticmethod(lambda k: 0)})()
for _ in range(300):        # полминуты боя: следы, снаряды, дым
    g.update(1 / 60.0)
# v2.9: постановочная ТУРЕЛЬ у игрока — новинка в кадре
g.player.turret_charges = 1
g._place_turret(g.player)
g._cam_snap()
# v3.14 постановка: ЯЩИКИ АВИАЗБРОСА — один ещё на парашюте, один лежит
# (правая-центральная зона кадра: левее — панель HUD, ниже-правее миникарта)
g.powerups.append(Airdrop(g.cam[0] + 520, g.cam[1] + 240, 1.2))
g.powerups.append(Airdrop(g.cam[0] + 780, g.cam[1] + 360, 0.0))
# v3.16 постановка: МАГНИТ — поле у игрока тянет лежащий ящик
# (пульсирующие кольца и неоновые «тросы» к бонусам в радиусе)
g.player.magnet_on = True
g.player.magnet_t = 2.0
# v3.17 постановка: КОМПАНЬОНЫ — у игрока ДРОН, у соседнего бота МИНИ-ТАНК
# (у бота спутник рядом с хозяином — видно оба вида в одном кадре)
from companion import Companion
_drone = Companion("drone", g.player)
_drone.x, _drone.y = g.player.x + 60, g.player.y - 60
g.companions.append(_drone)
_bot2 = g.tanks[1] if len(g.tanks) > 1 else g.player
_mini = Companion("mini", _bot2)
_mini.x, _mini.y = _bot2.x - 80, _bot2.y + 40
g.companions.append(_mini)
g.player.comp_kind = "drone"
# v3.19 постановка: в кадре летят ВСЕ ТРИ новых снаряда — ракета
# «Охотника» с огненным хвостом, болт «Рельсы» и навесной снаряд
# «Мортиры» с тенью (ещё в воздухе над стеной)
from bullet import Bullet as _Bullet
_foe = min((t for t in g.tanks if t is not g.player and t.alive),
           key=lambda t: (t.x - g.player.x) ** 2 + (t.y - g.player.y) ** 2)
_ang = math.degrees(math.atan2(_foe.y - g.player.y, _foe.x - g.player.x))
g.bullets.append(_Bullet(g.player.x + 50, g.player.y + 30, _ang, g.player,
                         damage=34, speed_mult=0.82, kind="missile"))
g.bullets.append(_Bullet(g.cam[0] + 380, g.cam[1] + 300, -25, g.player,
                         damage=33, speed_mult=1.6, kind="bolt"))
g.bullets.append(_Bullet(g.cam[0] + 640, g.cam[1] + 180, 15, g.player,
                         damage=48, speed_mult=0.72, kind="shell"))
for _ in range(22):        # хвост ракеты успевает вырасти, снаряды в кадре
    g.update(1 / 60.0)
g.draw()
out = "/home/z/my-project/tool-results/ffa.png"
pygame.image.save(g.screen, out)
print("ffa.png:", out)

# ----- кадр командного режима «2 против БОССА» -----
g.mode = 7
g.score = [0, 0]
g.bot_builds = [("light", "light", "shotgun", "sprinter", "electric"),
                ("heavy", "heavy", "shotgun", "turtle", "fire")]
g._reset_round()
g.arena = Arena(0, team=(g.mode >= 6))
g._fake_keys = type("K", (), {"__getitem__": staticmethod(lambda k: 0)})()
for _ in range(200):
    g.update(1 / 60.0)
g._cam_snap()
g.draw()
out = "/home/z/my-project/tool-results/boss.png"
pygame.image.save(g.screen, out)
print("boss.png:", out)

# ----- кадр режима «4 НА 4» (v2.3): две шеренги по четыре танка -----
g.mode = 9
g.score = [0, 0]
g.bot_builds = [("light", "compact", "rapidgun", "sprinter", "electric"),
                ("sport", "light", "shotgun", "none", "earth"),
                ("heavy", "armored", "howitzer", "turtle", "poison"),
                ("medium", "medium", "twin", "gunner", "water"),
                ("light", "light", "long", "none", "none"),
                ("heavy", "armored", "standard", "turtle", "fire"),
                ("sport", "compact", "shotgun", "sprinter", "vamp")]
g._reset_round()
g._fake_keys = type("K", (), {"__getitem__": staticmethod(lambda k: 0)})()
for _ in range(240):
    g.update(1 / 60.0)
g._cam_snap()
g.draw()
out = "/home/z/my-project/tool-results/team44.png"
pygame.image.save(g.screen, out)
print("team44.png:", out)

# ----- кадр КОНСОЛИ РАЗРАБОТЧИКА: пишем «Ту», внизу подсказка «Турбо» -----
g.state = "fight"
g.con_open = True
g.con_input = "Ту"
g.con_lines = ["> Огонь Игрок", "Выдано «Огонь»: Игрок",
               "> Рельса Бот", "Выдано «Рельса»: Бот",
               "> Веер", "Кликни по карте, чтобы поставить «ВЕЕР»."]
g._cam_snap()
g.draw()
out = "/home/z/my-project/tool-results/console.png"
pygame.image.save(g.screen, out)
print("console.png:", out)
g.con_open = False

# ангар: панель БИЛДОВ + 5 панелей сборки + жребий + эффекты на врага
# (v2.9: выбран билд «СТРОИТЕЛЬ» — видно подсветку и новейшую панель)
g.mode = 2
g.state = "select"
g.sel_build = 0                  # СТРОИТЕЛЬ выделен
g.sel_el = 1                    # «Огонь» выделен
g.sel_curses = ["shaky", "rusty"]      # взято два проклятья
g.sel_blessings = ["armor"]            # открыто три облегчения, взято одно
g.sel_enemy_keys = ["e_sabotage"]      # саботаж на врага
g.sel_en = 1                           # курсор на «Саботаже»
g._draw_select()
out = "/home/z/my-project/tool-results/garage.png"
pygame.image.save(g.screen, out)
print("garage.png:", out)

# тултип: курсор над карточкой «Лёгкое» — окошко с описанием крупным шрифтом
g.draw()
zone = next(r for r, kd, d in g._click_zones if kd == "ch" and d == 0)
g._mouse = zone.center
g.draw()
out2 = "/home/z/my-project/tool-results/tooltip.png"
pygame.image.save(g.screen, out2)
print("tooltip.png:", out2)

# меню: режимы боя (кнопки 1×1 … 2×БОСС)
g.state = "menu"
g.mode = 3
g.draw()
out3 = "/home/z/my-project/tool-results/menu.png"
pygame.image.save(g.screen, out3)
print("menu.png:", out3)

# ----- кадр v3.3 «КРЕПОСТЬ» + v3.4 «КОМАНДИР»: оборона внутри здания,
# над союзниками значки ПРИКАЗОВ, у игрока ЗВЁЗДНЫЙ снаряд -----
# этот кадр становится главным screenshot.png: здание из прочных стен,
# точка захвата внутри, защитники с комплектом, атака снаружи
from arena import ASSAULT_MAPS
g.mode = 25                       # ШТУРМ 5 на 5
g.assault_side = "def"
g.score = [0, 0]
g.bot_builds = [("light", "compact", "shotgun", "sprinter", "electric"),
                ("heavy", "armored", "mortar", "turtle", "fire"),
                ("medium", "medium", "rail", "gunner", "poison"),
                ("sport", "light", "long", "none", "vamp"),
                ("heavy", "heavy", "standard", "turtle", "earth"),
                ("light", "light", "twin", "sprinter", "water"),
                ("medium", "armored", "shotgun", "none", "ice"),
                ("sport", "compact", "rapidgun", "gunner", "fire"),
                ("heavy", "medium", "howitzer", "turtle", "poison")]
g._pick_assault_map = lambda: ASSAULT_MAPS[0]      # «ДОМ» — стабильный кадр
g._reset_round()
g.state = "fight"
g._fake_keys = type("K", (), {"__getitem__": staticmethod(lambda k: 0)})()
# v3.4 постановка: игрок со ЗВЁЗДНЫМ снарядом, приказы союзникам —
# двое ДЕРЖАТ позиции, один «ЗА МНОЙ» (значки над танками)
g.player.shell_type = "star"
_defenders = [t for t in g.tanks
              if t is not g.player
              and g.tank_team.get(t) == g.assault_def_team]
for i, b in enumerate(_defenders):
    b.order = "hold" if i % 3 != 2 else "follow"
for _ in range(420):              # 7 секунд: форт растёт, бой закипает
    g.update(1 / 60.0)
g.player.x, g.player.y = g.cap_xy[0] + 120, g.cap_xy[1] + 150
g._cam_snap()                     # камера в здание, на точку
# v3.6: открываем ОКНО ПРИКАЗОВ — плитки ботов, 8 приказов поверх боя
g.orders_open = True
g.orders_all = False
if _defenders:
    g.orders_pick = {_defenders[0]}   # плитка выбранного бота — золотом
g._mouse = (640, 240)             # курсор вне строк — без подсветки
g.update(1 / 60.0)
g.draw()
pygame.image.save(g.screen, os.path.join(ROOT, "screenshot.png"))
out4 = "/home/z/my-project/tool-results/fort.png"
pygame.image.save(g.screen, out4)
print("screenshot.png (КРЕПОСТЬ + КОМАНДИР + ОКНО ПРИКАЗОВ) + fort.png:",
      out4)

# ----- кадр v3.4: КОМАНДНЫЙ бой с ВРАЖЕСКИМ КОМАНДИРОМ (★) -----
# 4на4: у врагов звезда командира и приказы «ДЕРЖАТ», у союзников тоже
g.mode = 9
g.score = [0, 0]
g.bot_builds = [("light", "compact", "rapidgun", "sprinter", "electric"),
                ("sport", "light", "shotgun", "none", "earth"),
                ("heavy", "armored", "howitzer", "turtle", "poison"),
                ("medium", "medium", "twin", "gunner", "water"),
                ("light", "light", "long", "none", "none"),
                ("heavy", "armored", "standard", "turtle", "fire"),
                ("sport", "compact", "shotgun", "sprinter", "vamp")]
g._reset_round()
g.state = "fight"
g._fake_keys = type("K", (), {"__getitem__": staticmethod(lambda k: 0)})()
_allies = [t for t in g.tanks if t is not g.player
           and g.tank_team.get(t) == 0]
_foes = [t for t in g.tanks if g.tank_team.get(t) == 1]
for i, b in enumerate(_allies):
    b.order = "hold" if i % 2 == 0 else "follow"
for i, b in enumerate(_foes):
    if i > 0:
        b.order = "hold"
        b.order_t = 10.0
for _ in range(180):
    g.update(1 / 60.0)
g._cam_snap()
g.update(1 / 60.0)
g.draw()
out5 = "/home/z/my-project/tool-results/commander.png"
pygame.image.save(g.screen, out5)
print("commander.png:", out5)
pygame.quit()
