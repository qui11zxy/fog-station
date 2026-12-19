"""Fog Station local referee. Python 3.11+, no pip packages."""
from engine import Engine
from replay import Replay
from policy import perception, MotionGrace, STOP
import random
import argparse
import concurrent.futures as futures
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
CLOCK = time.monotonic


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate key")
        return obj
    return json.loads(path.read_text("utf-8-sig"), object_pairs_hook=unique)


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), "utf-8")
    # Windows readers may briefly prevent replacement while polling.
    for attempt in range(11):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if attempt==10:
                raise
            time.sleep(.01)


def valid_text(value, limit):
    return isinstance(value, str) and len(value) <= limit and all(
        c.isprintable() or c in "\n\t" for c in value)


def validate(data, day, eligible):
    require(isinstance(data, dict) and type(data.get("day")) is int and data.get("day") == day, "wrong day")
    votes = data.get("votes")
    require(set(data)=={"day","votes"}, "only day and votes are accepted")
    require(isinstance(votes, dict) and set(votes) == set(eligible), "need all living votes")
    require(all(type(v) is int and (v == 0 or str(v) in eligible) for v in votes.values()), "invalid target")
    return votes


def exchange(proc, msg, engine=False):
    stream = proc.stdin
    stream.write(json.dumps(msg, separators=(",", ":"), allow_nan=False).encode()
                 + (b"|\n" if engine else b"\n"))
    stream.flush()
    if engine:
        for line in proc.stdout:
            if line.startswith(b"@"):
                return json.loads(line[1:])
        raise RuntimeError("Godot stopped, check engine.stderr")
    line = proc.stdout.readline(16385)
    require(line.endswith(b"\n") and len(line) <= 16384, "EOF or oversized reply")
    reply = json.loads(line.decode("utf8"))
    require(isinstance(reply, dict) and type(reply.get("id")) is int and reply["id"] == msg["id"], "unexpected id")
    json.dumps(reply, allow_nan=False, ensure_ascii=False).encode("utf8")
    return reply


def actions(raw):
    """At most one motion plus one action. The game validates semantics."""
    if not isinstance(raw, list) or len(raw) > 2:
        return []
    result = []
    for cmd in raw:
        if not isinstance(cmd, dict) or not isinstance(cmd.get("type"), str) or len(cmd["type"]) > 32:
            return []
        if cmd.keys()-{"type","move","look","sprint","target","item","clue_day","location"}:
            return []
        clean = {"type":cmd["type"]}
        for key in ("move","look"):
            if key in cmd:
                vec = cmd[key]
                if not isinstance(vec,list) or len(vec) != 2 or not all(
                        type(n) in (float,int) and abs(n) <= 2 for n in vec):
                    return []
                clean[key] = vec
        for key in ("target","item","clue_day"):
            if key in cmd:
                if type(cmd[key]) is not int or not 0 <= cmd[key] <= 2147483647:
                    return []
                clean[key] = cmd[key]
        if "location" in cmd:
            if not valid_text(cmd["location"],160):
                return []
            clean["location"] = cmd["location"]
        if "sprint" in cmd:
            if type(cmd["sprint"]) is not bool:
                return []
            clean["sprint"] = cmd["sprint"]
        result.append(clean)
    return result if len({x["type"]=="move" for x in result}) == len(result) else []


def timed_exchange(proc,msg):
    result=exchange(proc,msg)
    return CLOCK(),result


