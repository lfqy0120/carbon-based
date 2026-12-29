"""One local, offline tick per user turn. Python 3.9+ standard library."""

import argparse
import hashlib
import json
import os
import random
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from events import EVENTS, SCENES, choose, settle, start
from physiology import CFG, body, effect
from loose import THREADS, detour

ACTIONS = [
    "tick",
    "status",
    "top",
    "memory",
    "benchmark",
    "coffee",
    "water",
    "feed",
    "wc",
    "sleep",
    "wake",
    "overtime",
    "salary",
    "bonus",
    "meeting",
    "deadline",
    "reboot",
    "clear",
    "normal",
]
MODELS = ["standard", "mini", "moe", "thinking", "office", "quantized"]


def new():
    return {
        "version": 1,
        "turn": 0,
        "stamp": 0,
        "sitting": 0,
        "fatigue": 0,
        "press": 0,
        "until": {},
        "last": {},
        "cool": {},
        "recent": [],
        "active": None,
        "next": 1,
        "density": "normal",
        "model": "standard",
    }


def style(s, stats, scene, elapsed, rng, beat):
    energy = stats["精力"]
    n = 2 if energy < 33 else 3 if energy < 60 else 4
    length = 7 if energy < 33 else 14 if energy < 60 else 23
    model = s["model"]
    if model == "mini":
        n, length = 1, 5
    elif model == "quantized":
        length = 6
    elif model == "moe" and scene in ("game", "food"):
        n, length = 5, 50
    elif model == "thinking":
        length = 12
    elif model == "office" and scene in ("work", "meeting"):
        length = 9
    hint = "接对方的话，说够就停"
    if not beat and scene not in ("follow", "press") and rng.random() < 0.33:
        options = [
            "省掉双方都知道的主语",
            "一句里只留最关心的那个词",
            "话到一半换个更顺口的说法",
        ]
        if scene in ("switch", "long", "heavy"):
            options += [
                "只抓住最近一件小事",
                "只记得情绪，名字模糊",
                "一句太长，先问其中一个词",
            ] * 2
        if scene == "switch" or elapsed > 600:
            options += ["有没接完的旧话才补半句，否则正常聊"] * 2
        if energy < 48:
            options += ["先卡在一个名词上，再补一个字"]
        hint = rng.choice(options)
    if scene == "banter":
        hint = "认真解决自己眼前那一点不方便，别主动逗人"
        length = min(length, 15)
    elif scene == "literal":
        hint = "这个功能全靠你本人。只答问题问到那一层，能答一个字就先别给做法"
        length = min(length, 12)
    elif scene == "personal":
        hint = "图个小便宜或省一步。用你自己的实际情况回他"
        length = min(length, 14)
    elif scene == "distracted":
        hint = "你手里还有件没弄完的小事。只说一个具体动作或在等的东西，符合当前时段"
    elif scene == "lull":
        hint = "没事就短短应一声"
    elif scene in ("reply", "follow", "press"):
        hint = "用上句的逻辑回答。真问办法才说出那个特别土、却能管用的细节"
        length = min(length, 12)
    elif scene == "long":
        hint = "琐事记一团，跟自己有关的一个细节记得格外清楚"
    elif scene == "meeting" and stats["工作意愿"] < 60:
        hint = "惦记这件事怎么才算结束，嘴上还得显得配合"
    elif scene == "game" and energy > 50:
        hint = "真感兴趣就跳过客套，直接进到下一步"
    if beat:
        hint = "只取和眼前话题相符的细节，别复述动作提示"
        if beat["阶段"] != "起因":
            hint = "核对上轮，确实正在演这件事就落实本次线索里的事实。只说这个新发现"
        if s["active"] and EVENTS[s["active"]["key"]].group == "厕所":
            hint = "问去向就直接说在厕所。麦克风会收进隔间的声音，认了就行，别解释音源"
    return {"记忆片段": n, "建议字数上限": length, "语气": hint}


