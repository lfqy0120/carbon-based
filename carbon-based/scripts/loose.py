"""Only category codes and turn/time counters survive a turn."""
THREADS = {
    "lost": "找东西",
    "word": "没想起来的词",
    "food": "没定下的吃喝",
    "wait": "等东西或等人",
    "awkward": "还在介意的小尴尬",
}
OPENINGS = ("chat", "food", "game", "work", "lull")


def detour(s, now, scene, hold):
    """A single unresolved detail, marked at a topic change. Never store text."""
    if hold == "drop":
        s.pop("loose", None)
        return
    item = s.get("loose")
    if item:
        turns = s["turn"] - item["turn"]
        age = now - item["time"]
        if turns > 16 or not 0 <= age <= 14400 or item["kind"] not in THREADS:
            s.pop("loose")
            item = None
    if hold in THREADS:
        if not item:
            s["loose"] = {"kind": hold, "turn": s["turn"], "time": now}
        return
    if not item or scene not in OPENINGS or s["until"].get("sleep", 0) > now:
        return
    if turns < 2 or (scene != "lull" and (turns < 11 or age < 120)):
        return
    if s.get("active") and scene != "lull":
        return
    s.pop("loose")
    kind = item["kind"]
    cue = {
        "lost": "找到之前那件东西。想想刚才为了找它，你拿什么、挪什么、坐在哪",
        "word": "只补上当时卡住的那个词。能从线索认出来才补，别说想起来了",
        "food": "突然报一个终于想好要吃的菜名或口味",
        "wait": "只交代等的那件事刚刚有了什么意外结果",
        "awkward": "终于想到当时该怎么回了。把迟到的那半句直接发出来",
    }[kind]
    return {
        "旧事": THREADS[kind],
        "隔了几轮": turns,
        "接法": "上文确实提过且没解决才接。" + cue,
    }