class Match:
    def __init__(self, args):
        self.cfg = c = load(args.config)
        self.base = args.config.resolve().parent
        players = c["players"]
        self.names = [p["name"] for p in players]
        require(len(set(self.names)) == len(players) and all(valid_text(n, 12) and n.strip() == n and n for n in self.names), "invalid names")
        self.humans = [i for i, p in enumerate(players, 1) if p.get("human")]
        self.mode = args.mode or c.get("mode", "timed" if self.humans else "auto")
        self.stride = c.get("stride", 2 if self.humans else 4)
        self.seconds = c.get("vote_seconds", 60)
        ms = args.timeout_ms if args.timeout_ms is not None else c.get("timeout_ms",250)
        lag = args.reaction_ms if args.reaction_ms is not None else c.get("reaction_ms",200)
        require(type(ms) is int and type(lag) is int and 0 <= lag <= 10000 and type(self.stride) is int, "invalid timing")
        self.timeout = ms/1000
        self.delay = (lag+49)//50
        hold=args.hold_ms if args.hold_ms is not None else c.get("hold_ms",200)
        require(type(hold) is int and 0<=hold<=10000 and hold%50==0,"hold_ms must be a multiple of 50")
        self.grace=MotionGrace(hold//50)
        self.vision=args.vision or c.get("vision","split")
        require(self.vision in ("split","snapshot"),"invalid vision mode")
        self.legacy = args.engine=="godot"
        self.local = None
        self.late = {}
        self.gateway = None
        require(self.mode in ("auto","timed", "external") and 1 <= self.stride <= 10
                and 0 < self.timeout <= 60
                and 0 < self.seconds <= 1800 and len(self.humans) <= 11, "invalid timing or seats")
        self.rules = dict(killers=c.get("killers", 1), day_ticks=c.get("day_ticks", 2000),
                          night_ticks=c.get("night_ticks", 2000), meeting_ticks=max(1, int(self.seconds * 20)))
        self.rules["safers"] = len(players) - self.rules["killers"]
        require(all(type(v) is int and 1 <= v <= 36000 for v in self.rules.values())
                and self.rules["killers"] <= 4 and self.rules["safers"] <= 8, "invalid rules")
        self.out = (args.out or ROOT / "out" / ("arena-" + secrets.token_hex(5))).resolve()
        self.out.mkdir(parents=True, exist_ok=False)
        print(self.out, flush=True)
        self.log = (self.out / "match.jsonl").open("w", encoding="utf8")
        self.replay=Replay(self.out/"replay.jsonl.gz")
        self.tick=0
        self.pool = futures.ThreadPoolExecutor(max_workers=16)
        self.procs = {}
        self.bots = {}
        self.serial = 0
        if self.legacy:
            self.godot = args.godot or os.getenv("GODOT") or next(ROOT.glob("Godot*/*64.exe"), "godot")

    def record(self, kind, **fields):
        if kind=="human":
            fields["tick"]=self.tick
        self.replay.write(kind,**fields)
        print(json.dumps(dict(event=kind, **fields), ensure_ascii=True), file=self.log, flush=True)

    def spawn(self, key, cmd):
        with (self.out / (key + ".stderr")).open("wb") as err:
            cwd=self.base if key=="engine" else self.base/self.cfg["players"][int(key)-1].get("cwd",".")
            p = subprocess.Popen(cmd, cwd=cwd, stdin=-1, stdout=-1, stderr=err,
                                 env=dict(os.environ, PYTHONUTF8="1"))
        self.procs[key] = p
        return p

    def engine(self, packet):
        if packet and "names" not in packet and packet.keys()!={"remaining"}:
            self.replay.write("input", tick=self.tick, packet=packet)
        views=self._engine(packet)
        if "waiting" not in views:
            self.tick=views["1"]["tick"]
        return views

    def _engine(self, packet):
        if not self.legacy:
            if self.local is None:
                self.local=Engine(packet,self.delay,self.replay)
                if self.humans:
                    from gateway import Gateway
                    self.gateway=Gateway(packet,self.record)
                views=self.local.current
            elif self.gateway and not self.gateway.started:
                views=self.local.current
            else:
                if self.gateway:
                    self.gateway.receive(self.local)
                views=self.local.advance(packet)
            if self.gateway:
                return self.gateway.publish(views,packet)
            return views
        v = self.pool.submit(exchange, self.procs["engine"], packet, True).result(15)
        for frame in v.pop("frames",[]):
            self.replay.frame(frame["views"],frame["world"])
        self.legacy_seen=v.pop("observed",None)
        require(v, "Godot rejected match or port")
        human = v.pop("human_log", [])
        if human:
            self.record("human", commands=human)
        return v

    def ask(self, kind, views, timeout, extra=None, poll=None, receive=None):
        # A pipe has one reader. Never queue frames behind an overdue decision.
        self.serial += 1
        pending = {}
        replies = {}
        self.timeouts=set()
        messages={}
        elapsed={}
        began=CLOCK()
        deadline = began+timeout

        def request(k, msg):
            messages[k]=msg
            future=self.pool.submit(timed_exchange,self.bots[k],msg)
            pending[future]=(k,msg,False)

        for k,v in views.items():
            if k not in self.bots:
                continue
            msg=dict(id=self.serial,type=kind,view=v,**(extra or {}).get(k,{}))
            if k in self.late:
                pending[self.late.pop(k)]=(k,msg,True)
            else:
                request(k,msg)
        while pending:
            left=max(0,deadline-CLOCK())
            done,_=futures.wait(pending,min(.05,left) if poll else left,
                                return_when=futures.FIRST_COMPLETED)
            if not done and CLOCK()>=deadline:
                for task,(k,msg,old) in pending.items():
                    self.late[k]=task
                    self.timeouts.add(k)
                    self.record("timeout",seat=k,request=kind,id=self.serial,error="TimeoutError")
                break
            for task in done:
                k,msg,old=pending.pop(task)
                try:
                    finished,r=task.result()
                except Exception as exc:
                    self.record("disabled",seat=k,error=repr(exc))
                    self.bots.pop(k).kill()
                    continue
                if not old:
                    elapsed[k]=round(1000*(finished-began),3)
                if old:
                    self.record("discarded",seat=k,id=r["id"])
                    if CLOCK()>=deadline:
                        self.timeouts.add(k)
                    if CLOCK()<deadline:
                        request(k,msg)
                elif finished<=deadline:
                    replies[k]=r
                    if receive:
                        receive(k,r)
                else:
                    self.timeouts.add(k)
                    self.record("timeout",seat=k,request=kind,id=self.serial,error="TimeoutError")
            if poll and pending:
                poll()
        # Do not serialize referee-private data until the decision window has closed.
        public_keys={"id","actions","vote","item","claims","chat"}
        self.replay.write("exchange",id=self.serial,request=kind,tick=self.tick,messages=messages,
                          elapsed_ms=elapsed,timeouts=sorted(self.timeouts),
                          replies={k:{f:x for f,x in r.items() if f in public_keys} for k,r in replies.items()})
        return replies

    def meeting(self, views):
        alive = {k:v for k,v in views.items() if "meeting" in v}
        first = next(iter(alive))
        day = alive[first]["day"]
        path = self.out / f"day-{day}"
        path.mkdir()
        reports = {} if self.mode=="auto" else self.ask("report", alive, max(1, self.timeout))
        actions = {}
        for k, r in reports.items():
            actions[k] = []
            if valid_text(r.get("chat"), 160):
                actions[k].append(dict(type="chat", text=r["chat"]))
            if type(r.get("item")) is int:
                actions[k].append(dict(type="present_clue", item=r["item"]))
                for claim in r.get("claims", [])[:12] if isinstance(r.get("claims"), list) else []:
                    if isinstance(claim, dict) and type(claim.get("target")) is int and claim.get("claim") in ("visited","not_visited"):
                        actions[k].append(dict(type="identify", target=claim["target"], claim=claim["claim"]))
                actions[k].append(dict(type="confirm_identify"))
        views = self.engine(actions)
        self.record("presentation", actions=actions, receipts={k:v["receipts"] for k,v in views.items()})
        public = path / "public.json"
        deadline = CLOCK() + self.seconds
        seen = set()

        def publish():
            save(public, dict(day=day, mode=self.mode, roster=views[first]["roster"], meeting=views[first]["meeting"]))

        def poll():
            nonlocal views
            packet = {"remaining": max(0, int((deadline-CLOCK())*20)) if self.mode == "timed" else 0}
            for file in sorted(path.glob("say-*.json")):
                if file in seen:
                    continue
                try:
                    msg = load(file)
                    seat = str(msg["seat"])
                    require(seat in alive and valid_text(msg["text"], 160), "invalid chat")
                    packet.setdefault(seat, []).append(dict(type="chat", text=msg["text"]))
                    seen.add(file)
                except (ValueError, KeyError, TypeError, OSError):
                    continue
            if self.humans or len(packet) > 1:
                views = self.engine(packet)
                publish()

        publish()
        print("Meeting", day, self.mode, path, flush=True)
        if self.mode == "external":
            save(path / "template.json", dict(day=day, votes=dict.fromkeys(alive, 0)))
            last_error = ""
            while True:
                poll()
                file = path / "result.json"
                if file.exists():
                    try:
                        votes = validate(load(file), day, alive)
                        break
                    except (ValueError, OSError, RecursionError) as e:
                        if str(e) != last_error:
                            print("Rejected", e, flush=True)
                            self.record("rejected", reason=str(e))
                            last_error = str(e)
                time.sleep(.15)
        else:
            votes = {}
            def lock(k, r):
                nonlocal views
                t = r.get("vote")
                votes[k] = t if type(t) is int and str(t) in alive else 0
                views = self.engine({"lock":{k:votes[k]}, "remaining":max(0,int((deadline-CLOCK())*20))})
                self.record("locked", seat=k, target=votes[k])
                publish()

            self.ask("vote", {k:views[k] for k in alive}, max(0, deadline-CLOCK()), poll=poll, receive=lock)
            humans = set(self.humans) & set(views[first]["meeting"]["eligible"])
            while CLOCK() < deadline and not humans <= set(views[first]["meeting"]["confirmed"]):
                time.sleep(.05)
                poll()
        views = self.engine({"resolve":votes})
        archive = views[first]["meeting_archive"]
        save(path / "closed.json", archive)
        self.record("closed", meeting=archive)
        return views

    def run(self):
        if self.legacy:
            self.spawn("engine", [self.godot,"--headless","--path",ROOT/"game","--log-file", self.out/"engine.log","-s","arena.gd"])
        rules = dict(self.rules, seed=self.cfg.get("seed", secrets.randbits(50)))
        port = self.cfg.get("port", 27180)
        require(type(rules["seed"]) is int and 0<=rules["seed"]<2**53,"seed must be a nonnegative 53-bit integer")
        bot_seed=self.cfg.get("bot_seed",secrets.randbits(32))
        require(type(bot_seed) is int and 0<=bot_seed<2**32,"invalid bot_seed")
        rng=random.Random(bot_seed)
        seeds={str(i):rng.getrandbits(32) for i in range(1,len(self.names)+1)}
        self.record("start", protocol=2,replay_version=1,tick_rate=20,bot_seed=bot_seed,seeds=seeds,
                    humans=self.humans,vision=self.vision,hold_ms=self.grace.ticks*50,rules=rules, names=self.names, mode=self.mode, reaction_ms=self.delay*50,timeout_ms=round(self.timeout*1000),stride=self.stride,engine="godot" if self.legacy else "python")
        views = self.engine(dict(names=self.names, rules=rules, stride=self.stride, humans=self.humans,
                                 port=port, delay=self.delay, capture=True, external=self.mode=="external"))
        if "waiting" in views:
            print("Waiting on", "UDP" if self.legacy else "TCP", port, [self.names[i-1] for i in self.humans], flush=True)
        while "waiting" in views:
            time.sleep(.05)
            views = self.engine({})
        for i,p in enumerate(self.cfg["players"], 1):
            if i not in self.humans:
                cmd = p["cmd"].copy()
                if cmd[0] == "python":
                    cmd[0] = sys.executable
                elif (self.base/p.get("cwd",".")/cmd[0]).is_file():
                    cmd[0]=str((self.base/p.get("cwd",".")/cmd[0]).resolve())
                self.bots[str(i)] = self.spawn(str(i),cmd)
        while True:
            v = views["1"]
            if v["phase"] == "ended":
                save(self.out/"result.json", v["result"])
                self.record("ended", result=v["result"])
                self.ask("end", views, 1)
                print(v["result"]["winner"], v["result"]["reason"])
                return
            if v["phase"] == "meeting":
                self.grace.reset()
                views = self.meeting(views)
                continue
            start = CLOCK()
            past = (self.legacy_seen or views) if self.legacy else self.local.observed()
            observed = perception(views,past,self.vision)
            extra = {k:dict(decision_tick=v["tick"],vision_tick=past[k]["tick"],
                            reaction_ms=self.delay*50) for k in views}
            if not v["tick"]:
                for k,e in extra.items():
                    e.update(protocol=2,rules=self.rules,names=self.names,mode=self.mode,seed=seeds[k],
                             vision=self.vision,hold_ms=self.grace.ticks*50,
                             stride=self.stride,timeout_ms=round(self.timeout*1000))
            replies = self.ask("turn", observed, self.timeout, extra)
            packet={}
            holds={}
            for k in views:
                if int(k) in self.humans:
                    continue
                if k not in replies:
                    packet[k],left=self.grace.missing(k,v["tick"],k in self.timeouts)
                    if left:
                        holds[k]=left
                    continue
                r=replies[k]
                raw=r.get("actions",[])
                cmds=actions(raw)
                if r.keys()-{"id","actions"} or (raw!=[] and not cmds):
                    self.record("invalid_turn",seat=k,id=self.serial)
                    cmds=[STOP]
                packet[k]=cmds
            if self.humans:
                time.sleep(max(0, start + min(self.stride,v["remaining_ticks"])/20 - CLOCK()))
            views = self.engine(dict(packet,hold_ticks=holds) if holds else packet)
            for k in replies:
                self.grace.accept(k,packet[k],views[k]["receipts"],v["tick"])
            self.record("step", tick=v["tick"], observed_tick=past["1"]["tick"], hold_ticks=holds, phase=v["phase"], actions=packet,
                        after={k:[u["self"]["position"],u["self"]["hp"],u["receipts"],u["events"]] for k,u in views.items()})

    def close(self):
        self.replay.close()
        if self.gateway:
            self.gateway.close()
        for p in self.procs.values():
            if p.poll() is None:
                try:
                    p.wait(.15)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
        self.pool.shutdown()
        for p in self.procs.values():
            p.stdin.close()
            p.stdout.close()
        self.log.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path, nargs="?", default=Path(__file__).with_name("demo.json"))
    parser.add_argument("--mode", choices=["auto","timed","external"])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--godot")
    parser.add_argument("--engine",choices=["python","godot"],default="python")
    parser.add_argument("--timeout-ms",type=int)
    parser.add_argument("--reaction-ms",type=int)
    parser.add_argument("--hold-ms",type=int)
    parser.add_argument("--vision",choices=["split","snapshot"])
    match = Match(parser.parse_args())
    try:
        match.run()
    finally:
        match.close()