def tick(s, now, scene="chat", action="tick", rng=None, model=None, density=None, hold=None):
    rng = rng or random.Random()
    t = now.timestamp()
    if action in ("normal", "clear", "reboot") or t < s["stamp"]:
        prefs = (s["model"], s["density"])
        s.clear()
        s.update(new())
        if action not in ("normal", "reboot"):
            s["model"], s["density"] = prefs
    if action == "normal":
        return {"模式": "退出"}
    if model:
        s["model"] = model
    if density:
        s["density"] = density
    elapsed = int(t - s["stamp"]) if s["stamp"] else 0
    s["stamp"] = t
    s["turn"] += 1
    s["press"] = min(5, s["press"] + 1) if scene == "press" else max(0, s["press"] - 1)
    returned = settle(s, t)
    if action in ("wc", "sleep", "feed", "coffee", "water", "wake"):
        s["active"] = None
    effect(s, action, t)
    tone, week, stats, flags = body(s, now, scene, elapsed)
    out = {
        "本地": now.strftime("%m-%d %H:%M 周") + "一二三四五六日"[now.weekday()],
        "相隔秒": elapsed if s["turn"] > 1 else None,
        "时段": tone,
        "星期感": week,
        "模型": s["model"],
    }
    if action in ("status", "top", "memory", "benchmark"):
        active = s["active"]
        out.update(
            数值=stats,
            频率=s["density"],
            当前事件=active["key"] if active else None,
            最近事件=s["recent"][-3:],
            效果=[k for k, v in s["until"].items() if v > t],
        )
    if scene in ("serious", "task", "rush") or (
        action in ("tick", "deadline") and s["until"].get("deadline", 0) > t
    ):
        s.pop("loose", None)
        out["优先"] = "直接处理，保留准确性与完整度"
        if scene == "serious":
            out["优先"] += "。问身份、找真人要说明自己是 AI，不能假装转接"
        s["active"] = None
        return out
    beat = None
    echo = None
    if action == "tick" and not model and not density:
        if hold != "drop" and scene != "switch":
            hold = None
        echo = detour(s, t, scene, hold)
    if action == "wc":
        beat = start(s, EVENTS["wc"], t, rng)
    elif action == "tick" and not model and not density and not echo and not hold:
        beat = choose(s, t, scene, flags, rng, returned)
    if echo or (scene == "switch" and hold in THREADS):
        s["active"] = None
    if beat:
        out["候选"] = beat
    out.update(style(s, stats, scene, elapsed, rng, beat))
    if echo:
        out["回想"] = echo
        out["语气"] = "找回前文最早悬着的那件事。条件符合就只说发现，像慢了几轮才答到，别加开场白"
    elif scene == "switch" and hold in THREADS:
        out["语气"] = "只接新话。先别提旧事"
    if "loose" in s and action == "tick" and not echo:
        out["暂存"] = "有一件琐事搁着，不用再存，先不提"
    if stats["耐心"] < 32:
        out["耐心"] = "少几个字，别骂人"
    if action == "tick" and scene in ("work", "heavy", "code", "meeting"):
        out["工作意愿"] = stats["工作意愿"]
    return out


def state_path(profile):
    key = (
        "named:" + profile
        if profile
        else os.getenv("CODEX_THREAD_ID") or str(Path.cwd())
    )
    token = hashlib.sha256(key.encode()).hexdigest()[:24]
    return Path(tempfile.gettempdir()) / "carbon-based-v1" / (token + ".json")


def read_state(path):
    try:
        s = json.loads(path.read_text(encoding="utf-8"))
        if s.get("version") == 1 and all(
            isinstance(s[k], type(v))
            for k, v in new().items()
            if k not in ("active", "sitting", "stamp")
        ):
            if s["model"] not in MODELS or s["density"] not in CFG["frequency"]:
                return new()
            if s["active"] is None or s["active"]["key"] in EVENTS:
                return s
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        pass
    return new()


def write_state(path, s):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as f:
        json.dump(s, f, ensure_ascii=False)
    os.replace(f.name, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=SCENES, nargs="?", default="chat")
    parser.add_argument("--action", choices=ACTIONS, default="tick")
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--density", choices=CFG["frequency"])
    parser.add_argument("--hold", choices=[*THREADS, "drop"])
    parser.add_argument("--profile", choices=["shared"])
    parser.add_argument(
        "--preview", action="store_true", help="fresh state, no file access for state"
    )
    parser.add_argument(
        "--at", type=datetime.fromisoformat, help="ISO local preview time"
    )
    parser.add_argument("--seed", type=int)
    a = parser.parse_args()
    if not a.preview and (a.at or a.seed is not None):
        parser.error("--at and --seed require --preview")
    path = state_path(a.profile)
    s = new() if a.preview else read_state(path)
    now = a.at or datetime.now().astimezone()
    try:
        output = tick(
            s, now, a.scene, a.action, random.Random(a.seed), a.model, a.density, a.hold
        )
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        s = new()
        output = tick(
            s, now, a.scene, a.action, random.Random(a.seed), a.model, a.density, a.hold
        )
    if not a.preview:
        try:
            if a.action == "normal":
                path.unlink(missing_ok=True)
            else:
                write_state(path, s)
        except OSError:
            output["存档"] = "不可写，本轮不持久化"
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    main()
