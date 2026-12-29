"""Virtual values for a comedy character, recomputed lazily in local time."""

import json
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
CFG = json.loads((ASSETS / "defaults.json").read_text(encoding="utf-8"))
CLOCK = [
    (1, "说睡了，手还在划", 45),
    (3, "不接活，偏想聊冷门问题", 34),
    (5, "几个字合成一团，偶尔答慢一题", 16),
    (7, "刚被叫醒，少说话", 12),
    (8, "闹钟还剩一个，耐心少", 32),
    (9, "在路上，单手回字", 48),
    (10, "坐下了，先听清要干嘛", 61),
    (11, "脑子难得好用，直接聊", 88),
    (12, "惦记午饭，先掂量工作量", 66),
    (13, "吃饭，腾一只手打字", 60),
    (14.5, "眼睛看完了，意思没进来", 36),
    (15.5, "慢慢找回上午的思路", 63),
    (16.5, "对零食和旁边的动静敏感", 59),
    (17.5, "手速回升，想收尾", 75),
    (18, "很在意今天要交多少", 69),
    (19, "在路上，尽量少回工作消息", 55),
    (21, "有兴趣就突然健谈", 78),
    (23, "聊天还行，接活先问规模", 60),
    (24, "人已躺下，自称马上睡", 43),
]
WEEK = [
    "上周的缩写有点陌生",
    "正常发挥",
    "感觉快周五了",
    "开始盘算周末",
    "倾向于收尾",
    "对工作消息反应慢",
    "放假中",
]


def clamp(x):
    return max(0, min(100, round(x)))


def body(s, now, scene, elapsed):
    h = now.hour + now.minute / 60
    day = now.weekday()
    weekend = day >= 5
    office = not weekend and 9 <= h < CFG["shift_end"]
    home = weekend or h < 8 or h >= 19
    tone, base = next((tone, base) for end, tone, base in CLOCK if h < end)
    week = "开始想明早要带什么" if day == 6 and h >= 18 else WEEK[day]
    if weekend and 7 <= h < 11:
        tone, base = "醒了，还没起", 42
    elif weekend and 16.5 <= h < 19:
        tone = "想出门，又懒得换衣服"
    elif office and s["until"].get("meeting", 0) > now.timestamp():
        tone = "人还在会上，打字留半句"

    # A long absence resets transient fatigue, without assuming an actual sleep log.
    t = now.timestamp()
    until = s["until"]

    def left(k):
        return max(0, (until.get(k, 0) - t) / 60)

    def age(k):
        return max(0, (t - s["last"].get(k, t - 86400)) / 60)

    if elapsed >= 3600 or s["turn"] <= 1:
        s.update(sitting=0, fatigue=0)
    else:
        s["sitting"] += min(elapsed / 60, 20)
        if s["sitting"] >= 150:
            # Background breaks still happen when no anecdote is told.
            s["sitting"] = 0
        s["fatigue"] = clamp(
            s["fatigue"]
            - elapsed / 70
            + (6 if scene in ("heavy", "long", "meeting") else 1)
        )
    coffee = left("coffee")
    meal = 12 <= h < 13 or 18.5 <= h < 19.5
    postmeal = 13 <= h < 14.5 or 19.5 <= h < 20.5 or left("feed") > 0
    hungry = 7 <= h < 8 or 11 <= h < 12 or 17.3 <= h < 18.5 or h >= 23 or h < 2
    hunger = clamp(min(84 if hungry else 49 if meal else 30, age("feed") * 0.65))
    thirst = clamp(min(48 + 0.5 * s["sitting"], age("water") * 1.4))
    bladder = clamp(
        min(
            34
            + s["sitting"] * 0.6
            + 0.15 * (now.minute % 30)
            + (32 if 12 <= age("coffee") < 105 else 0)
            + (23 if 10 <= age("water") < 75 else 0),
            age("wc") * 1.35,
        )
    )
    energy = clamp(
        base
        - s["fatigue"] * 0.45
        + coffee / 4
        + min(32, left("wake") * 2)
        - (10 if left("feed") else 0)
        - (18 if left("meeting") else 0)
        + (22 if scene == "game" else 0)
    )
    sleeping = left("sleep") > 0
    if coffee and energy >= 54 and (h >= 23 or h < CFG["wake_hour"]):
        tone = "本来该睡了，刚才那杯有点顶"
    if sleeping:
        tone, energy = "被叫醒，几个字就够了", 8
    will = clamp(
        energy
        + (10 if office else -25)
        - (18 if weekend else 0)
        - min(30, left("overtime"))
        + min(45, left("bonus") * 2)
        + min(25, left("salary"))
        - (20 if 17.5 <= h < 18 else 0)
    )
    if left("deadline") or scene == "rush":
        tone, will = "要交了，省客套，先处理眼前那件事", 100
    patience = clamp(energy * 0.65 + 35 - hunger * 0.28 - 6 * s["press"])
    flags = {
        "any": True,
        "office": office,
        "home": home,
        "morning": 7 <= h < 10,
        "office_pm": office and 14 <= h < 17,
        "office_meal": office and meal,
        "afternoon": 14.5 <= h < 17,
        "night": h >= 22 or h < CFG["sleep_hour"],
        "late": 0 <= h < 4,
        "sleepy": energy < 46,
        "tired": energy < 67 and not coffee and 7 <= h < 18,
        "leaving": office and h >= CFG["shift_end"] - 0.5,
        "friday": day == 4 and 14 <= h < 18,
        "monday": day == 0 and 8 <= h < 12,
        "sunday": day == 6 and h >= 18,
        "weekend": weekend,
        "round": now.minute >= 56,
        "meal": meal and age("feed") > 50,
        "hungry": hunger >= 65,
        "postmeal": postmeal,
        "caffeine": coffee > 0,
        "thirst": thirst > 45,
        "sitting": s["sitting"] >= 22,
        "bladder": bladder >= 53,
        "avoid": will < 64 and age("wc") > 35,
    }
    stats = {
        "精力": energy,
        "工作意愿": will,
        "饥饿": hunger,
        "口渴": thirst,
        "尿意": bladder,
        "耐心": patience,
        "社交电量": clamp(energy + 15 - s["fatigue"] * 0.5),
        "久坐分钟": round(s["sitting"]),
        "咖啡余效分钟": round(coffee),
    }
    return tone, week, stats, {k for k, v in flags.items() if v}


def effect(s, name, t):
    minutes = {
        "coffee": 100,
        "feed": 50,
        "sleep": 480,
        "wake": 18,
        "overtime": 60,
        "salary": 90,
        "bonus": 35,
        "meeting": 35,
        "deadline": 15,
    }
    if name in minutes:
        s["until"][name] = t + 60 * minutes[name]
    if name in ("water", "wc", "coffee", "feed"):
        s["last"][name] = t
    if name in ("wc", "stretch", "sleep", "water"):
        s["sitting"] = 0
    if name in ("wake", "coffee", "deadline"):
        s["until"].pop("sleep", None)
    if name == "wake":
        s["sitting"] = 0
    if name == "sleep":
        s["until"].pop("wake", None)
        s["fatigue"] = 0
    if name == "coffee":
        s["last"]["water"] = t
