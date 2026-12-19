"""Example for a single seat. Keep stdout strictly JSONL."""
import json
import math
import sys
import random
from pathlib import Path

strategy = "巡逻"
seen = set()
suspects = set()
last_day = 0
external = False
offset = 0
def notes(seat,day):
    return Path(f"seat-{seat}-day-{day}")
while True:
    line = sys.stdin.buffer.readline()
    if not line:
        break
    msg = json.loads(line)
    v = msg["view"]
    me = v["self"]
    reply = {"id": msg["id"]}
    if msg["type"] == "turn":
        if "map" in v:
            layout = v["map"]
            rng = random.Random(msg["seed"])
            offset = rng.uniform(0,math.tau)
            external = msg["mode"]=="external"
        if last_day != v["day"]:
            last_day=v["day"]
            if external and last_day>1:
                try:
                    order=notes(me["seat"],last_day-1).with_suffix(".in").read_text("utf-8-sig").strip()
                    if 0<len(order)<=256:
                        strategy=order
                except (OSError,UnicodeError):
                    pass
        suspects.update(h["attacker_seat"] for h in v.get("hit_sources",[]))
        suspects.update(h["attacker_seat"] for h in v["events"] if h["type"]=="hit" and "attacker_seat" in h)
        seen.update(c["name"] for c in v["contacts"] if "name" in c)
        angle = offset + v["tick"] // 32 * 1.7 + me["seat"] * 2
        direction = [math.cos(angle), math.sin(angle)]
        actions = []
        if "驻守" in strategy or v["interaction"]:
            direction = [0, 0]
        elif v["phase"] == "night" and v["contacts"]:
            x, y = me["position"]
            a, b = v["contacts"][0]["position"]
            dist = max(.001, math.hypot(a-x, b-y))
            sign = -1 if me["role"] == "safer" or "避战" in strategy else 1
            direction = [sign*(a-x)/dist, sign*(b-y)/dist]
            if sign == 1 and dist <= me["attack_range"] and not me.get("attack_cooldown_ticks"):
                actions.append({"type":"attack", "look":direction})
        elif "调查" in strategy:
            for point in v["search_points"]:
                if point["can_search"]:
                    direction = [0, 0]
                    actions.append({"type":"read_monitor" if point["kind"]=="monitor" else "search",
                                    "target":point["handle"]})
                    break
        actions.insert(0, {"type":"move", "move":direction, "sprint":"疾跑" in strategy and me["fatigue"] < 55})
        reply["actions"] = actions if me["alive"] else []
    elif msg["type"] == "report":
        feedback = f'{me["role"]} HP{me["hp"]} 位于{me["location"]}，认出{sorted(seen)}，监控{v["monitor_history"]}'[:512]
        if external:
            try:
                notes(me["seat"],v["day"]).with_suffix(".out").write_text(feedback,"utf8")
            except OSError as exc:
                print(exc,file=sys.stderr)
        reply["chat"] = f'今天认出了 {len(seen)} 人。'
        seen.clear()
    elif msg["type"] == "vote":
        targets=sorted(suspects.intersection(v["meeting"]["eligible"]))
        reply["vote"] = rng.choice(targets) if targets else 0
        seen.clear()
    print(json.dumps(reply), flush=True)
    if msg["type"] == "end":
        break
