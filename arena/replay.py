"""Self-contained visualization input. Gzip JSONL, one authoritative frame per tick."""
import gzip
import json
from time import monotonic


class Replay:
    def __init__(self,path):
        self.stream=gzip.open(path,"wt",encoding="utf8",compresslevel=2)
        self.start=monotonic()
        self.slots=None
        self.last_tick=-1
        self.last_meeting=None

    def write(self,event,**fields):
        row=dict(event=event,wall_ms=round((monotonic()-self.start)*1000),**fields)
        self.stream.write(json.dumps(row,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n")

    def frame(self,views,world):
        v=views["1"]
        tick=v["tick"]
        if tick==self.last_tick:
            meeting=next((x["meeting"] for x in views.values() if "meeting" in x),None)
            if meeting!=self.last_meeting:
                self.write("discussion",tick=tick,meeting=meeting,views=views)
                self.last_meeting=meeting
            return
        if tick!=self.last_tick+1:
            raise RuntimeError(f"Replay tick gap {self.last_tick} -> {tick}")
        self.last_tick=tick
        self.last_meeting=next((x["meeting"] for x in views.values() if "meeting" in x),None)
        # Absolute replacement by slot index. Empty objects retire old drops.
        slots=world.pop("slots")
        changed={str(i):s for i,s in enumerate(slots)
                 if self.slots is None or i>=len(self.slots) or s!=self.slots[i]}
        self.slots=slots
        self.write("frame",tick=tick,day=v["day"],phase=v["phase"],world=world,
                   slot_count=len(slots),slots=changed,views=views)
        if v["phase"] in ("meeting","ended"):
            self.stream.flush()

    def close(self):
        self.stream.close()


def verify(path):
    tick=-1
    seats=set()
    slots={}
    ended=False
    with gzip.open(path,"rt",encoding="utf8") as f:
        for line in f:
            row=json.loads(line)
            if row["event"]=="start":
                seats={str(i+1) for i in range(len(row["names"]))}
            if row["event"]=="frame":
                tick+=1
                if not seats or row["tick"]!=tick or set(row["views"])!=seats or set(row["world"]["players"])!=seats:
                    raise ValueError(f"Missing frame or seat at {tick}")
                if any(v["tick"]!=tick or (not tick and "map" not in v) for v in row["views"].values()):
                    raise ValueError(f"Incomplete views at {tick}")
                slots.update(row["slots"])
                if any(str(i) not in slots for i in range(row["slot_count"])):
                    raise ValueError(f"Missing world slots at {tick}")
                ended=row["phase"]=="ended"
    if not ended:
        raise ValueError("No final frame")
    return tick+1


if __name__=="__main__":
    import sys
    print("verified frames",verify(sys.argv[1]))
