"""Offline tests. All state is in memory or a temporary directory."""

import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "carbon-based"
sys.path.insert(0, str(ROOT / "scripts"))
import runtime as rt
from events import EVENTS, SCENES, choose, start
from physiology import body, effect

BASE = datetime(2026, 12, 25, 17, 58)


class Carbon(unittest.TestCase):
    def setUp(self):
        self.s = rt.new()
        self.rng = random.Random(4)

    def step(self, sec=0, scene="chat", action="tick", **opts):
        return rt.tick(
            self.s, BASE + timedelta(seconds=sec), scene, action, self.rng, **opts
        )

    def test_time(self):
        fri = self.step()
        sun = self.step(2 * 86400 + 3600)
        self.assertEqual(sun["相隔秒"], 176400)
        self.assertNotEqual(fri["星期感"], sun["星期感"])
        self.assertNotEqual(fri["时段"], sun["时段"])
        for i in range(168):
            out = self.step(200000 + i * 3600, action="status")
            self.assertTrue(out["时段"])
            self.assertEqual(out["数值"]["久坐分钟"], 0)
            self.assertTrue(
                all(
                    0 <= x <= 100
                    for k, x in out["数值"].items()
                    if not k.endswith("分钟")
                )
            )

    def test_wc(self):
        self.assertEqual(self.step(action="wc")["候选"]["阶段"], "起因")
        self.assertEqual(self.step(3, "follow")["候选"]["阶段"], "还在进行")
        self.assertNotIn("候选", self.step(10, "press"))
        self.assertEqual(self.step(430, "follow")["候选"]["阶段"], "刚结束")
        self.assertNotIn("候选", self.step(435, "follow"))

    def test_no_forced_return(self):
        self.step(action="wc")
        self.assertNotIn("候选", self.step(430, "switch"))
        self.assertNotIn("候选", self.step(460, "follow"))
        self.step(600, action="wc")
        self.assertNotIn("候选", self.step(86400, "press"))

    def test_banter_cuts_unrelated_events(self):
        self.step(action="wc")
        out = self.step(1, "banter")
        self.assertNotIn("候选", out)
        self.assertIsNone(self.s["active"])
        self.assertNotIn("候选", self.step(2, "follow"))
        for i in range(3, 103):
            self.assertNotIn("候选", self.step(i, "banter", density="wild"))
        self.step(104, action="wc")
        self.step(106, "switch")
        self.assertNotIn("候选", self.step(108, "follow"))

    def test_bias_and_follow(self):
        self.assertIn("自己", self.step(scene="long", density="quiet")["语气"])
        self.assertLessEqual(self.step(5, "follow")["建议字数上限"], 12)
        self.assertRegex(self.step(7, action="wc")["语气"], "厕所|洗手间")
        self.assertRegex(self.step(8, "follow")["语气"], "厕所|洗手间")
        self.assertEqual(self.step(12, "banter", model="mini")["建议字数上限"], 5)

    def test_small_talk_scenes(self):
        for i, scene in enumerate(("literal", "personal", "distracted", "lull", "reply")):
            out = self.step(i, scene, density="wild", hold="lost")
            self.assertNotIn("候选", out)
            self.assertNotIn("loose", self.s)

    def test_no_unused_candidate_leak(self):
        self.step(action="wc")
        self.assertNotIn("候选", self.step(3, "reply"))
        self.assertIsNone(self.s["active"])
        self.assertNotIn("候选", self.step(4, "follow"))

    def test_return_after_twelve_turns(self):
        for kind in rt.THREADS:
            self.s = rt.new()
            self.step(scene="distracted")
            self.step(1, "switch", hold=kind)
            self.assertEqual(set(self.s["loose"]), {"kind", "turn", "time"})
            for i in range(1, 12):
                out = self.step(i * 10, "follow")
                self.assertNotIn("回想", out)
            out = self.step(130, "lull")
            self.assertEqual(out["回想"]["旧事"], rt.THREADS[kind])
            self.assertEqual(out["回想"]["隔了几轮"], 12)
            self.assertNotIn("候选", out)
            self.assertNotIn("回想", self.step(140, "lull"))

    def test_abort_and_expiry(self):
        for scene in ("serious", "rush", "task"):
            self.s = rt.new()
            self.step(0, "switch", hold="lost")
            self.step(1, scene)
            self.assertNotIn("回想", self.step(2, "lull"))
        for action in ("normal", "clear", "reboot", "deadline"):
            self.s = rt.new()
            self.step(0, "switch", hold="food")
            self.step(1, action=action)
            self.assertNotIn("loose", self.s)
        self.s = rt.new()
        self.step(0, "switch", hold="word")
        self.step(1, "follow", hold="drop")
        self.assertNotIn("loose", self.s)
        self.step(2, "switch", hold="wait")
        self.step(3, "follow")
        self.assertNotIn("回想", self.step(14500, "lull"))
        self.step(15000, "switch", hold="word")
        for i in range(17):
            self.step(15001 + i, "follow")
        self.assertNotIn("loose", self.s)

    def test_loose_cli(self):
        with tempfile.TemporaryDirectory() as td:
            def cli(*args):
                return json.loads(subprocess.check_output(
                    [sys.executable, "-B", str(ROOT / "scripts/runtime.py"), *args],
                    env=dict(os.environ, TMP=td, TEMP=td, TMPDIR=td),
                ))
            cli("switch", "--hold", "food")
            cli("follow")
            self.assertIn("回想", cli("lull"))
            self.assertNotIn("回想", cli("lull"))

    def test_real(self):
        for i, scene in enumerate(["task", "serious", "rush"]):
            self.step(i * 2, action="wc")
            out = self.step(i * 2 + 1, scene)
            self.assertNotIn("候选", out)
            self.assertNotIn("建议字数上限", out)
            self.assertIsNone(self.s["active"])

    def test_controls(self):
        self.step(action="coffee")
        coffee = self.step(1200, action="status")["数值"]
        self.assertEqual(coffee["咖啡余效分钟"], 80)
        self.step(1201, action="wc")
        self.assertLess(
            self.step(1202, action="status")["数值"]["尿意"], coffee["尿意"]
        )
        self.step(1210, action="sleep")
        self.assertLess(self.step(1220, action="status")["数值"]["精力"], 15)
        self.step(1230, action="wake")
        self.assertGreater(self.step(1240, action="status")["数值"]["精力"], 40)
        self.assertIn("优先", self.step(1241, action="deadline"))
        self.assertIn("优先", self.step(1800))
        self.assertNotIn("优先", self.step(2400))
        self.assertEqual(self.step(2401, model="mini")["记忆片段"], 1)
        self.step(2402, action="normal")
        self.assertEqual(self.s, rt.new())

    def test_all_events(self):
        for e in EVENTS.values():
            s = rt.new()
            start(s, e, BASE.timestamp(), self.rng)
            self.assertEqual(
                rt.tick(s, BASE + timedelta(seconds=1), "follow")["候选"]["线索"],
                e.middle,
            )
            out = rt.tick(s, BASE + timedelta(seconds=e.duration[1] + 1), "follow")
            self.assertEqual(out["候选"]["线索"], e.end)

    def test_every_event_has_a_real_trigger(self):
        # Inspect the eligible pool at each hour and weekday, including late in the hour.
        eligible = set()

        class Probe(random.Random):
            def random(self):
                return 0.0

            def choices(self, pool, weights):
                eligible.update(e.key for e in pool)
                return [pool[0]]

        rng = Probe(1)
        for hour in range(168):
            now = BASE + timedelta(hours=hour)
            for scene in SCENES[:9]:
                s = rt.new()
                s.update(turn=2, sitting=40)
                if scene == "chat" and hour % 2:
                    effect(s, "coffee", now.timestamp() - 600)
                flags = body(s, now, scene, 2)[3]
                choose(s, now.timestamp(), scene, flags, rng, None)
        self.assertEqual(eligible, set(EVENTS))

    def test_frequency(self):
        counts = []
        union = set()
        for density in rt.CFG["frequency"]:
            s = rt.new()
            s["density"] = density
            rng = random.Random(17)
            seen = Counter()
            group = {}
            prev = -100
            for i in range(6000):
                now = BASE + timedelta(seconds=i * 180)
                scene = rng.choice(SCENES[:9])
                out = rt.tick(s, now, scene, rng=rng)
                if "候选" in out:
                    e = EVENTS[s["active"]["key"]]
                    self.assertIn(scene, e.scenes)
                    self.assertGreater(i - prev, rt.CFG["gap_turns"][density])
                    self.assertGreaterEqual(i - group.get(e.group, -100), 35 / 3)
                    self.assertNotIn(e.key, s["recent"][:-1])
                    seen[e.key] += 1
                    group[e.group] = prev = i
            union.update(seen)
            print(density, sum(seen.values()), "/ 6000, unique:", len(seen))
            counts.append(sum(seen.values()))
        self.assertTrue(0 < counts[0] < counts[1] < counts[2] < 3000)
        print("Sampled across all runs:", len(union), "of", len(EVENTS))

    def test_cli_isolation(self):
        with tempfile.TemporaryDirectory() as td:

            def cli(*args, thread="a", ok=True):
                p = subprocess.run(
                    [sys.executable, "-B", str(ROOT / "scripts" / "runtime.py"), *args],
                    env=dict(
                        os.environ, TMP=td, TEMP=td, TMPDIR=td, CODEX_THREAD_ID=thread
                    ),
                    cwd=td,
                    check=False,
                    capture_output=True,
                )
                self.assertEqual(p.returncode == 0, ok, p.stderr)
                if ok:
                    return json.loads(p.stdout)

            cli("chat", "--seed", "1", ok=False)
            cli("--preview", "--at", "2026-12-25T17:57", "--seed", "5")
            self.assertFalse(list(Path(td).rglob("*.json")))
            cli("--action", "wc")
            self.assertEqual(cli("follow")["候选"]["阶段"], "还在进行")
            self.assertIsNone(cli("--action", "status", thread="b")["当前事件"])
            cli("--action", "normal", thread="b")
            files = list(Path(td).rglob("*.json"))
            self.assertEqual(len(files), 1)
            files[0].write_text("{", encoding="utf8")
            self.assertIsNone(cli("--action", "status")["相隔秒"])
            cli("--action", "normal")
            self.assertFalse(list(Path(td).rglob("*.json")))


if __name__ == "__main__":
    unittest.main()
