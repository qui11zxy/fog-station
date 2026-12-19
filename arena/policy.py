"""Seat timing rules common to the Python and optional Godot backends."""

STOP = {"type":"move", "move":[0,0], "sprint":False}
VISUAL_EVENTS = {"contact_enter","recognized","goodwill","observed_hit","dealt_hit","observed_attack","monitor_read"}


def visual(event):
    return event["type"] in VISUAL_EVENTS or "contact_id" in event


def perception(current, past, mode):
    """Do not mutate either snapshot. Old coordinates are in world space."""
    if mode=="snapshot":
        return past
    result={}
    for seat,now in current.items():
        old=past[seat]
        v=now.copy()
        v["vision_tick"]=old["tick"]
        for name in ("contacts","known_beds","known_overlooks","search_points","direction_hint",
                     "monitor_result","monitor_history"):
            v[name]=old[name]
        # Damage and self action confirmations use the actual clock. Identity
        # requires recognition at impact AND delivery of that visual frame.
        own=[]
        for event in now["events"]:
            if visual(event):
                continue
            if event["type"]=="hit":
                event={k:x for k,x in event.items() if k!="attacker_seat"}
            own.append(event)
        own.extend(e for e in old["events"] if visual(e))
        v["events"]=sorted(own,key=lambda e:e["id"])
        v["hit_sources"]=[dict(hit_id=e["id"],tick=e["tick"],attacker_seat=e["attacker_seat"])
                          for e in old["events"] if e["type"]=="hit" and "attacker_seat" in e]
        if "death" in now:
            v["death"]=old.get("death",{"cause":now["death"]["cause"]})
        result[seat]=v
    return result


class MotionGrace:
    """Carry only an accepted continuous motion during a bounded outage."""
    def __init__(self, ticks):
        self.ticks=ticks
        self.reset()

    def reset(self):
        self.motion={}
        self.since={}

    def accept(self, seat, commands, receipts, tick):
        self.since.pop(seat,None)
        for cmd,ack in zip(commands,receipts):
            if cmd["type"]=="move" and ack["ok"]:
                self.motion[seat]=(tick,cmd)

    def missing(self,seat,tick,allowed):
        start=self.since.setdefault(seat,tick)
        last=self.motion.get(seat)
        remaining=self.ticks-(tick-start)
        if not allowed or not last or start-last[0]>10 or remaining<=0:
            self.motion.pop(seat,None)
            return [STOP],0
        return [last[1]],remaining
