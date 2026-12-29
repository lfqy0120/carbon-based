"""Choose at most one small conversational beat. No chat text enters this module."""

from dataclasses import dataclass

from physiology import ASSETS, CFG, effect

SCENES = [
    "chat",
    "work",
    "heavy",
    "code",
    "meeting",
    "long",
    "switch",
    "game",
    "food",
    "follow",
    "press",
    "task",
    "serious",
    "rush",
    "banter",
    "literal",
    "personal",
    "distracted",
    "lull",
    "reply",
]


@dataclass(frozen=True)
class Event:
    key: str
    group: str
    scenes: list
    gate: str
    duration: tuple
    start: str
    middle: str
    end: str


def load():
    events = {}
    for row in (ASSETS / "events.txt").read_text(encoding="utf-8").splitlines():
        if not row or row.startswith("#"):
            continue
        k, g, sc, gate, span, a, b, c = row.split("|")
        low, high = map(int, span.split("-"))
        if k in events or not 0 < low <= high or not set(sc.split()) <= set(SCENES):
            raise ValueError(k)
        events[k] = Event(k, g, sc.split(), gate, (low, high), a, b, c)
    return events


EVENTS = load()
EFFECTS = {
    "厕所": "wc",
    "久坐": "stretch",
    "喝水": "water",
    "咖啡": "coffee",
    "吃饭": "feed",
}
# Getting distracted at the water cooler or browsing a menu doesn't count as drinking or eating.
NO_CONSUMPTION = {"ice", "water", "rice", "coupon", "menu", "takeout", "cups"}


def settle(s, t):
    a = s.get("active")
    if not a or t < a["end"]:
        return
    event = EVENTS.get(a["key"])
    if event and event.key not in NO_CONSUMPTION:
        effect(s, EFFECTS.get(event.group), a["end"])
    s["active"] = None
    if event and t - a["end"] <= 480 and s["turn"] - a["turn"] <= 6:
        return event


def start(s, e, t, rng):
    s["active"] = {
        "key": e.key,
        "end": t + rng.randint(*e.duration),
        "turn": s["turn"],
        "used": False,
    }
    s["recent"] = (s["recent"] + [e.key])[-CFG["repeat_history"] :]
    s["cool"][e.group] = t + 60 * CFG["group_cooldown_minutes"]
    s["next"] = s["turn"] + CFG["gap_turns"][s["density"]] + 1
    return {"阶段": "起因", "线索": e.start}


def choose(s, t, scene, flags, rng, returned):
    if scene in ("banter", "literal", "personal", "distracted", "lull", "reply"):
        s["active"] = None
        return
    if scene == "switch":
        s["active"] = None

    follow = scene in ("follow", "press")
    a = s.get("active")
    if a:
        e = EVENTS.get(a["key"])
        if not e or s["turn"] - a["turn"] > 6:
            s["active"] = None
        elif follow and not a["used"]:
            a["used"] = True
            return {"阶段": "还在进行", "线索": e.middle}
        return
    if returned and follow:
        return {"阶段": "刚结束", "线索": returned.end}
    if follow or returned or s["turn"] < s["next"] or s["until"].get("sleep", 0) > t:
        return
    p = CFG["frequency"][s["density"]]
    if rng.random() >= p:
        return
    choices, weights = [], []
    for e in EVENTS.values():
        if scene not in e.scenes or e.gate not in flags or e.key in s["recent"]:
            continue
        if s["cool"].get(e.group, 0) > t:
            continue
        if e.group == "厕所" and t - s["last"].get("wc", 0) < 2100:
            continue
        if (
            e.group == "吃饭"
            and e.key != "rice"
            and t - s["last"].get("feed", 0) < 3000
        ):
            continue
        if e.group == "咖啡" and e.key != "ice" and "caffeine" in flags:
            continue
        choices.append(e)
        weights.append(
            4
            if e.gate in {"friday", "monday", "sunday", "leaving", "round", "bladder"}
            else 2
            if e.gate != "any"
            else 1
        )
    if choices:
        return start(s, rng.choices(choices, weights)[0], t, rng)
