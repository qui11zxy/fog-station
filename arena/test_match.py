import gzip
import json
import subprocess
import sys
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from referee import ROOT, load, save, validate, actions
from policy import perception, MotionGrace, STOP
from replay import verify

HERE = Path(__file__).resolve().parent


GODOT=os.getenv("GODOT") or next(ROOT.glob("Godot*/*64.exe"),None) or shutil.which("godot")


class TestMatch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.backend="python"
        self.cfg = load(HERE/"demo.json")
        self.cfg.update(day_ticks=12, night_ticks=12, seed=53, bot_seed=128, stride=4, vote_seconds=2)
        for player in self.cfg["players"]:
            player["cmd"][1] = str(HERE/"bot.py")
        self.run_dir = self.base/"run"

    def launch(self):
        save(self.base/"cfg.json", self.cfg)
        self.p = subprocess.Popen([sys.executable, HERE/"referee.py", self.base/"cfg.json", "--engine",self.backend,"--out", self.run_dir])
        self.addCleanup(self.stop, self.p)

    def stop(self, p):
        if p.poll() is None:
            p.kill()
            p.wait()

    def wait_for(self, name):
        path = self.run_dir/name
        for _ in range(200):
            if path.exists():
                return path
            time.sleep(.05)
        self.fail(name)

    def test_invalid(self):
        for obj in [dict(day=2,votes={"1":0}), dict(day=1,votes={}), dict(day=1,votes={"1":True}),
                    dict(day=1,votes={"1":2}), dict(day=1,votes={"1":0},instructions={"1":"雪"*513})]:
            with self.assertRaises(ValueError):
                validate(obj,1,["1"])

    def test_external(self):
        self.cfg["mode"] = "external"
        self.launch()
        for day in (1,2):
            template = self.wait_for(f"day-{day}/template.json")
            path = template.parent
            data = load(template)
            self.assertNotIn("feedback", (path/"public.json").read_text("utf8"))
            self.assertNotIn("instructions",data)
            self.assertFalse((path/"private-1.json").exists())
            self.assertTrue((self.base/f"seat-1-day-{day}.out").read_text("utf8"))
            if day == 1:
                save(path/"result.json", dict(data,day=2))
                save(path/"say-001.json",dict(seat=1,text="讨论"))
                time.sleep(.6)
                self.assertFalse((path/"closed.json").exists())
                (self.base/"seat-1-day-1.in").write_text("驻守","utf8")
            else:
                data["votes"] = dict.fromkeys(data["votes"],2)
            if day == 1:
                save(path/"result.json", data)
            else:
                cli = [sys.executable, HERE/"channel.py", path]
                for seat in data["votes"]:
                    subprocess.run(cli+["vote",seat,"2"], check=True)
                subprocess.run(cli+["submit"], check=True)
        self.assertEqual(self.p.wait(10),0)
        self.assertEqual(load(path/"closed.json")["exiled_seat"],2)
        records=[json.loads(l) for l in (self.run_dir/"match.jsonl").read_text().splitlines()]
        dawn=next(r for r in records if r["event"]=="step" and r["tick"]==25)
        self.assertEqual(dawn["actions"]["1"][0]["move"],[0,0])
        self.assertNotEqual(dawn["actions"]["2"][0]["move"],[0,0])
        self.assertIn("讨论",(self.run_dir/"day-1/closed.json").read_text("utf8"))

    def test_late_turn(self):
        script = """import json,sys,time
for line in sys.stdin:
    msg=json.loads(line)
    i=msg['id']
    if i==2:
        time.sleep(.34)
    move=[0,1] if i==2 else [1,0]
    print(json.dumps(dict(id=i, actions=[dict(type='move', move=move)])),flush=True)
"""
        self.cfg.update(day_ticks=24,timeout_ms=250,reaction_ms=101,hold_ms=0)
        self.cfg["players"][0]["cmd"]=["python","-c",script]
        self.launch()
        self.assertEqual(self.p.wait(12),0)
        log=[json.loads(row) for row in (self.run_dir/"match.jsonl").read_text().splitlines()]
        steps=[row for row in log if row["event"]=="step"]
        self.assertEqual(steps[1]["observed_tick"],1)
        self.assertEqual(steps[0]["after"]["1"][0],steps[1]["after"]["1"][0])
        self.assertEqual(steps[1]["actions"]["1"][0]["move"],[0,0])
        self.assertTrue(any(e["event"]=="discarded" and e["id"]==2 for e in log))
        self.assertTrue(any(row["actions"]["1"][0]["move"]==[1,0] for row in steps[2:5]))
        self.assertFalse(any(row["actions"]["1"][0]["move"]==[0,1] for row in steps))

    def test_replay_and_auto(self):
        self.launch()
        self.assertEqual(self.p.wait(12),0)
        path=self.run_dir/"replay.jsonl.gz"
        self.assertEqual(verify(path),51)
        with gzip.open(path,"rt",encoding="utf8") as f:
            rows=[json.loads(line) for line in f]
        exchanges=[r for r in rows if r["event"]=="exchange"]
        self.assertEqual({r["request"] for r in exchanges},{"turn","vote","end"})
        self.assertEqual(len(set(rows[0]["seeds"].values())),3)
        for k,m in exchanges[0]["messages"].items():
            self.assertEqual(m["seed"],rows[0]["seeds"][k])
            self.assertNotIn("seed",m["rules"])
        self.assertFalse(list(self.base.glob("*.out")))
        self.assertTrue(any(e["event"]=="frame" and e["slots"] for e in rows))

    def test_grace(self):
        g=MotionGrace(4)
        motion=dict(type="move",move=[1,0],sprint=True,look=[1,0])
        self.assertEqual(g.missing("1",0,True),([STOP],0))
        g.accept("1",[motion,dict(type="attack")],[dict(ok=True)]*2,2)
        self.assertEqual(g.missing("1",4,True),([motion],4))
        self.assertEqual(g.missing("1",6,True),([motion],2))
        self.assertEqual(g.missing("1",8,True),([STOP],0))
        self.assertFalse(actions([dict(type="attack",tick=23)]))
        self.assertFalse(actions([dict(type="attack",delay_ms=10)]))
        from engine import Engine
        e=Engine(dict(names=list("abc"),stride=6,rules=dict(seed=53,killers=1,safers=2)),0)
        x=e.current["1"]["self"]["position"][0]
        e.advance({"1":[dict(type="move",move=[1,0])],"hold_ticks":{"1":4}})
        self.assertAlmostEqual(e.current["1"]["self"]["position"][0],x+4*.165)

    def test_delayed_impact(self):
        from engine import Engine,Vector2
        from station import Perception
        for recognized,visible in ((False,True),(True,True),(False,False)):
            e=Engine(dict(names=list("abc"),stride=1,rules=dict(seed=53,killers=1,safers=2,day_ticks=1)),3)
            e.advance({})
            players=e.state.players
            attacker=next(i for i in players if players[i].killer)
            victim,witness=[i for i in players if not players[i].killer]
            key=str(victim)
            players[attacker].position=Vector2(100,100)
            players[victim].position=Vector2(100.8 if visible else 101.3,100)
            players[victim].facing=Vector2(1,0)
            players[witness].position=Vector2(103,102)
            players[witness].facing=Vector2(-1,0)
            Perception.update(e.state,e.sim._map,False)
            if visible:
                players[victim].contacts[attacker].recognized=recognized
            else:
                self.assertNotIn(attacker,players[victim].contacts)
            e.advance({str(attacker):[dict(type="attack",look=[1,0])]})
            now=perception(e.current,e.observed(),"split")
            hit=next(x for x in now[key]["events"] if x["type"]=="hit")
            self.assertNotIn("attacker_seat",hit)
            self.assertEqual(now[key]["self"]["hp"],2)
            self.assertFalse(now[key]["hit_sources"])
            self.assertNotIn("observed_attack",[x["type"] for x in now[key]["events"]])
            self.assertNotIn("observed_hit",[x["type"] for x in now[str(witness)]["events"]])
            for _ in range(3):
                e.advance({})
            later=perception(e.current,e.observed(),"split")
            self.assertEqual("observed_attack" in [x["type"] for x in later[key]["events"]],visible)
            self.assertIn("observed_hit",[x["type"] for x in later[str(witness)]["events"]])
            self.assertEqual(bool(later[key]["hit_sources"]),recognized)
            if recognized:
                self.assertEqual(later[key]["hit_sources"][0]["attacker_seat"],attacker)

    def test_interactions(self):
        from engine import Engine
        e=Engine(dict(names=list("abc"),stride=4,rules=dict(seed=53,killers=1,safers=2)),0)
        sim=e.sim
        player=e.state.players[1]
        def approach(slot):
            player.position=slot.position
            sim.step()
            return next(pt for pt in e.snapshot({})["1"]["search_points"] if pt["position"]==slot.position)
        monitor=approach(next(slot for slot in sim._exploration._slots if slot.kind=="monitor"))
        self.assertTrue(e.submit(1,dict(type="read_monitor",target=monitor["handle"]))["ok"])
        for _ in range(21):
            e.advance({})
        self.assertEqual(e.current["1"]["monitor_result"]["seat"],1)
        cabinet=next(slot for slot in sim._exploration._slots if slot.kind!="monitor" and slot.contents_list)
        box=approach(cabinet)
        self.assertTrue(e.submit(1,dict(type="search",target=box["handle"]))["ok"])
        for _ in range(14):
            e.advance({})
        opened=approach(cabinet)
        item=opened["items"][0]["handle"]
        self.assertTrue(e.submit(1,dict(type="take_item",target=box["handle"],item=item))["ok"])
        e.advance({})
        self.assertTrue(e.current["1"]["inventory"])

    def test_combat(self):
        from engine import Engine,Vector2
        e=Engine(dict(names=list("abc"),stride=1,rules=dict(seed=53,killers=1,safers=2,day_ticks=1)),0)
        e.advance({})
        players=e.state.players
        attacker=next(i for i in players if players[i].killer)
        victim=next(i for i in players if not players[i].killer)
        for hit in (1,2):
            players[attacker].position=Vector2(100,100)
            players[victim].position=Vector2(101,100)
            e.advance({str(attacker):[dict(type="attack",look=[1,0])]})
            if hit==1:
                self.assertEqual(players[victim].hp,2)
                for _ in range(12):
                    e.advance({})
        self.assertFalse(players[victim].alive)
        self.assertEqual(e.sim._combat[0].target,victim)
        self.assertEqual(e.sim._combat[0].damage,1)

    def test_snapshots(self):
        from engine import Engine
        e=Engine(dict(names=list("abc"),stride=4,rules=dict(seed=53,killers=1,safers=2,day_ticks=8,night_ticks=8)),3)
        x=e.current["1"]["self"]["position"][0]
        e.advance({"1":[dict(type="move",move=[1,0])]})
        self.assertAlmostEqual(e.observed()["1"]["self"]["position"][0],x+.165)
        self.assertNotIn("map",e.observed()["1"])
        e.advance({})
        self.assertEqual(e.observed()["1"]["phase"],"day")
        self.assertEqual(e.current["1"]["phase"],"night")
        e.advance({})
        e.advance({})
        self.assertEqual(len(e.history),0)
        e.advance({"resolve":{}})
        self.assertEqual(e.observed()["1"]["day"],2)

    def test_timeout(self):
        self.cfg["players"][0]["cmd"] = ["python","-c",
            "import sys,json,time\nfor line in sys.stdin:\n m=json.loads(line)\n if m['type']=='vote':time.sleep(.4)\n print(json.dumps(dict(id=m['id'])),flush=True)"]
        self.cfg["vote_seconds"] = .3
        self.launch()
        self.assertEqual(self.p.wait(10),0)
        self.assertEqual(load(self.run_dir/"day-1/closed.json")["votes"]["1"],0)
        self.assertIn("TimeoutError",(self.run_dir/"match.jsonl").read_text())

    @unittest.skipUnless(GODOT and (ROOT/"game/app").exists(),"optional Godot client")
    def test_guest(self):
        self.backend="godot"
        self.guest("join")

    @unittest.skipUnless(GODOT and (ROOT/"game/app").exists(),"optional Godot client")
    def test_python_guest(self):
        self.guest("arena")

    def guest(self,mode):
        self.cfg["mode"]="timed"
        self.cfg["players"][0] = dict(name="Guest",human=True)
        self.cfg["port"] = 29486
        self.launch()
        self.wait_for("engine.log" if mode=="join" else "match.jsonl")
        import os
        godot = os.getenv("GODOT") or next(ROOT.glob("Godot*/*64.exe"),"godot")
        guest = subprocess.Popen([godot,"--headless","--path",ROOT/"game","--log-file",self.base/"guest.log",
                                  "-s","qa/arena_guest.gd","--","--net="+mode,"--nick=Guest","--port=29486"])
        self.addCleanup(self.stop,guest)
        self.assertEqual(guest.wait(19),0)
        self.assertEqual(self.p.wait(5),0)
        self.assertEqual(load(self.run_dir/"day-1/closed.json")["votes"]["1"],2)
        self.assertIn('"move"',(self.run_dir/"match.jsonl").read_text())


if __name__ == "__main__":
    unittest.main()
